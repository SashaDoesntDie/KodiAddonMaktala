"""Opt-in providers for documented, authorized JSON feeds and lookup APIs.

HTML lookup accepts only a deliberately published Maktala JSON data block.
It does not inspect arbitrary embedded players, execute JS or bypass authentication.
"""
import json
from dataclasses import replace
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from ..core import http_url, read_source
from .base import Provider, Stream

MAX_PROVIDERS = 8

class PublishedCatalogParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.active = False
        self.blocks = []
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            fields = dict(attrs)
            self.active = fields.get("id") == "maktala-streams" and fields.get("type") == "application/json"
            self.parts = []

    def handle_data(self, data):
        if self.active:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.active:
            self.blocks.append("".join(self.parts))
            self.active = False

def parse_records(text, html=False):
    if html:
        parser = PublishedCatalogParser()
        parser.feed(text)
        if len(parser.blocks) != 1:
            raise ValueError("Expected one opt-in maktala-streams JSON block")
        text = parser.blocks[0]
    records = json.loads(text)
    if isinstance(records, dict):
        records = records.get("streams")
    if not isinstance(records, list):
        raise ValueError("Provider response must contain a stream array")
    return records

def fresh(record, now=None):
    expires = record.get("expires_at")
    if expires is None:
        return True
    try:
        expiry = datetime.fromisoformat(str(expires).replace("Z", "+00:00"))
        if expiry.tzinfo is None:
            return False
        return expiry > (now or datetime.now(timezone.utc))
    except (TypeError, ValueError):
        return False

def stream_records(records, provider, kind=None, tmdb_id=None, season=None, episode=None):
    results = []
    for record in records:
        if not isinstance(record, dict) or not fresh(record):
            continue
        if kind is not None:
            if (record.get("kind"), str(record.get("tmdb_id"))) != (kind, str(tmdb_id)):
                continue
            if kind == "tv" and (record.get("season"), record.get("episode")) != (season, episode):
                continue
        try:
            stream = Stream.from_record(record)
            results.append(replace(stream, provider=provider))
        except (ValueError, TypeError):
            continue
    return results

class ConfiguredProvider(Provider):
    """Refreshes the feed or makes a title-specific request on every lookup."""
    def __init__(self, name, mode, location, read_local=None, reader=read_source):
        if mode not in ("json_feed", "json_lookup", "html_lookup"):
            raise ValueError("Unsupported provider type")
        if not isinstance(location, str) or not location.strip():
            raise ValueError("Missing provider location")
        if mode != "json_feed" and not http_url(location):
            raise ValueError("Lookup requires an authorized HTTP(S) endpoint")
        self.name = name
        self.mode = mode
        self.location = location.strip()
        self.read_local = read_local
        self.reader = reader

    def _lookup_url(self, kind, tmdb_id, season, episode):
        if kind not in ("movie", "tv") or int(tmdb_id) <= 0:
            raise ValueError("Invalid title")
        params = {"kind": kind, "tmdb_id": int(tmdb_id)}
        if kind == "tv":
            if season is None or episode is None or season < 0 or episode < 0:
                raise ValueError("Episode identity required")
            params.update(season=season, episode=episode)
        parts = urlsplit(self.location)
        reserved = {"kind", "tmdb_id", "season", "episode"}
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in reserved]
        query += list(params.items())
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))

    def streams(self, kind, tmdb_id, season=None, episode=None):
        location = self.location if self.mode == "json_feed" else self._lookup_url(kind, tmdb_id, season, episode)
        records = parse_records(self.reader(location, self.read_local), self.mode == "html_lookup")
        return stream_records(records, self.name, kind, tmdb_id, season, episode)

    def all_streams(self):
        if self.mode != "json_feed":
            return []
        return stream_records(parse_records(self.reader(self.location, self.read_local)), self.name)

def load_config(location, read_local=None):
    """The config contains private provider URLs; do not commit it to Git."""
    if not location:
        return [], 0
    data = json.loads(read_source(location, read_local))
    if not isinstance(data, dict) or not isinstance(data.get("providers"), list):
        raise ValueError("Expected a providers array")
    if len(data["providers"]) > MAX_PROVIDERS:
        raise ValueError("Too many providers")
    providers, errors = [], 0
    for entry in data["providers"]:
        if not isinstance(entry, dict):
            errors += 1
            continue
        if entry.get("enabled", True) is not True or entry.get("type") in ("library_json", "library_html"):
            continue
        try:
            name = entry.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Missing provider name")
            providers.append(ConfiguredProvider(name.strip()[:80], entry.get("type"), entry.get("location"), read_local))
        except (ValueError, TypeError):
            errors += 1
    return providers, errors
