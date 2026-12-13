"""
Recipe database with ingredient-based search functionality
"""

import json
import re
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

from data_dir import get_data_dir
from ingredients import STAPLES, normalize_ingredient
from json_store import load_json, save_json_atomic

_RECIPE_DATA_PATH = Path(__file__).with_name('recipes.json')
_MY_RECIPES_FILENAME = 'my_recipes.json'
_TYPED = 'typed'
_SAVED = 'saved'


def load_recipe_database(path=None):
    """Read the built-in recipe library, failing loudly when it is missing."""
    source = Path(path) if path is not None else _RECIPE_DATA_PATH
    try:
        with open(source, encoding='utf-8') as f:
            recipes = json.load(f)
    except FileNotFoundError as e:
        raise RuntimeError(f'Recipe data file not found: {source}') from e
    if not isinstance(recipes, list):
        raise RuntimeError(f'Recipe data file must contain a list: {source}')
    return recipes


RECIPE_DATABASE = load_recipe_database()


def _recipe_key(name):
    return (name or '').strip().lower()


def _tagged(entries, source):
    """Read a legacy recipe file into entries carrying their source tag."""
    if not isinstance(entries, list):
        return []
    tagged = []
    for entry in entries:
        if not isinstance(entry, dict) or not _recipe_key(entry.get('name')):
            continue
        tagged_entry = dict(entry)
        tagged_entry['source'] = source
        tagged.append(tagged_entry)
    return tagged


def _deduplicated(entries):
    """One entry per name, preferring a typed recipe over a starred copy."""
    ordered = [entry for entry in entries if entry.get('source') == _TYPED]
    ordered += [entry for entry in entries if entry.get('source') != _TYPED]
    seen = set()
    unique = []
    for entry in ordered:
        key = _recipe_key(entry.get('name'))
        if key in seen:
            continue
        seen.add(key)
        unique.append(entry)
    return unique


class MyRecipes:
    """The user's recipes, typed in by hand or starred from the library.

    Both kinds live in one list in ``my_recipes.json`` and differ only by
    their ``source`` field, so listing and removing work the same for both.
    """

    def __init__(self, filename=None):
        self.filename = (
            Path(filename) if filename is not None else get_data_dir() / _MY_RECIPES_FILENAME
        )

    def get_all(self):
        """Every recipe, one per name, typed entries first."""
        return _deduplicated(self._load())

    def typed(self):
        """Only the hand-typed recipes, for merging with the built-in library."""
        return [entry for entry in self.get_all() if entry.get('source') == _TYPED]

    def add_typed(self, recipe):
        """Add a hand-typed recipe. Returns False when the name is taken."""
        return self._add(recipe, _TYPED)

    def add_saved(self, recipe):
        """Star a recipe. Returns False when it is already in the collection."""
        return self._add(recipe, _SAVED)

    def remove(self, name):
        """Remove an entry by name, whether typed or saved."""
        key = _recipe_key(name)
        entries = self.get_all()
        remaining = [entry for entry in entries if _recipe_key(entry.get('name')) != key]
        if len(remaining) == len(entries):
            return False
        save_json_atomic(self.filename, remaining)
        return True

    def _add(self, recipe, source):
        key = _recipe_key(recipe.get('name'))
        if not key:
            raise ValueError('recipe must have a name')
        entries = self.get_all()
        if any(_recipe_key(entry.get('name')) == key for entry in entries):
            return False
        entry = dict(recipe)
        entry['source'] = source
        if source == _SAVED:
            entry['saved_at'] = datetime.now(UTC).strftime('%Y-%m-%d %H:%M:%S')
        entries.append(entry)
        save_json_atomic(self.filename, entries)
        return True

    def _load(self):
        if self.filename.exists():
            data = load_json(self.filename, [])
            if not isinstance(data, list):
                return []
            return [entry for entry in data if isinstance(entry, dict)]
        return self._migrate()

    def _migrate(self):
        """Merge the two old stores on first read, leaving them on disk."""
        data_dir = self.filename.parent
        typed = _tagged(load_json(data_dir / 'user_recipes.json', []), _TYPED)
        saved = _tagged(load_json(data_dir / 'saved_recipes.json', []), _SAVED)
        if not typed and not saved:
            return []
        entries = _deduplicated(typed + saved)
        # A read-only data dir should still let the user browse. The merge
        # runs again next start and nothing is lost in the meantime.
        with suppress(OSError):
            save_json_atomic(self.filename, entries)
        return entries


def all_recipes():
    """Built-in recipes plus the recipes the user typed in."""
    return RECIPE_DATABASE + MyRecipes().typed()


