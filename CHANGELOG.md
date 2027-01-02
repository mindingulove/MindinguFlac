# Changelog

All notable changes to Mindinguflac are documented here.

---
## [1.5.3] — 2027-01-01

- Update Monochrome to the current Jukebox catalog and playback descriptor API, including source IDs, recording-ID fallback, and legacy ID normalization.
- Run Monochrome verification in app-owned native views and show upstream stream errors without repeated reconnect loops.
- Show Mornye's native verification window when background verification needs manual input.
- Refresh torrent provider searches and migrate retired source selections.
- Publish Android ARM64 build 63 with version 1.5.3 and the existing update signing certificate.

## [1.5] — 2026-11-28

- Introduce MindinguNet profiles, friend invitations, nearby requests, listening activity and direct messages.
- Add Mindingu Jam shared queues and playback synchronization using each participant's own music source.
- Add profile cards and Android sharing through messaging and email apps.
- Share any song directly with a friend from its track menu; the song appears as a card in the conversation and waits for delivery when needed.
- Fix Android profile photo selection.
- Allow Android WebView to read photo-picker content URIs and use an image-element decoder when `createImageBitmap` is unavailable.
- Keep fallback profile initials centered; friend-row subtitle styles no longer leak onto avatars.
- Preserve friends' shared listening artwork and fill missing covers without delaying playback.
- Support placeholder HTTPS profile invitations and Android's manual supported-link setting, without a hosted website.
- Keep friend invitations pending until their handler is ready, refresh friend lists after changes, and show native alerts for new friends and messages.
- Keep the profile tray header fixed below the status bar while its contents scroll, and dismiss the tray with a rightward swipe.
- Detect newer Android build numbers within the same release and notify when they are available.
- Keep video caching optional, with offline saves retained separately.

## [1.4.5] — 2026-11-28

- Make track titles select songs on an album page while retaining album links everywhere else.

## [1.4.4] — 2026-11-28

- Update Mornye to 2.2.5 and the Tidal provider, with the required utilities extension.
- Use YouTube directly for playback when Mornye fails, without trying Monochrome.
- Show provider verification in Mindinguflac on macOS and Android, with an Android notification and themed confirmation.
- Refresh Recently Played when selecting a track or receiving listening history from a paired device.
- Notify about new GitHub releases on macOS, Windows and Android.

## [1.4.3] — 2026-11-25

### Fixed
- Android: with the app minimized, the next song in the queue loaded but stayed paused and the notification controls disappeared. The playback service is now kept running between songs.

## [1.4.2] — 2026-11-24

### Added
- Optional volume normalization in Playback settings, with adaptive level matching for browser and native playback on desktop and Android. The preference is saved; music files are unchanged.
- Android: open Spotify links (or Share > Mindinguflac) straight into the running app.
- Android: track progress on the Glyph lights of Nothing phones, and music controls in Google Maps.

### Fixed
- YouTube downloads failed with "The page needs to be reloaded" when signed in to YouTube: yt-dlp updated to 2026.11.23 (desktop and Android), and that error now triggers the retry without the YouTube session.

### Changed
- ytmusicapi updated to 1.12.4 (YouTube Music catalog search) on desktop and Android.

## [1.4.1] — 2026-11-03

### Added
- Mornye failures fall back to Monochrome, then to YouTube for playback (straight to YouTube while Monochrome is cooling down). Lossless downloads keep the Mornye error rather than saving YouTube audio.
- YouTube Music catalog search (ytmusicapi) runs alongside the YouTube search, so songs whose plain search returns covers, live versions or nothing match the official release. A title-only search is the last resort.
- Every engine waits for the network to come back after a disconnect and then retries the song, instead of failing it. Network errors no longer blacklist a working YouTube video.
- YouTube sign-in on Android, as on the desktop, so downloads run as the signed-in user.

### Changed
- Monochrome and Mornye no longer prefetch upcoming songs: both limit requests per address, so only the song being played uses the quota. YouTube and torrent prefetch is unchanged.
- When the Mornye provider gateway answers 429, Mornye is skipped (and a running Mornye job is stopped) until the limit resets, with "Mornye download limit reached; it resets in about X h", and the song falls back at once instead of hanging.

