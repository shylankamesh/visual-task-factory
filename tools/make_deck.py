"""Build deck.pdf (solution deck) from the outputs in out/.  Usage: python tools/make_deck.py"""
import json
import os
from collections import defaultdict

from PIL import Image, ImageDraw, ImageFont

SW, SH = 1600, 900
INK, MUTED, BLUE, PANEL, LINE = (22, 24, 29), (95, 100, 110), (38, 110, 220), (244, 246, 249), (222, 225, 230)
OUT = "out"
slides = []


def F(size):
    return ImageFont.load_default(size=size)


def new(title, kicker=None):
    img = Image.new("RGB", (SW, SH), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 14, SH], fill=BLUE)
    if kicker:
        d.text((80, 56), kicker.upper(), font=F(20), fill=BLUE)
    d.text((80, 88), title, font=F(48), fill=INK)
    d.text((80, SH - 50), "Visual Task Factory  ·  Innodata AI Hackathon  ·  Track 2", font=F(18), fill=MUTED)
    d.text((SW - 110, SH - 50), str(len(slides) + 1), font=F(18), fill=MUTED)
    slides.append(img)
    return img, d


def bullets(d, items, x=80, y=190, size=28, gap=20, width=1440):
    for it in items:
        words, line, lines = it.split(), "", []
        for w in words:
            if d.textlength(line + " " + w, font=F(size)) > width - 40:
                lines.append(line); line = w
            else:
                line = (line + " " + w).strip()
        lines.append(line)
        d.ellipse([x, y + size * 0.42, x + 10, y + size * 0.42 + 10], fill=BLUE)
        for ln in lines:
            d.text((x + 30, y), ln, font=F(size), fill=INK)
            y += int(size * 1.35)
        y += gap
    return y


def table(d, rows, x, y, widths, size=24, header=True):
    for r, row in enumerate(rows):
        cx = x
        if r == 0 and header:
            d.rectangle([x, y, x + sum(widths), y + size * 2], fill=PANEL)
        for c, val in enumerate(row):
            d.text((cx + 14, y + size * 0.45), str(val), font=F(size), fill=MUTED if (r == 0 and header) else INK)
            cx += widths[c]
        y += size * 2
        d.line([x, y, x + sum(widths), y], fill=LINE)
    return y


tasks = [json.loads(x) for x in open(os.path.join(OUT, "tasks.jsonl"), encoding="utf-8")]
val = json.load(open(os.path.join(OUT, "validation.json"), encoding="utf-8"))
res = [json.loads(x) for x in open(os.path.join(OUT, "results.jsonl"), encoding="utf-8")]
by_id = {t["id"]: t for t in tasks}

# 1 title
img, d = new("Visual Task Factory", "Innodata AI Hackathon · Track 2: Visual Problem & Model Evaluation")
d.text((80, 200), "Chart and diagram reading tasks with answers verified", font=F(36), fill=INK)
d.text((80, 250), "two independent ways.", font=F(36), fill=INK)
x = 80
for tid in ("bar_chart-d1-000", "line_chart-d3-000", "color_grid-d2-000", "clock-d2-000"):
    im = Image.open(os.path.join(OUT, "images", tid + ".png")).resize((340, 255))
    img.paste(im, (x, 400)); d.rectangle([x, 400, x + 340, 655], outline=LINE)
    x += 365
d.text((80, 700), f"{len(tasks)} verified tasks  ·  7 task families  ·  3 difficulty levels  ·  one command, about two minutes",
       font=F(26), fill=MUTED)

# 2 problem
img, d = new("The problem", "Why this matters")
bullets(d, [
    "Vision models are now used to read charts, dashboards, diagrams and gauges in reports and documents. A misread bar or a wrong count becomes a wrong business answer.",
    "Benchmarks for this are only as good as their answer keys. Hand-labelled keys contain errors; model-labelled keys inherit the labelling model's blind spots.",
    "Fixed public benchmarks leak into training data, so scores stop meaning anything.",
    "Our image family: clean data graphics (bar, line and pie charts, grids, shape scenes, clock dials). The visual problem: can a model extract the exact fact a person would read off the picture?",
    "Our answer: manufacture fresh tasks on demand, where the answer is known before the image exists and is then re-checked from the pixels.",
])