_LEADING_AMOUNT_RE = re.compile(r'^(\d+(?:\.\d+)?)(?:\s*/\s*(\d+))?(?=\s|$)')


def _format_amount(value):
    rounded = round(value, 2)
    if abs(rounded - round(rounded)) < 1e-9:
        return str(round(rounded))
    return f'{rounded:g}'


# Units we know how to singularise. An explicit map rather than a "drop the
# trailing s" rule, which would turn "pint" into "pin" and "couscous" into
# "couscou". Anything not listed is passed through untouched.
_PLURAL_UNITS = {
    'bunches': 'bunch',
    'cans': 'can',
    'cloves': 'clove',
    'cups': 'cup',
    'eggs': 'egg',
    'fillets': 'fillet',
    'handfuls': 'handful',
    'heads': 'head',
    'lbs': 'lb',
    'slices': 'slice',
    'sprigs': 'sprig',
    'tortillas': 'tortilla',
}


def _render_quantity(amount, unit_text):
    """Render an amount with its unit, singularised when the count is one.

    "4 cups" at half scale is "2 cups", but "2 cups" at quarter scale is
    "1 cup" rather than "1 cups".
    """
    number = _format_amount(amount)
    unit_text = unit_text.strip()
    if number == '1' and unit_text:
        head, _, tail = unit_text.partition(' ')
        singular = _PLURAL_UNITS.get(head.lower())
        if singular:
            unit_text = f'{singular} {tail}'.strip() if tail else singular
    return f'{number} {unit_text}'.strip() if unit_text else number


def scale_recipe(recipe, factor):
    """Return a copy of the recipe scaled by ``factor``.

    Servings are multiplied. Quantities are scaled too, taken from the recipe's
    ``amounts`` sidecar when present (the built-in recipes use one so that
    ``ingredients`` can stay bare names for matching) and otherwise parsed from
    a leading amount in the ingredient string itself ("2 cups rice").

    The returned ``ingredients`` are display strings such as "3 lbs chicken".
    """
    factor = float(factor)
    if factor <= 0:
        raise ValueError('scale factor must be positive')

    scaled = dict(recipe)
    servings = recipe.get('servings', 1)
    try:
        scaled['servings'] = max(1, round(float(servings) * factor))
    except (TypeError, ValueError):
        scaled['servings'] = servings

    amounts = recipe.get('amounts') or {}

    def scale_quantity(quantity):
        """Scale the leading number of a quantity string, keeping the unit."""
        match = _LEADING_AMOUNT_RE.match(quantity.strip())
        if not match:
            return quantity
        amount = float(match.group(1))
        denominator = match.group(2)
        if denominator:
            amount /= float(denominator)
        rest = quantity.strip()[match.end() :].strip()
        return _render_quantity(amount * factor, rest)

    def render(ingredient):
        quantity = amounts.get(ingredient)
        if quantity is not None:
            return f'{scale_quantity(quantity)} {ingredient}'.strip()
        # No sidecar: fall back to a leading amount in the string itself.
        match = _LEADING_AMOUNT_RE.match(ingredient.strip())
        if not match:
            return ingredient
        amount = float(match.group(1))
        denominator = match.group(2)
        if denominator:
            amount /= float(denominator)
        rest = ingredient.strip()[match.end() :].strip()
        return _render_quantity(amount * factor, rest)

    scaled['ingredients'] = [render(i) for i in recipe.get('ingredients', [])]
    return scaled


def find_recipes_by_ingredients(available_ingredients):
    """Find recipes that can be made with the available ingredients.

    Ingredient names are normalized on both sides, so "chicken breast" finds
    a recipe that lists "chicken". Recipes are ranked by how much of their
    non-staple ingredients the query covers. Staples never make a match on
    their own, and a query of three or more non-staples drops recipes that
    share only one of them.

    Args:
        available_ingredients (list): List of ingredient names

    Returns:
        list: Recipes sorted by non-staple coverage, then match count
    """
    available = {normalize_ingredient(ingredient) for ingredient in available_ingredients}
    available.discard('')
    available_non_staples = available - STAPLES
    strict = len(available_non_staples) >= 3

    matches = []
    for recipe in all_recipes():
        names = {
            ingredient: normalize_ingredient(ingredient)
            for ingredient in recipe.get('ingredients', [])
        }
        recipe_ingredients = set(names.values())
        matching = recipe_ingredients & available
        matching_non_staples = matching - STAPLES

        if not matching_non_staples:
            continue
        if strict and len(matching_non_staples) < 2:
            continue

        missing = recipe_ingredients - available
        recipe_non_staples = recipe_ingredients - STAPLES
        matches.append(
            {
                'recipe': recipe,
                'matching_count': len(matching),
                'missing_count': len(missing),
                'match_percentage': len(matching_non_staples) / len(recipe_non_staples),
                'missing_ingredients': sorted(
                    name for name, normalized in names.items() if normalized in missing
                ),
            }
        )

    # Sort by non-staple coverage, then by number of matching ingredients
    matches.sort(key=lambda x: (x['match_percentage'], x['matching_count']), reverse=True)
    return matches