### Fixed
- Mornye providers on Android failed every song (`not_found_on_amazon`): the extension bridge now offers the synchronous `fetch()` the extensions expect.
- YouTube rate-limiting ("try again later", then "Video unavailable" for every video) stops the candidate loop without blacklisting good videos.
- Device sync no longer duplicates Recent rows or revives removed ones when the other device sends them back.

## [1.4] — 2026-10-24

### Added
- Add On this device and side-by-side, divided “This phone” and “Connected device” tabs to Offline, so the phone can browse and play the computer's completed downloads without copying its audio or exposing private file paths.
- Paired-computer playback in the Android Devices list over the existing pinned Wi-Fi connection. Forward song selection, queue and transport actions to the receiving desktop, show Listening on / Controlled by banners, and clear sessions on exit, timeout or pairing removal.
- Match the desktop and mobile album toolbar order, add the desktop overflow menu and persistent List/Compact views, and remove the extra Available offline header label. Android album sharing previews a customizable artwork card and opens the system image share sheet.
- Album header Play and Download All controls on desktop and Android. Download All queues the existing song action in order with the selected engine and quality, skips equal-or-better saved tracks, and shows remaining tracks in its progress ring. Queues survive navigation and resume when the app reopens.
- An automatic Offline playlist on desktop and Android, containing music downloaded on that device, with a four-cover artwork grid. It cannot be deleted and disappears when the device has no downloaded music.

### Changed
- Replace the retired SpotiFLAC dependency with embedded Mornye. Use its versioned REST API where supported and its artist-profile and lyrics functions for those features.
- Retain local artist-profile and lyrics implementations as compatibility fallbacks, and preserve already installed local provider extensions during migration.

### Fixed
- Show an animated remote-volume indicator with the connected device name and percentage on Android, and keep the remote session active in the background.
- Renew connected-device sessions from Android's native playback foreground service instead of relying on WebView background timers; hold a CPU wake lock only while remote control is active.
- Route Android hardware volume buttons and media-session volume controls to the selected computer only while connected; restore local phone volume when the remote session ends.
- Resolve artwork and metadata through each device's own backend and cache during remote playback; keep audio/video playback, downloads and prefetch on the receiving device.
- Mirror the receiving player's real loading state, progress, quality and queue title on the controller.
- Keep the remote seek thumb stable while dragging and send one seek when released, so both devices land at the same playback position.
- Left-align the remote playback banner and open Devices when it is tapped, without an extra local-device button.
- Reserve the measured banner and player-control heights in the desktop and mobile layouts, including full-screen playback.
- Allow downward swipes to dismiss Android album share cards.
- Acknowledge library jobs before metadata lookups, persist resolved identifiers from the worker, and recover accepted downloads after a lost acknowledgement so album queues remain sequential.
- Show download errors with a visible retry state, retry punctuation-sensitive Monochrome searches without weakening recording matching, and prevent saved album siblings from supplying another track's progress or completion file.
- Retry a timed-out stream or library-download request once after two seconds, recovering the accepted job first so the retry does not duplicate work.
- Explain when Monochrome search finds only a live or alternate take and safely skips it.
- Filter playlist recommendations against the saved playlist by recording identity, exclude incomplete artist/album catalog entries, and retain Spotify/ISRC identifiers on playable recommendations.
- Resolve artist artwork for the Android Your Library artist list using the local metadata backend.
- Restore desktop music search when file-based logging prevented the embedded Mornye API from starting.
- Keep Android playback controls locked during native startup and Monochrome buffering, and unlock them after a failed start so playback can be retried.
- Allow verified original-album recordings when a compilation edition is unavailable, while preserving the requested and resolved ISRCs.
- Keep compilation album IDs and album artists distinct from track performers, preserve each saved release in title links, and prevent exact album requests from opening a different album by name.
- Verify shortened compilation edits against the same performer, musical work and studio-album release before using the available original recording.
- Reload lyrics using the actual streaming recording’s title, ISRC and duration, prefer timed lyrics over plain text, and label untimed lyrics clearly.
- Align lyrics against independently recognized buffered vocals on desktop and Android. Apply a measured offset only when multiple phrases agree; retain manual adjustments per recording and lyric version, and use the audible native playback clock.
- Match alternate catalog ISRCs through shared recording identities and normalize Unicode punctuation in performer names.
- Match streaming audio to video through the shared playback buffer, retry incomplete prefixes, and keep offsets separate for each audio source. Allow videos which omit a long album intro.
- Preserve explicitly selected deluxe/remaster album links even when Spotify reuses a track ID.
- Reuse equal-or-better saved audio across engines; identify lossy YouTube files by their actual format and distinguish lossless ALAC from AAC in M4A files.