# 3 pipeline
img, d = new("How it works", "Pipeline")
boxes = [("Seed", "one integer"), ("Scene description", "values, positions, colours"),
         ("Answer key A", "computed from the description"), ("Rendered image", "exact palette colours"),
         ("Answer key B", "recomputed from pixels only"), ("Agree?", "no: quarantine and regenerate")]
x = 80
for i, (a, b) in enumerate(boxes):
    d.rounded_rectangle([x, 220, x + 220, 360], 14, fill=PANEL, outline=LINE)
    d.text((x + 16, 245), a, font=F(24), fill=INK)
    for j, part in enumerate(__import__("textwrap").wrap(b, 21)):
        d.text((x + 16, 290 + j * 24), part.strip(), font=F(17), fill=MUTED)
    if i < len(boxes) - 1:
        d.line([x + 224, 290, x + 244, 290], fill=BLUE, width=4)
    x += 246
bullets(d, [
    "The pixel verifier never sees the scene description or the key. The two paths share only the colour palette, so a bug in the generator, renderer or verifier shows up as a disagreement instead of a silently wrong key.",
    "Difficulty is set by explicit dials (item count, margin between competing answers, removal of labels), not by noise, so each level has a precise meaning.",
    "Any model plugs in through one method: answer(task, image_path). A scorer grades free-text replies and rejects hedged ones.",
], y=420, size=26)

# 4 families
img, d = new("Seven task families, three difficulty levels", "Meaningful variation")
table(d, [
    ("Family", "Example question", "What gets harder"),
    ("Bar chart", "Which bar is the tallest?", "4 to 9 bars, gap 20 to 3 units, labels removed"),
    ("Counting shapes", "How many blue circles?", "5 to 14 shapes, smaller, compound conditions"),
    ("Spatial relations", "Is the red circle left of the blue square?", "2 to 6 objects, separation 80 to 10 px"),
    ("Pie chart", "Which colour is the largest slice?", "3 to 7 slices, gap 15 to 2.5 points"),
    ("Line chart", "Where does the blue line peak?", "6 to 12 points, 1 to 3 crossing series"),
    ("Grid lookup", "What colour is cell C4?", "4x4 to 8x8, 3 to 6 colours"),
    ("Analog clock", "What time does the clock show?", "any minute, numerals removed"),
], 80, 190, [300, 560, 580], size=23)
d.text((80, 600), f"{val['variation']['question_kinds']} question kinds  ·  6 answer types  ·  "
       f"{val['variation']['unique_images']} of {val['variation']['tasks']} images unique  ·  "
       f"{val['variation']['distinct_answers']} distinct answers", font=F(26), fill=MUTED)
x = 80
for fam in ("shape_count", "spatial", "pie_chart", "line_chart", "color_grid", "bar_chart"):
    im = Image.open(os.path.join(OUT, "images", f"{fam}-d3-001.png")).resize((228, 171))
    img.paste(im, (x, 655)); d.rectangle([x, 655, x + 228, 826], outline=LINE)
    x += 242

# 5 validation
img, d = new("Validation evidence", "Accuracy & validation")
dp, rp, fi, sc = val["dual_path_stress"], val["repeatability"], val["fault_injection"], val["scorer_selftest"]
table(d, [
    ("Check", "Result"),
    ("Both answer paths agree, on fresh stress-test tasks", f"{dp['agree']} of {dp['attempts']}"),
    ("Image files byte-identical when rebuilt from the seed", f"{rp['identical_png_files']} of {rp['tasks']}"),
    ("Task records identical when rebuilt from the seed", f"{rp['identical_task_records']} of {rp['tasks']}"),
    ("Deliberately corrupted answer keys caught by the pixel check", f"{fi['caught']} of {fi['corrupted_keys']}"),
    ("Scorer self-test cases passing", f"{sc['cases'] - sc['failed']} of {sc['cases']}"),
    ("Unique images in the set", f"{val['variation']['unique_images']} of {val['variation']['tasks']}"),
], 80, 190, [1040, 400], size=26)
d.text((80, 610), "Every number on this slide is produced by `python -m vtf validate` and saved in out/validation.json.",
       font=F(24), fill=MUTED)

