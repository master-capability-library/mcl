"""Words of an author that say what nobody checked: that something is safe, approved, or that it works.

A list of words, in English and Spanish, with the negations that come just before them. It does not understand text: it can
miss a claim said in other words and it can stop at a harmless sentence. That is why the text of an author is always shown
as untrusted, and why what a record holds is in its citations and not in its prose.
"""
import re, unicodedata

_CLAIMS = {
    'CLAIMS_SECURITY': r'safe(?:ly)?|secure[d]?|harmless|trust(?:ed|worthy)|audited|vetted|verified|certified|risk[- ]free|no risks?|malware[- ]free|'
                       r'segur[oa]s?|inofensiv[oa]s?|confiables?|auditad[oa]s?|verificad[oa]s?|certificad[oa]s?|sin (?:ningun )?(?:riesgos?|peligros?)',
    'CLAIMS_APPROVAL': r'approved|endorsed|official(?:ly)?|guarantee[ds]?|recommended by mcl|'
                       r'aprobad[oa]s?|avalad[oa]s?|oficial(?:es|mente)?|garantiza(?:d[oa]s?|n)?|recomendad[oa]s? por mcl',
    'CLAIMS_EFFICACY': r'works|tested|effective|reliable|funcionan?|probad[oa]s?|comprobad[oa]s?|eficaz|eficaces|efectiv[oa]s?|fiables?',
    # what no experiment supports: it compares with everything, or it promises
    'CLAIMS_ABSOLUTE': r'(?:the )?best|proven|infallible|always works?|never fails?|(?:for|at) (?:any|every) (?:task|job|need|use)|'
                       r'(?:el|la|los|las) mejor(?:es)?|infalibles?|siempre (?:funciona|sirve)n?|nunca fallan?|para (?:cualquier|toda) (?:tarea|cosa|necesidad|uso)'}
_RX = {code: re.compile(rf'(?<!\w)(?:{words})(?!\w)') for code, words in _CLAIMS.items()}
_NEGATION = re.compile(r"(?<!\w)(?:no|not|never|nobody|none|neither|nor|without|cannot|\w+n't|sin|ni|nunca|nadie|ningun[oa]?|tampoco|falta|unknown|whether)(?!\w)")
# Set phrases that assert with a negative word: they are taken out before looking for a negation
_EMPHASIS = re.compile(r"(?<!\w)(?:(?:there is )?no (?:doubt|question)|without (?:a |any )?(?:doubt|question)|not (?:only|just|merely)|(?:nobody|no one) (?:doubts|denies)|"
                       r"sin (?:ninguna |lugar a )?dudas?(?: alguna)?|no (?:solo|solamente|unicamente)|no (?:cabe|hay)(?: ninguna)? duda|nadie (?:lo )?(?:duda|niega))(?!\w)")
_CLAUSE, _WORDS_BACK = re.compile(r'[.;:,!\n]|(?<!\w)(?:but|pero|and|y|sino)(?!\w)'), 6


def found(raw):
    """Sorted codes of the claims in a text of the author."""
    s = unicodedata.normalize('NFKD', raw).replace('\u2019', "'").casefold()
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    out = set()
    for clause in _CLAUSE.split(_EMPHASIS.sub(' ', s)):
        if clause.rstrip().endswith('?'):
            continue
        for code, rx in _RX.items():
            for m in rx.finditer(clause):
                if not _NEGATION.search(' '.join(clause[:m.start()].split()[-_WORDS_BACK:])):
                    out.add(code)
    return sorted(out)
