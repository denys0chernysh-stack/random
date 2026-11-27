"""AI chat providers: local Ollama and OpenAI-compatible online APIs (pure stdlib HTTP)."""
from __future__ import annotations

import json
import os
import shutil
import urllib.error
import urllib.request
from pathlib import Path

from .errors import ProviderError
from .logger import get_logger

log = get_logger("provider")
KEY_SERVICE = "RainAI"
_session_key = ""


# ---------------------------------------------------------------- secrets
def get_api_key() -> str:
    """API keys live in the Windows Credential Manager (via keyring), never in settings.json."""
    try:
        import keyring
        return keyring.get_password(KEY_SERVICE, "api_key") or _session_key
    except Exception:
        return _session_key


def set_api_key(key: str):
    """Returns (stored_securely, message)."""
    global _session_key
    _session_key = key
    try:
        import keyring
        if key:
            keyring.set_password(KEY_SERVICE, "api_key", key)
        else:
            try:
                keyring.delete_password(KEY_SERVICE, "api_key")
            except Exception:
                pass
        return True, "API key saved to the Windows Credential Manager."
    except Exception as exc:
        log.warning("keyring unavailable: %s", exc)
        return False, "Secure storage (keyring) is unavailable; the key is kept in memory for this session only."


# ---------------------------------------------------------------- http
def _open(url, data=None, headers=None, timeout=15):
    body = json.dumps(data).encode("utf-8") if data is not None else None
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(url, data=body, headers=hdrs)
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:400]
        except Exception:
            pass
        if e.code in (401, 403):
            raise ProviderError("The provider rejected the API key (HTTP %d). Check your key in Settings." % e.code)
        if e.code == 404:
            raise ProviderError("Not found (HTTP 404). The model or endpoint does not exist. " + detail)
        if e.code == 429:
            raise ProviderError("Rate limited or out of quota (HTTP 429). " + detail)
        raise ProviderError(f"HTTP {e.code}: {detail}")
    except urllib.error.URLError as e:
        raise ProviderError(f"Cannot connect to {url}: {e.reason}")
    except (TimeoutError, OSError) as e:
        raise ProviderError(f"Connection problem with {url}: {e}")


def _lines(resp, stop):
    try:
        for raw in resp:
            if stop is not None and stop.is_set():
                return
            line = raw.decode("utf-8", "replace").strip()
            if line:
                yield line
    finally:
        try:
            resp.close()
        except Exception:
            pass


# ---------------------------------------------------------------- providers
class BaseProvider:
    name = "base"

    def list_models(self):
        raise NotImplementedError

    def test(self):
        raise NotImplementedError

    def chat_stream(self, messages, model, stop=None):
        raise NotImplementedError


class OllamaProvider(BaseProvider):
    name = "Ollama (local)"

    def __init__(self, url="http://localhost:11434"):
        self.url = (url or "http://localhost:11434").rstrip("/")

    def list_models(self):
        with _open(self.url + "/api/tags") as r:
            data = json.loads(r.read().decode("utf-8"))
        return [m["name"] for m in data.get("models", [])]

    def test(self):
        models = self.list_models()
        if not models:
            return "Connected to Ollama, but no models are installed yet. Download one below."
        return f"Connected to Ollama. {len(models)} model(s) installed."

    def chat_stream(self, messages, model, stop=None):
        if not model:
            raise ProviderError("No Ollama model selected. Open Settings > AI Assistant and choose or download one.")
        try:
            resp = _open(self.url + "/api/chat", {"model": model, "messages": messages, "stream": True}, timeout=600)
        except ProviderError as e:
            if "404" in str(e):
                raise ProviderError(f"Model '{model}' is not installed in Ollama. Download it in Settings > AI Assistant.")
            raise
        for line in _lines(resp, stop):
            obj = json.loads(line)
            if obj.get("error"):
                raise ProviderError(obj["error"])
            piece = (obj.get("message") or {}).get("content", "")
            if piece:
                yield piece
            if obj.get("done"):
                return

    def pull(self, model, progress=None, stop=None):
        """Download a model through Ollama. progress(status, completed, total)."""
        resp = _open(self.url + "/api/pull", {"name": model, "stream": True}, timeout=3600)
        for line in _lines(resp, stop):
            obj = json.loads(line)
            if obj.get("error"):
                raise ProviderError(obj["error"])
            if progress:
                progress(obj.get("status", ""), obj.get("completed") or 0, obj.get("total") or 0)
        if stop is not None and stop.is_set():
            return False
        return True


class OpenAIProvider(BaseProvider):
    name = "Online (OpenAI-compatible)"

    def __init__(self, endpoint, key):
        self.endpoint = (endpoint or "").rstrip("/")
        self.key = key or ""

    def _headers(self):
        return {"Authorization": f"Bearer {self.key}"} if self.key else {}

    def list_models(self):
        if not self.endpoint:
            raise ProviderError("API endpoint is empty.")
        with _open(self.endpoint + "/models", headers=self._headers()) as r:
            data = json.loads(r.read().decode("utf-8"))
        items = data.get("data", data if isinstance(data, list) else [])
        return sorted(str(m.get("id", m)) if isinstance(m, dict) else str(m) for m in items)

    def test(self):
        if not self.key and "openai.com" in self.endpoint:
            raise ProviderError("OpenAI requires an API key. Enter one in Settings > AI Assistant.")
        models = self.list_models()
        return f"Connected. The endpoint reports {len(models)} model(s)."

    def chat_stream(self, messages, model, stop=None):
        if not self.key and "openai.com" in self.endpoint:
            raise ProviderError("This online provider requires an API key. Add it in Settings > AI Assistant.")
        if not model:
            raise ProviderError("No online model selected in Settings > AI Assistant.")
        resp = _open(self.endpoint + "/chat/completions",
                     {"model": model, "messages": messages, "stream": True},
                     headers=self._headers(), timeout=600)
        for line in _lines(resp, stop):
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                return
            obj = json.loads(payload)
            if obj.get("error"):
                raise ProviderError(str(obj["error"]))
            for ch in obj.get("choices", []):
                piece = (ch.get("delta") or {}).get("content")
                if piece:
                    yield piece


def build_provider(settings: dict, key: str = "") -> BaseProvider:
    if settings.get("provider") == "openai":
        return OpenAIProvider(settings.get("openai_endpoint"), key)
    return OllamaProvider(settings.get("ollama_url"))


def active_model(settings: dict) -> str:
    return settings.get("openai_model") if settings.get("provider") == "openai" else settings.get("ollama_model")


def find_ollama():
    """Locate an installed Ollama executable, or None."""
    p = shutil.which("ollama")
    if p:
        return p
    cands = [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",
             Path(os.environ.get("ProgramFiles", "")) / "Ollama" / "ollama.exe"]
    for c in cands:
        if c.name and c.exists():
            return str(c)
    return None
