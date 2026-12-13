"""Tests for the ingredient normalizer used by the matcher."""

import pytest

from ingredients import STAPLES, normalize_ingredient


@pytest.mark.parametrize(
    ('raw', 'normalized'),
    [
        ('  Chicken Breast ', 'chicken'),
        ('chicken thighs', 'chicken'),
        ('ground beef', 'beef'),
        ('salmon fillets', 'salmon'),
        ('fresh broccoli', 'broccoli'),
        ('frozen peas', 'pea'),
        ('boneless skinless chicken', 'chicken'),
        ('diced tomatoes', 'tomato'),
        ('tomatoes', 'tomato'),
        ('cookies', 'cookie'),
        ('smoothies', 'smoothie'),
        ('brownies', 'brownie'),
        ('veggies', 'veggie'),
        ('calories', 'calorie'),
        ('berries', 'berry'),
        ('fries', 'fry'),
        ('asparagus', 'asparagus'),
        ('hummus', 'hummus'),
        ('couscous', 'couscous'),
        ('molasses', 'molasses'),
        ('bell pepper', 'bell pepper'),
        ('chicken broth', 'broth'),
        ('olive oil', 'oil'),
        ('greek yogurt', 'yogurt'),
        ('', ''),
        ('steak', 'steak'),
        ('  steak ', 'steak'),
    ],
)
def test_normalizes_one_name(raw, normalized):
    assert normalize_ingredient(raw) == normalized


def test_every_staple_normalizes_to_itself():
    for staple in STAPLES:
        assert normalize_ingredient(staple) == staple
