# -*- mode: python ; coding: utf-8 -*-
import sys
import os
from PyInstaller.utils.hooks import collect_all, collect_submodules
from pathlib import Path

# Ensure project root is in path for analysis
sys.path.insert(0, os.path.abspath('.'))

datas = [
    ("local_metadata/LICENSE", "local_metadata"),
    ("local_metadata/PROVENANCE.md", "local_metadata"),
    ('static', 'static'),
    ('vendor/mornye-extensions/utilities', 'vendor/mornye-extensions/utilities'),
    ('vendor/mornye-extensions/tidal-web', 'vendor/mornye-extensions/tidal-web'),
]
binaries = []
hiddenimports = [
    'bluetooth_scan', 
    'IOBluetooth', 
    'AVFoundation', 
    'CoreAudio', 
    'UserNotifications',
    'torrfetch', 
    'torrent_sources',
    'torrent_race', 'desktop_jlibtorrent',
    'music_metadata',
    'isrc_resolver',
    'discogs_metadata',
    'backend_torrent',
    'backend_video',
    'backend_spotiflac', 'backend_mornye', 'mornye_bridge', 'mornye_runtime', 'mornye_verification',
    'local_metadata.artist_profile', 'local_metadata.lyrics', 'local_metadata.apple_ttml',
    'local_metadata.spotify_totp', 'local_metadata.response_cache', 'local_metadata.apple_music_metadata', 'local_metadata.http',
    'backend_tidal_hifi',
    'backend_monochrome',
    'monochrome_webview',
    'native_verification',
    'video_sync',
    'video_sources',
    'video_motion',
    'backend_ytpdl',
    'catalog',
    'service_downloader',
    'device_sync', 'remote_playback', 'friends', 'nearby', 'recovery_secret', 'desktop_friend_links',
    'playlist_sync',
    'ai_reranker',
    'duck_proxy',
    'codex_proxy',
    'browser_worker_proxy',
    'ddg_browser',
    'tour_ai', 'hypebot_tour', 'gemini_proxy', 'gemini_browser',
    'db', 'network_status'
]
hiddenimports += collect_submodules('qrcode')
# YouTube Music catalog search (backend_ytpdl); ships locale data files.
tmp_ret = collect_all('ytmusicapi')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
# Embedded Mornye REST service and narrowly scoped metadata adapters.
try:
    tmp_ret = collect_all('mornye')
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
    hiddenimports += collect_submodules('mornye')
except Exception:
    pass

# Mornye browser-backed session helpers use pydoll.
try:
    tmp_ret = collect_all('pydoll')
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
    hiddenimports += collect_submodules('pydoll')
except Exception:
    pass

# rapidfuzz has C extensions and is imported at module level across multiple files.
try:
    tmp_ret = collect_all('rapidfuzz')
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
except Exception:
    pass

# pydantic-core is a Rust extension — PyInstaller needs it explicitly collected.
for _pkg in ('pydantic', 'pydantic_core'):
    try:
        tmp_ret = collect_all(_pkg)
        datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
    except Exception:
        pass

# httpx with http2 pulls in h2/hpack/hyperframe which may not be traced statically.
for _pkg in ('httpx', 'httpcore', 'h2', 'hpack', 'hyperframe'):
    try:
        tmp_ret = collect_all(_pkg)
        datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
    except Exception:
        pass

# Votify is optional; when present it is used before YouTube for Spotify music videos.
try:
    tmp_ret = collect_all('votify')
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
    hiddenimports += collect_submodules('votify')
except Exception:
    pass

# countrystatecity_countries is imported inside a try block (dynamic-ish).
try:
    tmp_ret = collect_all('countrystatecity_countries')
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
except Exception:
    pass

# mutagen, cryptography, Pillow, and pywebview bundled for completeness.
for _pkg in ('mutagen', 'cryptography', 'PIL', 'pywebview', 'browser_cookie3', 'lz4', 'codex_auth', 'openai', 'httpx2', 'httpcore2'):
    try:
        tmp_ret = collect_all(_pkg)
        datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
    except Exception:
        pass

try:
    tmp_ret = collect_all('torrfetch')
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
    hiddenimports += collect_submodules('torrfetch')
except Exception:
    pass

# Desktop and Android use the same jlibtorrent 2.0.12.9 engine and Python race.
from desktop_torrent.build_bridge import build_bridge
from desktop_torrent.build_runtime import build_runtime_archive

