class Manager:
    def __init__(self, providers):
        self.providers = providers

    def streams(self, kind, tmdb_id, season=None, episode=None):
        result, errors = [], 0
        for provider in self.providers:
            try:
                for stream in provider.streams(kind, tmdb_id, season, episode):
                    if stream not in result:
                        result.append(stream)
            except Exception:
                errors += 1
        return result, errors
