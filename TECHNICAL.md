# Technical explanation

## The problem with visual benchmarks

A visual benchmark is only as good as its answer key. Hand-labelled keys contain
errors, and model-labelled keys inherit the blind spots of the model that made
them. This system never asks a model or a person what is in a picture. It draws
the picture from a description it already holds, so the answer is known before
the image exists.

## Pipeline

```
seed ─► scene description ─► answer key (from the description)
              │
              ▼
        rendered image ─► answer recomputed from pixels (independent)
                                   │
              keys agree? ── no ──► quarantine.jsonl, regenerate
                   │ yes
                   ▼
           tasks.jsonl + images ─► model under test ─► scorer ─► report
```

### 1. Generation (`vtf/core.py`)

Each task is built from `Random(f"{seed}|{family}|{difficulty}|{index}|{attempt}")`.
A generator samples a scene description (bar values, object positions, slice
shares, clock time), picks a question kind, and computes the answer from the
description. Scenes are rejection-sampled so that the answer is unambiguous by
a stated margin: for example, on a hard bar chart the tallest bar beats the
runner-up by at least 3 units (about 8 pixels).

Difficulty is controlled by explicit dials per family (item count, margin
between competing answers, removal of labels and gridlines), not by noise, so
each level has a precise meaning.

### 2. Independent verification (`vtf/verify.py`)

The verifier receives the image, the question parameters and public conventions
(such as the label alphabet). It never receives the scene description or the
answer key. It recomputes the answer from pixels alone:

| Family | Pixel method |
|---|---|
| Bar chart | Column-wise count of bar-coloured pixels gives each bar's height |
| Counting, spatial | Connected components; shape from fill ratio of the bounding box (square ≈ 1.0, circle ≈ 0.79, triangle ≈ 0.5) |
| Pie chart | Pixel area per colour |
| Line chart | Extreme pixel of the series colour, mapped to the nearest tick |
| Grid | Components clustered into rows and columns by position |
| Clock | Direction of the centroid of each hand's pixels |

A task ships only if both answers match. Duplicate images are also rejected.
The two paths share no code beyond the colour palette, so a bug in either the
generator, the renderer or the verifier shows up as a disagreement rather than
as a silently wrong key.

### 3. Evaluation (`vtf/models.py`)

A model is anything with `answer(task, image_path) -> str`. The scorer accepts
natural phrasing ("There are seven shapes.") and rejects hedged replies
("red or blue"). It is covered by a self-test.

Reference solvers calibrate the benchmark itself:

- **oracle** must score 100%, proving the harness and scorer are wired correctly.
- **blind** answers with the most common key per question kind without seeing the image. Its 30% shows the questions cannot be answered from wording alone.
- **random** gives the chance floor (19%).
- **lowvisionK** is a simulated resolution stress test, not an AI model.

### 4. Evidence (`python -m vtf validate`)

- **Repeatability**: the dataset is rebuilt from the seed and compared with the files on disk, byte for byte.
- **Variation**: all images unique; overlap with a different seed is counted.
- **Dual-path stress test**: 840 fresh tasks, never inspected by a person, pass through both answer paths.
- **Fault injection**: every key is corrupted and the pixel check must notice.
- **Scorer self-test**: fixed grading cases.

## Engineering choices

- **Pillow only, no numpy or matplotlib.** Shapes are drawn without anti-aliasing in exact palette colours, and all text is neutral grey, so "is this pixel data?" is an exact test. This is what makes pixel verification reliable.
- **Two hashes per image.** The PNG hash proves byte-level repeatability on one machine; the raw pixel hash is independent of the PNG encoder.
- **Self-contained report.** One HTML file with embedded images, no server.

## Findings

On 6 December 2026, `gemini-3.8-flash` answered **241 of 252** tasks correctly
(95.6%, truncated to one decimal place) through the Vertex AI global endpoint.
The run used the Google Gen AI SDK 2.34.0, low thinking, and a 600-token output
limit including reasoning. **Zero** API calls failed after retries.

| Task family | Easy | Medium | Hard | Overall |
|---|---:|---:|---:|---:|
| Bar chart | 12/12 | 12/12 | 12/12 | 36/36 |
| Counting shapes | 12/12 | 12/12 | 12/12 | 36/36 |
| Spatial relations | 12/12 | 12/12 | 11/12 | 35/36 |
| Pie chart | 12/12 | 12/12 | 12/12 | 36/36 |
| Line chart | 12/12 | 12/12 | 12/12 | 36/36 |
| Grid lookup | 12/12 | 12/12 | 11/12 | 35/36 |
| Analog clock | 12/12 | 10/12 | 5/12 | 27/36 |
| **All families** | **84/84** | **82/84** | **75/84** | **241/252** |

Clock reading accounted for 9 of 11 errors. The other two were a nearest-object
question (1 of 16 wrong) and a grid colour count (1 of 19 wrong). Gemini scored
near 100% overall and solved every hard task in four families. Those hard
levels need more demanding tasks. Hard clocks still distinguished performance
at 5 of 12 correct.

| Task ID | Question | Verified answer | Gemini reply |
|---|---|---|---|
| `spatial-d3-006` | Which object is closest to the red triangle, measured centre to centre? Answer with its colour and shape, for example 'green triangle'. | blue square | pink circle |
| `color_grid-d3-000` | How many cells in the grid are blue? Answer with a number only. | 13 | 11 |
| `clock-d2-004` | What time does this clock show? The short red hand is the hour hand and the long blue hand is the minute hand. Answer in the form H:MM only. | 10:57 | 11:57 |
| `clock-d3-005` | What time does this clock show? The short red hand is the hour hand and the long blue hand is the minute hand. Answer in the form H:MM only. | 12:08 | 12:09 |
| `clock-d3-008` | What time does this clock show? The short red hand is the hour hand and the long blue hand is the minute hand. Answer in the form H:MM only. | 3:11 | 2:12 |

## Limits (stated plainly)

- The shipped report includes one Gemini model and one run on the seed-7 dataset. The Anthropic adapter has yet to be exercised.
- Byte-identical PNGs are guaranteed for the same Pillow version (recorded in `manifest.json`); a different Pillow version may render text differently.
- In this run the quarantine caught nothing: 0 disagreements in 1,092 attempts. The mechanism is exercised by fault injection, which corrupts the key rather than the image.
- The simulated low-resolution solver is a coarse probe. It mainly shows that the grid family depends on 2-pixel cell gaps.
- Scenes are clean synthetic graphics. Results do not transfer directly to photographs or scanned documents.
- The clock family has a small state space at the easy level (144 times), so a different seed can repeat an image.

## Extending

Add a family by writing a generator (`gen_*`), a renderer (`render_*`) and a
pixel verifier (`v_*`), then registering them in `FAMILIES` and `VERIFIERS`.
The validation suite covers the new family automatically.
