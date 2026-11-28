"""Desktop protocol registration and local handoff for profile invitations."""
from __future__ import annotations

import json
import os
import sys
import threading
import uuid
from pathlib import Path
from urllib.parse import urlparse


def valid_friend_link(value: str) -> bool:
    if not isinstance(value, str) or len(value) > 2048:
        return False
    try:
        url = urlparse(value)
        return url.scheme == 'mindinguflac' and url.netloc == 'friend' and bool(url.path.strip('/'))
    except ValueError:
        return False


def queue_link(runtime: Path, value: str) -> bool:
    if not valid_friend_link(value):
        return False
    directory = runtime / 'friend-invites'
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(directory, 0o700)
    except OSError:
        pass
    basename = uuid.uuid4().hex
    target = directory / (basename + '.invite')
    temporary = directory / (basename + '.tmp')
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(value)
    os.replace(temporary, target)
    return True


def register_windows_protocol() -> None:
    if sys.platform != 'win32' or not getattr(sys, 'frozen', False):
        return
    import winreg
    root = r'Software\Classes\mindinguflac'
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, root) as key:
        winreg.SetValueEx(key, '', 0, winreg.REG_SZ, 'URL:Mindinguflac profile')
        winreg.SetValueEx(key, 'URL Protocol', 0, winreg.REG_SZ, '')
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, root + r'\shell\open\command') as key:
        winreg.SetValueEx(key, '', 0, winreg.REG_SZ, f'"{sys.executable}" "%1"')


def install_macos_handler(runtime: Path):
    if sys.platform != 'darwin':
        return None
    from Foundation import NSObject, NSAppleEventManager
    class FriendURLHandler(NSObject):
        def handleGetURLEvent_withReplyEvent_(self, event, reply):
            descriptor = event.paramDescriptorForKeyword_(int.from_bytes(b'----', 'big'))
            value = descriptor.stringValue() if descriptor else ''
            if value:
                queue_link(runtime, str(value))
    handler = FriendURLHandler.alloc().init()
    manager = NSAppleEventManager.sharedAppleEventManager()
    code = int.from_bytes(b'GURL', 'big')
    manager.setEventHandler_andSelector_forEventClass_andEventID_(handler, b'handleGetURLEvent:withReplyEvent:', code, code)
    return handler


def start_dispatcher(runtime: Path, window, stop: threading.Event) -> threading.Thread:
    def run():
        directory = runtime / 'friend-invites'
        while not stop.wait(0.5):
            for path in sorted(directory.glob('*.invite')):
                try:
                    value = path.read_text(encoding='utf-8')
                    if not valid_friend_link(value):
                        path.unlink(missing_ok=True)
                        continue
                    script = '(function(){if(typeof window.handleDevicePairingUrl!=="function")return false;return !!window.handleDevicePairingUrl(' + json.dumps(value) + ');})()'
                    if window.evaluate_js(script) is True:
                        path.unlink(missing_ok=True)
                except Exception:
                    # Keep the invitation until the window is ready.
                    pass
    worker = threading.Thread(target=run, name='friend-link-dispatch', daemon=True)
    worker.start()
    return worker
