"""Tests for the table-driven main menu.

Item numbers are part of the interface, so they are pinned here. Adding or
reordering an entry has to be a deliberate change.
"""

from io import StringIO

import pytest
from rich.console import Console

import ai_chef


@pytest.fixture
def console_capture(monkeypatch):
    buffer = StringIO()
    monkeypatch.setattr(ai_chef, 'console', Console(file=buffer, width=200, no_color=True))
    return buffer


def _answers(monkeypatch, *responses):
    """Script Prompt.ask to return ``responses`` in order."""
    queue = list(responses)
    monkeypatch.setattr(ai_chef.Prompt, 'ask', lambda *args, **kwargs: queue.pop(0))


def test_main_menu_numbers_the_entries_in_order(monkeypatch, console_capture):
    _answers(monkeypatch, '10')

    ai_chef.main_menu()

    output = console_capture.getvalue()
    for number, (label, _) in enumerate(ai_chef._MENU_ITEMS, 1):
        assert f'{number}. {label}' in output
    assert 'Happy cooking' in output


def test_main_menu_dispatches_by_number(monkeypatch, console_capture, tmp_path):
    monkeypatch.setenv('AI_CHEF_DATA_DIR', str(tmp_path / 'data'))
    _answers(monkeypatch, '5', '10')

    ai_chef.main_menu()

    assert 'My Recipes' in console_capture.getvalue()
