import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import mornye_verification


class MornyeVerificationTests(unittest.TestCase):
    def test_rejects_insecure_verification_url_before_opening_window(self):
        solver = mornye_verification.make_solver(SimpleNamespace())
        with self.assertRaises(ValueError):
            solver('', 'http://example.com/challenge')

    def test_installs_hidden_webview_on_the_upstream_solver(self):
        solver = SimpleNamespace(solve_with_callback=None)
        main = SimpleNamespace()
        loader = MagicMock(return_value=solver)
        with patch('sys.platform', 'darwin'), patch.dict('sys.modules', {
            'mornye.extensions.utilities': SimpleNamespace(load_module=loader),
        }):
            self.assertTrue(mornye_verification.install(main))
        self.assertEqual(solver.solve_with_callback.__module__, 'mornye_verification')
        loader.assert_called_once_with('solver')

    def test_cancelled_challenge_cleans_up_without_showing_any_window(self):
        import threading
        cancel = threading.Event()
        cancel.set()
        main, window = MagicMock(), MagicMock()
        webview, platforms = MagicMock(), MagicMock()
        webview.create_window.return_value = window
        form = MagicMock()
        platforms.winforms.BrowserView.instances = {window.uid: form}
        form.BeginInvoke.side_effect = lambda callback: callback()
        modules = {
            'webview': webview, 'webview.platforms': platforms,
            'webview.platforms.winforms': platforms.winforms,
            'System': SimpleNamespace(Action=lambda fn: fn),
        }
        with patch.dict('sys.modules', modules), patch('sys.platform', 'win32'):
            with self.assertRaisesRegex(RuntimeError, 'cancelled'):
                mornye_verification.make_solver(main)('', 'https://example.com/challenge', cancel_event=cancel)
        window.destroy.assert_called_once()
        window.show.assert_not_called()
        main.show.assert_not_called()

    def test_challenge_completes_without_showing_or_focusing_windows(self):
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
                self.assertTrue(webview.create_window.call_args.kwargs['hidden'])
                window.restore.assert_not_called()
                window.show.assert_not_called()
                main.show.assert_not_called()
                window.destroy.assert_called_once()

    def test_stalled_check_reveals_once_and_waits_for_manual_grant(self):
        import threading
        from mornye_runtime import verification_pending, verification_manual
        for completed_at in (50, None):
            with self.subTest(completed_at=completed_at):
                clock = [0.0]
                closed, ready = threading.Event(), threading.Event()
                closed.wait = lambda seconds: clock.__setitem__(0, clock[0] + seconds)
                main, window, webview, platforms, form = (MagicMock() for _ in range(5))
                url = 'https://example.com/challenge'
                window.get_current_url.return_value = url
                def evaluate(script):
                    if script == mornye_verification.TURNSTILE_POINT_SCRIPT:
                        return {'x': 30, 'y': 30}
                    return 'manual-grant' if completed_at and clock[0] >= completed_at else ''
                window.evaluate_js.side_effect = evaluate
                webview.create_window.return_value = window
                platforms.winforms.BrowserView.instances = {window.uid: form}
                form.BeginInvoke.side_effect = lambda callback: callback()
                modules = {'webview': webview, 'webview.platforms': platforms,
                           'webview.platforms.winforms': platforms.winforms,
                           'System': SimpleNamespace(Action=lambda fn: fn)}
                with patch.dict('sys.modules', modules), patch('sys.platform', 'win32'), \
                     patch.object(mornye_verification.threading, 'Event', side_effect=[closed, ready]), \
                     patch.object(mornye_verification.time, 'monotonic', side_effect=lambda: clock[0]), \
                     patch.object(mornye_verification, 'click_hidden_webview') as click:
                    solver = mornye_verification.make_solver(main)
                    if completed_at:
                        self.assertEqual(solver('', url, timeout=30), ('', 'manual-grant'))
                        self.assertEqual(clock[0], completed_at)
                    else:
                        with self.assertRaises(TimeoutError):
                            solver('', url, timeout=30)
                        self.assertEqual(clock[0], 123)
                window.show.assert_called_once()
                window.restore.assert_called_once()
                click.assert_called_once()
                window.destroy.assert_called_once()
                self.assertFalse(verification_pending.is_set())
                self.assertFalse(verification_manual.is_set())
