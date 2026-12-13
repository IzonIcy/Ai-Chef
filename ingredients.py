"""Normalize ingredient names so the matcher compares food, not strings.

Recipes store bare lowercase names, but people type "chicken breast" and
recipes say "ground beef". This module folds plurals, cut and preparation
words, and a small synonym table into one canonical name. The grocery list
keeps its own simpler normalization; this one exists for matching.
"""

STAPLES = frozenset(
    {
        'salt',
        'pepper',
        'oil',
        'butter',
        'garlic',
        'onion',
        'water',
        'broth',
        'stock',
        'sugar',
        'flour',
    }
)

_CUT_WORDS = frozenset(
    {
        'breast',
        'thigh',
        'ground',
        'fresh',
        'frozen',
        'raw',
        'boneless',
        'skinless',
        'diced',
        'chopped',
        'minced',
        'fillet',
        'steak',
        'strip',
        'wing',
        'leg',
    }
)

_SYNONYMS = {
    'chicken broth': 'broth',
    'beef broth': 'broth',
    'vegetable broth': 'broth',
    'olive oil': 'oil',
    'greek yogurt': 'yogurt',
    'green onion': 'onion',
    'scallion': 'onion',
    'courgette': 'zucchini',
    'aubergine': 'eggplant',
}


_IRREGULAR_PLURALS = {
    'brownies': 'brownie',
    'calories': 'calorie',
    'cookies': 'cookie',
    'smoothies': 'smoothie',
    'veggies': 'veggie',
}

_UNCOUNTABLE = frozenset({'asparagus', 'citrus', 'couscous', 'hummus', 'molasses', 'swiss'})


def _singularize(word):
    if word in _IRREGULAR_PLURALS:
        return _IRREGULAR_PLURALS[word]
    if word in _UNCOUNTABLE:
        return word
    if len(word) > 4 and word.endswith('ies'):
        return f'{word[:-3]}y'
    if len(word) > 4 and word.endswith('oes'):
        return word[:-2]
    if len(word) > 3 and word.endswith('s') and not word.endswith(('ss', 'us', 'is')):
        return word[:-1]
    return word


def normalize_ingredient(name):
    """Lowercase, trim, drop cut words, singularize, and map synonyms.

    A cut word is dropped only when something else is left, so ``steak`` stays
    ``steak`` rather than emptying a name that the matcher then discards.
    """
    words = [_singularize(word) for word in str(name).lower().split()]
    kept = [word for word in words if word and word not in _CUT_WORDS]
    if not kept:
        kept = [word for word in words if word]
    normalized = ' '.join(kept)
    return _SYNONYMS.get(normalized, normalized)