# 6 findings
img, d = new("Findings", "Model evaluation")
acc = defaultdict(lambda: [0, 0])
for r in res:
    acc[r["model"]][0] += r["correct"]; acc[r["model"]][1] += 1
label = {"oracle": "Oracle: reads the key (harness check, must be 100%)",
         "blind": "Blind: never sees the image (most common answer)",
         "random": "Random guess over valid options"}
rows = [("Solver", "Correct", "Share")]
for m, (g, n) in acc.items():
    if m.startswith("gemini:"):
        name = f"{m.split(':', 1)[1]} (real vision model, Vertex AI)"
    elif m.startswith("anthropic:"):
        name = f"{m.split(':', 1)[1]} (real vision model, Anthropic API)"
    elif m.startswith("lowvision"):
        name = f"Simulated low resolution, {m[len('lowvision'):]}x down-sampled"
    else:
        name = label.get(m, m)
    share = (1000 * g // n) / 10 if m.startswith("gemini:") else 100 * g / n
    rows.append((name, f"{g} of {n}", f"{share:.1f}%"))
y = table(d, rows, 80, 190, [960, 260, 220], size=24)
findings = []
family_names = {
    "bar_chart": "bar charts", "shape_count": "shape counting", "spatial": "spatial relations",
    "pie_chart": "pie charts", "line_chart": "line charts", "color_grid": "grid lookup",
    "clock": "analog clocks",
}
for m in acc:
    if not m.startswith("gemini:"):
        continue
    family = defaultdict(lambda: [0, 0])
    level = defaultdict(lambda: [0, 0])
    hard = defaultdict(lambda: [0, 0])
    for r in res:
        if r["model"] != m:
            continue
        t = by_id[r["id"]]
        for counts in (family[t["family"]], level[t["difficulty"]]):
            counts[0] += r["correct"]
            counts[1] += 1
        if t["difficulty"] == 3:
            hard[t["family"]][0] += r["correct"]
            hard[t["family"]][1] += 1
    lowest = min(g / n for g, n in family.values())
    weak = ", ".join(family_names[k] for k, (g, n) in family.items() if g / n == lowest)
    g, n = next((g, n) for g, n in family.values() if g / n == lowest)
    if g < n:
        findings.append(f"Gemini's lowest family accuracy was {g}/{n} ({weak}).")
    else:
        findings.append("Gemini answered every task in every family correctly.")
    counts = ", ".join(f"{level[i][0]}/{level[i][1]} {name}"
                       for i, name in enumerate(("easy", "medium", "hard"), start=1))
    findings.append(f"Gemini by difficulty: {counts}.")
    perfect = sum(g == n for g, n in hard.values())
    if perfect:
        findings.append(f"Gemini solved every hard task in {perfect} of {len(hard)} families. "
                        "Those families need harder tasks.")
if "blind" in acc:
    g, n = acc["blind"]
    findings.append(f"The blind solver answered {g}/{n} correctly using question kinds alone.")
bullets(d, findings, y=y + 30, size=25)

# 7 run
img, d = new("Run it", "Implementation & repeatability")
y = 200
for cmd in ("docker build -t vtf .", "docker run --rm -v \"$PWD/out:/app/out\" vtf",
            "", "# or without Docker (Python 3.10+, Pillow only)", "pip install -r requirements.txt",
            "python -m vtf all --seed 7 --per-cell 12 --out out"):
    if cmd:
        d.text((100, y), cmd, font=F(28), fill=MUTED if cmd.startswith("#") else INK)
    y += 48
bullets(d, [
    "Outputs: images, tasks.jsonl, manifest.json (hashes), quarantine.jsonl, validation.json, results.jsonl, report.html.",
    "Stack: Python, Pillow. No numpy, no matplotlib, no GPU, no network needed to generate or validate.",
    "Add a task family with three functions: a generator, a renderer and a pixel verifier. The validation suite covers it automatically.",
], y=y + 30, size=25)

slides[0].save("deck.pdf", save_all=True, append_images=slides[1:], resolution=150)
print("deck.pdf", len(slides), "slides", os.path.getsize("deck.pdf") // 1024, "KB")
