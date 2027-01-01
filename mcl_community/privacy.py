"""What must not leave this computer inside a contribution. Standard library only.

BLOCK stops the export; NOTICE is shown and the person decides. A finding says which rule fired and where, never the text.

The private names are the login, the machine and the profile folder of this session, and whatever the person puts in
MCL_COMMUNITY_PRIVATE_NAMES (separated by ';'): they are searched, never stored and never repeated ("name 2 of the list").

Limits: the rules are syntactic. They do not see text split over several fields, encoded text (base64), an address written
as "name at domain", or a name nobody gave. No finding does not mean "there is nothing private": the person reads the preview.
The rules follow tools/release/scan.py, which a package of the product does not import; tests/test_community_privacy.py
compares the two. Every repetition has a bound: the text may come from somebody else.
"""
import re, unicodedata
from urllib.parse import unquote

from mcl_core import text as core_text
from mcl_library import skills_import as si

NAMES_VARIABLE = 'MCL_COMMUNITY_PRIVATE_NAMES'
BLOCK, NOTICE = 'BLOCK', 'NOTICE'
MAX_TEXT = 8000

_USERS = r'(?:users|usuarios|documents and settings)'
_NAME = r'(?![<%$\{*])[^\\/\s"\'<>|*?`]'
_SEC = (r'(?:pass(?:word|wd|phrase)?|contrase(?:ñ|n)a|clave|secret|api[_-]?key|access[_-]?key|private[_-]?key|'
        r'(?:access|auth|bearer|refresh)[_-]?token|client[_-]?secret|token)')
