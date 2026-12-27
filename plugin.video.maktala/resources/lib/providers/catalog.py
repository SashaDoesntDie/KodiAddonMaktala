"""User-configured, authorized JSON catalog. Matches exact TMDB identifiers."""
import json
from .base import Provider, Stream
from ..core import read_source

class Catalog(Provider):
    def __init__(self, location, read_local=None):
        self.data = json.loads(read_source(location, read_local))
        if not isinstance(self.data, list):
            raise ValueError("Catalog must be a JSON array")

    def streams(self, kind, tmdb_id, season=None, episode=None):
        results = []
        for record in self.data:
            if not isinstance(record, dict):
                continue
            if (record.get("kind"), str(record.get("tmdb_id"))) != (kind, str(tmdb_id)):
                continue
            if kind == "tv" and (record.get("season"), record.get("episode")) != (season, episode):
                continue
            try:
                results.append(Stream.from_record(record))
            except ValueError:
                continue
        return results

    def all_streams(self):
        result = []
        for record in self.data:
            if not isinstance(record, dict):
                continue
            try:
                result.append(Stream.from_record(record))
            except ValueError:
                continue
        return result
