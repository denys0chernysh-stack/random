"""Turns detected/manual hardware into an engine configuration (profiles A-D)."""
from __future__ import annotations

from copy import deepcopy


def parse_gb(label: str) -> float:
    return float(str(label).upper().replace("GB", "").replace("+", "").strip() or 0)


def effective_hardware(hw: dict, settings: dict):
    """Returns (vram_gb, ram_gb, cuda, source). Manual mode overrides detection."""
    if settings.get("hw_mode") == "manual":
        return parse_gb(settings.get("manual_vram", "8GB")), parse_gb(settings.get("manual_ram", "16GB")), True, "manual"
    return (float(hw.get("vram_gb", 0) or 0), float(hw.get("ram_total_gb", 0) or 0),
            bool(hw.get("cuda_available")), "auto")


def choose_profile(vram, ram, cuda):
    if not cuda:
        return "CPU"
    if vram < 7:
        return "D"
    if vram < 11:
        return "B" if ram >= 28 else "A"
    return "C"


_BASE = {
    "CPU": dict(label="CPU fallback (no CUDA GPU) - extremely slow", offload="none", vae_slicing=True, vae_tiling=True,
                resolutions=["384x256"], default_resolution="384x256", default_steps=20, max_steps=30,
                flush_every=1, keep_clips_in_ram=0, transition_blend=0, max_clip_seconds=5, device="cpu"),
    "D": dict(label="Profile D - 4-6 GB VRAM (maximum memory protection)", offload="sequential", vae_slicing=True,
              vae_tiling=True, resolutions=["384x256", "448x256", "512x320"], default_resolution="384x256",
              default_steps=25, max_steps=40, flush_every=1, keep_clips_in_ram=0, transition_blend=0, max_clip_seconds=5),
    "A": dict(label="Profile A - 8 GB VRAM + 16 GB RAM", offload="model", vae_slicing=True, vae_tiling=True,
              resolutions=["384x256", "512x320", "512x384"], default_resolution="512x320", default_steps=30,
              max_steps=50, flush_every=1, keep_clips_in_ram=0, transition_blend=0, max_clip_seconds=5),
    "B": dict(label="Profile B - 8 GB VRAM + 32 GB+ RAM", offload="model", vae_slicing=True, vae_tiling=True,
              resolutions=["512x320", "512x384", "640x384", "704x480"], default_resolution="640x384",
              default_steps=30, max_steps=50, flush_every=2, keep_clips_in_ram=1, transition_blend=3, max_clip_seconds=5),
    "C": dict(label="Profile C - 12 GB+ VRAM", offload="none", vae_slicing=False, vae_tiling=True,
              resolutions=["512x320", "640x384", "704x480", "768x512", "1280x704"], default_resolution="768x512",
              default_steps=40, max_steps=60, flush_every=3, keep_clips_in_ram=2, transition_blend=4, max_clip_seconds=5),
}


def build_config(hw: dict, settings: dict) -> dict:
    vram, ram, cuda, source = effective_hardware(hw or {}, settings)
    prof = choose_profile(vram, ram, cuda)
    cfg = deepcopy(_BASE[prof])
    cfg.update(profile=prof, vram_gb=vram, ram_gb=ram, cuda=cuda, source=source, notes=[])
    cfg.setdefault("device", "cuda")
    cfg["dtype"] = "float32" if prof == "CPU" else ("bfloat16" if hw.get("bf16", True) else "float16")
    if prof == "C":
        # The T5-XXL text encoder alone is ~9.5 GB in bf16, so true full-GPU residency needs >= 16 GB.
        if vram < 16:
            cfg["offload"] = "model"
            cfg["notes"].append("12 GB cards cannot hold the whole pipeline (T5 text encoder ~9.5 GB): model CPU offload stays on.")
            cfg["vae_slicing"] = True
            cfg["resolutions"] = [r for r in cfg["resolutions"] if r != "1280x704"]
            cfg["default_resolution"] = "640x384"
        else:
            cfg["notes"].append("Full GPU residency: pipeline stays on the GPU (no CPU offload).")
        if vram >= 24:
            cfg["resolutions"] = cfg["resolutions"] + ["1920x1088"]
            cfg["notes"].append("1920x1088 is experimental: LTX-Video is trained mainly up to ~720p.")
    if prof == "A" and settings.get("hw_mode") != "manual" and hw.get("ram_total_gb", 16) and ram < 12:
        cfg["notes"].append("Under 12 GB RAM: model offload may swap heavily; consider the 4-6 GB profile.")
    if prof in ("A", "B") and vram >= 7:
        cfg["notes"].append("System RAM does not increase GPU VRAM; extra RAM only allows gentler flushing and caching.")
    if prof == "CPU":
        cfg["notes"].append("No CUDA GPU found: generation will run on the CPU and may take hours per clip.")
    if settings.get("default_resolution") in cfg["resolutions"]:
        cfg["default_resolution"] = settings["default_resolution"]
    if settings.get("default_steps"):
        cfg["default_steps"] = min(cfg["max_steps"], settings["default_steps"])
    return cfg


def describe(cfg: dict) -> str:
    off = {"none": "none (full GPU residency)", "model": "model CPU offload", "sequential": "sequential CPU offload"}[cfg["offload"]]
    lines = [cfg["label"],
             f"Hardware source: {cfg['source']}  |  VRAM {cfg['vram_gb']:.0f} GB  |  RAM {cfg['ram_gb']:.0f} GB",
             f"Precision: {cfg['dtype']} (bf16 only if the GPU supports it)",
             f"Offloading: {off}",
             f"VAE slicing: {'on' if cfg['vae_slicing'] else 'off'}  |  VAE tiling: {'on' if cfg['vae_tiling'] else 'off'}",
             f"Default resolution: {cfg['default_resolution']}  |  Steps: {cfg['default_steps']}",
             f"Memory flush every {cfg['flush_every']} clip(s)  |  Clips cached in RAM: {cfg['keep_clips_in_ram']}"]
    lines += ["Note: " + n for n in cfg.get("notes", [])]
    return "\n".join(lines)
