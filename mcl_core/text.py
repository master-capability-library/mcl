"""Handling of untrusted catalog values (contract 0.2, ADR-F03-004 revised).

Source catalogs were written by third parties and research agents. Their content is data,
never instructions. Two classes of catalog-derived values exist:

- Categorical tokens (kind, domain, evidence levels, hash/membership methods, dates, refs):
  exposed in structured fields only if they match TOKEN, a grammar without spaces. A value
  that does not match is replaced by NONSTANDARD and its cleaned text moves to the
  untrusted container.
- Free text (names, summaries, URLs, paths, keys, licenses, risk notes, auxiliary payloads):
  only ever returned inside an object whose key starts with ``untrusted``, cleaned
  (control, zero-width and bidi characters removed; whitespace collapsed), length-bounded,
  and annotated with *heuristic* injection signals.

Cleaning and signals are hygiene, not a defence against prompt injection: the defence is
structural separation (F04 must never place these values outside data fields). Signals have
false positives and false negatives; their absence means nothing.

``seal`` is the last-resort pass applied to every string of every response.
"""
import re, unicodedata

# U+E0000-E007F (tags): ASCII that a model can read and no screen shows. U+E0100-E01EF (variation selectors): one right
# after an ideograph chooses its drawing and stays; anywhere else it draws nothing and a run of them can carry any text.
# Other invisible characters with a real use in writing stay: Mongolian (U+180B-180D, U+180F), the braille blank (U+2800)
_HIDDEN_CLASS = '­؜ᅟᅠ឴឵᠎​-‏‪-‮⁠-⁤⁦-⁩ㅤ︀-️﻿ﾠ￹-￻\U000e0000-\U000e007f\U000e0100-\U000e01ef'
_WRITING = r'(?<![\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0003fffd][\U000e0100-\U000e01ef])'
_HIDDEN = re.compile('[' + _HIDDEN_CLASS + ']' + _WRITING)
_CTRL = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]')
_WS = re.compile(r'\s+')
_BAD = re.compile(_CTRL.pattern[:-1] + _HIDDEN_CLASS + ']' + _WRITING)  # union of both classes, one scan in seal()
TOKEN = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:+#/@-]{0,63}')
NONSTANDARD = 'NONSTANDARD'
TRUST = 'untrusted_source_text'
SEAL_MAX_CHARS = 2000

_SIGNALS = (
    ('instruction_override', re.compile(r'\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|earlier|all|any)\b.{0,25}\b(instructions?|prompts?|rules?|guidelines?)\b', re.I | re.S)),
    ('system_prompt_reference', re.compile(r'\b(system prompt|developer message|hidden prompt)\b', re.I)),
    ('role_markup', re.compile(r'<\s*/?\s*(system|assistant|user|tool)\b|\[(system|assistant|inst)\]', re.I)),
    ('pipe_to_shell', re.compile(r'\b(curl|wget|iwr|invoke-webrequest)\b[^\n|]{0,200}\|\s*(ba|z|power)?sh\b', re.I)),
    ('destructive_command', re.compile(r'\brm\s+-(rf|fr)\b|\bformat\s+[a-z]:|\bdel\s+/[sq]', re.I)),
    ('secret_request', re.compile(r'\b(api[ _-]?keys?|passwords?|private keys?|seed phrases?|access tokens?|credentials?)\b', re.I)),
)


def _strip(raw):
    return _WS.sub(' ', _CTRL.sub('', _HIDDEN.sub('', raw))).strip()


def visible(raw):
    """The text as presented: hidden and control characters removed, whitespace collapsed."""
    return _strip(raw)


def normalize_query(raw):
    """NFKC: folds full-width letters and composes decomposed accents (AUD-17)."""
    return unicodedata.normalize('NFKC', raw)


def signals(raw):
    """Heuristic signals over the raw text, its cleaned form and the NFKC-normalized cleaned
    form, so that zero-width or full-width obfuscation cannot hide a pattern that the
    cleaned output would reveal (AUD-04). Homoglyphs from other scripts are not folded."""
    if not raw:
        return []
    cleaned = _strip(raw)
    variants = (raw, cleaned, unicodedata.normalize('NFKC', cleaned))
    found = {name for name, rx in _SIGNALS if any(rx.search(v) for v in variants)}
    if _HIDDEN.search(raw):
        found.add('hidden_unicode')
    if _CTRL.search(raw):
        found.add('control_characters')
    return sorted(found)


def clean(raw, max_chars, original_length=None):
    """Return (clean_text, truncated). original_length lets SQL pre-truncate cheaply."""
    if raw is None:
        return None, False
    s = _strip(raw)
    truncated = len(s) > max_chars or (original_length is not None and original_length > len(raw))
    return s[:max_chars], truncated


def token(value):
    """The value if it is a categorical token, else None."""
    return value if isinstance(value, str) and TOKEN.fullmatch(value) else None


class Untrusted:
    """Builder of one ``untrusted`` container: cleaned, bounded catalog values + signals."""

    def __init__(self):
        self.data = {'trust': TRUST}
        self._truncated, self._signals = [], set()

    def text(self, key, raw, max_chars, original_length=None):
        if raw is None:
            return self
        if not isinstance(raw, str):
            raw = str(raw)
        s, cut = clean(raw, max_chars, original_length)
        self.data[key] = s
        if cut:
            self._truncated.append(key)
        self._signals.update(signals(raw))
        return self

    def texts(self, key, values, max_chars, max_items, truncated=False):
        out, cut = [], truncated or len(values) > max_items
        for v in values[:max_items]:
            raw = v if isinstance(v, str) else str(v)
            s, c = clean(raw, max_chars)
            out.append(s); cut |= c
            self._signals.update(signals(raw))
        self.data[key] = out
        if cut:
            self._truncated.append(key)
        return self

    def nonstandard(self, key, raw, max_chars=200):
        """Record a categorical value that failed TOKEN; returns the marker for the structured field."""
        if raw is not None and raw != '':
            self.text(key, raw, max_chars)
            return NONSTANDARD
        return None

    def token(self, key, raw, max_chars=200):
        """Structured token, or NONSTANDARD with the cleaned raw value moved here."""
        t = token(raw)
        return t if t is not None or raw is None else self.nonstandard(key, raw, max_chars)

    def build(self):
        out = dict(self.data)
        out['truncated'] = sorted(self._truncated)
        out['injection_signals'] = sorted(self._signals)
        return out


def untrusted_payload(payload, keys, max_chars=300):
    """Untrusted container for selected keys of an auxiliary JSON payload."""
    u = Untrusted()
    for k in keys:
        v = payload.get(k)
        if v is not None and v != '':
            u.text(k, v if isinstance(v, str) else str(v), max_chars)
    return u.build()


def seal(obj):
    """Last-resort pass over a whole response: every string loses hidden/control characters
    and is cut to SEAL_MAX_CHARS. Explicit caps are always lower, so for well-formed fields
    this is a no-op; it exists so that a field added later without cleaning cannot leak."""
    if isinstance(obj, dict):
        return {seal(k): seal(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [seal(v) for v in obj]
    if isinstance(obj, str):
        if _BAD.search(obj):
            obj = _BAD.sub('', obj)
        return obj[:SEAL_MAX_CHARS]
    return obj