build_bridge()
_jre = build_runtime_archive()
datas.extend([
    (str(Path('desktop_torrent/classes')), 'desktop_torrent/classes'),
    (str(Path('desktop_torrent/jars')), 'desktop_torrent/jars'),
    (str(_jre), '.'),
])
try:
    tmp_ret = collect_all('jpype')
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
    hiddenimports += collect_submodules('jpype')
except Exception:
    pass

# imageio-ffmpeg bundles a static ffmpeg binary used by the ytp-dl YouTube
# postprocessors. Collect its binaries folder so get_ffmpeg_exe() resolves in
# the frozen app.
try:
    tmp_ret = collect_all('imageio_ffmpeg')
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
except Exception:
    pass

# Native direct-to-device streaming decodes Monochrome's HTTP response to PCM
# and sends it to the selected CoreAudio output without writing a track file.
try:
    tmp_ret = collect_all('sounddevice')
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
    hiddenimports += collect_submodules('sounddevice')
    tmp_ret = collect_all('soundfile')
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
    tmp_ret = collect_all('numpy')
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
except Exception:
    pass

# yt-dlp is imported dynamically so PyInstaller won't detect it automatically.
try:
    tmp_ret = collect_all('yt_dlp')
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
    hiddenimports += collect_submodules('yt_dlp')
except Exception:
    pass

# YouTube's challenge solver scripts are distributed as a companion package.
tmp_ret = collect_all('yt_dlp_ejs')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]

# Playwright (Duck.ai AI-reranker browser worker). collect_all bundles the node
# driver + package data; playwright_stealth bundles its JS evasion files. NOTE:
# the actual Chromium browser is NOT bundled — it lives in the per-user
# ms-playwright cache, so the app still needs a one-time
# `python -m playwright install chromium`. The reranker degrades gracefully if
# the browser is unavailable.
for _pkg in ('playwright', 'playwright_stealth'):
    try:
        tmp_ret = collect_all(_pkg)
        datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
    except Exception:
        pass

datas = [
    (src, dest)
    for src, dest in datas
    if Path(src).name not in {'.endpoints_cache.txt', 'endpoints_cache.txt'}
]


helper = Path('build/macos/MindinguflacNowPlayingHelper')
if helper.is_file():
    binaries.append((str(helper), '.'))

import shutil
for _media_tool in ('ffmpeg', 'ffprobe'):
    _media_executable = shutil.which(_media_tool)
    if _media_executable:
        binaries.append((_media_executable, '.'))


# The lyrics aligner ships its verified model and native CPU bridge.
import subprocess
subprocess.run([sys.executable, 'scripts/prepare_lyrics_alignment.py', '--build-desktop'], check=True)
_lyrics_build = Path('build/lyrics-whisper/windows/Release') if sys.platform == 'win32' else Path('build/lyrics-whisper/macos')
_lyrics_library = _lyrics_build / ('lyrics_whisper.dll' if sys.platform == 'win32' else 'liblyrics_whisper.dylib')
binaries.append((str(_lyrics_library), '.'))
datas.append(('assets/lyrics-alignment', 'assets/lyrics-alignment'))
datas += [(str(Path('native/lyrics_alignment') / name), 'assets/lyrics-alignment') for name in ('assets.json', 'THIRD_PARTY_NOTICES.md')]
hiddenimports.append('lyrics_alignment')

a = Analysis(
    ['desktop.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=['runtime_hook_mornye.py'],
    excludes=['SpotiFLAC', 'MediaLibrary', 'Photos', 'Contacts', 'EventKit', 'CoreLocation'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Mindinguflac',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['build/icons/mindinguflac.icns'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Mindinguflac',
)
app = BUNDLE(
    coll,
    name='Mindinguflac.app',
    icon='build/icons/mindinguflac.icns',
    bundle_identifier='com.mindinguflac.app',
    info_plist={
        'CFBundleURLTypes': [{'CFBundleURLName': 'Mindinguflac friend invitation', 'CFBundleURLSchemes': ['mindinguflac']}],
        'CFBundleShortVersionString': '1.5.3',
        'CFBundleVersion': '1.5.3',
        'NSHumanReadableCopyright': 'Copyright © 2026 Mindingulove. All rights reserved.',
        'NSBluetoothAlwaysUsageDescription': 'Mindinguflac needs Bluetooth access to discover and connect audio devices.',
        'NSBluetoothPeripheralUsageDescription': 'Mindinguflac needs Bluetooth access to discover and connect audio devices.',
        'NSMicrophoneUsageDescription': 'Mindinguflac needs microphone access to correctly identify some audio output devices.',
    },
)
