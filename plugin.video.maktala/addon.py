"""Kodi entry point. All network and storage work is performed on-device."""
import hashlib
import sys
from pathlib import Path
from urllib.parse import parse_qs

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

from resources.lib.core import Cache, LANGUAGES, route, MAX_BYTES
from resources.lib.tmdb import TMDB
from resources.lib.providers.base import Stream
from resources.lib.providers.iptv import IPTV
from resources.lib.providers.manager import Manager
from resources.lib.providers.configured import ConfiguredProvider, load_config
from resources.lib.core import http_url
from resources.lib.providers.library import LibraryManager, load_libraries
from resources.lib.resolvers.manager import DirectResolver
import json

BASE = sys.argv[0]
HANDLE = int(sys.argv[1])
ADDON = xbmcaddon.Addon()
DIALOG = xbmcgui.Dialog()

def setting(key):
    return ADDON.getSetting(key).strip()

def read_local(path):
    if not path:
        raise ValueError("No source configured")
    file = xbmcvfs.File(path)
    try:
        if file.size() > MAX_BYTES:
            raise ValueError("Source exceeds size limit")
        return file.read(MAX_BYTES + 1).lstrip("\ufeff")
    finally:
        file.close()

def tmdb():
    folder = Path(xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))) / "tmdb-cache"
    return TMDB(setting("tmdb_token"), Cache(folder), setting("region") or "IN")

def item(label, action, folder=True, art=None, info=None, **params):
    li = xbmcgui.ListItem(label=label)
    if art:
        li.setArt(art)
    if info:
        tag = li.getVideoInfoTag()
        tag.setTitle(info.get("title", label))
        tag.setPlot(info.get("overview", ""))
        date = info.get("release_date") or info.get("first_air_date") or info.get("air_date") or ""
        if len(date) >= 4 and date[:4].isdigit():
            tag.setYear(int(date[:4]))
        if info.get("vote_average"):
            tag.setRating(float(info["vote_average"]))
    if not folder:
        li.setProperty("IsPlayable", "true")
    xbmcplugin.addDirectoryItem(HANDLE, route(BASE, action, **params), li, folder)

def finish(content="files"):
    xbmcplugin.setContent(HANDLE, content)
    xbmcplugin.endOfDirectory(HANDLE)

def art(data):
    return {k: "https://image.tmdb.org/t/p/" + size + data[field]
            for k, size, field in (("poster", "w500", "poster_path"), ("fanart", "w780", "backdrop_path"),
                                   ("thumb", "w500", "still_path")) if data.get(field)}

def home():
    item("Provider movies", "library_languages", kind="movie")
    item("Provider TV episodes", "library_languages", kind="tv")
    item("Search provider library", "library_search")
    item("Playback tests (no setup)", "playback_tests")
    item("Latest movies", "languages", kind="movie")
    item("Latest TV series", "languages", kind="tv")
    item("Search movies", "search_languages", kind="movie")
    item("Search TV series", "search_languages", kind="tv")
    item("My authorized catalog", "catalog")
    item("Playback providers", "providers")
    item("Live TV", "live_languages")
    item("Play authorized direct URL", "direct", folder=False)
    item("Settings", "settings")
    item("About / TMDB attribution", "about")
    finish()

def languages(kind, action):
    for code, name in LANGUAGES.items():
        item(name, action, kind=kind, language=code)
    if action == "search":
        item("All languages", action, kind=kind, language="")
    finish()

def list_titles(kind, language, page, query=None):
    client = tmdb()
    data = client.latest(kind, language, page) if query is None else client.search(kind, query, language, page)
    for entry in data.get("results", []):
        if entry.get("original_language") not in LANGUAGES:
            continue
        name = entry.get("title") or entry.get("name") or "Untitled"
        date = entry.get("release_date") or entry.get("first_air_date") or ""
        label = f"{name} ({date[:4]})" if date else name
        item(label, "play" if kind == "movie" else "seasons", folder=kind != "movie",
             art=art(entry), info={**entry, "title": name}, kind=kind, id=entry["id"])
    if page < min(500, data.get("total_pages", 0)):
        args = dict(kind=kind, language=language, page=page + 1)
        if query is not None:
            args["query"] = query
        item("Next page", "titles" if query is None else "search", **args)
    finish("movies" if kind == "movie" else "tvshows")

def seasons(tmdb_id):
    data = tmdb().details("tv", tmdb_id)
    for s in data.get("seasons", []):
        item(s.get("name", "Season"), "episodes", art=art(s), info=s,
             id=tmdb_id, season=s["season_number"])
    finish("seasons")