### Security and version
- Upgrade Pillow to 13.0.0, including the bundled native Android decoder.
- Update Settings, backend user agents, macOS bundle metadata and Android to version **1.4**. Android versionCode is **24**.

Mornye provider downloads require an installed provider extension. Monochrome, YouTube and torrent backends remain independent.

## [1.3.2] — 2026-10-19

### Added
- Introduce Monochrome as a new playback engine for direct FLAC streaming on supported tracks.
- Select YouTube Music by default on fresh installs and preserve the user's choice in Settings.
- Improve music-video synchronization by matching the audio and video soundtracks, following playback timestamps, and saving automatic offsets and manual nudges per song and clip in normalized SQLite tables. The matching path works on Android and desktop.
- Prefer curated official-video links from MusicBrainz, then Wikidata and configured Odesli; keep the existing YouTube search and ranking as the fallback.

### Fixed
- Resolve ISRC and Spotify track URI identifiers consistently before tracks are saved to the library, and persist both with saved album tracks in the database.
- Fix Android ISRC lookup by using the app's Spotify metadata client before falling back to external providers.
- Fix Monochrome matching for remastered tracks when the provider uses a different ISRC and its reported duration differs slightly.
- Reduce duplicate torrent-provider work in the desktop first pass while keeping every selected tracker in the parallel search; use the focused album, track, and lossless queries shared with Android.
- Keep high-seed album matches from being lost to overloaded provider/detail lookups, and reuse a verified album magnet for the next queued track.
- Improve Android torrent candidate discovery and preserve the winning album source for subsequent tracks.
- Start next-track prefetch while the current track plays and expose separate playback/prefetch concurrency plus metadata-timeout settings.
- Keep YouTube audio fallback available while FLAC torrent candidates continue in parallel.
- Remove the ED2K download provider and its bundled runtime while retaining the Torrent engine.
- Resolve playback title links from the Spotify track ID, keep track IDs out of album lookups, and bypass stale album caches when an exact release ID is available. Use saved album tracks if Spotify cannot reload them.
- Fetch and persist each track's canonical Spotify URI (`spotify:track:…`) alongside its Spotify ID and ISRC.
- Update Settings, backend user-agent, macOS bundle, and Android versions to 1.3.2; increment Android versionCode to 18.

## [1.3.1] — 2026-10-16

### Fixed
- Open album track lists before optional metadata and artwork lookups; preserve Spotify release dates and play counts.
- Publish a signed Android APK so Android accepts installation.
- Include the desktop YouTube sign-in and Windows sign-out fixes.
- Update Settings, backend, macOS bundle, and Android versions to 1.3.1; increment Android versionCode to 4.

## [1.3.0]

### Added
- Pair Android and desktop over the local Wi-Fi network with a fingerprint-checked, expiring QR invitation and an explicit confirmation dialog.
- Sync recently played tracks, listening statistics, shared preferences, and the Discogs token between paired devices.
- Browse playlists, albums, and deduplicated artists in the Android library, and reorder the Android queue with touch gestures.

### Fixed
- Keep AI advisor provider and model choices device-specific while syncing shared settings.
- Renew a visible desktop pairing QR code automatically and provide a Show/Hide toggle.
- Open scanned pairing links in Android Settings and retain them until the WebView is ready.
- Correct pairing preview routing and report the scanned desktop name when verification fails.

## [1.2.9] — 2026-09-20

### Fixed
- Windows first-run extraction now sanitizes reserved device names such as `CON` before creating directories, preventing `WinError 267` when bundled dependency data contains a reserved path component.
- The Windows build now writes portable ZIP member paths, checks the completed bundle for corruption and unsafe names, and fails the build on case-insensitive path collisions.
- Location suggestions preserve the real `GB-CON` state code while loading Cornwall city data from the sanitized `_CON` directory used in Windows bundles.
- The launcher rejects absolute paths and parent-directory traversal in its embedded ZIP before writing files.

### Updated
- Updated the Settings footer, HTTP server header, backend user-agent, macOS bundle metadata, and release helper to version 1.2.9.
- Aligned the Windows build's forced SpotiFLAC install with the repository's pinned 3.9.0 commit so every desktop artifact uses the same provider version.

