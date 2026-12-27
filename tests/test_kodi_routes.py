"""Mock Kodi modules to exercise routing, not actual player/network behavior."""
import importlib.util
import sys
import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "plugin.video.maktala"
sys.path.insert(0, str(ROOT))
from resources.lib.providers.base import Stream

class KodiTests(unittest.TestCase):
    def setUp(self):
        self.modules = {name: MagicMock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs")}
        self.modules["xbmcaddon"].Addon.return_value.getSetting.return_value = ""
        self.patch = patch.dict(sys.modules, self.modules)
        self.patch.start()
        self.argv = patch.object(sys, "argv", ["plugin://plugin.video.maktala/", "42", ""])
        self.argv.start()
        spec = importlib.util.spec_from_file_location("maktala_entry", ROOT / "addon.py")
        self.app = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.app)

    def tearDown(self):
        self.argv.stop()
        self.patch.stop()

    def test_home(self):
        self.app.dispatch({})
        self.assertGreaterEqual(self.modules["xbmcplugin"].addDirectoryItem.call_count, 8)
        self.modules["xbmcplugin"].endOfDirectory.assert_called_once()

    def test_movie_listing(self):
        with patch.object(self.app, "tmdb") as client:
            client.return_value.latest.return_value = {"results": [{"id": 1, "title": "Test", "original_language": "te"}], "total_pages": 2}
            self.app.dispatch({"action": "titles", "kind": "movie", "language": "te"})
        calls = self.modules["xbmcplugin"].addDirectoryItem.call_args_list
        self.assertIn("action=play", calls[0].args[1])
        self.assertIn("page=2", calls[1].args[1])

    def test_resolve_formats(self):
        for fmt in ("mp4", "hls", "dash"):
            self.modules["xbmc"].getCondVisibility.return_value = True
            self.app.resolve(Stream("Test", "https://example.org/test", fmt))
            self.assertTrue(self.modules["xbmcplugin"].setResolvedUrl.call_args.args[1])
        self.modules["xbmc"].getCondVisibility.return_value = False
        self.app.resolve(Stream("Test", "https://example.org/test", "dash"))
        self.assertFalse(self.modules["xbmcplugin"].setResolvedUrl.call_args.args[1])

    def test_unconfigured_playback(self):
        self.app.dispatch({"action": "play", "id": "1", "kind": "movie"})
        self.assertFalse(self.modules["xbmcplugin"].setResolvedUrl.call_args.args[1])

    def test_configured_provider_playback(self):
        from resources.lib.providers.configured import ConfiguredProvider
        import json
        record = {"kind": "movie", "tmdb_id": 12, "title": "Fixture", "url": "https://example.invalid/a.mp4", "format": "mp4"}
        provider = ConfiguredProvider("Test API", "json_lookup", "https://example.invalid/api", reader=lambda *_: json.dumps([record]))
        with patch.object(self.app, "load_config", return_value=([provider], 0)), patch.object(self.app, "setting", side_effect=lambda key: "config.json" if key == "provider_config" else ""):
            self.app.dispatch({"action": "play", "id": "12", "kind": "movie"})
        self.assertTrue(self.modules["xbmcplugin"].setResolvedUrl.call_args.args[1])

    def test_demo_menu_playback(self):
        from resources.lib.providers.base import Stream
        self.modules["xbmcvfs"].translatePath.return_value = str(ROOT)
        self.app.dispatch({"action": "playback_tests"})
        calls = self.modules["xbmcplugin"].addDirectoryItem.call_args_list
        self.assertEqual(len(calls), 3)
        from urllib.parse import parse_qs, urlsplit
        params = {k: v[0] for k,v in parse_qs(urlsplit(calls[0].args[1]).query).items()}
        self.app.dispatch(params)
        self.assertTrue(self.modules["xbmcplugin"].setResolvedUrl.call_args.args[1])
