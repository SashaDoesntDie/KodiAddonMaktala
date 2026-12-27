# Codex project instructions

- Keep addon ID plugin.video.maktala and repository ID repository.maktala stable.
- Target Kodi 21+ Android/macOS; avoid platform-specific paths, use xbmcvfs for Kodi files.
- Keep pure Python services independent of Kodi and use standard library where possible.
- Add providers only for documented, authorized access. Never bypass DRM or access controls, or scrape unauthorized sources. Do not store tokens, private feeds or stream URLs in Git.
- Preserve exact TMDB identifiers for matching; do not imply metadata is a stream.
- Never log private URLs or credentials. UI navigation must terminate directory listings or resolve playback on every path.
- Before committing run python3 -m unittest discover -s tests -v and python3 scripts/build.py. Tests must not require network or Kodi.
- Bump relevant addon.xml version for each released update. Pages deployment uses GitHub Actions and the exact project URL in repository.maktala/addon.xml.
- Document untested functionality and verify real-device behavior before calling playback supported.
