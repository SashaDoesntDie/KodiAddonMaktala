# Maktala Kodi add-on

A personal video add-on for Kodi 21+ (Omega and later), designed for Android projectors and macOS. No media server or video hosting is required. GitHub Pages serves **only code ZIPs and repository metadata**.

## What works in the implementation
- Recent movie and first-air TV series discovery via TMDB, original-language categories English, Hindi, Telugu; search, posters, seasons and episodes.
- Playback of user-authorized HTTP(S) MP4 and HLS URLs through Kodi; clear DASH via InputStream Adaptive (install/enable separately).
- Exact TMDB ID matching against your private JSON catalog, including season/episode, language and quality labels; separate catalog browsing without TMDB.
- Authorized M3U IPTV channel listings filtered by explicit language, or unspecified language.
- Local TMDB metadata cache, provider isolation, settings, error handling, and automated repository builds.
- Direct URL playback independent of TMDB, for testing with a stream you are permitted to use.

**No bundled movie/TV sources, no MovieRulz/DesiCinemas integration, no scraping, no DRM/authentication bypass and no automatic acquisition of new title streams.** New TMDB listings do not imply streams are available. You need a compatible authorized provider catalog (which can itself be updated by its owner) or individual authorized URLs. Dubbed audio labels may be supplied by your catalog; TMDB discovery is original-language only. Search's "All languages" means the three supported languages combined. No country bypass, OTT logins, EPG, subtitles download or quality transcoding is implemented. Kodi handles available audio/subtitle tracks and playback.

## Local build and tests

Requires Python 3.9+ (development CI uses 3.11); no pip packages needed.

    python3 -m unittest discover -s tests -v
    python3 scripts/build.py

Output under dist/:
- repository.maktala/repository.maktala-1.0.0.zip
- plugin.video.maktala/plugin.video.maktala-1.0.0.zip
- addons.xml and addons.xml.md5
- browsable HTML index pages

Tests mock Kodi/TMDB and validate packaging, not real projector playback. Kodi 21+ is targeted, not live-device certified. Test on desktop before the projector.

## Publish from your Mac

Download KodiAddonMaktala-source.zip from the chat. The ZIP contains project files at its root. If you have not already cloned the repo:

    mkdir -p "$HOME/Documents/Python Projects"
    cd "$HOME/Documents/Python Projects"
    git clone https://github.com/SashaDoesntDie/KodiAddonMaktala.git

Then (if the repo is empty or contains only your initialization files):

    cd "$HOME/Documents/Python Projects/KodiAddonMaktala"
    unzip -o "$HOME/Downloads/KodiAddonMaktala-source.zip" -d .
    python3 -m unittest discover -s tests -v
    python3 scripts/build.py
    git status
    git add .
    git commit -m "Implement Maktala Kodi addon and repository"
    git branch -M main
    git push -u origin main

If you have existing edits, extract to a temporary directory instead and merge manually rather than overwriting them. Do not force push. If GitHub rejects the push, authenticate with GitHub CLI or your configured credential helper; never commit credentials.

On GitHub open Settings > Pages > Build and deployment > Source > GitHub Actions (not Deploy from a branch). In Actions, run "Test and publish Kodi repository" manually if the initial run failed before Pages was enabled. Wait for the deploy job's green check. The intended URL is:
https://sashadoesntdie.github.io/KodiAddonMaktala/

Check that /addons.xml and /repository.maktala/repository.maktala-1.0.0.zip return successfully before installing.

## Install on Kodi

Quick test: install dist/plugin.video.maktala/plugin.video.maktala-1.0.0.zip directly. Transfer it to the device or install on desktop.
For updates: after Pages publishes, download the repository ZIP from the Pages URL. In Kodi, enable Settings > System > Add-ons > Unknown sources; then Settings > Add-ons > Install from ZIP file. Select the downloaded repository ZIP (or add the Pages URL under File manager > Add source and browse its folder). Then Install from repository > Maktala Repository > Video add-ons > Maktala > Install.
Open Home > Add-ons > Video add-ons > Maktala.
InputStream Adaptive is optional; install/enable the official Kodi add-on if using DASH.
When releasing changes increment the version in the relevant addon.xml before pushing to main. Kodi compares versions to determine updates. The build publishes the current versions only; maintain version history via Git tags if desired.

## Configure sources privately

Open Maktala > Settings. Obtain a TMDB API read access token at https://www.themoviedb.org/settings/api and enter it in Kodi, not GitHub. Set region (default IN). TMDB API terms and attribution apply; this product uses the TMDB API but is not endorsed or certified by TMDB. See https://developer.themoviedb.org/docs/faq and use the required approved logo/attribution before wider distribution.

Copy examples/catalog.example.json and examples/playlist.example.m3u to a private location outside the repository. Example URLs are intentionally nonfunctional. Replace them with actual authorized media URLs and set the paths or HTTPS URLs in Settings. On Android grant Kodi access to the chosen local folder. Local paths may be Kodi VFS paths. No stream URLs, credentials or playlists should be committed to a public repo. HTTP URLs are supported for trusted local media, but HTTPS is preferable.

JSON catalog: array of objects with kind ("movie"/"tv"), numeric TMDB ID, title, URL, optional format ("mp4"/"hls"/"dash"), language ("en"/"hi"/"te") and quality. TV requires integer season and episode. Exact IDs prevent title collisions. For extensionless URL specify format. Current provider accepts direct URLs only, not web pages or embedded players. No custom auth headers or cookies are supported. Live M3U entries must have EXTINF followed by a direct URL with recognized extension; optional tvg-language="Telugu" (or Hindi/English). Not tagged: browse "Unspecified language".

First test with direct URL: Maktala > Play authorized direct URL, paste your permitted MP4/HLS/DASH URL and select format. Then configure catalog and test it without TMDB. Finally set TMDB token and check exact title matching.

## Troubleshooting

- Empty metadata: check token and network (Kodi log contains sanitized exception class); latest TV means first-air date, not newest episodes across existing shows.
- No sources: matching ID/season/episode is missing from your catalog. Add the authorized direct URL. No automatic stream lookup is included.
- DASH fails: install InputStream Adaptive and use a supported clear manifest; DRM not implemented.
- Repository unavailable: ensure Pages deploy succeeded, URLs are exact and version increased.
- Playback fails: confirm source permits external playback and URL has not expired. Some providers need authentication or unsupported codecs.

## Development

Core and provider modules have no Kodi dependency. addon.py is the entry point; build script generates the repository. See AGENTS.md.
