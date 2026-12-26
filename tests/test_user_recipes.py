"""Tests for MyRecipes, the one store behind typed and starred recipes."""

import json

import pytest

import recipes
from recipes import MyRecipes, all_recipes, filter_recipes, get_recipe_by_name


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv('AI_CHEF_DATA_DIR', str(tmp_path / 'data'))
    return tmp_path / 'data'


def _sample(name='My Secret Chili'):
    return {
        'name': name,
        'ingredients': ['beans', 'chili powder'],
        'cook_time': 45,
        'difficulty': 'medium',
        'cuisine': 'Tex-Mex',
        'dietary': ['vegetarian'],
        'servings': 4,
        'instructions': ['Brown it all', 'Simmer 30 minutes'],
    }


def _write(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entries))


# ---------------------------------------------------------------------------
# The collection
# ---------------------------------------------------------------------------


def test_load_returns_empty_when_missing(data_dir):
    assert MyRecipes().get_all() == []


def test_roundtrip_and_merge_into_all_recipes(data_dir):
    assert MyRecipes().add_typed(_sample()) is True

    entries = MyRecipes().get_all()
    assert [entry['name'] for entry in entries] == ['My Secret Chili']
    assert entries[0]['source'] == 'typed'

    assert 'My Secret Chili' in [r['name'] for r in all_recipes()]
    assert len(all_recipes()) == len(recipes.RECIPE_DATABASE) + 1


def test_duplicate_typed_names_rejected_case_insensitively(data_dir):
    assert MyRecipes().add_typed(_sample()) is True
    assert MyRecipes().add_typed(_sample(name='my secret chili')) is False
    assert len(MyRecipes().get_all()) == 1


def test_nameless_recipe_rejected(data_dir):
    with pytest.raises(ValueError):
        MyRecipes().add_typed({'ingredients': ['air']})


def test_saved_recipe_is_tagged_and_persisted(data_dir):
    assert MyRecipes().add_saved({'name': 'Beef Tacos', 'cook_time': 20}) is True

    (entry,) = MyRecipes().get_all()
    assert entry['source'] == 'saved'
    assert 'saved_at' in entry


def test_saved_duplicate_rejected(data_dir):
    assert MyRecipes().add_saved({'name': 'Beef Tacos'}) is True
    assert MyRecipes().add_saved({'name': 'beef tacos'}) is False
    assert len(MyRecipes().get_all()) == 1


def test_starring_a_builtin_does_not_duplicate_it_in_the_library(data_dir):
    MyRecipes().add_saved({'name': 'Beef Tacos'})

    assert len(all_recipes()) == len(recipes.RECIPE_DATABASE)


def test_lookup_and_filter_include_typed_recipes(data_dir):
    MyRecipes().add_typed(_sample())

    found = get_recipe_by_name('my secret chili')
    assert found and found['cuisine'] == 'Tex-Mex'

    veg = filter_recipes(dietary='vegetarian')
    assert any(r['name'] == 'My Secret Chili' for r in veg)

    matches = recipes.find_recipes_by_ingredients(['beans'])
    assert any(m['recipe']['name'] == 'My Secret Chili' for m in matches)


def test_removal_works_for_a_typed_and_a_saved_entry(data_dir):
    my_recipes = MyRecipes()
    my_recipes.add_typed(_sample())
    my_recipes.add_saved({'name': 'Beef Tacos'})

    assert my_recipes.remove('MY SECRET CHILI') is True
    assert [entry['name'] for entry in my_recipes.get_all()] == ['Beef Tacos']

    assert my_recipes.remove('beef tacos') is True
    assert my_recipes.get_all() == []
    assert my_recipes.remove('nope') is False


# ---------------------------------------------------------------------------
# Migrating the old user_recipes.json and saved_recipes.json
# ---------------------------------------------------------------------------


def test_migrates_when_only_saved_recipes_exists(data_dir):
    _write(data_dir / 'saved_recipes.json', [{'name': 'Beef Tacos', 'saved_at': '2026-01-01'}])

    (entry,) = MyRecipes().get_all()

    assert entry['name'] == 'Beef Tacos'
    assert entry['source'] == 'saved'
    assert entry['saved_at'] == '2026-01-01'


def test_migrates_when_both_old_files_exist(data_dir):
    _write(data_dir / 'user_recipes.json', [_sample()])
    _write(data_dir / 'saved_recipes.json', [{'name': 'Beef Tacos'}])

    entries = MyRecipes().get_all()

    assert [(entry['name'], entry['source']) for entry in entries] == [
        ('My Secret Chili', 'typed'),
        ('Beef Tacos', 'saved'),
    ]

    written = json.loads((data_dir / 'my_recipes.json').read_text())
    assert [(entry['name'], entry['source']) for entry in written] == [
        ('My Secret Chili', 'typed'),
        ('Beef Tacos', 'saved'),
    ]


