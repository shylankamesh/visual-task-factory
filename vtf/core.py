"""Scene generators, renderers and answer keys.

Every task is produced from a seeded scene description (the "spec").
The answer key is computed from the spec, never from the picture.
A second, independent answer is later recomputed from the rendered pixels
(see verify.py); tasks where the two disagree are quarantined.
"""
import hashlib
import math
import random

from PIL import Image, ImageDraw, ImageFont

W, H = 480, 360
BG = (255, 255, 255)
INK = (40, 40, 40)          # text: always neutral grey, never a palette colour
AXIS = (90, 90, 90)
GRIDLINE = (225, 225, 225)

# Saturated, clearly nameable colours. Anything with r == g == b is "not data".
PALETTE = {
    "red": (220, 50, 47),
    "blue": (38, 110, 220),
    "green": (40, 160, 70),
    "orange": (240, 140, 20),
    "purple": (140, 70, 180),
    "yellow": (240, 210, 30),
    "pink": (240, 110, 170),
    "cyan": (30, 180, 200),
    "brown": (140, 90, 50),
}
COLORS = list(PALETTE)
SHAPES = ["circle", "square", "triangle"]
LETTERS = "ABCDEFGHIJKL"
UNIT = 2.6                  # pixels per data unit on charts
CLOCK_C = (240, 180)

_fonts = {}


def font(size=14):
    if size not in _fonts:
        try:
            _fonts[size] = ImageFont.load_default(size=size)
        except TypeError:  # very old Pillow
            _fonts[size] = ImageFont.load_default()
    return _fonts[size]


def txt(d, xy, s, size=14, anchor="mm", fill=INK):
    try:
        d.text(xy, str(s), font=font(size), fill=fill, anchor=anchor)
    except (ValueError, TypeError):
        d.text(xy, str(s), font=font(size), fill=fill)


def canvas():
    img = Image.new("RGB", (W, H), BG)
    return img, ImageDraw.Draw(img)


def draw_shape(d, shape, color, cx, cy, r):
    fill = PALETTE[color]
    if shape == "circle":
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill)
    elif shape == "square":
        d.rectangle([cx - r, cy - r, cx + r, cy + r], fill=fill)
    else:
        d.polygon([(cx, cy - r), (cx - r, cy + r), (cx + r, cy + r)], fill=fill)


def place(rng, n, rmin, rmax, margin=8, gap=6, tries=6000):
    """Rejection-sample n boxes whose bounding boxes never touch."""
    objs = []
    for _ in range(tries):
        if len(objs) == n:
            break
        r = rng.randint(rmin, rmax)
        cx = rng.randint(margin + r, W - margin - r)
        cy = rng.randint(margin + r, H - margin - r)
        if all(max(abs(cx - o[0]), abs(cy - o[1])) >= r + o[2] + gap for o in objs):
            objs.append((cx, cy, r))
    return objs if len(objs) == n else None


# --------------------------------------------------------------- bar chart
def gen_bar(rng, d):
    n = {1: 4, 2: 6, 3: 9}[d]
    gap = {1: 20, 2: 8, 3: 3}[d]
    minpair = {1: 5, 2: 3, 3: 2}[d]
    while True:
        vals = [rng.randint(10, 100) for _ in range(n)]
        s = sorted(vals)
        if s[-1] - s[-2] < gap or s[1] - s[0] < gap:
            continue
        if min(b - a for a, b in zip(s, s[1:])) < minpair:
            continue
        break
    labels = list(LETTERS[:n])
    kind = rng.choice(["tallest", "shortest"] if d == 1 else ["tallest", "shortest", "count_above"])
    q = {"kind": kind}
    if kind == "tallest":
        text = "Which bar is the tallest? Answer with the bar's letter only."
        ans, atype, opts = labels[vals.index(max(vals))], "label", labels
    elif kind == "shortest":
        text = "Which bar is the shortest? Answer with the bar's letter only."
        ans, atype, opts = labels[vals.index(min(vals))], "label", labels
    else:
        t = rng.randrange(n)
        q["target"] = labels[t]
        text = f"How many bars are taller than bar {labels[t]}? Answer with a number only."
        ans, atype = sum(v > vals[t] for v in vals), "int"
        opts = [str(i) for i in range(n)]
    spec = {"values": vals, "labels": labels, "style": d}
    return spec, q, {"labels": labels}, text, ans, atype, opts


