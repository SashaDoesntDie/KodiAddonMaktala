"""Provider-first discovery: read a publisher's opt-in JSON or structured HTML library."""
import hashlib
import json
from dataclasses import dataclass
from datetime import date
from html.parser import HTMLParser
from ..core import LANGUAGES, http_url, read_source
from ..resolvers.manager import DocumentedResolver, ResolverManager

MODES = ("library_json", "library_html")

@dataclass(frozen=True)
class Title:
    key: str
    content_id: str
    title: str
    kind: str
    language: str
    date: str
    season: int = 0
    episode: int = 0

def identity(provider, location, content_id):
    return hashlib.sha256(json.dumps([provider, location, content_id], ensure_ascii=False).encode()).hexdigest()

class LibraryBlock(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.blocks = []
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            a = dict(attrs)
            self.active = a.get("id") == "maktala-catalog" and a.get("type") == "application/json"
            self.parts = []

    def handle_data(self, data):
        if self.active:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.active:
            self.blocks.append("".join(self.parts))
            self.active = False

def parse_library(text, html=False):
    if html:
        parser = LibraryBlock()
        parser.feed(text)
        if len(parser.blocks) != 1:
            raise ValueError("Expected one publisher-provided maktala-catalog block")
        text = parser.blocks[0]
    data = json.loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("titles"), list):
        raise ValueError("Expected a titles array")
    return data["titles"]

class LibraryProvider:
    def __init__(self, name, mode, location, endpoint="", read_local=None, reader=read_source):
        if mode not in MODES or not isinstance(name, str) or not name.strip():
            raise ValueError("Invalid library provider")
        if not isinstance(location, str) or not location.strip():
            raise ValueError("Missing catalog")
        if endpoint and not http_url(endpoint):
            raise ValueError("Invalid endpoint")
        self.name, self.mode, self.location, self.endpoint = name, mode, location, endpoint
        self.read_local, self.reader = read_local, reader

    def records(self):
        rows = parse_library(self.reader(self.location, self.read_local), self.mode == "library_html")
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            content_id, title, lang, kind = (row.get(k) for k in ("content_id", "title", "language", "kind"))
            if not isinstance(content_id, str) or not content_id or len(content_id) > 200 or content_id in seen:
                continue
            if not isinstance(title, str) or not title.strip() or lang not in LANGUAGES or kind not in ("movie", "tv"):
                continue
            season, episode = row.get("season", 0), row.get("episode", 0)
            if kind == "tv" and (type(season) != int or type(episode) != int or season < 0 or episode < 1):
                continue
            released = row.get("release_date", "")
            try:
                if released:
                    date.fromisoformat(released)
            except (TypeError, ValueError):
                released = ""
            sources = row.get("streams", [])
            if not isinstance(sources, list):
                continue
            if not sources and not self.endpoint:
                continue
            seen.add(content_id)
            title_obj = Title(identity(self.name, self.location, content_id), content_id, title.strip(), kind, lang,
                              released, season if kind == "tv" else 0, episode if kind == "tv" else 0)
            yield title_obj, sources

    def browse(self, kind="", language="", query=""):
        return [t for t, _ in self.records() if (not kind or t.kind == kind)
                and (not language or t.language == language) and (not query or query.casefold() in t.title.casefold())]

    def play(self, key):
        for title, sources in self.records():
            if title.key == key:
                resolver = ResolverManager(documented=DocumentedResolver(self.endpoint, self.reader) if self.endpoint else None)
                streams, errors = resolver.resolve(title.content_id, sources, self.name)
                return True, streams, errors
        return False, [], 0

def load_libraries(location, read_local=None):
    if not location:
        return [], 0
    config = json.loads(read_source(location, read_local))
    if not isinstance(config, dict) or not isinstance(config.get("providers"), list) or len(config["providers"]) > 8:
        raise ValueError("Invalid provider configuration")
    libraries, errors = [], 0
    for p in config["providers"]:
        if not isinstance(p, dict) or p.get("enabled", True) is not True or p.get("type") not in MODES:
            continue
        try:
            libraries.append(LibraryProvider(p.get("name"), p["type"], p.get("location"), p.get("playback_endpoint", ""), read_local))
        except (ValueError, TypeError):
            errors += 1
    return libraries, errors

class LibraryManager:
    def __init__(self, providers):
        self.providers = providers

    def browse(self, kind="", language="", query=""):
        result, errors, seen = [], 0, set()
        for p in self.providers:
            try:
                for t in p.browse(kind, language, query):
                    if t.key not in seen:
                        result.append(t)
                        seen.add(t.key)
            except Exception:
                errors += 1
        return sorted(result, key=lambda t: (t.date, t.title.casefold()), reverse=True), errors

    def play(self, key):
        errors = 0
        for p in self.providers:
            try:
                found, streams, count = p.play(key)
                errors += count
                if found:
                    return streams, errors
            except Exception:
                errors += 1
        return [], errors