def test_migration_leaves_the_old_files_on_disk(data_dir):
    _write(data_dir / 'user_recipes.json', [_sample()])
    _write(data_dir / 'saved_recipes.json', [{'name': 'Beef Tacos'}])

    MyRecipes().get_all()

    assert (data_dir / 'user_recipes.json').exists()
    assert (data_dir / 'saved_recipes.json').exists()
    assert (data_dir / 'my_recipes.json').exists()


def test_a_recipe_that_is_both_typed_and_starred_migrates_once(data_dir):
    _write(data_dir / 'user_recipes.json', [_sample()])
    _write(data_dir / 'saved_recipes.json', [_sample()])

    entries = MyRecipes().get_all()

    assert [(entry['name'], entry['source']) for entry in entries] == [('My Secret Chili', 'typed')]
    assert len(json.loads((data_dir / 'my_recipes.json').read_text())) == 1


def test_missing_my_recipes_file_does_not_overwrite_an_existing_one(data_dir):
    MyRecipes().add_typed(_sample())
    _write(data_dir / 'saved_recipes.json', [{'name': 'Beef Tacos'}])

    assert [entry['name'] for entry in MyRecipes().get_all()] == ['My Secret Chili']


def test_a_recipe_whose_only_ingredient_is_a_cut_word_can_be_found(data_dir):
    # "steak" is a cut word, so the name used to normalise to "" and the
    # matcher dropped it before comparing anything.
    recipe = _sample('Steak Night')
    recipe['ingredients'] = ['steak']
    assert MyRecipes().add_typed(recipe)

    matches = recipes.find_recipes_by_ingredients(['steak'])
    names = [match['recipe']['name'] for match in matches]
    assert 'Steak Night' in names


# ---------------------------------------------------------------------------
# Cached library and indexes
# ---------------------------------------------------------------------------


def test_cache_sees_an_added_typed_recipe(data_dir):
    assert 'My Secret Chili' not in [r['name'] for r in all_recipes()]

    MyRecipes().add_typed(_sample())

    assert 'My Secret Chili' in [r['name'] for r in all_recipes()]
    assert get_recipe_by_name('my secret chili') is not None


def test_cache_sees_a_removed_recipe(data_dir):
    my_recipes = MyRecipes()
    my_recipes.add_typed(_sample())
    assert get_recipe_by_name('my secret chili') is not None

    assert my_recipes.remove('my secret chili') is True

    assert get_recipe_by_name('my secret chili') is None
    assert 'My Secret Chili' not in [r['name'] for r in all_recipes()]


def test_cache_sees_a_direct_file_edit(data_dir):
    MyRecipes().add_typed(_sample())
    assert get_recipe_by_name('my secret chili') is not None

    path = data_dir / 'my_recipes.json'
    entries = json.loads(path.read_text())
    entries[0]['name'] = 'My Secret Chila'
    path.write_text(json.dumps(entries))

    assert get_recipe_by_name('my secret chili') is None
    assert get_recipe_by_name('my secret chila') is not None


def test_cache_sees_legacy_migration_files(data_dir):
    assert all_recipes() == recipes.RECIPE_DATABASE

    _write(data_dir / 'user_recipes.json', [_sample()])

    assert get_recipe_by_name('my secret chili') is not None


def test_cache_sees_a_replaced_database(data_dir, monkeypatch):
    assert get_recipe_by_name('Beef Tacos') is not None

    monkeypatch.setattr('recipes.RECIPE_DATABASE', [])

    assert get_recipe_by_name('Beef Tacos') is None
    assert all_recipes() == []


def test_cache_ignores_saved_recipes(data_dir):
    assert len(all_recipes()) == len(recipes.RECIPE_DATABASE)

    MyRecipes().add_saved({'name': 'Beef Tacos'})

    assert len(all_recipes()) == len(recipes.RECIPE_DATABASE)
    assert get_recipe_by_name('Beef Tacos') is not None


def test_ingredient_index_sees_an_added_recipe(data_dir):
    assert not any(
        match['recipe']['name'] == 'My Secret Chili'
        for match in recipes.find_recipes_by_ingredients(['beans'])
    )

    MyRecipes().add_typed(_sample())

    assert any(
        match['recipe']['name'] == 'My Secret Chili'
        for match in recipes.find_recipes_by_ingredients(['beans'])
    )


def test_filter_result_does_not_clear_the_cache(data_dir):
    result = filter_recipes()
    result.clear()

    assert all_recipes()
    assert get_recipe_by_name('Beef Tacos') is not None