## [1.2.8] — 2026-09-16

### Updated
- Updated SpotiFLAC to 3.9.0 at upstream commit `a471fdc`, including its current normalized track metadata and play-count surface.
- Added a Spotify-style expanded Now Playing view that covers the app above the player, uses a full-width 16:9 video stage, and lays out related music, artist details, credits, tour dates, and queue content responsively.
- Updated the Settings footer, HTTP server header, backend user-agent, macOS bundle metadata, and release helper to version 1.2.8.

### Fixed
- Artist-page play counts now remain enriched even when the fast sidebar preview populated its cache first.
- Duplicate track editions from compilation search results are collapsed by recording identity.
- Artist Popular Tracks retain Spotify's original order instead of being re-ranked by the local taste profile.

## [1.2.7] — 2026-09-11

### Updated
- This patch fixes the YouTube browser-login handoff in packaged desktop apps.
- Imports a signed-in YouTube browser session into Mindinguflac's private application data directory, allowing yt-dlp to reuse it for the current and later downloads.
- Checks the imported session from the local desktop UI after opening YouTube and automatically retries the failed download as soon as the user is signed in.
- Avoids relying on macOS browser focus/return events, which are not delivered reliably to the packaged webview.
- Stores imported browser cookies with owner-only permissions and excludes them from source control and release assets.
- Updates the Settings label, HTTP server header, backend user-agent, macOS bundle metadata, and release helper to version 1.2.7.



## [1.2.6] — 2026-08-29

### Updated
- SpotiFLAC download module updated from `1.6.0` to `3.7.0` at upstream commit `902bf67`. Mindinguflac now uses the relocated `SpotiFLAC.core.spotify_metadata` API, supports the downloader's resumable-stream argument, and keeps the frozen-app endpoint cache redirect compatible with the cache's move into `SpotiFLAC.core`.
- SpotiFLAC 3.7.0 is extension-first: the built-in provider package has been removed. Existing provider names remain supported as aliases for installed extensions (`tidal-web`, `qobuz-web`, `amazon`, `deezer`, `soundcloud`, and `ytmusic-spotiflac`). A SpotiFLAC provider extension must be installed in `~/.spotiflac/extensions` for downloads to work.
- The complete reviewed SpotiFLAC extension registry set is installed locally: Spotify Web, Amazon Music, Apple Music, SoundCloud, YouTube Music, Deezer, Pandora, Qobuz Web, and Tidal Web.
- YouTube authentication now uses `browser_cookie3` discovery instead of a hardcoded browser list. Supported local cookie stores are checked fresh for every job; only YouTube-domain cookies are exported to a permission-restricted temporary job file, and that file is deleted when the job ends.
- Settings now offers Codex with GPT-5.4 Mini as a third AI advisor. Selecting it starts a browser-based PKCE login through `codex-auth`; credentials remain in that package's permission-restricted token store and are refreshed by the authentication client.
- The obsolete optional Qobuz user-token setting and persistence logic have been removed. Qobuz remains available through its SpotiFLAC provider extension without that legacy field.
- Duck.ai and Gemini now share one browser-worker lifecycle manager, and all download backends use the same normalized advisor settings. Dead browser-side chat helpers and unauthenticated debug chat endpoints were removed.
- AI requests stay with the provider explicitly selected in Settings instead of silently falling through to another provider. Video lookup now receives the saved provider/model settings correctly.
- Visible Settings footer, HTTP server header, backend user-agent, release helper, and macOS About/bundle versions now report `1.2.6`.

