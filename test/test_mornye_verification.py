import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import mornye_verification


class MornyeVerificationTests(unittest.TestCase):
    def test_rejects_insecure_verification_url_before_opening_window(self):
        solver = mornye_verification.make_solver(SimpleNamespace())
        with self.assertRaises(ValueError):
            solver('', 'http://example.com/challenge')

    def test_installs_manual_window_on_the_upstream_solver(self):
        solver = SimpleNamespace(solve_with_callback=None)
        main = SimpleNamespace()
        with patch('sys.platform', 'darwin'), patch('mornye.extensions.utilities.load_module', return_value=solver):
            self.assertTrue(mornye_verification.install(main))
        self.assertEqual(solver.solve_with_callback.__module__, 'mornye_verification')

    def test_pending_challenge_returns_when_player_is_active(self):
        for platform in ('darwin', 'win32'):
            with self.subTest(platform=platform):
                main, window = MagicMock(), MagicMock()
                url = 'https://example.com/challenge'
                window.get_current_url.return_value = url
                window.evaluate_js.return_value = 'example-grant'
                webview = MagicMock()
                webview.create_window.return_value = window
                webview.active_window.return_value = main
                platforms, form = MagicMock(), MagicMock()
                platforms.winforms.BrowserView.instances = {window.uid: form}
                form.BeginInvoke.side_effect = lambda callback: callback()
                modules = {
                    'webview': webview, 'webview.platforms': platforms,
                    'webview.platforms.winforms': platforms.winforms,
                    'PyObjCTools': SimpleNamespace(AppHelper=SimpleNamespace(callAfter=lambda fn: fn())),
                    'System': SimpleNamespace(Action=lambda fn: fn),
                }
                with patch.dict('sys.modules', modules), patch('sys.platform', platform):
                    result = mornye_verification.make_solver(main)('', url)
                self.assertEqual(result, ('', 'example-grant'))
                window.load_url.assert_called_once_with(url)
                window.restore.assert_called_once()
                window.show.assert_called_once()
                window.destroy.assert_called_once()
