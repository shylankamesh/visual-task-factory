"""Models under test, and the scorer that grades free-text replies.

Built-in reference solvers need no API key:
  oracle      reads the answer key          -> must score 100% (harness sanity check)
  blind       never looks at the image      -> shows tasks cannot be guessed from the question
  random      uniform guess over options    -> chance floor
  lowvisionK  SIMULATED degraded perception: the pixel reader run on an image
              down-sampled K times. Not an AI model; it shows that the
              difficulty dials actually make tasks harder to see.
Real model:
  anthropic:<model-id>   e.g. anthropic:claude-opus-5-5  (needs the `anthropic` package and credentials)

To test another model, add a class with `answer(task, image_path) -> str` and register it in build().
"""
import base64
import random
import re
from collections import Counter

from PIL import Image

from .core import COLORS, SHAPES, W, H
from .verify import pixel_answer

PROMPT_SUFFIX = "\nRespond with only the answer."


class Oracle:
    def answer(self, task, path):
        return task["answer"]


class Blind:
    """Most common key per question type. An upper bound for any solver that ignores the image."""

    def __init__(self, tasks):
        c = {}
        for t in tasks:
            c.setdefault((t["family"], t["q"]["kind"]), Counter())[t["answer"]] += 1
        self.best = {k: v.most_common(1)[0][0] for k, v in c.items()}

    def answer(self, task, path):
        return self.best[(task["family"], task["q"]["kind"])]


class Random:
    def answer(self, task, path):
        return random.Random("guess|" + task["id"]).choice(task["options"])


class LowVision:
    def __init__(self, k):
        self.k = k

    def answer(self, task, path):
        img = Image.open(path).convert("RGB")
        small = img.resize((W // self.k, H // self.k), Image.NEAREST)
        try:
            return pixel_answer(task, small.resize((W, H), Image.NEAREST))
        except Exception:
            return "unknown"


class AnthropicModel:
    def __init__(self, model):
        import anthropic
        self.anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.model = model

    def answer(self, task, path):
        with open(path, "rb") as f:
            data = base64.standard_b64encode(f.read()).decode("ascii")
        a = self.anthropic
        try:
            msg = self.client.messages.create(
                model=self.model,
                max_tokens=4000,
                messages=[{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}},
                    {"type": "text", "text": task["question"] + PROMPT_SUFFIX},
                ]}],
            )
        except a.RateLimitError:
            raise
        except a.APIStatusError as e:
            return f"[api error {e.status_code}]"
        except a.APIConnectionError:
            return "[connection error]"
        if msg.stop_reason == "refusal":
            return "[refused]"
        return " ".join(b.text for b in msg.content if b.type == "text").strip()


def build(name, tasks):
    if name == "oracle":
        return Oracle()
    if name == "blind":
        return Blind(tasks)
    if name == "random":
        return Random()
    if name.startswith("lowvision"):
        return LowVision(int(name[len("lowvision"):]))
    if name.startswith("anthropic:"):
        return AnthropicModel(name.split(":", 1)[1])
    raise SystemExit(f"unknown model '{name}'")


# ------------------------------------------------------------------ scoring
WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty".split())}


def _int(text):
    m = re.search(r"-?\d+", text)
    if m:
        return int(m.group())
    for w in re.findall(r"[a-z]+", text.lower()):
        if w in WORDS:
            return WORDS[w]
    return None


def is_correct(reply, task):
    """Grade a free-text reply against the key. Tolerates phrasing, rejects hedged lists."""
    reply = (reply or "").strip()
    low = reply.lower().replace("gray", "grey")
    key, kind = task["answer"], task["answer_type"]
    if kind == "int":
        return _int(low) == int(key)
    if kind == "yesno":
        m = re.search(r"\b(yes|no)\b", low)
        return bool(m) and m.group(1) == key
    if kind == "time":
        m = re.search(r"\b(\d{1,2})[:.](\d{2})\b", low)
        return bool(m) and f"{int(m.group(1))}:{m.group(2)}" == key
    if kind == "label":
        if re.fullmatch(r"\W*[A-La-l]\W*", reply):
            return re.sub(r"\W", "", low) == key
        found = re.findall(r"\b[A-L]\b", re.sub(r"\b[Aa] (?=[a-z])", "", reply))
        return len(set(found)) == 1 and found[0].lower() == key
    said_colors = {c for c in COLORS if re.search(rf"\b{c}\b", low)}
    if kind == "color":
        return said_colors == {key}
    if kind == "object":
        c, s = key.split()
        said_shapes = {x for x in SHAPES if re.search(rf"\b{x}s?\b", low)}
        return said_colors == {c} and said_shapes == {s}
    return False


SCORER_CASES = [  # (reply, key, type, expected)
    ("7", "7", "int", True), ("There are seven shapes.", "7", "int", True), ("8", "7", "int", False),
    ("Yes.", "yes", "yesno", True), ("No, it is not.", "yes", "yesno", False),
    ("The time is 7:35.", "7:35", "time", True), ("07:35", "7:35", "time", True),
    ("7:30", "7:35", "time", False),
    ("C", "c", "label", True), ("c", "c", "label", True), ("d.", "c", "label", False), ("Bar C", "c", "label", True), ("**C**", "c", "label", True),
    ("Either B or C", "c", "label", False), ("D", "c", "label", False),
    ("Red", "red", "color", True), ("The red slice.", "red", "color", True),
    ("red or blue", "red", "color", False), ("blue", "red", "color", False),
    ("Green triangle", "green triangle", "object", True),
    ("the green triangle.", "green triangle", "object", True),
    ("green square", "green triangle", "object", False),
    ("", "3", "int", False), ("unknown", "yes", "yesno", False),
]


def scorer_selftest():
    bad = [c for c in SCORER_CASES
           if is_correct(c[0], {"answer": c[1], "answer_type": c[2]}) != c[3]]
    return len(SCORER_CASES), bad
