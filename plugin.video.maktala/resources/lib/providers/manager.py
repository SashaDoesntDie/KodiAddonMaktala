"""Isolate provider errors; query concurrently with stable configuration order."""
from concurrent.futures import ThreadPoolExecutor

class Manager:
    def __init__(self, providers, concurrent=True):
        self.providers = providers
        self.concurrent = concurrent

    def _collect(self, operation):
        if not self.providers:
            return [], 0
        result, errors, seen = [], 0, set()
        def collect(get):
            nonlocal errors
            try:
                for stream in get():
                    key = (stream.url, stream.format)
                    if key not in seen:
                        seen.add(key)
                        result.append(stream)
            except Exception:
                errors += 1
        if self.concurrent:
            with ThreadPoolExecutor(max_workers=min(4, len(self.providers))) as executor:
                futures = [executor.submit(operation, provider) for provider in self.providers]
                for future in futures:
                    collect(future.result)
        else:
            for provider in self.providers:
                collect(lambda: operation(provider))
        return result, errors

    def streams(self, kind, tmdb_id, season=None, episode=None):
        return self._collect(lambda provider: provider.streams(kind, tmdb_id, season, episode))

    def all_streams(self):
        return self._collect(lambda provider: provider.all_streams())
