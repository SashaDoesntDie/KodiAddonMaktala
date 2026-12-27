import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1] / "plugin.video.maktala"
sys.path.insert(0, str(ROOT))
from resources.lib.providers.library import LibraryProvider, LibraryManager, parse_library, load_libraries
from resources.lib.resolvers.manager import ResolverManager, DocumentedResolver
from resources.lib.providers.configured import load_config

def source(url="https://example.invalid/video.mp4", **args):
    return {"title": "Source", "url": url, "format": "mp4", **args}

def title(content_id="movie1", **args):
    return {"content_id": content_id, "title": "Fixture", "kind": "movie",
            "language": "te", "release_date": "2026-01-02", "streams": [source()], **args}

def response(*rows):
    return json.dumps({"titles": list(rows)})

class LibraryTests(unittest.TestCase):
    def test_browse_and_refresh(self):
        reader = Mock(side_effect=[response(title()), response(title(streams=[source("https://example.invalid/new.mp4")]))])
        p = LibraryProvider("Fixture", "library_json", "/fixture", reader=reader)
        t = p.browse("movie", "te", "fix")[0]
        streams, errors = LibraryManager([p]).play(t.key)
        self.assertEqual(errors, 0)
        self.assertTrue(streams[0].url.endswith("/new.mp4"))
        self.assertEqual(reader.call_count, 2)

    def test_filters_and_order(self):
        data = response(title(), title("2", language="hi", release_date="2026-01-03"),
                        title("3", language="ta"), title("4", kind="tv", season=1, episode=2),
                        title("bad", kind="tv"))
        p = LibraryProvider("Fixture", "library_json", "/fixture", reader=lambda *_: data)
        self.assertEqual([x.content_id for x in LibraryManager([p]).browse("movie")[0]], ["2", "movie1"])
        self.assertEqual(len(p.browse("tv", "te")), 1)
        self.assertEqual(p.browse(query="absent"), [])

    def test_html_requires_opt_in(self):
        html = '<script id="maktala-catalog" type="application/json">' + response(title()) + '</script>'
        p = LibraryProvider("HTML", "library_html", "/fixture", reader=lambda *_: html)
        self.assertEqual(len(p.browse()), 1)
        with self.assertRaises(ValueError):
            parse_library('<a href="https://example.invalid/video.mp4">Video</a>', html=True)

    def test_documented_lookup_matches_exact_id(self):
        data = {"streams": [source(content_id="unrelated"), source("https://example.invalid/right.mp4", content_id="movie1")]}
        reader = Mock(side_effect=[response(title(streams=[])), response(title(streams=[])), json.dumps(data)])
        p = LibraryProvider("Fixture", "library_json", "/fixture", "https://example.invalid/lookup?region=IN", reader=reader)
        t = p.browse()[0]
        streams, errors = LibraryManager([p]).play(t.key)
        self.assertEqual((len(streams), errors), (1, 0))
        self.assertTrue(streams[0].url.endswith("/right.mp4"))
        self.assertEqual(parse_qs(urlsplit(reader.call_args.args[0]).query), {"region": ["IN"], "content_id": ["movie1"]})

    def test_resolver_fallback(self):
        endpoint = DocumentedResolver("https://example.invalid/api", reader=Mock(side_effect=OSError()))
        streams, errors = ResolverManager(documented=endpoint).resolve("movie1", [source()], "Provider")
        self.assertEqual((len(streams), errors), (1, 1))

    def test_unmatched_key(self):
        p = LibraryProvider("Fixture", "library_json", "/fixture", reader=lambda *_: response(title()))
        self.assertEqual(LibraryManager([p]).play("removed"), ([], 0))

    def test_config_compatibility(self):
        config = json.dumps({"providers":[{"name":"New", "type":"library_json", "location":"/lib"},
             {"name":"Old", "type":"json_feed", "location":"/old"}]})
        self.assertEqual(len(load_libraries("/config", lambda _: config)[0]), 1)
        old, errors = load_config("/config", lambda _: config)
        self.assertEqual((len(old), errors), (1, 0))

    def test_bundled_samples(self):
        records = json.loads((ROOT / "resources/data/playback-tests.json").read_text())
        streams, errors = ResolverManager().resolve("test", records, "demo")
        self.assertEqual((len(streams), errors), (3, 0))
        self.assertEqual({s.format for s in streams}, {"mp4", "hls"})
