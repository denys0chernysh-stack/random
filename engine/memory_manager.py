"""RAM/VRAM housekeeping and out-of-memory detection."""
import gc

from .logger import get_logger

log = get_logger("memory")


def _torch():
    try:
        import torch
        return torch
    except Exception:
        return None


def cleanup():
    """gc.collect() + torch.cuda.empty_cache()."""
    gc.collect()
    t = _torch()
    if t is not None and t.cuda.is_available():
        try:
            t.cuda.empty_cache()
            t.cuda.ipc_collect()
        except Exception as exc:
            log.debug("cuda cleanup failed: %s", exc)


def vram_snapshot():
    t = _torch()
    if t is None or not t.cuda.is_available():
        return None
    gb = 1024 ** 3
    free, total = t.cuda.mem_get_info()
    return {"allocated_gb": t.cuda.memory_allocated() / gb, "reserved_gb": t.cuda.memory_reserved() / gb,
            "free_gb": free / gb, "total_gb": total / gb}


def log_vram(tag=""):
    s = vram_snapshot()
    if s:
        log.info("VRAM %s: allocated %.2f GB, reserved %.2f GB, free %.2f / %.2f GB", tag,
                 s["allocated_gb"], s["reserved_gb"], s["free_gb"], s["total_gb"])
    return s


def is_oom(exc: BaseException) -> bool:
    t = _torch()
    if t is not None and hasattr(t.cuda, "OutOfMemoryError") and isinstance(exc, t.cuda.OutOfMemoryError):
        return True
    msg = str(exc).lower()
    return "out of memory" in msg or "cuda error: out of memory" in msg or "can't allocate memory" in msg
