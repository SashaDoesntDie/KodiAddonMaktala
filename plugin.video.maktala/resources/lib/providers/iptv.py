"""Plain M3U channel listings for user-authorized feeds."""
import re
from .base import Provider, Stream
from ..core import read_source

def parse_m3u(text):
    result = []
    pending = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#EXTINF:"):
            attrs, _, title = line.partition(",")
            lang = re.search(r'(?:tvg-language|language)="([^"]+)"', attrs, re.I)
            mapping = {"english": "en", "hindi": "hi", "telugu": "te", "eng": "en", "hin": "hi", "tel": "te"}
            language = lang.group(1).lower() if lang else ""
            pending = {"title": title.strip() or "Channel", "language": mapping.get(language, language)}
        elif line and not line.startswith("#") and pending is not None:
            try:
                result.append(Stream.from_record({**pending, "url": line}))
            except ValueError:
                pass
            pending = None
    return result

class IPTV(Provider):
    def __init__(self, location, read_local=None):
        self.items = parse_m3u(read_source(location, read_local))

    def streams(self, kind, tmdb_id, season=None, episode=None):
        return []

    def channels(self):
        return self.items
