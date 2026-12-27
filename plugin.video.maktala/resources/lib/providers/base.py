from dataclasses import dataclass
from urllib.parse import urlsplit
from ..core import http_url

@dataclass(frozen=True)
class Stream:
    title: str
    url: str
    format: str
    language: str = ""
    quality: str = ""
    provider: str = ""

    @classmethod
    def from_record(cls, record):
        url = record.get("url", "")
        if not http_url(url):
            raise ValueError("Invalid stream URL")
        fmt = str(record.get("format") or urlsplit(url).path.rsplit(".", 1)[-1]).lower()
        fmt = {"m3u8": "hls", "mpd": "dash"}.get(fmt, fmt)
        if fmt not in ("mp4", "hls", "dash"):
            raise ValueError("Unsupported stream format")
        return cls(str(record.get("title") or "Source"), url, fmt,
                   str(record.get("language", "")), str(record.get("quality", "")))

class Provider:
    def streams(self, kind, tmdb_id, season=None, episode=None):
        raise NotImplementedError

    def channels(self):
        return []
