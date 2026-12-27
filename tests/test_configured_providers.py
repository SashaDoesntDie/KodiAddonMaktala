import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin.video.maktala"))
from resources.lib.providers.configured import ConfiguredProvider, load_config, parse_records
from resources.lib.providers.manager import Manager

def record(**kwargs):
    return {"kind": "movie", "tmdb_id": 12, "title": "Fixture", "format": "hls",
            "url": "https://example.invalid/a.m3u8", "language": "te", **kwargs}

class ProviderTests(unittest.TestCase):
    def test_lookup_and_refresh(self):
        reader = Mock(side_effect=[json.dumps([record()]), json.dumps([record(url="https://example.invalid/new.m3u8")])])
        p = ConfiguredProvider("API", "json_lookup", "https://example.invalid/lookup?region=IN&tmdb_id=99", reader=reader)
        self.assertEqual(p.streams("movie", 12)[0].provider, "API")
        self.assertTrue(p.streams("movie", 12)[0].url.endswith("/new.m3u8"))
        self.assertEqual(reader.call_count, 2)
        query = parse_qs(urlsplit(reader.call_args.args[0]).query)
        self.assertEqual(query, {"kind": ["movie"], "tmdb_id": ["12"], "region": ["IN"]})

    def test_episode_exact_matching(self):
        records = [record(kind="tv", season=2, episode=1), record(kind="tv", season=2, episode=2),
                   record(kind="tv", season=1, episode=1), record()]
        reader = Mock(return_value=json.dumps({"streams": records}))
        p = ConfiguredProvider("TV", "json_lookup", "https://example.invalid/tv", reader=reader)
        self.assertEqual(len(p.streams("tv", 12, 2, 1)), 1)
        query = parse_qs(urlsplit(reader.call_args.args[0]).query)
        self.assertEqual(query["season"], ["2"])
        self.assertEqual(query["episode"], ["1"])

    def test_expired_and_invalid(self):
        records = [record(expires_at="2000-01-01T00:00:00Z"),
                   record(expires_at="nonsense"),
                   record(expires_at="2099-01-01T00:00:00Z"),
                   record(url="file:///private"),
                   record(tmdb_id=99)]
        p = ConfiguredProvider("Feed", "json_feed", "/fixture", reader=Mock(return_value=json.dumps(records)))
        self.assertEqual(len(p.streams("movie", 12)), 1)
        self.assertEqual(len(p.all_streams()), 2)

    def test_explicit_html_data_block(self):
        html = '<video src="https://example.invalid/ignore.mp4"></video><script type="application/json" id="maktala-streams">' + json.dumps([record()]) + '</script>'
        p = ConfiguredProvider("HTML", "html_lookup", "https://example.invalid/page", reader=Mock(return_value=html))
        self.assertEqual(len(p.streams("movie", 12)), 1)
        self.assertEqual(p.all_streams(), [])
        with self.assertRaises(ValueError):
            parse_records('<iframe src="https://example.invalid"></iframe>', html=True)

    def test_fallback_dedup(self):
        p = ConfiguredProvider("One", "json_feed", "/fixture", reader=Mock(return_value=json.dumps([record()])))
        q = ConfiguredProvider("Two", "json_feed", "/fixture", reader=Mock(return_value=json.dumps([record()])))
        bad = ConfiguredProvider("Broken", "json_feed", "/bad", reader=Mock(side_effect=OSError()))
        for parallel in (True, False):
            streams, errors = Manager([bad, p, q], concurrent=parallel).streams("movie", 12)
            self.assertEqual((len(streams), errors), (1, 1))
            self.assertEqual(streams[0].provider, "One")

    def test_configuration_independent_validation(self):
        data = {"providers": [
            {"name": "Good", "type": "json_feed", "location": "/feed"},
            {"name": "Disabled", "type": "json_feed", "location": "/feed", "enabled": False},
            {"name": "Bad", "type": "html_lookup", "location": "file:///bad"},
        ]}
        providers, errors = load_config("/config", lambda _: json.dumps(data))
        self.assertEqual((len(providers), errors), (1, 1))
        self.assertEqual(providers[0].name, "Good")

    def test_bad_provider_response(self):
        with self.assertRaises(ValueError):
            parse_records('{"error":"unavailable"}')