### Fixed
- Music search now recovers from an expired or transiently failing SpotiFLAC session and parses Spotify's current `tracksV2` fallback response instead of silently returning zero results.
- Artist popular-track titles and album names are normalized at the metadata boundary, preventing Python regex objects from appearing in the interface while preserving Spotify IDs used by downloads and Torrent matching.
- Artist biographies once again include Spotify's **Where people listen** cities and listener counts when those statistics are available.
- YouTube jobs with missing or expired signed-in browser cookies now show an actionable macOS/Windows notification. The action opens YouTube in the system default browser and retries the same failed track automatically when the user returns to Mindinguflac.
- YouTube login failures now also use the operating system notification service. macOS requests notification permission when the app first opens, making Mindinguflac available in System Settings before a download fails; clicking the native banner opens YouTube in the default browser, while the in-app action remains available if permission is denied.
- Desktop side-effect endpoints now reject cross-site browser origins, while preserving native and same-port loopback requests. Codex tokens are never returned by the local status or login APIs.
- Album pages and saved/favorite album rows now recover missing original release years through MusicBrainz, including old saved entries without album IDs. The year appears beside the artist, track count, duration, and sidebar album label; same-named singles no longer override the album year.
- Duck.ai's first readiness check now retries after Playwright's one-time Chromium installation, preventing a false unavailable status when the newly installed worker is already usable.
- The macOS Dock command now reads the actual native-or-browser audio state: it says **Pause** while music is playing and **Play** while playback is paused or stopped.
- Relaunching Mindinguflac restores the last selected song and its saved playback timestamp. The song opens paused at that position and resumes from there when Play is pressed.
- Spotify track, album, artist, ISRC, and cross-service identifiers remain unchanged through the SpotiFLAC metadata migration. Torrent remains an independent engine with its source selection and shared-session behavior unchanged.

## [1.2.5] — 2026-08-07

### Fixed
- The sidebar **Related music** card no longer stays empty until you skip to another track and back. `/api/artist/top_tracks` returned HTTP 500 (`'NoneType' object has no attribute 'strip'`) whenever the card sent `artist_id: null`, which is the normal state for a track whose Spotify artist ID has not been resolved yet. The card's error handler removes itself on failure, and since the sidebar only rebuilds when the track key changes, it never retried — so the card stayed gone for the whole track. `spotify_artist_top_tracks()` now coerces a missing artist name or ID instead of raising.
- The same card no longer hangs on `Loading related music...` before disappearing. `/api/artist/top_tracks` ran per-track play-count enrichment sequentially, taking 30–80s for artists with large catalogues, while the frontend aborts that request after 20s — so the card never populated. The endpoint now skips enrichment (its only consumer renders artwork and title, never play counts), cutting a cold Michael Jackson response from 79.5s to 5.1s. Artist-page sorting still enriches play counts as before.

### Updated
- SpotiFLAC download module updated from `1.5.2` to `1.6.0`, bringing its provider-pool cleanup on batch completion and a configurable concurrent-download limit.
- macOS and Windows PyInstaller specs now bundle `pydoll`. SpotiFLAC 1.6.0 imports it at package-import time (`core/solver.py` and `core/signed_session_mono.py`, reached via `providers/amazon.py`), and upstream declares it only in its `requirements.txt` rather than its package dependencies — without this, `import SpotiFLAC` fails at startup in a frozen build.
- Visible Settings footer, backend user-agent, release helper, and macOS About/bundle versions now report `1.2.5`.

---

## [1.2.4] — 2026-07-25

### Fixed
- YouTube fallback now detects a signed-in local browser session when YouTube requires bot verification, trying Safari then Chrome on macOS and Edge then Chrome on Windows.
- Browser selection skips profiles without YouTube login cookies and reports the selected browser in the cache log.

### Updated
- Visible Settings footer, backend user-agent, release helper, and macOS About/bundle versions now report `1.2.4`.
- SpotiFLAC download module updated to version `1.5.2`.

---

## [1.2.3] — 2026-07-22

### Fixed
- Download engines now explicitly request uncompressed HTTP responses, avoiding `incorrect header check` failures from proxies that mislabel response encoding across YouTube, Torrent, and SpotiFLAC downloads.
- SpotiFLAC provider attempts now use a fresh async HTTP client per event loop, preventing a successful first provider from leaving Deezer, Apple, or Tidal bound to its closed loop.

### Updated
- SpotiFLAC → 1.5.2, bringing its current async download orchestration and provider updates.
- Desktop builds now include the `nodriver` dependency required by SpotiFLAC's browser-backed provider fallback.

---

## [1.2.2] — 2026-07-14