_MIXED = r'(?![<{$%])(?=[^\s"\'&]{0,200}[0-9])(?=[^\s"\'&]{0,200}[A-Za-z])[^\s"\'<>{}&]{8,}'
_BARE = r'(?=[^\s"\']{0,200}[0-9])(?=[^\s"\']{0,200}[a-z])(?=[^\s"\']{0,200}[A-Z])[A-Za-z0-9+/_.~-]{12,}={0,2}(?=[\s;,"\'`&]|$)'
_THREE = r'(?=[A-Za-z+/_-]{0,200}[0-9])(?=[A-Z0-9+/_-]{0,200}[a-z])(?=[a-z0-9+/_-]{0,200}[A-Z])'
_FOLDED = (   # matched on fold(text)
    (BLOCK, 'PERSONAL_PATH', re.compile(r'(?<![a-z0-9])[a-z]:[\\/]{1,4}' + _USERS + r'[\\/]{1,4}' + _NAME)),
    (BLOCK, 'PERSONAL_PATH', re.compile(r'(?<![\w.<>-])(?:/mnt)?(?:/[a-z])?/(?:users|home)/' + _NAME)),
    (BLOCK, 'PERSONAL_PATH', re.compile(r'(?<![a-z0-9])[a-z]--users-[a-z0-9]')),
    (BLOCK, 'LOCAL_PATH', re.compile(r'(?<![a-z0-9])[a-z]:(?:\\{1,2}|/)(?![/\\])(?!' + _USERS + r'[\\/])(?!(?:ruta|path|windows|program files)(?![\w-]))[^\W_]')),
    (BLOCK, 'LOCAL_PATH', re.compile(r'(?<![a-z0-9])[a-z]:(?:\\{1,2}|/)(?![/\\])(?!' + _USERS + r'[\\/])(?!(?:ruta|path|windows|program files)[\\/])'
                                     r'[^\W\d_][\w .-]{0,100}(?:[\\/]|\.\w)')),
    (BLOCK, 'LOCAL_PATH', re.compile(r'(?<![\w.:/<>*-])/(?:(?:mnt|media|srv|volumes|root|data)/[\w.-]|[a-z]/(?!' + _USERS + r'/)[\w.-]{2})')),
    (BLOCK, 'NETWORK_PATH', re.compile(r'(?<![\w:/.])//[a-z0-9][\w-]{0,100}/[\w$]')),
    (BLOCK, 'NETWORK_PATH', re.compile(r'(?<![\w\\])\\\\(?:\\\\)?(?!(?:server|host|servidor)\\)[a-z0-9][\w.-]{0,100}\\{1,2}[\w$][\w $.-]{0,100}')),
    (BLOCK, 'EMAIL', re.compile(r'(?<![\w.+%-])[\w.+%-]{1,100}@(?!(?:[\w-]{1,63}\.){0,8}example\.(?:com|org|net)\b)'
                                r'(?!(?:[\w-]{1,63}\.){1,8}(?:example|invalid|test)\b)(?:[\w-]{1,63}\.){1,8}[^\W\d_]{2,24}\b')),
    (BLOCK, 'PHONE', re.compile(r'(?<![\w+])\+\d{1,3}(?:[ ().-]{0,2}\d){7,12}(?!\d)')),
    (BLOCK, 'INTERNAL_ADDRESS', re.compile(r'(?<![\d.])(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d.]*\d)')),
    (BLOCK, 'INTERNAL_ADDRESS', re.compile(r'\bhttps?://(?:(?!localhost\b)[a-z0-9-]{1,63}|(?:[a-z0-9-]{1,63}\.){1,8}(?:local|lan|corp|internal|intranet|home))'
                                           r'(?![\w-]|\.\w)')),
    (BLOCK, 'CATALOGUE_ID', re.compile(r'(?<![a-z0-9])(?:mc-\d{6}(?!\d)|s-[0-9a-f]{10}(?![0-9a-z])|mcl:(?:loc:|obs:(?!local:)))')),
    (NOTICE, 'HOME_VARIABLE_PATH', re.compile(r'(?:%userprofile%|\$env:userprofile|\$home|%homepath%|(?<!\w)~)[\\/]')),
    (NOTICE, 'ROOTED_PATH', re.compile(r'(?<![\w.:/<>*~%}-])/(?!(?:usr|etc|bin|tmp|dev|proc|api)/)[\w.-]{2,100}/[\w.-]')),
    (NOTICE, 'URL', re.compile(r'\b(?:https?|ftp|ssh|git)://')),
)
_AS_IT_IS = (   # case matters. A new KEY rule is added next to the others: it does not replace one that already stops something
    (BLOCK, 'KEY', re.compile(r'-----BEGIN [A-Z ]{0,40}PRIVATE KEY-----')),
    (BLOCK, 'KEY', re.compile(r'\bsk-[A-Za-z0-9_-]{20,}|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}|\bglpat-[A-Za-z0-9_-]{16,}|'
                              r'(?<![A-Za-z0-9])[srp]k_(?:live|test)_[A-Za-z0-9]{16,}|'
                              r'\b(?:npm|hf|pypi)[_-][A-Za-z0-9]{30,}|\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bAIza[A-Za-z0-9_-]{30,}|\bxox[abeprs]-[A-Za-z0-9-]{10,}')),
    (BLOCK, 'KEY', re.compile(r'\beyJ[A-Za-z0-9_-]{10,2000}\.eyJ[A-Za-z0-9_-]{10,2000}\.[A-Za-z0-9_-]{10,}')),
    (BLOCK, 'KEY', re.compile(r'(?<![A-Za-z0-9])[a-z][a-z0-9+.-]{0,20}://[^\s/:@<>]{1,200}:[^\s/@<>]{1,200}@')),
    (BLOCK, 'KEY', re.compile(r'(?<![A-Za-z0-9])(?i:' + _SEC + r')["\']?\s{0,4}[:=]\s{0,4}["\'](?![<{$%])(?=[^"\']{0,200}[0-9])(?=[^"\']{0,200}[A-Za-z])[^"\'\s]{8,200}["\']')),
    (BLOCK, 'KEY', re.compile(r'(?<![A-Za-z0-9])(?i:' + _SEC + r')\s{0,4}[:=]\s{0,4}' + _MIXED)),
    (BLOCK, 'KEY', re.compile(r'(?<![A-Za-z0-9])(?i:bearer|basic)\s{1,4}(?=[^\s"\']{16})' + _MIXED)),
    (BLOCK, 'KEY', re.compile(r'(?<![A-Za-z0-9])(?i:' + _SEC + r')\s{0,4}[:=]\s{0,4}' + _BARE)),
    (BLOCK, 'KEY', re.compile(r'(?i:\bauthorization["\']?\s{0,4}[:=]\s{0,4}["\']?(?:bearer|basic|token))\s{1,4}' + _BARE)),
    (BLOCK, 'KEY', re.compile(r'(?i:\bauthorization["\']?\s{0,4}[:=]\s{0,4}["\']?(?:bearer|basic|token))\s{1,4}' + _MIXED)),
    (BLOCK, 'KEY', re.compile(r'(?<![A-Za-z0-9+/_-])' + _THREE + r'[A-Za-z0-9+/]{40}(?![A-Za-z0-9+/_-])')),
    (NOTICE, 'SECRET_WORD', re.compile(r'(?<![A-Za-z0-9])(?i:' + _SEC + r')\s{0,4}[:=]\s{0,4}["\']?(?![<{$%])[^\s"\'<>{}]{9,}')),
    (NOTICE, 'LONG_MIXED', re.compile(r'(?<![A-Za-z0-9+/_-])' + _THREE + r'[A-Za-z0-9+/_-]{32,}')),
    (BLOCK, 'KEY', re.compile(r'(?<![A-Za-z0-9+_])(?=[A-Za-z+_]{0,200}[0-9])(?=[A-Z0-9+_]{0,200}[a-z])(?=[a-z0-9+_]{0,200}[A-Z])[A-Za-z0-9+_]{32,}')),
)
_LONG_HEX = re.compile(r'(?<!sha256:)(?<![0-9A-Za-z])(?:0[xX])?([0-9a-fA-F]{32,})(?![0-9A-Za-z])')           # "sha256:..." says what it is
_DIGEST_KEY = re.compile(r'(?:sha_?256|sha_?1|commit|digests?|sha|hash(?:es)?|^head|^plan|^previous)$')     # head, plan, previous: mcl-experiment/0.1
_DIGEST = re.compile(r'[0-9a-f]{64}|[0-9a-f]{40}')
_DASHES = dict.fromkeys(map(ord, '\u2010\u2011\u2012\u2013\u2212\ufe63\uff0d'), '-')
_GENERIC = {'user', 'users', 'usuario', 'usuarios', 'admin', 'administrator', 'administrador', 'root', 'runner', 'guest', 'invitado',
            'default', 'public', 'home', 'desktop', 'laptop', 'localhost', 'workgroup', 'windows', 'linux', 'python', 'test', 'mcl'}
