# Mindinguflac 1.5.1

- Switching tracks cancels superseded playback downloads and preserves requested offline saves. Playback polls only the selected job. Android recognizes validated Wi-Fi when checking connectivity.
- Audio playback gets priority across all engines.
- YouTube video previews and downloads now use separate copies of your saved session. The app also recognizes session cookies saved with zero expiry.
- YouTube searches spend less time waiting for optional catalog results and AI ranking.
- Pending Mornye checks open directly when you return to the app. Complete the provider’s check in the window that appears.

## Android ARM64 build 61

[Download build 61](https://github.com/mindingulove/MindinguFlac/releases/download/v1.5.1/Mindinguflac-android-arm64-v1.5.1-build61.apk) and install it over your existing app. This build uses the same signing certificate as builds 52–60. The .sha256 file is a checksum, not an installer.

- Playback reports when YouTube search finds no matching recording for the selected artist and title.
- Replaying a completed audio stream reuses its cached file across engine quality settings.
- Identified tracks can start provider playback without an extra metadata lookup. Progress logs follow the current selection, and local playback shows when the player is opening the saved file.
- Saved WebM audio opens in the Android native player. A completed cache job no longer restarts the same file after playback begins.
- Tap an Android update notification to download and install the verified APK. The app opens Android permission or confirmation screens when required.
- Playback and queue prefetch reuse downloaded songs across engines, even when the selected engine requests higher quality.
- Android can start offline even when its download engine is unavailable. Downloaded tracks play from local storage, and the desktop cache field stays hidden on Android.
- The current music video loads in parallel after the audio request starts. Switch to video as soon as the clip is ready. Background video downloads use extra data.
- Mornye shows whether playback is queued, waiting for verification or waiting for audio. Stalled streams can fall back to YouTube. Provider rate limits are detected again.
- **App updates** has its own section above Maintenance. **Save settings** has its own row.
- Future updates download automatically on unmetered networks. Open **Settings → App updates → Automatic updates → Allow automatic installation** to enable installation. Android may still ask for confirmation.
- Before installation, the app checks the file size, SHA-256, app ID, version, build number and signing certificate. You can retry an interrupted update from Settings.
- MindinguNet defaults on and resumes after reboot or app update where Android permits. The app respects your existing background messaging setting.
- The invitation setup prompt checks Android’s supported-link settings before appearing.