### Fixed
- Prevented duplicate Mindinguflac app instances from opening a second desktop window on macOS startup/relaunch.
- Connected Bluetooth devices in the Connect panel now try to activate the matching audio output instead of remaining a dead no-op row.
- When a saved or selected Bluetooth output is not reachable, playback now falls back to `This computer` instead of staying stuck on an unavailable device.
- Native Bluetooth mute on macOS now honors an explicit `0` volume request instead of snapping back to full volume through the native-audio API path.
- Side video playback now stays in sync when audio is playing through the native output path, including tracks launched from Recently Played.
- Artist pages now render a fast initial Popular Tracks section immediately, then stream enriched playcounts in place instead of blocking the whole discovery view.
- Artist page albums and related artists now load in parallel with the slower top-track enrichment pass, so those sections appear without waiting for every playcount lookup to finish.
- Artist page top-track headers now use the compact single-height layout instead of leaving an oversized blank gap above the row labels.
- Artist page Popular Tracks headers no longer show a transient `Updating plays...` label while the background enrichment pass is still running.
- Missing Spotify playcounts on artist-page overflow tracks are now backfilled with per-track Spotify stats, so fallback tracks such as compilation or non-top10 rows still show populated plays.
- Listening Stats now fall back to period-filtered raw listening events for top artists, top albums, and top genres whenever the newer aggregate tables are incomplete, keeping those sections populated and aligned with the selected period.

---

## [1.2.1] — 2026-07-08

### Fixed
- SpotiFLAC provider HTTP clients now request identity encoding, preventing broken compressed API responses from crashing cache jobs with `incorrect header check`.
- Provider decompression failures are now captured as provider failures, allowing the controlled fallback chain to continue instead of surfacing a raw cache-job error.
- Apple Music is now included in the SpotiFLAC fallback order shown by Settings, with Apple lossless/Atmos quality values mapped to `ALAC` and `ATMOS`.
- Deezer/provider downloads mislabeled as `.flac` are repaired to their actual audio container before validation and metadata embedding.
- YouTube downloads now discover explicit `cookies.txt` files and retry without auth options when cookie-based attempts fail.
- Packaged macOS builds now redirect SpotiFLAC's internal provider endpoint cache (`SpotiFLAC/core/.endpoints_cache.txt`) to app data; the bundled copy is only used as a read-only seed, so endpoint refreshes no longer mutate the signed `.app` bundle.

### Updated
- Visible Settings footer, backend user-agent, release helper, and macOS About/bundle versions now report `1.2.1`.

---

## [1.2.0] — 2026-07-05

### Added
- Expanded synced lyrics support.
- Music video playback: the backend searches eight torrent providers (apibay, knaben, SolidTorrents, 1337x, KickAss, limetorrents, torlock, torrentdownloads) in parallel with a YouTube lookup; whichever returns a valid clip first is used, with YouTube as the automatic fallback when no torrent clip is found. An AI advisor (Duck.ai or Gemini) reranks torrent candidates in parallel before download begins.

