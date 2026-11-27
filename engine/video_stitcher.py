"""FFmpeg / ImageIO helpers: write clips, stitch, probe, extract frames."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .errors import Cancelled, FFmpegError
from .logger import get_logger

log = get_logger("stitcher")
_custom = ""
INSTALL_HELP = ("FFmpeg was not found. Install it with `winget install Gyan.FFmpeg` and restart Rain AI, set its path in "
                "Settings > Video, or `pip install imageio-ffmpeg` for a bundled copy.")


def configure(path: str):
    global _custom
    _custom = path or ""


def find_ffmpeg():
    if _custom and Path(_custom).exists():
        return _custom
    p = shutil.which("ffmpeg")
    if p:
        return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def ffmpeg_or_raise() -> str:
    p = find_ffmpeg()
    if not p:
        raise FFmpegError(INSTALL_HELP)
    os.environ["IMAGEIO_FFMPEG_EXE"] = p
    return p


def _flags():
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def write_frames(frames, path, fps, crf=18, preset="medium"):
    """Encode PIL frames to H.264 MP4 using ImageIO + FFmpeg."""
    ffmpeg_or_raise()
    import imageio.v2 as imageio
    import numpy as np
    w = imageio.get_writer(str(path), format="FFMPEG", mode="I", fps=fps, codec="libx264", pixelformat="yuv420p",
                           macro_block_size=1, ffmpeg_params=["-crf", str(crf), "-preset", preset])
    try:
        for f in frames:
            w.append_data(np.asarray(f.convert("RGB")) if hasattr(f, "convert") else np.asarray(f))
    finally:
        w.close()
    return Path(path)


def _run(args, total_seconds=None, progress=None, cancel=None):
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, creationflags=_flags())
    tail = []
    try:
        for line in proc.stdout:
            line = line.strip()
            if cancel is not None and cancel.is_set():
                proc.kill()
                raise Cancelled()
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    secs = int(line.split("=")[1]) / 1_000_000
                    if progress and total_seconds:
                        progress(min(1.0, secs / total_seconds))
                except ValueError:
                    pass
            elif "=" not in line or line.startswith(("Error", "[")):
                tail.append(line)
                tail = tail[-12:]
        proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
    if proc.returncode != 0:
        raise FFmpegError("FFmpeg failed:\n" + "\n".join(tail))


def stitch(inputs, out, fps, width, height, crf=18, preset="medium", total_seconds=None, progress=None, cancel=None):
    """Concatenate clips with identical size/fps/pixel format (re-encoded, H.264 when available)."""
    ff = ffmpeg_or_raise()
    inputs = [str(i) for i in inputs]
    if not inputs:
        raise FFmpegError("There are no clips to stitch.")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".part.mp4")
    n = len(inputs)
    parts = [f"[{k}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
             f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps},setsar=1,format=yuv420p[v{k}]" for k in range(n)]
    graph = ";".join(parts + ["".join(f"[v{k}]" for k in range(n)) + f"concat=n={n}:v=1:a=0[outv]"])
    base = [ff, "-y", "-hide_banner", "-loglevel", "error", "-nostats", "-progress", "pipe:1"]
    for i in inputs:
        base += ["-i", i]
    base += ["-filter_complex", graph, "-map", "[outv]"]
    last = None
    for codec in (["-c:v", "libx264", "-crf", str(crf), "-preset", preset, "-pix_fmt", "yuv420p", "-movflags", "+faststart"],
                  ["-c:v", "mpeg4", "-q:v", "3", "-pix_fmt", "yuv420p"]):
        try:
            _run(base + codec + [str(tmp)], total_seconds, progress, cancel)
            os.replace(tmp, out)
            return out
        except FFmpegError as exc:
            last = exc
            log.warning("encode attempt failed: %s", exc)
    tmp.unlink(missing_ok=True)
    raise last


def probe(path):
    ffmpeg_or_raise()
    import imageio.v2 as imageio
    r = imageio.get_reader(str(path), format="FFMPEG")
    try:
        m = r.get_meta_data()
    finally:
        r.close()
    return {"fps": m.get("fps"), "size": m.get("size"), "duration": m.get("duration")}


def tail_frames(path, seconds=2):
    """Return the last `seconds` of a video as PIL frames (for choosing a continuation frame)."""
    ff = ffmpeg_or_raise()
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        _run([ff, "-y", "-hide_banner", "-loglevel", "error", "-sseof", f"-{seconds}", "-i", str(path),
              "-vsync", "0", os.path.join(td, "f_%05d.png")])
        files = sorted(Path(td).glob("f_*.png"))
        frames = []
        for f in files:
            with Image.open(f) as im:
                frames.append(im.convert("RGB").copy())
        return frames
