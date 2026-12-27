import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin.video.maktala"))
sys.path.insert(0, str(ROOT))
from resources.lib.core import Cache, http_url, route
from resources.lib.tmdb import TMDB
from resources.lib.providers.base import Stream
from resources.lib.providers.catalog import Catalog
from resources.lib.providers.iptv import parse_m3u
from resources.lib.providers.manager import Manager
from scripts.build import build

class CoreTests(unittest.TestCase):
    def test_url_validation(self):
        for url in ("file:///tmp/x", "https://", "https://user:pass@example.org/a", "https://example.org/a|User-Agent=x"):
            self.assertFalse(http_url(url))
        self.assertTrue(http_url("https://example.org/a.mp4?token=abcdef"))

    def test_formats(self):
        for suffix, expected in (("mp4", "mp4"), ("m3u8", "hls"), ("mpd", "dash")):
            self.assertEqual(Stream.from_record({"url": "https://example.org/a." + suffix + "?x=1"}).format, expected)
        with self.assertRaises(ValueError):
            Stream.from_record({"url": "https://example.org/a.html"})

    def test_route(self):
        self.assertIn("query=A%26B", route("plugin://test/", "search", query="A&B"))

    def test_cache(self):
        with tempfile.TemporaryDirectory() as d:
            cache = Cache(d)
            loader = Mock(return_value={"ok": True})
            self.assertEqual(cache.get("key", loader), cache.get("key", loader))
            loader.assert_called_once()

    def test_catalog_match(self):
        catalog = Catalog("example", lambda _: json.dumps([
            {"kind": "tv", "tmdb_id": 8, "season": 2, "episode": 3, "url": "https://example.org/a.m3u8"},
            {"kind": "tv", "tmdb_id": 8, "season": 2, "episode": 4, "url": "https://example.org/b.mp4"},
            {"kind": "movie", "tmdb_id": 8, "url": "https://example.org/c.mp4"},
            {"kind": "movie", "tmdb_id": 8, "url": "file:///bad"}
        ]))
        self.assertEqual(len(catalog.streams("tv", 8, 2, 3)), 1)
        self.assertEqual(len(catalog.streams("movie", 8)), 1)
        self.assertEqual(len(catalog.all_streams()), 3)
        broken = Mock()
        broken.streams.side_effect = RuntimeError()
        streams, errors = Manager([broken, catalog, catalog]).streams("movie", 8)
        self.assertEqual((len(streams), errors), (1, 1))

    def test_iptv(self):
        items = parse_m3u('#EXTM3U\n#EXTINF:-1 tvg-language="Telugu",Channel, HD\nhttps://example.org/channel.m3u8\n#EXTINF:-1,Invalid\nfile:///bad\n')
        self.assertEqual(len(items), 1)
        self.assertEqual((items[0].language, items[0].title), ("te", "Channel, HD"))

    def test_tmdb(self):
        response = {"total_pages": 2, "results": [{"original_language": "te"}, {"original_language": "hi"}]}
        transport = Mock(return_value=json.dumps(response).encode())
        with tempfile.TemporaryDirectory() as d:
            client = TMDB("secret", Cache(d), "IN", transport)
            client.latest("movie", "te", 2)
            url, headers = transport.call_args.args
            self.assertIn("with_original_language=te", url)
            self.assertIn("primary_release_date.lte=", url)
            self.assertEqual(headers["Authorization"], "Bearer secret")
            self.assertEqual(len(client.search("tv", "test", "hi")["results"]), 1)
            with self.assertRaises(ValueError):
                TMDB("", Cache(d)).latest("movie", "te")

class BuildTests(unittest.TestCase):
    def test_repository(self):
        build()
        out = ROOT / "dist"
        xml = (out / "addons.xml").read_bytes()
        self.assertEqual((out / "addons.xml.md5").read_text(), hashlib.md5(xml).hexdigest())
        entries = ET.fromstring(xml).findall("addon")
        self.assertEqual(len(entries), 2)
        for add in entries:
            name, version = add.attrib["id"], add.attrib["version"]
            zpath = out / name / f"{name}-{version}.zip"
            with zipfile.ZipFile(zpath) as z:
                self.assertIsNone(z.testzip())
                self.assertIn(name + "/addon.xml", z.namelist())
                self.assertTrue(all(x.startswith(name + "/") for x in z.namelist()))
                self.assertFalse(any("__pycache__" in x for x in z.namelist()))
                self.assertEqual(ET.fromstring(z.read(name + "/addon.xml")).attrib, add.attrib)
        self.assertIn("https://sashadoesntdie.github.io/KodiAddonMaktala/", xml.decode())

if __name__ == "__main__":
    unittest.main()