### Updated
- SpotiFLAC → 1.3.1.
- Visible Settings footer, backend user-agent, and macOS About/bundle versions now report `1.2.0`.
- Windows build now ships as a single launcher exe. First run shows a native setup window (follows system light/dark theme) with an Unpack button; files are extracted to `%LOCALAPPDATA%\Mindinguflac\app\<version>\` and reused on every subsequent launch. Updating to a new version re-extracts automatically. Desktop and Start Menu shortcuts are offered during setup.

---

## [1.1.4] — 2026-06-27

### Fixed
- Artist popular tracks now load through the async SpotiFLAC client path.
- Saved SpotiFLAC provider selections are honored before inherited defaults.
- Finalized cache playback now clears stale red error status icons left by earlier failed stream attempts.

### Updated
- SpotiFLAC → 1.2.8.
- Download requests now pass SpotiFLAC 1.2.8 options directly.
- ytp-dl and torrent searches now use a metadata-driven classical search path for classical genre/style tracks, with catalog-number safeguards so normal music searches keep the existing stricter behavior.
- ytp-dl and torrent stream jobs now enrich missing genre metadata before search-profile selection using Spotify/ISRC and MusicBrainz genre/tag lookup, so classical tracks can enter the classical search path even when the frontend payload is sparse.
- Recently Played and other `track_key`-only playback entries now recover Spotify/ISRC identifiers before download metadata enrichment.
- ytp-dl now falls back to title-only searches when sparse queue/recent items have no artist metadata, without penalizing otherwise strong title matches.
- Visible Settings footer, backend user-agent, and macOS About/bundle versions now report `1.1.4`.

---

## [1.1.3] — 2026-06-21

### Fixed
- **Artist About section** — was silently failing to load (monthly listeners, biography, gallery) because Spotify removed the inline TOTP secret format (`let eU=[{secret:…}]`) from their web player JS bundle, causing every auth attempt to raise internally and return empty data.
- **Related Artists section** — same root cause; "Fans also like" tiles were never populated on the artist page.
- Both sections now use SpotiFLAC's `SpotifyWebClient` for authentication (TOTP via community secrets repo + required `Client-Token` header), with the live `queryArtistOverview` hash pulled dynamically from Spotify's JS bundle and a known fallback hash if scraping fails.

### Updated
- **SpotiFLAC → 1.2.1** — includes Deezer, Tidal, Amazon, and base provider updates; Phase 1 asyncio migration; FLAC validation for additional providers.
- Updated `stream_to_file` monkey-patch to accept the new `stop_event` parameter added in SpotiFLAC 1.2.1.

---

## [1.1.2] — 2026-06-14

### Fixed
- Artist top tracks failing to load after SpotiFLAC 1.1.8 upgrade.
- Typo in artist page section highlight.
- Windows CI artifact upload path.
- Visible version strings not updated on previous release.

### Updated
- SpotiFLAC → 1.1.8.

---

## [1.1.1] — 2026-06-12

### Fixed
- Prefetch handoff race condition causing the wrong track to play after fast skipping.
- macOS Now Playing widget: disappearing after sleep, duplicate widget on resume, artwork not updating.
- macOS Now Playing helper startup reliability and UI search dropdown z-index bleed.
- Play loop resolution after Now Playing interactions.
- All remaining `backend.*` import paths broken by the SpotiFLAC 1.1.0 package rename.

---

## [1.1.0] — 2026-06-11

### Added
- **Playlist recommendations** streamed progressively as they resolve.
- **Remove from playlist** context menu action.
- **ID-first routing** — direct navigation to artist/album/track by Spotify ID.
- Taste backfill v2 to seed tracks added after the v1 sentinel.
- Pill scroll arrows for overflow tabs.

### Fixed
- Artist queue seeding order.
- Listening metadata persistence.
- Settings navigation rendering.
- SpotiFLAC 1.1.0 import compatibility and frozen app bundling (macOS + Windows).

### Updated
- SpotiFLAC → 1.1.0 (package renamed from `backend` to `SpotiFLAC`).
- yt-dlp bundled explicitly in both macOS and Windows specs.

---

## [1.0.3] — 2026-06-10

### Fixed
- Artist page album discovery and sorting (studio albums prioritised over singles/compilations, newest first).

---

## [1.0.2] — 2026-06-10

### Added
- **Artist page "Fans also like"** section — Spotify related artists tiles.
- **Sidebar "Related music" carousel** — scrollable related artist cards.
- **"On Tour" section** on artist page with tile grid and Duck.ai / Gemini live date lookup.
- Wikipedia bio fallback with inline article links and page image preserved.
- Next-in-queue card shown immediately on first track selection and refreshed on queue mutations.
- Context menu overhaul: album context menu, boundary clamping, dynamic z-index, share links, MusicBrainz / YouTube ID detection.
- Album "Add to Queue" and "Share" actions.
- Queue wrap-around support.

### Fixed
- Artist ID re-resolution when a supplied ID returns no Spotify stats.
- Cached poisoned artist IDs scrubbed on startup.
- Context menu positioning (fixed, flip logic, long header wrapping).
- Duplicate tracks appearing in queue when playing from Home.
- Album-to-playlist batch addition.

### Updated
- SpotiFLAC → 1.0.0.
- Removed dead musicdl / backend_other engine code.

---

## [1.0.1] — earlier

### Added
- Per-service quality options in settings.
- Player pie progress ring (static before download starts, animated during).
- 2-second prefetch trigger for next track.
- Volume persistence across restarts.
- Playlist feature with Spotify import.
- macOS desktop app (PyInstaller .app bundle).
- Windows single-executable build.

### Fixed
- Artists/Albums nav both highlighting simultaneously.
- Spotify playlist metadata not auto-refreshing more than once per open.

---

## [1.0.0] — initial release

- Initial public release of Mindinguflac.
- SpotiFLAC, Torrent, and YTP-DL download engines.
- 5-track parallel prefetch with job reuse.
- Persistent SQLite storage for sources, blacklist, and metadata cache.
- macOS native audio output routing via NSSound.
- Duck.ai AI reranker for torrent candidate selection.
- HI-RES / HQ quality pills in the sidebar.
- Safari Audio error 4 auto-retry.
