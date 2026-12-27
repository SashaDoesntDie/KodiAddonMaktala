"""Pure Python utilities; independent of Kodi."""
import json
import re
import hashlib
import time
from pathlib import Path
from urllib.parse import urlsplit, urlencode
from urllib.request import Request, urlopen

LANGUAGES = {"en": "English", "hi": "Hindi", "te": "Telugu"}
MAX_BYTES = 8 * 1024 * 1024

def http_url(value):
    if not isinstance(value, str) or any(c.isspace() for c in value) or "|" in value:
        return False
    try:
        p = urlsplit(value)
        return p.scheme in ("https", "http") and bool(p.hostname) and not p.username and not p.password
    except ValueError:
        return False

def fetch(url, headers=None):
    if not http_url(url):
        raise ValueError("Invalid HTTP(S) URL")
    request = Request(url, headers={"User-Agent": "Maktala-Kodi/1.0", **(headers or {})})
    with urlopen(request, timeout=15) as response:
        payload = response.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError("Source exceeds size limit")
    return payload

def read_source(location, read_local=None):
    if http_url(location):
        return fetch(location).decode("utf-8-sig")
    if read_local:
        return read_local(location)
    with Path(location).expanduser().open("rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Source exceeds size limit")
    return data.decode("utf-8-sig")

class Cache:
    def __init__(self, directory, ttl=3600):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.ttl = ttl

    def get(self, key, loader):
        path = self.directory / (hashlib.sha256(key.encode()).hexdigest() + ".json")
        try:
            if time.time() - path.stat().st_mtime < self.ttl:
                return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        result = loader()
        # Atomic replace avoids partial writes.
        import tempfile
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.directory, delete=False) as f:
            json.dump(result, f)
            tmp = Path(f.name)
        try:
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
        return result

def route(base, action, **params):
    return base + "?" + urlencode({"action": action, **params})

def matching_language(item, language):
    return not language or item.get("original_language") == language