_SEARCH_FIELDS = ('name', 'cuisine', 'ingredients', 'instructions')

# Relevance weights. A term in the title matters far more than the same term
# buried in the method, so "chicken" should surface "Garlic Chicken and Rice"
# above a recipe that merely uses chicken.
_SEARCH_WEIGHTS = {
    'name': 100,
    'cuisine': 40,
    'ingredients': 30,
    'instructions': 5,
}


def _searchable_text(recipe, field):
    """Return the lowercased text of ``field`` for a recipe."""
    value = recipe.get(field)
    if isinstance(value, list):
        return ' '.join(str(item) for item in value).lower()
    return str(value or '').lower()


# Words keep internal hyphens and apostrophes so "stir-fry" and "chef's" stay
# whole tokens rather than splitting into fragments.
_WORD_RE = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)*")


def _term_matches(text, term):
    """True when any word in ``text`` starts with ``term``.

    Prefix matching, not substring: "asi" finds "Asian" but not "roasting",
    and "chick" still finds "chicken". Substring matching made short queries
    return whatever happened to contain the letters.
    """
    return any(word.startswith(term) for word in _WORD_RE.findall(text))


def _score_recipe(recipe, terms):
    """Sum the weights of every (term, field) hit. ``None`` if a term is missing."""
    total = 0
    for term in terms:
        best = 0
        for field in _SEARCH_FIELDS:
            if _term_matches(_searchable_text(recipe, field), term):
                best = max(best, _SEARCH_WEIGHTS[field])
        if best == 0:
            return None
        total += best
    return total


def search_recipes(query):
    """Free-text search across built-in and user recipes.

    Every whitespace-separated term must appear somewhere in the recipe, which
    keeps results precise: "chicken rice" finds the one-pan recipe, not every
    chicken dish. An empty query browses everything, sorted by name.

    Args:
        query (str): Free text, e.g. "thai", "noodles", "chicken rice"

    Returns:
        list: Matching recipes, most relevant first.
    """
    terms = query.lower().split()
    candidates = all_recipes()

    if not terms:
        return sorted(candidates, key=lambda r: r['name'].lower())

    scored = []
    for recipe in candidates:
        score = _score_recipe(recipe, terms)
        if score is not None:
            scored.append((score, recipe))

    scored.sort(key=lambda pair: (-pair[0], pair[1]['name'].lower()))
    return [recipe for _, recipe in scored]


def all_cuisines():
    """Every cuisine present in the merged recipe set, sorted and deduplicated."""
    return sorted({r.get('cuisine', '') for r in all_recipes() if r.get('cuisine')})


def filter_recipes(cook_time=None, difficulty=None, dietary=None, cuisine=None, pool=None):
    """
    Filter recipes based on various criteria.

    Args:
        cook_time (int): Maximum cooking time in minutes
        difficulty (str): Difficulty level (easy, medium, hard)
        dietary (str): Dietary restriction (vegetarian, vegan, gluten-free, etc.)
        cuisine (str): Cuisine type. Partial names match, so "asi" finds "Asian".
        pool (list): Restrict filtering to these recipes instead of all of them.
            Used to narrow the results of a search.

    Returns:
        list: Filtered recipes
    """
    filtered = list(pool) if pool is not None else all_recipes()

    if cook_time:
        filtered = [r for r in filtered if r['cook_time'] <= cook_time]

    if difficulty:
        filtered = [r for r in filtered if r['difficulty'].lower() == difficulty.lower()]

    if dietary:
        filtered = [r for r in filtered if dietary.lower() in [d.lower() for d in r['dietary']]]

    if cuisine:
        # Substring, not equality: "asi" should find "Asian".
        needle = cuisine.lower().strip()
        filtered = [r for r in filtered if needle in r['cuisine'].lower()]

    return filtered


def get_recipe_by_name(name):
    """Get a specific recipe by name."""
    for recipe in all_recipes():
        if recipe['name'].lower() == name.lower():
            return recipe
    return None