def render_bar(spec):
    img, d = canvas()
    vals, labels, style = spec["values"], spec["labels"], spec["style"]
    left, right, base = 50, 460, 310
    if style <= 2:
        for v in range(0, 101, 20):
            y = base - round(v * UNIT)
            d.line([left, y, right, y], fill=GRIDLINE)
            txt(d, (left - 8, y), v, 11, "rm")
    d.line([left, base, right, base], fill=AXIS, width=1)
    slot = (right - left) / len(vals)
    for i, v in enumerate(vals):
        x0 = round(left + slot * i + slot * 0.2)
        x1 = round(left + slot * i + slot * 0.8)
        h = round(v * UNIT)
        d.rectangle([x0, base - h, x1, base - 1], fill=PALETTE["blue"])
        txt(d, ((x0 + x1) // 2, base + 14), labels[i], 14)
        if style == 1:
            txt(d, ((x0 + x1) // 2, base - h - 9), v, 11)
    return img


# ----------------------------------------------------------- shape counting
def gen_count(rng, d):
    n = {1: 5, 2: 9, 3: 14}[d]
    rmin, rmax = {1: (22, 34), 2: (16, 30), 3: (12, 24)}[d]
    ncol = {1: 3, 2: 4, 3: 5}[d]
    cols = rng.sample(COLORS, ncol)
    while True:
        pos = place(rng, n, rmin, rmax)
        if pos:
            break
    objs = [{"shape": rng.choice(SHAPES), "color": rng.choice(cols), "cx": x, "cy": y, "r": r}
            for x, y, r in pos]
    kind = rng.choice(["count_color", "count_shape"] if d == 1
                      else ["count_color", "count_shape", "count_both"])
    q = {"kind": kind}
    if kind == "count_color":
        c = rng.choice(cols)
        q["color"] = c
        text = f"How many {c} shapes are in the image? Answer with a number only."
        ans = sum(o["color"] == c for o in objs)
    elif kind == "count_shape":
        s = rng.choice(SHAPES)
        q["shape"] = s
        text = f"How many {s}s are in the image? Answer with a number only."
        ans = sum(o["shape"] == s for o in objs)
    else:
        c, s = rng.choice(cols), rng.choice(SHAPES)
        q["color"], q["shape"] = c, s
        text = f"How many {c} {s}s are in the image? Answer with a number only."
        ans = sum(o["color"] == c and o["shape"] == s for o in objs)
    return {"objects": objs}, q, {}, text, ans, "int", [str(i) for i in range(n + 1)]


def render_objects(spec):
    img, d = canvas()
    for o in spec["objects"]:
        draw_shape(d, o["shape"], o["color"], o["cx"], o["cy"], o["r"])
    return img


# -------------------------------------------------------- spatial relations
def gen_spatial(rng, d):
    n = {1: 2, 2: 4, 3: 6}[d]
    lo, hi = {1: (80, 999), 2: (30, 80), 3: (10, 30)}[d]
    nearest_margin = {2: 25, 3: 8}.get(d)
    r = 22
    combos = [(c, s) for c in COLORS for s in SHAPES]
    while True:
        pos = place(rng, n, r, r)
        if not pos:
            continue
        ids = rng.sample(combos, n)
        objs = [{"color": c, "shape": s, "cx": x, "cy": y, "r": rr}
                for (c, s), (x, y, rr) in zip(ids, pos)]
        kind = rng.choice(["left_of", "above"] if d == 1 else ["left_of", "above", "nearest"])
        a, b = rng.sample(range(n), 2)
        A, B = objs[a], objs[b]
        name = lambda o: f"{o['color']} {o['shape']}"
        q = {"kind": kind, "a": [A["color"], A["shape"]]}
        if kind == "left_of":
            if not lo <= abs(A["cx"] - B["cx"]) <= hi:
                continue
            q["b"] = [B["color"], B["shape"]]
            text = (f"Is the {name(A)} to the left of the {name(B)}? "
                    "Compare their centres. Answer yes or no.")
            ans, atype, opts = ("yes" if A["cx"] < B["cx"] else "no"), "yesno", ["yes", "no"]
        elif kind == "above":
            if not lo <= abs(A["cy"] - B["cy"]) <= hi:
                continue
            q["b"] = [B["color"], B["shape"]]
            text = (f"Is the {name(A)} higher in the image than the {name(B)}? "
                    "Compare their centres. Answer yes or no.")
            ans, atype, opts = ("yes" if A["cy"] < B["cy"] else "no"), "yesno", ["yes", "no"]
        else:
            dist = sorted((math.hypot(o["cx"] - A["cx"], o["cy"] - A["cy"]), i)
                          for i, o in enumerate(objs) if i != a)
            if dist[1][0] - dist[0][0] < nearest_margin:
                continue
            if d == 3 and dist[1][0] - dist[0][0] > 40:
                continue
            text = (f"Which object is closest to the {name(A)}, measured centre to centre? "
                    "Answer with its colour and shape, for example 'green triangle'.")
            ans, atype = name(objs[dist[0][1]]), "object"
            opts = [name(o) for i, o in enumerate(objs) if i != a]
        return {"objects": objs}, q, {}, text, ans, atype, opts


# ---------------------------------------------------------------- pie chart
def gen_pie(rng, d):
    k = {1: 3, 2: 5, 3: 7}[d]
    gap = {1: 150, 2: 60, 3: 25}[d]          # per-mille
    cols = rng.sample(COLORS, k)
    while True:
        w = [rng.random() + 0.15 for _ in range(k)]
        shares = [round(1000 * x / sum(w)) for x in w]
        shares[0] += 1000 - sum(shares)
        s = sorted(shares)
        if s[0] < 40 or s[-1] - s[-2] < gap or s[1] - s[0] < gap:
            continue
        kind = rng.choice(["largest", "smallest"] if d == 1 else ["largest", "smallest", "compare"])
        q = {"kind": kind}
        if kind == "largest":
            text = "Which colour is the largest slice of the pie chart? Answer with the colour only."
            ans, atype, opts = cols[shares.index(max(shares))], "color", cols
        elif kind == "smallest":
            text = "Which colour is the smallest slice of the pie chart? Answer with the colour only."
            ans, atype, opts = cols[shares.index(min(shares))], "color", cols
        else:
            a, b = rng.sample(range(k), 2)
            if abs(shares[a] - shares[b]) < gap:
                continue
            q["a"], q["b"] = cols[a], cols[b]
            text = f"Is the {cols[a]} slice larger than the {cols[b]} slice? Answer yes or no."
            ans, atype, opts = ("yes" if shares[a] > shares[b] else "no"), "yesno", ["yes", "no"]
        spec = {"shares": shares, "colors": cols, "start": rng.randint(0, 359)}
        return spec, q, {"colors": cols}, text, ans, atype, opts


def render_pie(spec):
    img, d = canvas()
    ang = float(spec["start"])
    for share, c in zip(spec["shares"], spec["colors"]):
        end = ang + 360.0 * share / 1000.0
        d.pieslice([110, 50, 370, 310], ang, end, fill=PALETTE[c])
        ang = end
    return img


# --------------------------------------------------------------- line chart
def gen_line(rng, d):
    n = {1: 6, 2: 8, 3: 12}[d]
    m = {1: 1, 2: 2, 3: 3}[d]
    gap = {1: 15, 2: 6, 3: 3}[d]
    cols = rng.sample(["red", "blue", "green", "orange", "purple"], m)
    while True:
        series = [[rng.randint(10, 100) for _ in range(n)] for _ in range(m)]
        kind = rng.choice(["peak", "lowest"] if m == 1 else ["peak", "lowest", "final_highest"])
        t = rng.randrange(m)
        q = {"kind": kind}
        if kind in ("peak", "lowest"):
            s = sorted(series[t])
            if (s[-1] - s[-2] if kind == "peak" else s[1] - s[0]) < gap:
                continue
            q["color"] = cols[t]
            word = "highest" if kind == "peak" else "lowest"
            text = (f"The x-axis positions are numbered 1 to {n}. At which position does the "
                    f"{cols[t]} line reach its {word} value? Answer with a number only.")
            v = max(series[t]) if kind == "peak" else min(series[t])
            ans, atype = series[t].index(v) + 1, "int"
            opts = [str(i) for i in range(1, n + 1)]
        else:
            finals = sorted(s[-1] for s in series)
            if min(b - a for a, b in zip(finals, finals[1:])) < gap:
                continue
            text = ("Which line has the highest value at the last (right-most) position? "
                    "Answer with the line's colour only.")
            ans, atype, opts = cols[max(range(m), key=lambda i: series[i][-1])], "color", cols
        spec = {"series": series, "colors": cols, "n": n, "style": d}
        return spec, q, {"n": n, "colors": cols}, text, ans, atype, opts


def render_line(spec):
    img, d = canvas()
    n, left, right, base = spec["n"], 60, 440, 310
    xs = [round(left + i * (right - left) / (n - 1)) for i in range(n)]
    if spec["style"] == 1:
        for v in range(0, 101, 20):
            y = base - round(v * UNIT)
            d.line([left - 10, y, right + 10, y], fill=GRIDLINE)
    d.line([left - 10, base + 8, right + 10, base + 8], fill=AXIS)
    for i, x in enumerate(xs):
        txt(d, (x, base + 24), i + 1, 12)
    for vals, c in zip(spec["series"], spec["colors"]):
        pts = [(x, base - round(v * UNIT)) for x, v in zip(xs, vals)]
        d.line(pts, fill=PALETTE[c], width=3)
        for x, y in pts:
            d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=PALETTE[c])
    return img


# --------------------------------------------------------------- colour grid
def gen_grid(rng, d):
    size = {1: 4, 2: 6, 3: 8}[d]
    k = {1: 3, 2: 4, 3: 6}[d]
    cols = rng.sample(COLORS, k)
    while True:
        cells = [[rng.choice(cols) for _ in range(size)] for _ in range(size)]
        kind = rng.choice(["cell_color", "count_color"] if d == 1
                          else ["cell_color", "count_color", "row_most"])
        q = {"kind": kind}
        if kind == "cell_color":
            r, c = rng.randrange(size), rng.randrange(size)
            q["row"], q["col"] = r + 1, LETTERS[c]
            text = (f"What colour is the cell in column {LETTERS[c]}, row {r + 1}? "
                    "Answer with the colour only.")
            ans, atype, opts = cells[r][c], "color", cols
        elif kind == "count_color":
            c = rng.choice(cols)
            q["color"] = c
            text = f"How many cells in the grid are {c}? Answer with a number only."
            ans, atype = sum(row.count(c) for row in cells), "int"
            opts = [str(i) for i in range(size * size + 1)]
        else:
            c = rng.choice(cols)
            counts = sorted(row.count(c) for row in cells)
            if counts[-1] == counts[-2]:
                continue
            q["color"] = c
            text = (f"Which row contains the most {c} cells? "
                    "Answer with the row number only.")
            ans, atype = max(range(size), key=lambda i: cells[i].count(c)) + 1, "int"
            opts = [str(i) for i in range(1, size + 1)]
        return {"cells": cells, "size": size}, q, {"size": size, "colors": cols}, text, ans, atype, opts


def render_grid(spec):
    img, d = canvas()
    size = spec["size"]
    cell = 260 // size
    x0, y0 = 130, 60
    for c in range(size):
        txt(d, (x0 + c * cell + cell // 2 - 1, y0 - 16), LETTERS[c], 14)
    for r in range(size):
        txt(d, (x0 - 18, y0 + r * cell + cell // 2 - 1), r + 1, 14)
        for c in range(size):
            d.rectangle([x0 + c * cell, y0 + r * cell, x0 + (c + 1) * cell - 3, y0 + (r + 1) * cell - 3],
                        fill=PALETTE[spec["cells"][r][c]])
    return img


# -------------------------------------------------------------------- clock
def gen_clock(rng, d):
    hour = rng.randint(1, 12)
    minute = rng.randrange(0, 60, 5) if d == 1 else rng.randrange(60)
    text = ("What time does this clock show? The short red hand is the hour hand and the long "
            "blue hand is the minute hand. Answer in the form H:MM only.")
    ans = f"{hour}:{minute:02d}"
    opts = [f"{h}:{m:02d}" for h in range(1, 13) for m in range(0, 60, 5 if d == 1 else 1)]
    return {"hour": hour, "minute": minute, "style": d}, {"kind": "read_time"}, \
        {"center": list(CLOCK_C)}, text, ans, "time", opts


def render_clock(spec):
    img, d = canvas()
    cx, cy = CLOCK_C
    R = 150
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=AXIS, width=3)
    for h in range(12):
        a = math.radians(h * 30)
        d.line([cx + (R - 14) * math.sin(a), cy - (R - 14) * math.cos(a),
                cx + (R - 3) * math.sin(a), cy - (R - 3) * math.cos(a)], fill=AXIS, width=3)
        show = spec["style"] == 1 or (spec["style"] == 2 and h % 3 == 0)
        if show:
            txt(d, (cx + (R - 30) * math.sin(a), cy - (R - 30) * math.cos(a)), 12 if h == 0 else h, 15)
    ma = math.radians(spec["minute"] * 6)
    ha = math.radians((spec["hour"] % 12) * 30 + spec["minute"] * 0.5)
    d.line([cx, cy, cx + 70 * math.sin(ha), cy - 70 * math.cos(ha)], fill=PALETTE["red"], width=9)
    d.line([cx, cy, cx + 112 * math.sin(ma), cy - 112 * math.cos(ma)], fill=PALETTE["blue"], width=3)
    d.ellipse([cx - 7, cy - 7, cx + 7, cy + 7], fill=AXIS)
    return img


FAMILIES = {
    "bar_chart": (gen_bar, render_bar, "Bar chart reading"),
    "shape_count": (gen_count, render_objects, "Counting shapes"),
    "spatial": (gen_spatial, render_objects, "Spatial relations"),
    "pie_chart": (gen_pie, render_pie, "Pie chart shares"),
    "line_chart": (gen_line, render_line, "Line chart reading"),
    "color_grid": (gen_grid, render_grid, "Grid lookup"),
    "clock": (gen_clock, render_clock, "Analog clock reading"),
}


def make_task(seed, family, difficulty, idx, attempt=0):
    """Deterministic: the same five arguments always give the same task."""
    rng = random.Random(f"{seed}|{family}|{difficulty}|{idx}|{attempt}")
    spec, q, public, text, ans, atype, opts = FAMILIES[family][0](rng, difficulty)
    return {
        "id": f"{family}-d{difficulty}-{idx:03d}",
        "family": family, "difficulty": difficulty,
        "seed": seed, "index": idx, "attempt": attempt,
        "question": text, "answer": str(ans).lower(), "answer_type": atype,
        "options": [str(o) for o in opts],
        "q": q, "public": public, "spec": spec,
    }


def render(task):
    return FAMILIES[task["family"]][1](task["spec"])


def pixel_hash(img):
    return hashlib.sha256(img.tobytes()).hexdigest()