WHY = {'PERSONAL_PATH': 'a path inside the folder of a person', 'LOCAL_PATH': 'a path of one computer', 'NETWORK_PATH': 'a path of a private network',
       'EMAIL': 'an e-mail address', 'PHONE': 'a telephone number', 'INTERNAL_ADDRESS': 'an address of a private network',
       'CATALOGUE_ID': 'an id of the research catalogue, whose redistribution is not reviewed', 'KEY': 'something with the shape of a key or a password',
       'LONG_HEX': 'a long hexadecimal number: it may be a key', 'COMMIT_LIKE': 'a number with the shape of a commit: check that its repository is public',
       'SECRET_WORD': 'a word such as password or token with something after it: check that it is not a real one',
       'LONG_MIXED': 'a long run of letters and digits: a path of a repository, or a key', 'ROOTED_PATH': 'a path from the root of a disk: check that it is not of your computer',
       'HOME_VARIABLE_PATH': 'a path that starts in a personal folder', 'URL': 'an address: check that it is public',
       'HIDDEN_TEXT': 'characters that are not seen on the screen', 'TEXT_TOO_LONG': 'a text of more than %d characters' % MAX_TEXT}


def fold(value):
    """The text as a person reads it, for matching only: compatibility forms, hidden characters and case removed."""
    value = unicodedata.normalize('NFKC', value).translate(_DASHES)
    return ''.join(ch for ch in value if unicodedata.category(ch) != 'Cf').casefold()


def bare(value):
    """fold() without accents: 'Zútano' and 'zutano' are the same name."""
    return ''.join(ch for ch in unicodedata.normalize('NFD', fold(value)) if not unicodedata.combining(ch))


def _name_rx(value):
    """A name whatever separates its words, or nothing. From 8 letters on, wherever it is; a short one as a whole word."""
    words = [w for w in re.split(r'[\W_]+', bare(re.sub(r'(?<=[a-zà-ÿ])(?=[A-ZÀ-Þ])', ' ', value))) if w]
    size, gap = sum(map(len, words)), r'[\W_]{0,4}'
    if not words:
        return None
    if size < 5:
        return re.compile(r'(?<![a-z0-9])%s(?![a-z0-9])' % gap.join(map(re.escape, words)))
    if size >= 8:
        return re.compile(gap.join(re.escape(ch) for w in words for ch in w))
    rx = gap.join(map(re.escape, words))
    return re.compile(r'(?<![a-z])%s(?![a-z])' % rx if len(words) > 1 else rx)


