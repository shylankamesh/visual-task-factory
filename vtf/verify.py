"""Independent answer path: recompute every answer from the rendered pixels.

This module never sees task["spec"] or task["answer"]. It receives only the
image, the question parameters (task["q"]) and public conventions
(task["public"], e.g. the label alphabet). If its answer differs from the
answer key derived from the scene description, the task is quarantined.
"""
import math

from .core import PALETTE, W, H

RGB2NAME = {v: k for k, v in PALETTE.items()}


def color_map(img):
    """Flat list: palette colour name per pixel, or None."""
    raw = img.tobytes()
    out = [None] * (W * H)
    get = RGB2NAME.get
    for i in range(W * H):
        j = 3 * i
        r = raw[j]
        g = raw[j + 1]
        b = raw[j + 2]
        if r == g == b:
            continue
        out[i] = get((r, g, b))
    return out


def components(cmap, min_area=20):
    """4-connected same-colour blobs with bounding box and shape class."""
    seen = bytearray(W * H)
    comps = []
    for i in range(W * H):
        name = cmap[i]
        if name is None or seen[i]:
            continue
        stack = [i]
        seen[i] = 1
        area = 0
        x0 = x1 = i % W
        y0 = y1 = i // W
        while stack:
            p = stack.pop()
            area += 1
            x, y = p % W, p // W
            if x < x0: x0 = x
            if x > x1: x1 = x
            if y < y0: y0 = y
            if y > y1: y1 = y
            if x > 0 and not seen[p - 1] and cmap[p - 1] == name:
                seen[p - 1] = 1; stack.append(p - 1)
            if x < W - 1 and not seen[p + 1] and cmap[p + 1] == name:
                seen[p + 1] = 1; stack.append(p + 1)
            if y > 0 and not seen[p - W] and cmap[p - W] == name:
                seen[p - W] = 1; stack.append(p - W)
            if y < H - 1 and not seen[p + W] and cmap[p + W] == name:
                seen[p + W] = 1; stack.append(p + W)
        if area < min_area:
            continue
        fill = area / float((x1 - x0 + 1) * (y1 - y0 + 1))
        shape = "square" if fill > 0.9 else "circle" if fill > 0.65 else "triangle"
        comps.append({"color": name, "shape": shape, "area": area,
                      "x0": x0, "y0": y0, "cx": (x0 + x1) / 2.0, "cy": (y0 + y1) / 2.0})
    return comps


def pixels_of(cmap, name):
    return [(i % W, i // W) for i in range(W * H) if cmap[i] == name]


def v_bar(cmap, q, public):
    heights = [0] * W
    for i in range(W * H):
        if cmap[i] == "blue":
            heights[i % W] += 1
    bars, run = [], []
    for x in range(W):
        if heights[x]:
            run.append(heights[x])
        elif run:
            bars.append(max(run)); run = []
    labels = public["labels"]
    if len(bars) != len(labels):
        raise ValueError("bar count mismatch")
    if q["kind"] == "tallest":
        return labels[bars.index(max(bars))]
    if q["kind"] == "shortest":
        return labels[bars.index(min(bars))]
    t = bars[labels.index(q["target"])]
    return sum(b > t for b in bars)


def v_count(cmap, q, public):
    return sum(("color" not in q or c["color"] == q["color"]) and
               ("shape" not in q or c["shape"] == q["shape"]) for c in components(cmap))


def v_spatial(cmap, q, public):
    comps = components(cmap)
    find = lambda cs: next(c for c in comps if [c["color"], c["shape"]] == cs)
    a = find(q["a"])
    if q["kind"] == "left_of":
        return "yes" if a["cx"] < find(q["b"])["cx"] else "no"
    if q["kind"] == "above":
        return "yes" if a["cy"] < find(q["b"])["cy"] else "no"
    best = min((c for c in comps if c is not a),
               key=lambda c: math.hypot(c["cx"] - a["cx"], c["cy"] - a["cy"]))
    return f"{best['color']} {best['shape']}"


def v_pie(cmap, q, public):
    area = {c: 0 for c in public["colors"]}
    for name in cmap:
        if name in area:
            area[name] += 1
    if q["kind"] == "largest":
        return max(area, key=area.get)
    if q["kind"] == "smallest":
        return min(area, key=area.get)
    return "yes" if area[q["a"]] > area[q["b"]] else "no"


def v_line(cmap, q, public):
    n = public["n"]
    if q["kind"] == "final_highest":
        xmax = max(i % W for i in range(W * H) if cmap[i] in public["colors"])
        mean_y = {}
        for c in public["colors"]:
            ys = [y for x, y in pixels_of(cmap, c) if x >= xmax - 3]
            mean_y[c] = sum(ys) / len(ys)
        return min(mean_y, key=mean_y.get)
    pts = pixels_of(cmap, q["color"])
    xs = [p[0] for p in pts]
    lo, hi = min(xs) + 5, max(xs) - 5
    ys = [p[1] for p in pts]
    edge = min(ys) if q["kind"] == "peak" else max(ys)
    row = [x for x, y in pts if y == edge]
    x = sum(row) / len(row)
    return int(round((x - lo) / float(hi - lo) * (n - 1))) + 1


def v_grid(cmap, q, public):
    comps = components(cmap)
    cols = sorted({c["x0"] for c in comps})
    rows = sorted({c["y0"] for c in comps})
    size = public["size"]
    if len(cols) != size or len(rows) != size or len(comps) != size * size:
        raise ValueError("grid structure mismatch")
    if q["kind"] == "cell_color":
        cx = cols["ABCDEFGHIJKL".index(q["col"])]
        cy = rows[q["row"] - 1]
        return next(c["color"] for c in comps if c["x0"] == cx and c["y0"] == cy)
    if q["kind"] == "count_color":
        return sum(c["color"] == q["color"] for c in comps)
    per_row = [sum(c["color"] == q["color"] and c["y0"] == y for c in comps) for y in rows]
    if sorted(per_row)[-1] == sorted(per_row)[-2]:
        raise ValueError("ambiguous row")
    return per_row.index(max(per_row)) + 1


def v_clock(cmap, q, public):
    cx, cy = public["center"]

    def angle(name):
        sx = sy = k = 0
        for x, y in pixels_of(cmap, name):
            if (x - cx) ** 2 + (y - cy) ** 2 > 22 ** 2:
                sx += x - cx; sy += y - cy; k += 1
        if not k:
            raise ValueError("hand not found")
        return math.degrees(math.atan2(sx, -sy)) % 360

    minute = int(round(angle("blue") / 6.0)) % 60
    hour = int(round((angle("red") - minute * 0.5) / 30.0)) % 12
    return f"{hour or 12}:{minute:02d}"


VERIFIERS = {"bar_chart": v_bar, "shape_count": v_count, "spatial": v_spatial, "pie_chart": v_pie,
             "line_chart": v_line, "color_grid": v_grid, "clock": v_clock}


def pixel_answer(task, img):
    """Answer the task's question from pixels alone. Raises if the image is unreadable."""
    return str(VERIFIERS[task["family"]](color_map(img), task["q"], task["public"])).lower()
