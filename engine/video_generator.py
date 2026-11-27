"""Video generation: Continuous Extend, Image-to-Video, Extend Existing Video, Independent Clips, Storyboard."""
from __future__ import annotations

import inspect
import shutil
import time
from pathlib import Path

from . import memory_manager as mem
from . import video_extender as ext
from . import video_stitcher as vs
from .errors import Cancelled, GenerationError, ModelError
from .logger import get_logger

log = get_logger("generator")
CLIP_SECONDS = 5
DEFAULT_NEGATIVE = "worst quality, inconsistent motion, blurry, jittery, distorted, watermark, text"


def friendly_oom():
    return ("The GPU ran out of memory. Try a lower resolution, fewer steps, or the 4-6 GB hardware profile in "
            "Hardware Settings. Clips that finished were kept.")


class VideoGenerator:
    def __init__(self, models, hw_cfg, settings):
        self.models, self.cfg, self.settings = models, dict(hw_cfg), settings
        self.progress = lambda d: None
        self.cancel = None
        self.clip_times = []
        self.done = 0
        self.total = 1

    # ------------------------------------------------------------ helpers
    def _check(self):
        if self.cancel is not None and self.cancel.is_set():
            raise Cancelled()

    def _eta(self, frac_of_current=0.0):
        if not self.clip_times:
            return None
        avg = sum(self.clip_times) / len(self.clip_times)
        return max(0, avg * (self.total - self.done - frac_of_current))

    def _emit(self, stage, step_frac=0.0, message=None, **extra):
        pct = (self.done + step_frac) / max(1, self.total) * 92.0
        self.progress({"stage": stage, "percent": pct, "clip": min(self.done + 1, self.total), "total_clips": self.total,
                       "message": message or stage, "eta": self._eta(step_frac), **extra})

    def _call_pipe(self, pipe, mode, job, w, h, frames_n, image, seed, clip_index):
        import torch
        steps = int(job["steps"])
        gen = torch.Generator("cpu").manual_seed(int(seed))

        def on_step(p, i, t, kw):
            self._check()
            self._emit("Generating Clip", (i + 1) / steps, f"Rendering Clip {clip_index} of {self.total}")
            return kw

        kwargs = dict(prompt=job["prompt"], negative_prompt=job.get("negative") or DEFAULT_NEGATIVE, width=w, height=h,
                      num_frames=frames_n, num_inference_steps=steps, guidance_scale=float(job.get("guidance", 3.0)),
                      generator=gen, frame_rate=int(job["fps"]), callback_on_step_end=on_step, output_type="pil")
        if mode == "i2v":
            kwargs["image"] = image
        accepted = inspect.signature(pipe.__call__).parameters
        kwargs = {k: v for k, v in kwargs.items() if k in accepted}
        with torch.inference_mode():
            out = pipe(**kwargs)
        return list(out.frames[0])

    def _make_clip(self, mode, job, w, h, frames_n, image, seed, clip_index):
        """Run one clip with a single out-of-memory recovery attempt (switch to sequential offload)."""
        for attempt in (0, 1):
            try:
                pipe = self.models.load(mode, self.cfg, status=lambda s: self._emit(s, 0, s))
                return self._call_pipe(pipe, mode, job, w, h, frames_n, image, seed, clip_index)
            except Cancelled:
                raise
            except Exception as exc:
                if not mem.is_oom(exc):
                    raise
                log.warning("OOM on clip %s (attempt %s): %s", clip_index, attempt, exc)
                mem.cleanup()
                if attempt == 0 and self.cfg.get("offload") != "sequential" and self.cfg.get("device") != "cpu":
                    self.cfg["offload"] = "sequential"
                    self.models.unload()
                    self._emit("Preparing GPU", 0, "Out of memory - retrying with sequential CPU offload")
                    continue
                raise GenerationError(friendly_oom())
        raise GenerationError(friendly_oom())

    # ------------------------------------------------------------ segments
    def _segment(self, seg, si, work, job, w, h, clips_out):
        """Generate seg['n_clips'] clips; chain them via last-frame conditioning if seg['chain']."""
        fps, crf, preset = int(job["fps"]), self.settings.get("crf", 18), self.settings.get("preset", "medium")
        keep_ram = self.cfg.get("flush_every", 1)
        prev_last = seg.get("start_image")
        local = dict(job, prompt=seg["prompt"])
        paths = []
        for ci in range(seg["n_clips"]):
            self._check()
            t0 = time.time()
            use_i2v = prev_last is not None
            seed = (int(job["seed"]) if int(job.get("seed", -1)) >= 0 else int(time.time()) % 2_000_000_000) + len(clips_out)
            self._emit("Preparing Next Scene" if ci else "Generating Clip", 0, f"Rendering Clip {self.done + 1} of {self.total}")
            frames = self._make_clip("i2v" if use_i2v else "t2v", local, w, h, ext.frames_for(CLIP_SECONDS, fps),
                                     prev_last, seed, self.done + 1)
            frames = [f if f.size == (w, h) else f.resize((w, h)) for f in frames]
            if use_i2v:
                frames = ext.drop_duplicate_head(frames)
                frames = ext.blend_transition(prev_last, frames, self.cfg.get("transition_blend", 0))
            self._emit("Extracting Final Frame", 0.99, "Extracting final frame")
            _, prev_last = ext.last_usable_frame(frames)
            prev_last = prev_last.copy()
            path = work / f"clip_{len(clips_out) + 1:03d}.mp4"
            self._emit("Encoding MP4", 0.99, f"Saving clip {self.done + 1}")
            vs.write_frames(frames, path, fps, crf, preset)
            del frames
            clips_out.append(str(path))
            paths.append(str(path))
            self.clip_times.append(time.time() - t0)
            self.done += 1
            if self.done % max(1, keep_ram) == 0 or self.cfg.get("profile") in ("A", "D", "CPU"):
                mem.cleanup()  # gc.collect() + torch.cuda.empty_cache()
                mem.log_vram(f"after clip {self.done}")
            if not seg.get("chain", True):
                prev_last = None
        return paths

    # ------------------------------------------------------------ main entry
    def run(self, job, progress, cancel):
        self.progress, self.cancel = progress, cancel
        mode = job["mode"]
        w, h = (int(x) for x in job["resolution"].split("x"))
        fps = int(job["fps"])
        out_dir = Path(job["out_dir"])
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d_%H%M%S")
        story = mode == "storyboard"
        work = out_dir / (f"RainAI_storyboard_{stamp}" if story else f"RainAI_clips_{stamp}")
        if story and job.get("work_dir"):
            work = Path(job["work_dir"])
        work.mkdir(parents=True, exist_ok=True)

        segments, prepend = self._plan(job, fps)
        self.total = max(1, sum(s["n_clips"] for s in segments if not s.get("reuse")))
        self.done, self.clip_times = 0, []
        clips, final_inputs, scene_files = [], list(prepend), {}
        result = {"output": None, "clips": clips, "work_dir": str(work), "scene_files": scene_files,
                  "cancelled": False, "width": w, "height": h, "fps": fps}
        try:
            for si, seg in enumerate(segments):
                if seg.get("reuse") and Path(seg["reuse"]).exists():
                    final_inputs.append(seg["reuse"])
                    scene_files[seg["id"]] = seg["reuse"]
                    continue
                paths = self._segment(seg, si, work, job, w, h, clips)
                if story:
                    if len(paths) == 1:
                        sf = paths[0]
                    else:
                        sf = str(work / f"scene_{si + 1:02d}_{seg['id']}.mp4")
                        vs.stitch(paths, sf, fps, w, h, self.settings.get("crf", 18), self.settings.get("preset", "medium"), cancel=cancel)
                    scene_files[seg["id"]] = sf
                    final_inputs.append(sf)
                else:
                    final_inputs += paths
            self._check()
            total_s = self.total * CLIP_SECONDS + len(prepend) * 0
            out = out_dir / f"RainAI_{stamp}.mp4"
            self.progress({"stage": "Stitching Video", "percent": 93.0, "message": "Stitching Video", "clip": self.total,
                           "total_clips": self.total, "eta": None})

            def sp(f):
                self.progress({"stage": "Encoding MP4", "percent": 93 + 7 * f, "message": "Encoding MP4",
                               "clip": self.total, "total_clips": self.total, "eta": None})

            vs.stitch(final_inputs, out, fps, w, h, self.settings.get("crf", 18), self.settings.get("preset", "medium"),
                      total_seconds=max(1, total_s), progress=sp, cancel=cancel)
            result["output"] = str(out)
            if not story and not self.settings.get("save_temp_clips"):
                shutil.rmtree(work, ignore_errors=True)
                result["work_dir"] = ""
            self.progress({"stage": "Generation Complete", "percent": 100.0, "message": "Generation Complete",
                           "clip": self.total, "total_clips": self.total, "eta": 0})
            return result
        except Cancelled:
            result["cancelled"] = True
            return result
        except GenerationError as exc:
            exc.clips, exc.work_dir = clips, str(work)
            raise
        except ModelError:
            raise
        except Exception as exc:
            log.exception("generation failed")
            raise GenerationError(f"Video generation failed: {exc}\nCompleted clips were kept in {work}", clips, str(work))
        finally:
            mem.cleanup()

    def _plan(self, job, fps):
        mode = job["mode"]
        n = ext.clip_count(int(job.get("duration", 5)), CLIP_SECONDS)
        prepend = []
        if mode == "storyboard":
            segs = [{"id": s["id"], "prompt": s["prompt"], "n_clips": ext.clip_count(int(s["seconds"])), "chain": True,
                     "reuse": s.get("reuse")} for s in job["scenes"]]
            return segs, prepend
        if mode == "independent":
            return [{"id": f"c{i}", "prompt": job["prompt"], "n_clips": 1, "chain": False} for i in range(n)], prepend
        seg = {"id": "main", "prompt": job["prompt"], "n_clips": n, "chain": True}
        if mode == "i2v":
            from PIL import Image
            w, h = (int(x) for x in job["resolution"].split("x"))
            with Image.open(job["start_image"]) as im:
                seg["start_image"] = self._fit(im.convert("RGB"), w, h)
        elif mode == "extend":
            frames = vs.tail_frames(job["source_video"], 2)
            if not frames:
                raise GenerationError("Could not read frames from the source video.")
            w, h = (int(x) for x in job["resolution"].split("x"))
            seg["start_image"] = self._fit(ext.last_usable_frame(frames)[1], w, h)
            prepend.append(job["source_video"])
        return [seg], prepend

    @staticmethod
    def _fit(img, w, h):
        """Center-crop to the target aspect ratio, then resize (avoids stretching)."""
        iw, ih = img.size
        target = w / h
        if iw / ih > target:
            nw = int(ih * target)
            img = img.crop(((iw - nw) // 2, 0, (iw - nw) // 2 + nw, ih))
        else:
            nh = int(iw / target)
            img = img.crop((0, (ih - nh) // 2, iw, (ih - nh) // 2 + nh))
        return img.resize((w, h))
