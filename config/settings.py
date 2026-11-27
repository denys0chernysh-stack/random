"""Paths and persistent settings for Rain AI."""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from pathlib import Path

APP_NAME = "RainAI"
VALID_DURATIONS = list(range(5, 65, 5))
VRAM_OPTIONS = ["4GB", "6GB", "8GB", "12GB", "16GB", "24GB+"]
RAM_OPTIONS = ["8GB", "16GB", "32GB", "64GB+"]
THEME_NAMES = ["Rain Dark", "Midnight Violet", "Emerald Storm"]
MODES = ["Continuous Extend", "Image-to-Video", "Extend Existing Video", "Independent Clips"]
PRESETS = ["ultrafast", "veryfast", "fast", "medium", "slow"]

_FALLBACK_DEFAULTS = {
    "theme": "Rain Dark", "launch_at_startup": False, "output_dir": "", "workspace_dir": "",
    "default_fps": 24, "default_mode": "Continuous Extend", "save_temp_clips": False,
    "background_path": "", "provider": "ollama", "ollama_url": "http://localhost:11434",
    "ollama_model": "", "openai_endpoint": "https://api.openai.com/v1", "openai_model": "gpt-4o-mini",
    "custom_instructions": "", "hw_mode": "auto", "manual_vram": "8GB", "manual_ram": "16GB",
    "model_dir": "", "model_repo": "Lightricks/LTX-Video", "default_resolution": "",
    "default_duration": 5, "default_steps": 0, "default_guidance": 3.0, "crf": 18,
    "preset": "medium", "ffmpeg_path": "",
}


def resource_path(rel: str) -> str:
    """Resolve a bundled resource both from source and from a PyInstaller build."""
    base = getattr(sys, "_MEIPASS", None)
    if base is None:
        base = Path(__file__).resolve().parent.parent
    return str(Path(base) / rel)


def _env_dir(var: str, fallback: Path) -> Path:
    v = os.environ.get(var)
    return Path(v) if v else fallback


def appdata_dir() -> Path:
    return _env_dir("APPDATA", Path.home() / ".config") / APP_NAME


def local_dir() -> Path:
    return _env_dir("LOCALAPPDATA", Path.home() / ".local" / "share") / APP_NAME


def models_dir_default() -> Path:
    return local_dir() / "Models"


def logs_dir() -> Path:
    return local_dir() / "Logs"


def data_dir() -> Path:
    return local_dir() / "Data"


def videos_dir_default() -> Path:
    return Path.home() / "Videos" / "Rain AI"


def workspace_dir_default() -> Path:
    return Path.home() / "Documents" / "Rain AI" / "Files"


def default_bg_path() -> str:
    return resource_path("rain_bg.gif")


def ensure_dirs() -> None:
    for d in (appdata_dir(), local_dir(), logs_dir(), data_dir(), models_dir_default()):
        d.mkdir(parents=True, exist_ok=True)


def load_defaults() -> dict:
    try:
        with open(resource_path("config/defaults.json"), "r", encoding="utf-8") as fh:
            d = json.load(fh)
        if isinstance(d, dict) and d:
            return {**_FALLBACK_DEFAULTS, **d}
    except Exception:
        pass
    return dict(_FALLBACK_DEFAULTS)


def valid_resolution(s: str) -> bool:
    m = re.fullmatch(r"(\d{3,4})x(\d{3,4})", s or "")
    return bool(m) and int(m.group(1)) % 32 == 0 and int(m.group(2)) % 32 == 0


class Settings:
    """JSON settings stored in %APPDATA%\\RainAI\\settings.json with validation."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else appdata_dir() / "settings.json"
        self.defaults = load_defaults()
        self.data = dict(self.defaults)
        self.warning = ""
        self._lock = threading.RLock()
        self.load()

    # -- access -------------------------------------------------------
    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value, save=True):
        with self._lock:
            if key not in self.defaults:
                raise KeyError(key)
            self.data[key] = value
            self.data = self.validate(self.data)
            if save:
                self.save()

    def update(self, values: dict):
        with self._lock:
            self.data.update({k: v for k, v in values.items() if k in self.defaults})
            self.data = self.validate(self.data)
            self.save()

    def reset(self, keys=None):
        with self._lock:
            for k in (keys or list(self.defaults)):
                self.data[k] = self.defaults[k]
            self.save()

    # -- persistence --------------------------------------------------
    def load(self):
        if not self.path.exists():
            self.save()
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("settings root is not an object")
            self.data = self.validate(raw)
        except Exception as exc:
            stamp = time.strftime("%Y%m%d-%H%M%S")
            try:
                self.path.rename(self.path.with_name(f"settings.corrupt-{stamp}.json"))
            except OSError:
                pass
            self.data = dict(self.defaults)
            self.warning = f"Settings file was corrupted ({exc}); safe defaults restored."
            self.save()

    def save(self):
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)

    @staticmethod
    def _type_ok(value, default) -> bool:
        if isinstance(default, bool):
            return isinstance(value, bool)
        if isinstance(default, int):
            return isinstance(value, int) and not isinstance(value, bool)
        if isinstance(default, float):
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        if isinstance(default, str):
            return isinstance(value, str)
        return False

    def validate(self, raw: dict) -> dict:
        out = dict(self.defaults)
        for k, d in self.defaults.items():
            if k in raw and self._type_ok(raw[k], d):
                out[k] = raw[k]
        if out["default_duration"] not in VALID_DURATIONS:
            out["default_duration"] = self.defaults["default_duration"]
        if not 4 <= out["default_fps"] <= 60:
            out["default_fps"] = self.defaults["default_fps"]
        if out["provider"] not in ("ollama", "openai"):
            out["provider"] = "ollama"
        if out["hw_mode"] not in ("auto", "manual"):
            out["hw_mode"] = "auto"
        if out["manual_vram"] not in VRAM_OPTIONS:
            out["manual_vram"] = self.defaults["manual_vram"]
        if out["manual_ram"] not in RAM_OPTIONS:
            out["manual_ram"] = self.defaults["manual_ram"]
        if out["theme"] not in THEME_NAMES:
            out["theme"] = THEME_NAMES[0]
        if out["default_mode"] not in MODES:
            out["default_mode"] = MODES[0]
        if out["default_resolution"] and not valid_resolution(out["default_resolution"]):
            out["default_resolution"] = ""
        if out["default_steps"] and not 4 <= out["default_steps"] <= 100:
            out["default_steps"] = 0
        if not 10 <= out["crf"] <= 35:
            out["crf"] = 18
        if out["preset"] not in PRESETS:
            out["preset"] = "medium"
        out["default_guidance"] = float(min(12.0, max(1.0, out["default_guidance"])))
        return out

    # -- derived paths ------------------------------------------------
    def output_dir(self) -> Path:
        return Path(self.get("output_dir") or videos_dir_default())

    def workspace_dir(self) -> Path:
        return Path(self.get("workspace_dir") or workspace_dir_default())

    def model_dir(self) -> Path:
        return Path(self.get("model_dir") or models_dir_default())
