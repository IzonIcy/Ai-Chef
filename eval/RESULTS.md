# Ingredient extraction results

## Baseline

Apple's on-device Foundation Model, macOS 27.3, commit `a86b255`, 2026-12-09.
The framework ships no HTTP server, so a local bridge exposed it as an
OpenAI-compatible endpoint; nothing in the repository depends on that bridge.

```
overall precision 0.97  recall 0.95  exact set match 0.85 (17/20)
```

The three cases that missed:

- `fridge-shelf-meat`: said `raw chicken` where the label says `chicken`.
- `salad-board`: said `lettuce` where the label says `romaine lettuce`.
- `fridge-door`: did not name `white wine`.

Synonyms are not folded, so the first two are naming differences rather than
missed items. The third is a real miss.

## Second run

Same model and endpoint, 2026-12-13, against the code that ships today.

```
overall precision 0.97  recall 0.97  exact set match 0.90 (18/20)
```

Two cases missed:

- `broth-shelf`: said `broth` and `chicken` where the label says `chicken broth`,
  which costs one extra name and one missing name.
- `fridge-door`: again did not name `white wine`.

One naming case from the first run cleared and the split compound cost a case,
so the two runs agree on the shape of the failures: the prompt finds what is on
the shelf and loses on compound names and on the wine. The 17/20 to 18/20 move
is one case on 20, which is inside run-to-run noise for this size.


## Recording one

Run from the repository root against any OpenAI-compatible vision endpoint:

```bash
OPENAI_API_KEY=sk-... .venv/bin/python scripts/eval_ingredients.py
```

Against a local server:

```bash
OPENAI_BASE_URL=http://localhost:11434/v1 OPENAI_MODEL=llava \
  .venv/bin/python scripts/eval_ingredients.py
```

Paste the summary line under "Baseline" with the model name, the date and the
commit SHA, so a later run has a number to beat. A real run costs 20 requests.

## What is measured

The `--photo` path turns a picture into bare ingredient names. This repository
ships no photo set, so `eval/ingredient_cases.tsv` holds 20 kitchen scenes as
written descriptions, each with the ingredient names a person reading that
scene would list. The description stands in for the picture, and the script
sends it through the same extraction function `--photo` uses, marked as no
photo being available. A score here covers the prompt and the reply parsing.
It says nothing about a vision model's reading of pixels.

Every expected name is a bare lowercase name that appears in `recipes.py`
ingredients, so a hit is a name the recipe matcher can use.

## Scoring rules

Both sides are lowercased and whitespace-collapsed, then compared as sets.

- Precision is the share of the model's names that are labelled. An empty
  reply scores 0.
- Recall is the share of the labelled names the model found.
- Exact set match is true only when the two sets are equal.
- Overall accuracy is the mean of precision, the mean of recall, and the share
  of cases that matched exactly.
- Synonyms are not folded. `tomato` and `tomatoes` are separate names, so a
  model that says one where the label says the other loses on both sides.

`python scripts/eval_ingredients.py --dry-run` validates the labels file and
prints the case count without calling a model.
