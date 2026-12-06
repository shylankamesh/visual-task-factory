"""Self-contained HTML report: accuracy map per model, validation evidence, sample and failure galleries."""
import base64
import html
import json
import os
from collections import defaultdict

from .core import FAMILIES
from .models import GEMINI_API_ERROR

LEVEL = {1: "Easy", 2: "Medium", 3: "Hard"}
MODEL_NOTE = {
    "oracle": "Reads the answer key. Must be 100%: proves the scorer and harness are wired correctly.",
    "blind": "Never sees the image; gives the most common key for each question type. "
             "Ceiling for any solver that ignores the picture.",
    "random": "Uniform guess over the valid options. Chance floor.",
}

CSS = """
:root{--ink:#16181d;--ink2:#555b66;--line:#e3e5ea;--bg:#fff;--panel:#f6f7f9}
*{box-sizing:border-box}body{font:15px/1.5 system-ui,Segoe UI,Arial,sans-serif;color:var(--ink);
background:var(--bg);margin:0;padding:32px 20px}main{max-width:1060px;margin:0 auto}
h1{font-size:28px;margin:0 0 4px}h2{font-size:19px;margin:40px 0 6px}h3{font-size:15px;margin:22px 0 4px}
p{margin:6px 0;max-width:78ch}.sub{color:var(--ink2)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:18px 0}
.tile{background:var(--panel);border-radius:10px;padding:14px 16px}.tile b{display:block;font-size:26px}
.tile span{color:var(--ink2);font-size:13px}
table{border-collapse:separate;border-spacing:2px;margin:8px 0}th,td{padding:7px 12px;text-align:left;font-size:14px}
th{color:var(--ink2);font-weight:600}td.c{text-align:center;min-width:86px;border-radius:4px;font-variant-numeric:tabular-nums}
td.t{font-weight:600}table.ev td{border-bottom:1px solid var(--line);vertical-align:top}
.gal{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:14px}
.card{border:1px solid var(--line);border-radius:10px;padding:10px;font-size:13px}
.card img{width:100%;border-radius:6px;border:1px solid var(--line)}.card .q{margin:6px 0 2px}
.key{color:var(--ink2)}.tag{display:inline-block;background:var(--panel);border-radius:20px;padding:1px 9px;font-size:12px;color:var(--ink2)}
.scale{display:flex;align-items:center;gap:8px;font-size:12px;color:var(--ink2);margin:4px 0 14px}
.scale i{display:block;width:180px;height:10px;border-radius:5px;background:linear-gradient(90deg,hsl(214 70% 96%),hsl(214 70% 30%))}
"""


def cell(acc, n, good, show_count=False):
    light = 96 - 66 * acc
    ink = "#16181d" if light > 58 else "#fff"
    label = f"{good}/{n}" if show_count else f"{100 * acc:.0f}%"
    return (f'<td class="c" style="background:hsl(214 70% {light:.0f}%);color:{ink}" '
            f'title="{good} of {n} correct">{label}</td>')


def img_tag(out, tid):
    with open(os.path.join(out, "images", tid + ".png"), "rb") as f:
        return '<img alt="task image" src="data:image/png;base64,%s">' % base64.b64encode(f.read()).decode()


def card(out, t, extra=""):
    return (f'<div class="card">{img_tag(out, t["id"])}<div><span class="tag">{FAMILIES[t["family"]][2]} · '
            f'{LEVEL[t["difficulty"]]}</span></div><div class="q">{html.escape(t["question"])}</div>'
            f'<div class="key">Verified answer: <b>{html.escape(t["answer"])}</b></div>{extra}</div>')


