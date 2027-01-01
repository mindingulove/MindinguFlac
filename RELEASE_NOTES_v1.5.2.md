# Mindinguflac 1.5.2

- Starting playback or an offline download checks the selected recording first. Large download histories no longer trigger tag rewrites across previously cached songs.
- Offline saves with a known Spotify track, artist and title can start Mornye or YouTube without waiting for extra catalog metadata. Download progress requests fetch only the selected job.
- Updated the embedded Mornye service to 2.5.0 and yt-dlp to 2026.12.12 with its matching JavaScript runtime package. The yt-dlp update includes fixes for YouTube webpage and TV client extraction.

Android ARM64 build 62 uses the same signing certificate as build 61. Install the APK to update. Desktop ZIPs are labeled by platform and architecture.
