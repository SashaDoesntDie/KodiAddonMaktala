"""TMDB metadata only; never returns video playback streams."""
import datetime
import json
from urllib.parse import urlencode
from .core import fetch, matching_language, LANGUAGES

class TMDB:
    def __init__(self, token, cache, region="IN", transport=fetch):
        self.token = token.strip()
        self.cache = cache
        self.region = region.upper().strip()
        self.transport = transport

    def request(self, path, **parameters):
        if not self.token:
            raise ValueError("Set your TMDB read access token in Settings.")
        url = "https://api.themoviedb.org/3/" + path + "?" + urlencode(parameters)
        return self.cache.get(url, lambda: json.loads(self.transport(url, {"Authorization": "Bearer " + self.token})))

    def latest(self, kind, language, page=1):
        if kind not in ("movie", "tv") or language not in LANGUAGES:
            raise ValueError("Invalid media type or language")
        today = datetime.date.today().isoformat()
        params = dict(with_original_language=language, include_adult="false", page=page)
        if kind == "movie":
            params.update({"sort_by": "primary_release_date.desc", "primary_release_date.lte": today, "region": self.region})
        else:
            params.update({"sort_by": "first_air_date.desc", "first_air_date.lte": today})
        return self.request("discover/" + kind, **params)

    def search(self, kind, query, language="", page=1):
        if kind not in ("movie", "tv"):
            raise ValueError("Invalid media type")
        result = self.request("search/" + kind, query=query, page=page, include_adult="false")
        return {**result, "results": [x for x in result.get("results", []) if matching_language(x, language)]}

    def details(self, kind, tmdb_id):
        if kind not in ("movie", "tv"):
            raise ValueError("Invalid media type")
        return self.request(f"{kind}/{int(tmdb_id)}")

    def season(self, tmdb_id, season):
        return self.request(f"tv/{int(tmdb_id)}/season/{int(season)}")
