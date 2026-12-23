# Mindinguflac 1.5.1

- Audio playback gets priority across all engines. Choose **Switch to video** to load a clip. If video mode stays on, the next clip starts loading after audio playback begins.
- YouTube video previews and downloads now use separate copies of your saved session. The app also recognizes session cookies saved with zero expiry.
- YouTube searches spend less time waiting for optional catalog results and AI ranking.
- Pending Mornye checks open directly when you return to the app. Complete the provider’s check in the window that appears.

## Android ARM64 build 54

[Download build 54](https://github.com/mindingulove/MindinguFlac/releases/download/v1.5.1/Mindinguflac-android-arm64-v1.5.1-build54.apk) and install it over your existing app. This build uses the same signing certificate as build 52. The .sha256 file is a checksum, not an installer.

- Future updates download automatically on unmetered networks. Open **Settings → App updates → Allow automatic installation** to enable installation. Android may still ask for confirmation.
- Before installation, the app checks the file size, SHA-256, app ID, version, build number and signing certificate. You can retry an interrupted update from Settings.
- Tapping an update notification opens the app's update screen. It also offers a link to GitHub.
- MindinguNet defaults on and resumes after reboot or app update where Android permits. The app respects your existing background messaging setting.
- The invitation setup prompt checks Android’s supported-link settings before appearing.