def episodes(tmdb_id, season):
    data = tmdb().season(tmdb_id, season)
    for e in data.get("episodes", []):
        label = f'E{e["episode_number"]:02d} - {e.get("name", "")}'
        item(label, "play", folder=False, art=art(e), info=e, kind="tv", id=tmdb_id,
             season=season, episode=e["episode_number"])
    finish("episodes")

def failure(message=None):
    if message:
        DIALOG.ok("Maktala", message)
    xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())

def resolve(stream):
    li = xbmcgui.ListItem(path=stream.url)
    li.setContentLookup(False)
    if stream.format == "dash":
        if not xbmc.getCondVisibility("System.HasAddon(inputstream.adaptive)"):
            failure("Install and enable InputStream Adaptive from the official Kodi repository to play DASH.")
            return
        li.setMimeType("application/dash+xml")
        li.setProperty("inputstream", "inputstream.adaptive")
    elif stream.format == "hls":
        li.setMimeType("application/vnd.apple.mpegurl")
    else:
        li.setMimeType("video/mp4")
    xbmcplugin.setResolvedUrl(HANDLE, True, li)

def select_stream(streams):
    if not streams:
        failure("No authorized source returned a matching stream for this title. Check your providers or catalog.")
        return
    if len(streams) == 1:
        resolve(streams[0])
        return
    options = [" | ".join(x for x in (s.provider, s.title, s.language, s.quality, s.format) if x) for s in streams]
    selected = DIALOG.select("Choose playback source", options)
    if selected < 0:
        failure()
    else:
        resolve(streams[selected])

def provider_manager():
    providers, errors = [], 0
    if setting("catalog"):
        providers.append(ConfiguredProvider("My catalog", "json_feed", setting("catalog"), read_local))
    try:
        extra, invalid = load_config(setting("provider_config"), read_local)
        providers.extend(extra)
        errors += invalid
    except Exception:
        errors += 1
    # Kodi VFS file operations remain on the main thread if any local feed is used.
    remote_only = all(http_url(p.location) for p in providers)
    return Manager(providers, concurrent=remote_only), errors

def show_providers():
    manager, errors = provider_manager()
    libraries, lib_errors = library_manager()
    errors += lib_errors
    lines = [p.name + " : " + p.mode for p in manager.providers + libraries.providers]
    if errors:
        lines.append(f"{errors} invalid configuration(s).")
    if not lines:
        lines.append("No providers configured. Open Settings to add a catalog or provider configuration.")
    lines.append("Provider availability is checked when you select a title.")
    DIALOG.ok("Maktala providers", "\n".join(lines))
    finish()

def play(kind, tmdb_id, season=None, episode=None):
    manager, config_errors = provider_manager()
    if not manager.providers:
        failure("Configure an authorized catalog or provider configuration in Settings first." if not config_errors else "Provider configuration is invalid. Check Settings.")
        return
    streams, errors = manager.streams(kind, tmdb_id, season, episode)
    if (errors or config_errors) and not streams:
        failure("No matching stream found; one or more providers were unavailable or misconfigured.")
        return
    select_stream(streams)

def fingerprint(stream):
    return hashlib.sha256((stream.url + "\0" + stream.format).encode()).hexdigest()

def catalog_streams():
    manager, config_errors = provider_manager()
    streams, errors = manager.all_streams()
    return streams, errors + config_errors

def my_catalog():
    streams, errors = catalog_streams()
    if not streams:
        DIALOG.ok("Maktala", "No catalog entries found. Configure a JSON feed in Settings." if not errors else "Catalog unavailable. Check your provider configuration.")
    for s in streams:
        if s.language and s.language not in LANGUAGES:
            continue
        item(" | ".join(x for x in (s.provider, s.title, s.language, s.quality) if x), "catalog_play",
             folder=False, key=fingerprint(s))
    finish()

def library_manager():
    try:
        providers, errors = load_libraries(setting("provider_config"), read_local)
        return LibraryManager(providers), errors
    except Exception:
        return LibraryManager([]), 1

def library_languages(kind):
    for code, name in LANGUAGES.items():
        item(name, "library_browse", kind=kind, language=code)
    item("All supported languages", "library_browse", kind=kind)
    finish()

def library_browse(kind="", language="", query="", page=1):
    manager, config_errors = library_manager()
    titles, errors = manager.browse(kind, language, query)
    if not titles:
        DIALOG.ok("Maktala", "No matching provider titles. Configure a compatible library source in Settings." if not errors + config_errors else "Provider library unavailable or misconfigured.")
    start = (page - 1) * 50
    for t in titles[start:start+50]:
        label = f"{t.title} ({t.date[:4]})" if t.date else t.title
        if t.kind == "tv":
            label += f" S{t.season:02d}E{t.episode:02d}"
        item(label + " | " + LANGUAGES[t.language], "library_play", folder=False, key=t.key)
    if start + 50 < len(titles):
        item("Next page", "library_browse", kind=kind, language=language, query=query, page=page+1)
    finish()

