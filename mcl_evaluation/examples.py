"""Five experiments that MCL can run on itself in seconds. Their plans were written before their first run; what they gave,
whatever it was, is in docs/R12_EVALUACION.md. Two of them are controls: their answer is known, and they test the ruler."""


def _search(name, hypothesis, baseline, variant):
    return {'experiment': name, 'hypothesis': hypothesis, 'evaluator': 'library-search', 'baseline': baseline, 'variant': variant,
            'metric': {'name': 'reciprocal_rank_at_10'}, 'fixture': {'parameters': {'seed': 20261229, 'skills': 150, 'questions': 60}},
            'repetitions': 1, 'seed': 12, 'order': 'alternated', 'decision': {'margin': 0.05, 'alpha': 0.05, 'minimum_units': 50},
            'exclusions': {'reasons': [], 'maximum_units': 0}}


def _noise(name, hypothesis, effect):
    return {'experiment': name, 'hypothesis': hypothesis, 'evaluator': 'seeded-noise',
            'baseline': {'arm': 'baseline', 'parameters': {'effect': 0.0}}, 'variant': {'arm': 'variant', 'parameters': {'effect': effect}},
            'metric': {'name': 'value'}, 'fixture': {'parameters': {'seed': 20261229, 'units': 40, 'noise': 0.2}},
            'repetitions': 3, 'seed': 12, 'order': 'seeded', 'decision': {'margin': 0.05, 'alpha': 0.05, 'minimum_units': 30},
            'exclusions': {'reasons': [], 'maximum_units': 0}}


_AUTO = {'arm': 'auto', 'parameters': {'match': 'auto', 'add': ''}}
SPECS = {
    'search-auto': _search('search-auto', 'For questions in plain English, match=auto puts what answers them higher than match=all',
                           {'arm': 'all', 'parameters': {'match': 'all', 'add': ''}}, _AUTO),
    'search-add-skill': _search('search-add-skill', 'Adding the word "skill" to every question, as agents often do, puts what answers them higher',
                                _AUTO, {'arm': 'auto-plus-skill', 'parameters': {'match': 'auto', 'add': 'skill'}}),
    'search-any': _search('search-any', 'match=any asks for less than match=auto, so it puts what answers a question higher',
                          _AUTO, {'arm': 'any', 'parameters': {'match': 'any', 'add': ''}}),
    'control-same': _noise('control-same', 'Control: both arms are the same thing, so any BETTER or WORSE is a false alarm', 0.0),
    'control-planted': _noise('control-planted', 'Control: the variant has a planted effect of 0.15, three times the margin', 0.15),
}
