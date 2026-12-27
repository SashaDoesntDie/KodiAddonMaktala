"""Resolve direct media or call a provider's explicitly documented playback endpoint."""
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from ..core import http_url, read_source
from ..providers.configured import parse_records, stream_records

class DirectResolver:
    def resolve(self, sources, name):
        return stream_records(sources, name)

class DocumentedResolver:
    """An approved endpoint must return a matching content_id and direct media sources."""
    def __init__(self, endpoint, reader=read_source):
        if not http_url(endpoint):
            raise ValueError("Invalid playback endpoint")
        self.endpoint = endpoint
        self.reader = reader

    def resolve(self, content_id, name):
        parts = urlsplit(self.endpoint)
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "content_id"]
        query.append(("content_id", content_id))
        url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))
        records = parse_records(self.reader(url, None))
        matching = [r for r in records if isinstance(r, dict) and r.get("content_id") == content_id]
        return stream_records(matching, name)

class ResolverManager:
    def __init__(self, direct=None, documented=None):
        self.direct = direct or DirectResolver()
        self.documented = documented

    def resolve(self, content_id, sources, name):
        streams, errors = self.direct.resolve(sources, name), 0
        if self.documented:
            try:
                streams.extend(self.documented.resolve(content_id, name))
            except Exception:
                errors += 1
        unique, seen = [], set()
        for stream in streams:
            key = (stream.url, stream.format)
            if key not in seen:
                unique.append(stream)
                seen.add(key)
        return unique, errors
