"""Deterministic ranking for query-mode search (contract 0.2, AUD-02 + F03-003).

Order: tier, then bm25 ascending, then internal row id.

- tier 0 ("exact name, informative summary"): the observation's name, normalized, equals the
  normalized query, and its summary is informative (definition below).
- tier 1 ("exact name, no informative summary"): exact name, summary empty or uninformative.
- tier 2: every other match.

Name normalization = NFKC, combining marks removed, casefold, split into word tokens with the
same word rule as query terms ([^\\W_]+), tokens joined by one space. So "skill-creator",
"Skill Creator" and "skill_creator" all equal the query "skill creator"; "skill-creator-v2"
and "my skill-creator" do not.

Informative summary (F03-003): after the same cleaning used to present it (hidden and control
characters removed, whitespace collapsed), the summary, normalized like a name, is non-empty and
differs from the normalized name. So an empty or blank summary, a summary of punctuation only,
or a summary that only repeats the name is not informative. This says that the observation has
some descriptive text, nothing more: not quality, safety, official provenance or effectiveness.

Why: bm25 normalizes by document length, and an observation without summary is indexed as its
name alone, so inside the exact-name tier it scored best and summary-less homonyms filled the
first positions (H15 Q04: 12 of 299, positions 1-12).

Properties (tested in tests/test_core_ranking.py):
- Each tier keeps exactly the 0.1 order (bm25, id). Tier 2 (non-exact) is unchanged from 0.1 and
  from strategy /1; tiers 0 and 1 together are the old exact tier, stably partitioned.
- Nothing depends on snapshot, source, kind, evidence or any quality attribute.
- Homonyms are not merged or removed: every exact-name observation stays.

Candidates for the exact tiers are prefiltered by the FTS5 phrase anchored at the start of the
name column, then confirmed by ``mcl_exact_name``; ``mcl_informative_summary`` is evaluated only
on those candidates. Both are deterministic Python functions registered on the read-only
connection and allowlisted by name in the authorizer.
"""
import re, unicodedata

from . import text

STRATEGY = 'exact-name-informative-summary-then-bm25/2'
FUNCTION = 'mcl_exact_name'
SUMMARY_FUNCTION = 'mcl_informative_summary'
GROUPS = ('exact_name_informative_summary', 'exact_name_no_informative_summary', 'other')
_WORD = re.compile(r'[^\W_]+')


def name_key(s):
    if not isinstance(s, str):
        return None
    s = unicodedata.normalize('NFKD', unicodedata.normalize('NFKC', s))
    s = ''.join(ch for ch in s if not unicodedata.combining(ch)).casefold()
    return ' '.join(_WORD.findall(s))


def informative_summary(summary, name):
    if not isinstance(summary, str):
        return False
    k = name_key(text.visible(summary))
    return bool(k) and k != name_key(name if isinstance(name, str) else '')


def _exact(name, key):
    return 1 if key and name_key(name) == key else 0


def _informative(summary, name):
    return 1 if informative_summary(summary, name) else 0


def register(conn):
    conn.create_function(FUNCTION, 2, _exact, deterministic=True)
    conn.create_function(SUMMARY_FUNCTION, 2, _informative, deterministic=True)


# ---------------------------------------------------------------------------------------------
# F03-004 (contract 0.3): match='auto', coverage of informative terms. 'all' and 'any' keep their
# 0.2 meaning and strategy STRATEGY exactly.
#
# Interpretation of the query (general rules, no per-query exceptions):
# - stopwords: a closed list of English and Spanish function words (articles, prepositions,
#   conjunctions, pronouns, auxiliaries, question words). They are ignored for matching unless the
#   query has nothing else. Content words (nouns, verbs, adjectives) are never in the list.
# - number folding: each remaining term also matches its regular English singular/plural form
#   (commit/commits, policy/policies); no other stemming.
# - weights: BM25 idf of each term over the whole index, w = round(1000 * ln(1 + (N - df + 0.5)/(df + 0.5))).
# - coverage: an observation qualifies when it matches at least REQUIRED(k) of the k present terms
#   AND at least MIN_WEIGHT_FRACTION of their total weight (so frequent words cannot carry a match).
# - order: exact-name tiers 0/1 first (unchanged rule, on the full query), then covered weight
#   descending, then bm25 of the OR of the present terms, then internal row id.
STRATEGY_AUTO = 'exact-name-informative-summary-then-coverage-bm25/3'
MIN_WEIGHT_FRACTION = 0.5
STOPWORDS = frozenset((
    # English
    'a an the and or but nor so yet of to in on at by for with from into onto upon about above below over under between among '
    'through during before after without within along across behind beyond toward towards via per as than then that this these '
    'those it its is are was were be been being am do does did done have has had having i me my mine we us our ours you your '
    'yours he him his she her hers they them their theirs what which who whom whose where when why how there here all any each '
    'both either neither some such no not only own same too very can could should would will shall may might must just also if '
    'else while because until unless whether again further once'
    # Spanish
    ' de del al la el los las un una unos unas y e o u en con por para sin sobre entre desde hasta que como cual cuando donde '
    'mi mis tu tus su sus se lo le les nos es son ser esta este esto estos estas ese esa eso'
).split())


def required(k):
    """Terms an observation must match: all of 1 or 2, at least half (rounded up) from 3 on."""
    return k if k <= 2 else -(-k // 2)


def variants(term):
    """Regular English singular/plural forms of one query term (deterministic, no dictionary)."""
    v = [term]
    if not (term.isascii() and term.isalpha() and len(term) >= 3):
        return v
    if len(term) >= 4 and term.endswith('ies'):
        v.append(term[:-3] + 'y')
    elif len(term) >= 5 and term.endswith(('sses', 'xes', 'zes', 'ches', 'shes')):
        v.append(term[:-2])
    elif term.endswith('ss'):
        v.append(term + 'es')
    elif term.endswith('s'):
        if len(term) >= 4:  # known conflation, documented: a non-plural like 'news' also matches 'new'
            v.append(term[:-1])
    else:
        v.append(term + 's')
    return v


def term_expr(term):
    """FTS5 expression matching any variant of one term. Terms come from the engine's word rule,
    so they never contain quotes or FTS syntax."""
    return ' OR '.join(f'"{x}"' for x in variants(term))


def name_phrase(terms):
    """FTS5 expression: the terms as one phrase anchored at the first token of the name column.
    Terms come from the engine's word rule, so they never contain quotes or FTS syntax."""
    return 'name : ^"' + ' '.join(terms) + '"'