def private_names(env):
    """-> ([(compiled, label)], given): what to search and how to call it without saying it; whether the person gave a list."""
    given = [n.strip() for n in env.get(NAMES_VARIABLE, '').split(';') if n.strip()]
    found = [(n, 'name %d of %s' % (i, NAMES_VARIABLE)) for i, n in enumerate(given, 1)]
    session = [(env.get(k, ''), 'the login or the machine of this session (%s)' % k) for k in ('USERNAME', 'USER', 'LOGNAME', 'COMPUTERNAME', 'HOSTNAME')]
    session.append((re.split(r'[\\/]', (env.get('USERPROFILE') or env.get('HOME') or '').rstrip('\\/'))[-1], 'the folder name of this profile'))
    out, seen = [], set()
    for value, label in found + [(v, w) for v, w in session if len(v) >= 3 and bare(v) not in _GENERIC]:
        rx = _name_rx(value)
        if rx is not None and bare(value) not in seen:
            seen.add(bare(value)); out.append((rx, label))
    return out, bool(given)


def is_clean(value):
    """True if what is seen is all there is: the cleaning of the importer and that of the engine leave the text as it is."""
    return si.clean(value, len(value) + 1) == value and core_text.visible(value) == value


def hidden(value):
    """For the text of a record, where line breaks are allowed. One linear pass: a record may come from somebody else."""
    return core_text._BAD.search(value) is not None


def texts(value):
    """Every text of a JSON value, keys included."""
    todo = [value]
    while todo:
        v = todo.pop()
        if isinstance(v, dict):
            todo += [*v, *v.values()]
        elif isinstance(v, (list, tuple)):
            todo += v
        elif isinstance(v, str):
            yield v


def injection_signals(value):
    """What the engine calls signals, over a whole record. Heuristic: their absence means nothing."""
    return sorted({s for t in texts(value) for s in core_text.signals(core_text.visible(t))})


def find(value, names=(), digest_field=False):
    """[(level, rule, detail)] of one text, each rule once. Nothing of the text is in the answer."""
    if len(value) > MAX_TEXT:
        return [(BLOCK, 'TEXT_TOO_LONG', WHY['TEXT_TOO_LONG'])]
    if digest_field and _DIGEST.fullmatch(value):
        return []
    forms = [value]
    while len(forms) < 4 and '%' in forms[-1]:                  # an address may be written with %5C, or with %255C
        plain = unquote(forms[-1], errors='replace')
        if plain == forms[-1]:
            break
        forms.append(plain)
    out = {}
    for form in forms:
        low = fold(form)
        as_read = ''.join(ch for ch in unicodedata.normalize('NFKC', form) if unicodedata.category(ch) != 'Cf')
        for rules, subject in ((_FOLDED, low), (_AS_IT_IS, form), (_AS_IT_IS, as_read)):
            for level, rule, rx in rules:
                if rule not in out and rx.search(subject):
                    out[rule] = (level, rule, WHY[rule])
        for m in _LONG_HEX.finditer(form):
            rule = 'COMMIT_LIKE' if len(m[1]) == 40 else 'LONG_HEX'
            out.setdefault(rule, (NOTICE if rule == 'COMMIT_LIKE' else BLOCK, rule, WHY[rule]))
        plain = bare(form) if names else ''
        for rx, label in names:
            if rx.search(plain):
                out.setdefault(('PRIVATE_NAME', label), (BLOCK, 'PRIVATE_NAME', label))
    return list(out.values())


def find_in_record(value, names=()):
    """[(level, rule, detail, where)] of every text of a JSON value, keys included. `where` is a path of keys; a key that is
    not a plain word, or that itself has a finding, is said by its position."""
    out, todo = [], [(value, '', False)]
    while todo:
        v, where, digest_field = todo.pop()
        if isinstance(v, str):
            found = find(v, names, digest_field) + ([(BLOCK, 'HIDDEN_TEXT', WHY['HIDDEN_TEXT'])] if hidden(v) else [])
            out += [(level, rule, detail, where or '/') for level, rule, detail in found]
        elif isinstance(v, dict):
            for n, (k, inner) in enumerate(v.items(), 1):
                found = find(k, names) + ([(BLOCK, 'HIDDEN_TEXT', WHY['HIDDEN_TEXT'])] if hidden(k) else [])
                step = where + '/' + (k if core_text.token(k) and not found else '(key %d)' % n)
                out += [(level, rule, detail, step) for level, rule, detail in found]
                todo.append((inner, step, digest_field or bool(_DIGEST_KEY.search(k))))
        elif isinstance(v, (list, tuple)):
            todo += [(inner, '%s/%d' % (where, n), digest_field) for n, inner in enumerate(v)]
    return sorted(out, key=lambda f: (f[3], f[1], f[2]))
