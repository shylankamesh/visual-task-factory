"""Visual Task Factory command line.

  python -m vtf all --seed 7 --per-cell 12 --out out
  python -m vtf generate | validate | evaluate | report   (same options)
"""
import argparse
import hashlib
import io
import json
import os
import random
import time
from collections import Counter

import PIL

from . import models as M
from .core import FAMILIES, make_task, render, pixel_hash
from .verify import pixel_answer
from .report import write_report

DIFFS = (1, 2, 3)


def png_bytes(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def build_dataset(seed, per_cell, start=0):
    """Yield accepted (task, image) pairs plus a list of quarantined attempts."""
    accepted, quarantine, seen = [], [], set()
    for fam in FAMILIES:
        for d in DIFFS:
            for idx in range(start, start + per_cell):
                for attempt in range(40):
                    task = make_task(seed, fam, d, idx, attempt)
                    img = render(task)
                    try:
                        pix = pixel_answer(task, img)
                    except Exception as e:  # unreadable render
                        pix = f"error: {e}"
                    ph = pixel_hash(img)
                    if pix != task["answer"]:
                        quarantine.append({"id": task["id"], "attempt": attempt, "reason": "dual-path disagreement",
                                           "key_from_scene": task["answer"], "key_from_pixels": pix})
                        continue
                    if ph in seen:
                        quarantine.append({"id": task["id"], "attempt": attempt, "reason": "duplicate image"})
                        continue
                    seen.add(ph)
                    task["pixel_sha256"] = ph
                    accepted.append((task, img))
                    break
                else:
                    raise RuntimeError(f"could not build {fam} d{d} #{idx}")
    return accepted, quarantine


def load(out):
    with open(os.path.join(out, "tasks.jsonl"), encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def dump(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, sort_keys=True)


def cmd_generate(a):
    os.makedirs(os.path.join(a.out, "images"), exist_ok=True)
    t0 = time.time()
    accepted, quarantine = build_dataset(a.seed, a.per_cell)
    files = {}
    with open(os.path.join(a.out, "tasks.jsonl"), "w", encoding="utf-8") as f:
        for task, img in accepted:
            data = png_bytes(img)
            with open(os.path.join(a.out, "images", task["id"] + ".png"), "wb") as g:
                g.write(data)
            files[task["id"]] = {"png_sha256": hashlib.sha256(data).hexdigest(),
                                 "pixel_sha256": task["pixel_sha256"]}
            f.write(json.dumps(task, sort_keys=True) + "\n")
    with open(os.path.join(a.out, "quarantine.jsonl"), "w", encoding="utf-8") as f:
        for qd in quarantine:
            f.write(json.dumps(qd, sort_keys=True) + "\n")
    digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    dump(os.path.join(a.out, "manifest.json"),
         {"seed": a.seed, "per_cell": a.per_cell, "tasks": len(accepted), "quarantined": len(quarantine),
          "pillow": PIL.__version__, "dataset_sha256": digest, "files": files})
    print(f"generated {len(accepted)} tasks ({len(quarantine)} attempts quarantined) "
          f"in {time.time() - t0:.1f}s  dataset_sha256={digest[:16]}")


def cmd_validate(a):
    tasks = load(a.out)
    with open(os.path.join(a.out, "manifest.json"), encoding="utf-8") as f:
        man = json.load(f)
    v = {}

    # 1. Repeatability: rebuild from the seed and compare to what is on disk.
    again, _ = build_dataset(man["seed"], man["per_cell"])
    same_png = same_px = same_task = 0
    for (task, img), old in zip(again, tasks):
        with open(os.path.join(a.out, "images", old["id"] + ".png"), "rb") as f:
            same_png += f.read() == png_bytes(img)
        same_px += task["pixel_sha256"] == old["pixel_sha256"]
        same_task += json.dumps(task, sort_keys=True) == json.dumps(old, sort_keys=True)
    v["repeatability"] = {"tasks": len(tasks), "identical_png_files": same_png,
                          "identical_pixels": same_px, "identical_task_records": same_task}

    # 2. Variation: uniqueness inside the set, and overlap with a different seed.
    other, _ = build_dataset(man["seed"] + 1, man["per_cell"])
    mine = {t["pixel_sha256"] for t in tasks}
    overlap = Counter(t["family"] for t, _ in other if t["pixel_sha256"] in mine)
    v["variation"] = {"unique_images": len(mine), "tasks": len(tasks),
                      "shared_with_seed_plus_1": sum(overlap.values()),
                      "shared_by_family": dict(overlap),
                      "question_kinds": len({(t["family"], t["q"]["kind"]) for t in tasks}),
                      "distinct_answers": len({t["answer"] for t in tasks})}
    yn = Counter(t["answer"] for t in tasks if t["answer_type"] == "yesno")
    v["variation"]["yes_no_balance"] = dict(yn)

    # 3. Dual-path agreement at scale, on tasks that were never hand-checked.
    t0 = time.time()
    acc, quar = build_dataset(man["seed"] + 1000, a.stress)
    dis = [qd for qd in quar if qd["reason"] == "dual-path disagreement"]
    v["dual_path_stress"] = {"attempts": len(acc) + len(dis), "agree": len(acc), "disagree": len(dis),
                             "disagree_by_family": dict(Counter(qd["id"].split("-d")[0] for qd in dis)),
                             "seconds": round(time.time() - t0, 1)}

    # 4. Fault injection: corrupt every answer key and see if the pixel check notices.
    caught = 0
    for task in tasks:
        wrong = [o.lower() for o in task["options"] if o.lower() != task["answer"]]
        bad = dict(task, answer=random.Random("fault|" + task["id"]).choice(wrong))
        caught += pixel_answer(bad, render(bad)) != bad["answer"]
    v["fault_injection"] = {"corrupted_keys": len(tasks), "caught": caught}

    # 5. Scorer self-test.
    n, bad = M.scorer_selftest()
    v["scorer_selftest"] = {"cases": n, "failed": len(bad), "failures": bad}

    dump(os.path.join(a.out, "validation.json"), v)
    print(json.dumps(v, indent=1))


def cmd_evaluate(a):
    tasks = load(a.out)
    rows = []
    for name in a.models.split(","):
        model = M.build(name, tasks)
        ok = 0
        for t in tasks:
            reply = model.answer(t, os.path.join(a.out, "images", t["id"] + ".png"))
            good = M.is_correct(reply, t)
            ok += good
            rows.append({"model": name, "id": t["id"], "reply": reply, "correct": bool(good)})
        print(f"{name:28s} {ok}/{len(tasks)} = {100.0 * ok / len(tasks):.1f}%")
        if isinstance(model, M.GeminiModel):
            print(f"  API failures: {model.failed_calls}; usage: {model.input_tokens} input tokens, "
                  f"{model.output_tokens} output tokens including reasoning")
    with open(os.path.join(a.out, "results.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")


def cmd_report(a):
    print("wrote", write_report(a.out))


def main():
    p = argparse.ArgumentParser(prog="vtf", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["generate", "validate", "evaluate", "report", "all"])
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--per-cell", type=int, default=12, help="tasks per family per difficulty level")
    p.add_argument("--stress", type=int, default=40, help="extra tasks per cell for the dual-path stress test")
    p.add_argument("--out", default="out")
    p.add_argument("--models", default="oracle,blind,random,lowvision4,lowvision8")
    a = p.parse_args()
    steps = {"generate": cmd_generate, "validate": cmd_validate, "evaluate": cmd_evaluate, "report": cmd_report}
    for name in (steps if a.command == "all" else [a.command]):
        steps[name](a)


if __name__ == "__main__":
    main()
