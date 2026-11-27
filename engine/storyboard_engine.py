"""Storyboard data model: scenes, reordering, duration balancing, (de)serialisation."""
from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field

STEP = 5


@dataclass
class Scene:
    prompt: str = ""
    seconds: int = 5
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    file: str = ""  # last rendered scene clip (reused unless the scene changes)


class Storyboard:
    def __init__(self):
        self.scenes: list[Scene] = []

    def add(self, prompt="", seconds=5):
        s = Scene(prompt, seconds)
        self.scenes.append(s)
        return s

    def remove(self, i):
        if 0 <= i < len(self.scenes):
            self.scenes.pop(i)

    def move(self, i, delta):
        j = i + delta
        if 0 <= i < len(self.scenes) and 0 <= j < len(self.scenes):
            self.scenes[i], self.scenes[j] = self.scenes[j], self.scenes[i]
            return j
        return i

    def edit(self, i, prompt=None, seconds=None):
        s = self.scenes[i]
        if (prompt is not None and prompt != s.prompt) or (seconds is not None and seconds != s.seconds):
            s.file = ""  # invalidate cached render
        if prompt is not None:
            s.prompt = prompt
        if seconds is not None:
            s.seconds = int(seconds)

    def total(self):
        return sum(s.seconds for s in self.scenes)

    def auto_balance(self, target: int):
        """Spread `target` seconds over the scenes in 5 s steps (min 5 s each)."""
        n = len(self.scenes)
        if n == 0:
            return
        if target < n * STEP:
            raise ValueError(f"{n} scenes need at least {n * STEP} seconds.")
        blocks = target // STEP
        base, extra = divmod(blocks, n)
        for k, s in enumerate(self.scenes):
            new = (base + (1 if k < extra else 0)) * STEP
            if new != s.seconds:
                s.seconds, s.file = new, ""

    def validate(self, target: int | None = None):
        errs = []
        if not self.scenes:
            errs.append("Add at least one scene.")
        for i, s in enumerate(self.scenes, 1):
            if not s.prompt.strip():
                errs.append(f"Scene {i} has no prompt.")
        if self.total() > 60 or self.total() < 5:
            errs.append(f"Total length must be 5-60 s (currently {self.total()} s).")
        if target is not None and self.total() != target:
            errs.append(f"Scene durations add up to {self.total()} s but the target is {target} s. Use Auto-balance.")
        return errs

    def to_dict(self):
        return {"scenes": [asdict(s) for s in self.scenes]}

    @classmethod
    def from_dict(cls, d):
        sb = cls()
        for s in d.get("scenes", []):
            sb.scenes.append(Scene(s.get("prompt", ""), int(s.get("seconds", 5)), s.get("id") or uuid.uuid4().hex[:10], s.get("file", "")))
        return sb
