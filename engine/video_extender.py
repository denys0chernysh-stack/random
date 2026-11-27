"""Helpers for clip continuation: usable-frame selection, transitions, clip planning."""
from __future__ import annotations

import math


def frames_for(seconds: float, fps: int) -> int:
    """LTX-Video needs 8k+1 frames."""
    return max(9, round((seconds * fps - 1) / 8) * 8 + 1)


def clip_count(duration_s: int, clip_s: int = 5) -> int:
    return max(1, math.ceil(duration_s / clip_s))


def is_black(img, threshold=10.0) -> bool:
    import numpy as np
    return float(np.asarray(img.convert("L")).mean()) < threshold


def last_usable_frame(frames):
    """Final frame that is not black/blank (scans back from the end). Returns (index, frame)."""
    for i in range(len(frames) - 1, max(-1, len(frames) - 25), -1):
        if not is_black(frames[i]):
            return i, frames[i]
    return len(frames) - 1, frames[-1]


def drop_duplicate_head(frames):
    """The first frame of an image-conditioned clip duplicates the conditioning frame."""
    return frames[1:] if len(frames) > 1 else frames


def blend_transition(prev_last, frames, n):
    """Ease the first n frames from the previous clip's last frame toward the new clip (smoother joins)."""
    if not n or prev_last is None or not frames:
        return frames
    from PIL import Image
    out = list(frames)
    prev = prev_last.convert("RGB")
    if prev.size != out[0].size:
        return frames
    for i in range(min(n, len(out))):
        a = (i + 1) / (n + 1)
        out[i] = Image.blend(prev, out[i].convert("RGB"), a)
    return out
