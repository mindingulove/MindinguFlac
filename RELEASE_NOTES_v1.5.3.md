# Mindinguflac 1.5.3

- Update Monochrome playback to the current Jukebox catalog and playback API. Resolve audio descriptors before opening the shared playback buffer, support current source IDs, fall back to numeric recording IDs, and normalize legacy catalog prefixes.
- Keep Monochrome verification inside the app on macOS, Windows, and Android. Report upstream stream errors in the player instead of repeatedly reconnecting without an explanation.
- Try Mornye verification in the background first, then show its verification window when manual CAPTCHA input is needed. Closing the window cancels verification.
- Refresh torrent searches and migrate retired TorrentDownloads and SolidTorrents selections to the available provider group.

## Downloads

| Platform | Download |
| --- | --- |
| macOS Apple Silicon | `Mindinguflac-macos-arm64.zip` |
| macOS Intel | `Mindinguflac-macos-x86_64.zip` |
| Windows | `Mindinguflac-windows.zip` |
| Android ARM64 | `Mindinguflac-android-arm64-v1.5.3-build63.apk` |

Android build 63 uses the same signing certificate as build 62. Install the APK over the existing app to update. The `.sha256` sidecars contain checksums, not installers.

This stable release uses tag `v1.5.3`. Existing 1.5.2 installations can detect it through App updates; Android also recognizes build 63 as newer than build 62.
