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