def write_report(out):
    rd = lambda name: open(os.path.join(out, name), encoding="utf-8")
    tasks = [json.loads(x) for x in rd("tasks.jsonl")]
    by_id = {t["id"]: t for t in tasks}
    man = json.load(rd("manifest.json"))
    val = json.load(rd("validation.json")) if os.path.exists(os.path.join(out, "validation.json")) else {}
    res = [json.loads(x) for x in rd("results.jsonl")] if os.path.exists(os.path.join(out, "results.jsonl")) else []
    quar = [json.loads(x) for x in rd("quarantine.jsonl")]
    models = list(dict.fromkeys(r["model"] for r in res))

    h = [f"<!doctype html><meta charset=utf-8><title>Visual Task Factory report</title><style>{CSS}</style><main>",
         "<h1>Visual Task Factory</h1>",
         '<p class="sub">Synthetic visual tasks with answers verified two independent ways, '
         "and a map of where a vision model succeeds or struggles.</p>"]
    dp = val.get("dual_path_stress", {})
    rep = val.get("repeatability", {})
    h.append('<div class="tiles">'
             f'<div class="tile"><b>{len(tasks)}</b><span>verified tasks in this set</span></div>'
             f'<div class="tile"><b>{len(FAMILIES)} × 3</b><span>task families × difficulty levels</span></div>'
             f'<div class="tile"><b>{dp.get("agree", "–")}/{dp.get("attempts", "–")}</b>'
             "<span>stress-test tasks where both answer paths agree</span></div>"
             f'<div class="tile"><b>{rep.get("identical_png_files", "–")}/{rep.get("tasks", "–")}</b>'
             "<span>image files byte-identical when rebuilt from the seed</span></div></div>")

    # ---- accuracy maps
    h.append("<h2>Where each solver succeeds and struggles</h2>"
             "<p>Share of tasks answered correctly, by task family and difficulty. "
             "Gemini cells show exact counts. Hover any cell to see how many answers were correct.</p>"
             '<div class="scale">0% <i></i> 100%</div>')
    for m in models:
        agg = defaultdict(lambda: [0, 0])
        gemini = m.startswith("gemini:")
        api_failures = 0
        for r in res:
            if r["model"] == m:
                api_failures += gemini and r["reply"] == GEMINI_API_ERROR
                t = by_id[r["id"]]
                for k in ((t["family"], t["difficulty"]), (t["family"], 0), ("all", t["difficulty"]), ("all", 0)):
                    agg[k][0] += r["correct"]
                    agg[k][1] += 1
        note = MODEL_NOTE.get(m) or (
            "SIMULATED resolution stress test, not an AI model: the pixel reader run on an image down-sampled "
            f"{m[len('lowvision'):]}×. Shows which task families depend on fine detail "
            "(grid cells are separated by 2-pixel gaps, so the grid collapses first)."
            if m.startswith("lowvision") else "Real vision model, queried through its API.")
        g, n = agg[("all", 0)]
        overall = f"{g}/{n} correct" if gemini else f"{100 * g / n:.1f}%"
        if gemini:
            note = f"Real vision model, queried through Vertex AI. Failed API calls: {api_failures}."
        h.append(f"<h3>{html.escape(m)} — {overall} overall</h3><p class=sub>{note}</p>"
                 "<table><tr><th>Task family</th><th>Easy</th><th>Medium</th><th>Hard</th><th>All</th></tr>")
        for fam in list(FAMILIES) + ["all"]:
            name = "All families" if fam == "all" else FAMILIES[fam][2]
            h.append(f'<tr><td class="t">{name}</td>' +
                     "".join(cell(agg[(fam, d)][0] / max(1, agg[(fam, d)][1]), agg[(fam, d)][1],
                                  agg[(fam, d)][0], show_count=gemini)
                             for d in (1, 2, 3, 0)) + "</tr>")
        h.append("</table>")
    if not any(m.startswith(("anthropic:", "gemini:")) for m in models):
        h.append('<p class="sub">No real vision model was run for this report (no API credentials on the build '
                 "machine). Run <code>python -m vtf evaluate --models anthropic:claude-opus-5-5</code> then "
                 "<code>python -m vtf report</code> to add one.</p>")

    # ---- validation evidence
    if val:
        var, fi, sc = val["variation"], val["fault_injection"], val["scorer_selftest"]
        rows = [
            ("Two independent answer paths",
             f"Each key is computed from the scene description and again from the rendered pixels. On "
             f"{dp['attempts']} fresh stress-test tasks the two agreed on {dp['agree']}; the {dp['disagree']} "
             f"disagreements were quarantined automatically ({json.dumps(dp['disagree_by_family'])})."),
            ("Quarantine in the shipped set",
             f"{len(quar)} generation attempts were rejected and regenerated "
             f"({sum(x['reason'] == 'dual-path disagreement' for x in quar)} disagreements, "
             f"{sum(x['reason'] == 'duplicate image' for x in quar)} duplicate images). "
             "Every shipped task passed both paths."),
            ("Fault injection",
             f"All {fi['corrupted_keys']} answer keys were deliberately corrupted; "
             f"the pixel check caught {fi['caught']}."),
            ("Repeatability",
             f"Rebuilt from seed {man['seed']}: {rep['identical_png_files']}/{rep['tasks']} PNG files byte-identical, "
             f"{rep['identical_pixels']}/{rep['tasks']} pixel hashes identical, "
             f"{rep['identical_task_records']}/{rep['tasks']} task records identical. "
             f"Dataset hash <code>{man['dataset_sha256'][:24]}…</code>"),
            ("Variation",
             f"{var['unique_images']}/{var['tasks']} images unique; {var['question_kinds']} question kinds; "
             f"{var['distinct_answers']} distinct answers; yes/no keys {json.dumps(var['yes_no_balance'])}. "
             f"A different seed shares {var['shared_with_seed_plus_1']} images with this set."),
            ("Scorer self-test",
             f"{sc['cases'] - sc['failed']}/{sc['cases']} grading cases pass (verbose replies accepted, "
             "hedged or wrong replies rejected)."),
        ]
        h.append("<h2>Validation evidence</h2><table class=ev>" +
                 "".join(f"<tr><td class=t>{a}</td><td>{b}</td></tr>" for a, b in rows) + "</table>")

    # ---- samples
    h.append("<h2>Sample tasks</h2><p>One per family and difficulty level.</p><div class=gal>")
    shown = set()
    for t in tasks:
        k = (t["family"], t["difficulty"])
        if k not in shown:
            shown.add(k)
            h.append(card(out, t))
    h.append("</div>")

    # ---- failures
    for m in models:
        if m in MODEL_NOTE:
            continue
        fails, per = [], defaultdict(int)
        for r in res:
            t = by_id[r["id"]]
            if r["model"] == m and not r["correct"] and per[t["family"]] < 2:
                per[t["family"]] += 1
                fails.append((t, r))
        if fails:
            h.append(f"<h2>Failure gallery — {html.escape(m)}</h2><div class=gal>")
            for t, r in fails:
                h.append(card(out, t, f'<div>Solver said: <b>{html.escape(r["reply"][:80])}</b></div>'))
            h.append("</div>")
    h.append("</main>")
    path = os.path.join(out, "report.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(h))
    return path