def library_play(key):
    manager, config_errors = library_manager()
    streams, errors = manager.play(key)
    if not streams and (errors + config_errors):
        failure("No playable result; one or more provider requests failed.")
    else:
        select_stream(streams)

def demo_streams():
    # Built-in public test links; not a catalogue of commercial films.
    path = Path(xbmcvfs.translatePath(ADDON.getAddonInfo("path"))) / "resources" / "data" / "playback-tests.json"
    records = json.loads(path.read_text(encoding="utf-8"))
    return DirectResolver().resolve(records, "Public playback test")

def playback_tests():
    for s in demo_streams():
        item(s.title, "demo_play", folder=False, key=fingerprint(s))
    finish()

def live_languages():
    for code, name in LANGUAGES.items():
        item(name, "live", language=code)
    item("Unspecified language", "live", language="")
    finish()

def live_channels():
    if not setting("playlist"):
        return []
    return IPTV(setting("playlist"), read_local).channels()

def live(language):
    if not setting("playlist"):
        DIALOG.ok("Maktala", "Configure an authorized M3U playlist in Settings.")
    for s in live_channels():
        if s.language == language:
            item(s.title, "live_play", folder=False, key=fingerprint(s))
    finish()

def play_key(key, streams):
    select_stream([s for s in streams if fingerprint(s) == key])

def direct():
    url = DIALOG.input("Enter authorized MP4, HLS or DASH URL").strip()
    if not url:
        failure()
        return
    formats = ["Auto (from file extension)", "MP4", "HLS", "DASH"]
    idx = DIALOG.select("Stream format", formats)
    if idx < 0:
        failure()
        return
    record = {"url": url}
    if idx:
        record["format"] = formats[idx].lower()
    resolve(Stream.from_record(record))

def dispatch(params):
    action = params.get("action", "home")
    kind = params.get("kind", "movie")
    lang = params.get("language", "")
    page = max(1, min(500, int(params.get("page", "1"))))
    if action == "home":
        home()
    elif action == "library_languages":
        library_languages(kind)
    elif action == "library_browse":
        library_browse(params.get("kind", ""), lang, params.get("query", ""), page)
    elif action == "library_search":
        query = DIALOG.input("Search provider titles").strip()
        if query:
            library_browse(query=query)
        else:
            finish()
    elif action == "library_play":
        library_play(params["key"])
    elif action == "playback_tests":
        playback_tests()
    elif action == "demo_play":
        play_key(params["key"], demo_streams())
    elif action == "languages":
        languages(kind, "titles")
    elif action == "search_languages":
        languages(kind, "search")
    elif action == "titles":
        list_titles(kind, lang, page)
    elif action == "search":
        query = params.get("query") or DIALOG.input("Search titles").strip()
        if query:
            list_titles(kind, lang, page, query)
        else:
            finish()
    elif action == "seasons":
        seasons(int(params["id"]))
    elif action == "episodes":
        episodes(int(params["id"]), int(params["season"]))
    elif action == "play":
        play(kind, int(params["id"]), int(params["season"]) if "season" in params else None,
             int(params["episode"]) if "episode" in params else None)
    elif action == "catalog":
        my_catalog()
    elif action == "catalog_play":
        play_key(params["key"], catalog_streams()[0])
    elif action == "providers":
        show_providers()
    elif action == "live_languages":
        live_languages()
    elif action == "live":
        live(lang)
    elif action == "live_play":
        play_key(params["key"], live_channels())
    elif action == "direct":
        direct()
    elif action == "settings":
        ADDON.openSettings()
        finish()
    elif action == "about":
        DIALOG.ok("Maktala", "This product uses the TMDB API but is not endorsed or certified by TMDB. Metadata: themoviedb.org. Playback: your authorized sources only.")
        finish()
    else:
        raise ValueError("Unknown menu action")

def run():
    params = {k: v[-1] for k, v in parse_qs(sys.argv[2][1:] if len(sys.argv) > 2 else "", keep_blank_values=True).items()}
    try:
        dispatch(params)
    except Exception as exc:
        # Never log raw URLs, tokens, or exception messages from remote endpoints.
        xbmc.log("Maktala error: " + type(exc).__name__, xbmc.LOGERROR)
        message = "Unable to complete the request. Check settings, source format and network connectivity."
        if params.get("action") in ("play", "catalog_play", "live_play", "direct", "library_play", "demo_play"):
            failure(message)
        else:
            DIALOG.ok("Maktala", message)
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False)

if __name__ == "__main__":
    run()
