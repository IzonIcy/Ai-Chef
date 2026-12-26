"""Tests for the central data directory."""

import json

from data_dir import data_dir_path
from meal_planner import MealPlanner, PantryManager
from recipes import MyRecipes


def _expected_file(tmp_path, name):
    return tmp_path / 'ai-chef' / name


def test_data_dir_env_override_used_by_all_classes(tmp_path, monkeypatch):
    monkeypatch.setenv('AI_CHEF_DATA_DIR', str(tmp_path / 'ai-chef'))

    # Trigger a write through each class so every default file is created.
    planner = MealPlanner()
    planner.meal_plan['2026-01-05'] = {'Monday': {}}
    planner.save_meal_plan()

    PantryManager().save_items()
    MyRecipes().add_typed({'name': 'Test Recipe'})

    for name in (
        'meal_plans.json',
        'pantry_inventory.json',
        'my_recipes.json',
    ):
        assert _expected_file(tmp_path, name).exists(), f'missing {name}'


def test_explicit_filename_still_wins(tmp_path, monkeypatch):
    monkeypatch.setenv('AI_CHEF_DATA_DIR', str(tmp_path / 'data'))

    explicit = tmp_path / 'elsewhere.json'
    planner = MealPlanner(filename=str(explicit))
    planner.save_meal_plan()
    assert explicit.exists()
    assert not _expected_file(tmp_path, 'meal_plans.json').exists()


def test_xdg_data_home_respected(tmp_path, monkeypatch):
    monkeypatch.delenv('AI_CHEF_DATA_DIR', raising=False)
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path / 'xdg'))
    monkeypatch.chdir(tmp_path)

    planner = MealPlanner()
    planner.save_meal_plan()

    xdg_file = tmp_path / 'xdg' / 'ai-chef' / 'meal_plans.json'
    assert xdg_file.exists()
    assert isinstance(json.loads(xdg_file.read_text()), dict)


def test_data_dir_path_does_not_create_the_directory(tmp_path, monkeypatch):
    monkeypatch.setenv('AI_CHEF_DATA_DIR', str(tmp_path / 'missing'))

    assert data_dir_path() == tmp_path / 'missing'
    assert not (tmp_path / 'missing').exists()


def test_data_dir_path_respects_xdg(tmp_path, monkeypatch):
    monkeypatch.delenv('AI_CHEF_DATA_DIR', raising=False)
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path / 'xdg'))

    assert data_dir_path() == tmp_path / 'xdg' / 'ai-chef'
