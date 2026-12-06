# Visual Task Factory

Innodata AI Hackathon · Challenge 02

A system that manufactures visual question-answering tasks whose answers are
**verified two independent ways**, then measures where a vision model succeeds
or struggles.

- **Generate**: seeded synthetic images and questions across 7 task families × 3 difficulty levels.
- **Verify**: every answer is derived from the scene description *and* recomputed from the rendered pixels. Disagreements are quarantined.
- **Evaluate**: run any model, grade free-text replies, and get an accuracy map by family and difficulty with a failure gallery.

## Setup

Requires Python 3.10+ and Pillow. Nothing else.

```
pip install -r requirements.txt
```

## Run

One command builds the dataset, validates it, scores the reference solvers and writes the report:

```
python -m vtf all --seed 7 --per-cell 12 --out out
```

It takes about two minutes. Open `out/report.html`.

### With Docker

```
docker build -t vtf .
docker run --rm -v "$PWD/out:/app/out" vtf
```

The Dockerfile was written but not built on the development machine, which had no Docker.

Steps can be run separately: `generate`, `validate`, `evaluate`, `report`.

| Option | Meaning | Default |
|---|---|---|
| `--seed` | Master seed. Same seed gives byte-identical output. | 7 |
| `--per-cell` | Tasks per family per difficulty level. | 12 (252 tasks) |
| `--stress` | Extra tasks per cell for the dual-path stress test. | 40 (840 tasks) |
| `--models` | Comma-separated solvers to score. | reference solvers |

### Testing a real vision model

The Gemini adapter requires Python 3.11+, the Google Gen AI SDK, and a
billing-enabled Google Cloud project with the Vertex AI API enabled.
On a local machine, authenticate with
`gcloud auth application-default login`. Cloud Shell supplies application default
credentials through the signed-in session.

```bash
pip install -r requirements-gemini.txt
export GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID
export GOOGLE_CLOUD_LOCATION=global
python -m vtf evaluate --out out --models oracle,blind,random,lowvision4,lowvision8,gemini:gemini-3.8-flash
python -m vtf report --out out
```

In PowerShell, set the variables with
`$env:GOOGLE_CLOUD_PROJECT = "YOUR_PROJECT_ID"` and
`$env:GOOGLE_CLOUD_LOCATION = "global"`. Evaluate all desired solvers together
because each evaluation replaces `out/results.jsonl`.

The Anthropic adapter is also available.

```
pip install anthropic
python -m vtf evaluate --out out --models oracle,blind,random,anthropic:claude-opus-5-5
python -m vtf report --out out
```

Credentials are read by the Anthropic SDK from the environment. To test any
other model, add a class with `answer(task, image_path) -> str` in
`vtf/models.py` and register it in `build()`.

**Status:** the shipped report includes a live Vertex AI evaluation of
`gemini-3.8-flash` on 6 December 2026. Gemini answered 241 of 252 tasks
correctly with zero failed API calls.

## Task families

| Family | Example question | Difficulty dials |
|---|---|---|
| Bar chart | Which bar is the tallest? How many bars are taller than bar D? | 4→9 bars, gap between top bars 20→3 units, value labels and gridlines removed |
| Counting shapes | How many blue circles are in the image? | 5→14 shapes, smaller shapes, more colours, compound conditions |
| Spatial relations | Is the red circle to the left of the blue square? Which object is closest? | 2→6 objects, separation 80+→10 px |
| Pie chart | Which colour is the largest slice? | 3→7 slices, gap between slices 15→2.5 percentage points, no labels |
| Line chart | At which position does the blue line peak? Which line ends highest? | 6→12 points, 1→3 crossing series, gap 15→3 units |
| Grid lookup | What colour is the cell in column C, row 4? Which row has the most red cells? | 4×4→8×8, 3→6 colours |
| Analog clock | What time does this clock show? | 5-minute steps→any minute, numerals removed |

19 question kinds in total. Answer types: letter, number, yes/no, colour, object, time.

## Outputs (in `out/`)

| File | Contents |
|---|---|
| `images/*.png` | One image per task |
| `tasks.jsonl` | Question, verified answer, answer type, options, scene description, pixel hash |
| `manifest.json` | SHA-256 of every image and one hash for the whole dataset |
| `quarantine.jsonl` | Rejected generation attempts and why |
| `validation.json` | Evidence: repeatability, variation, dual-path agreement, fault injection, scorer self-test |
| `results.jsonl` | Every solver reply and whether it was graded correct |
| `report.html` | Self-contained report |

## Validation evidence from the shipped run (seed 7)

| Check | Result |
|---|---|
| Dual-path agreement on fresh stress-test tasks | 840 of 840 |
| Rebuild from seed: byte-identical PNG files | 252 of 252 |
| Rebuild from seed: identical task records | 252 of 252 |
| Unique images in the set | 252 of 252 |
| Corrupted answer keys caught by the pixel check | 252 of 252 |
| Scorer self-test cases passing | 24 of 24 |
| Oracle solver (must be 100%) | 252 of 252 |
| Blind solver, never sees the image | 76 of 252 (30.2%) |
| Random guess | 49 of 252 (19.4%) |
| Simulated low vision at 4× down-sampling | 206 of 252 (81.7%) |
| Simulated low vision at 8× down-sampling | 198 of 252 (78.6%) |
| Gemini 3.8 Flash on Vertex AI | 241 of 252 (95.6%) |

See `TECHNICAL.md` for the design and its limits.
