"""Detects GPU, VRAM, CUDA, RAM, CPU and disk space."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path

from .logger import get_logger

log = get_logger("hardware")
GB = 1024 ** 3


def _vendor(name: str) -> str:
    n = (name or "").lower()
    if "nvidia" in n or "geforce" in n or "rtx" in n or "gtx" in n or "quadro" in n:
        return "NVIDIA"
    if "amd" in n or "radeon" in n:
        return "AMD"
    if "intel" in n or "arc" in n:
        return "Intel"
    return "Unknown" if name else "None"


def _nvidia_smi():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=8,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip().splitlines()
        if out:
            name, mem = [s.strip() for s in out[0].split(",")[:2]]
            return name, float(mem) / 1024
    except Exception as exc:
        log.debug("nvidia-smi failed: %s", exc)
    return None


def _cpu_name() -> str:
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                return winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
        except Exception:
            pass
    return platform.processor() or platform.machine() or "Unknown CPU"


def detect(disk_path: str | Path | None = None) -> dict:
    info = {"gpu_name": "No GPU detected", "gpu_vendor": "None", "vram_gb": 0.0, "cuda_available": False,
            "cuda_version": "n/a", "torch_version": "not installed", "ram_total_gb": 0.0, "ram_avail_gb": 0.0,
            "cpu_model": _cpu_name(), "cpu_cores": os.cpu_count() or 1, "cpu_threads": os.cpu_count() or 1,
            "disk_free_gb": 0.0, "ffmpeg": "not found", "os": f"{platform.system()} {platform.release()}",
            "python": platform.python_version(), "notes": []}
    try:
        import psutil
        vm = psutil.virtual_memory()
        info["ram_total_gb"], info["ram_avail_gb"] = vm.total / GB, vm.available / GB
        info["cpu_cores"] = psutil.cpu_count(logical=False) or info["cpu_cores"]
        info["cpu_threads"] = psutil.cpu_count(logical=True) or info["cpu_threads"]
    except Exception as exc:
        info["notes"].append(f"psutil unavailable: {exc}")
    try:
        import torch
        info["torch_version"] = torch.__version__
        info["cuda_version"] = torch.version.cuda or "none (CPU build of PyTorch)"
        if torch.cuda.is_available():
            p = torch.cuda.get_device_properties(0)
            info.update(gpu_name=p.name, vram_gb=p.total_memory / GB, cuda_available=True, gpu_vendor=_vendor(p.name))
            info["bf16"] = bool(torch.cuda.is_bf16_supported())
        else:
            info["notes"].append("PyTorch cannot see a CUDA GPU. Install the CUDA build of PyTorch (see README).")
    except ImportError:
        info["notes"].append("PyTorch is not installed; video generation is unavailable until it is.")
    except Exception as exc:
        info["notes"].append(f"PyTorch probe failed: {exc}")
    if not info["cuda_available"]:
        smi = _nvidia_smi()
        if smi:
            info.update(gpu_name=smi[0], vram_gb=smi[1], gpu_vendor="NVIDIA")
        else:
            try:
                import GPUtil
                g = GPUtil.getGPUs()
                if g:
                    info.update(gpu_name=g[0].name, vram_gb=g[0].memoryTotal / 1024, gpu_vendor=_vendor(g[0].name))
            except Exception:
                pass
    try:
        p = Path(disk_path) if disk_path else Path.home()
        while not p.exists() and p != p.parent:
            p = p.parent
        info["disk_free_gb"] = shutil.disk_usage(p).free / GB
    except Exception:
        pass
    try:
        from . import video_stitcher
        ff = video_stitcher.find_ffmpeg()
        info["ffmpeg"] = ff or "not found"
    except Exception:
        pass
    return info
