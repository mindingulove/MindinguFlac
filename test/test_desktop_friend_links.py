import tempfile
import threading
import time
import unittest
import types
from pathlib import Path
from unittest.mock import patch

import desktop_friend_links as links


class DesktopFriendLinkTests(unittest.TestCase):
    def test_only_profile_invitations_are_queued_and_dispatched_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp)
            self.assertFalse(links.queue_link(runtime, 'https://example.com/'))
            invitation = 'mindinguflac://friend/example?token=test'
            self.assertTrue(links.queue_link(runtime, invitation))
            class Window:
                ready = False
                received = []
                def evaluate_js(self, script):
                    if not self.ready:
                        return False
                    self.received.append(script)
                    return True
            window = Window()
            stop = threading.Event()
            worker = links.start_dispatcher(runtime, window, stop)
            try:
                time.sleep(0.6)
                self.assertEqual(len(list((runtime / 'friend-invites').glob('*.invite'))), 1)
                window.ready = True
                for _ in range(20):
                    if window.received:
                        break
                    time.sleep(0.1)
                self.assertEqual(len(window.received), 1)
                self.assertIn(invitation, window.received[0])
                self.assertEqual(list((runtime / 'friend-invites').glob('*.invite')), [])
            finally:
                stop.set()
                worker.join(2)

    def test_protocol_validation(self):
        self.assertTrue(links.valid_friend_link('mindinguflac://friend/hello'))
        for bad in ('mindinguflac://friend/', 'mindinguflac://other/hello', 'https://friend/hello', 'x' * 3000):
            self.assertFalse(links.valid_friend_link(bad))

    def test_windows_registers_user_protocol_to_frozen_executable(self):
        entries = {}
        class Key:
            def __init__(self, path): self.path = path
            def __enter__(self): return self
            def __exit__(self, *args): pass
        winreg = types.SimpleNamespace(HKEY_CURRENT_USER='user', REG_SZ=1,
            CreateKey=lambda root, path: Key(path),
            SetValueEx=lambda key, name, reserved, kind, value: entries.__setitem__((key.path, name), value))
        with patch.dict('sys.modules', {'winreg': winreg}), patch.object(links.sys, 'platform', 'win32'), \
             patch.object(links.sys, 'frozen', True, create=True), patch.object(links.sys, 'executable', r'C:\Program Files\Mindinguflac\Mindinguflac.exe'):
            links.register_windows_protocol()
        command = entries[(r'Software\Classes\mindinguflac\shell\open\command', '')]
        self.assertEqual(command, r'"C:\Program Files\Mindinguflac\Mindinguflac.exe" "%1"')
        self.assertEqual(entries[(r'Software\Classes\mindinguflac', 'URL Protocol')], '')

if __name__ == '__main__':
    unittest.main()
