import unittest
from types import SimpleNamespace
from unittest.mock import patch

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
