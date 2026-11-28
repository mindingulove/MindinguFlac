import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import app
import db
import device_sync
from config import AppConfig


class FriendNameSyncTests(unittest.TestCase):
    def test_new_paired_device_adopts_profile_name_even_with_newer_settings(self):
        config = AppConfig(profile_name='')
        manager = SimpleNamespace(_lock=threading.RLock(), jobs={}, update_config=lambda _: None)
        snapshot = {'schema': device_sync.PROTOCOL, 'settings': {'profile_name': 'Alice'}, 'settings_revision': 1, 'settings_revision_mode': 1}
        with patch.object(app, 'app_config', config), patch.object(app, 'config_lock', threading.RLock()), \
             patch.object(app, 'service_downloader', manager), patch.object(app, 'save_config'), \
             patch.object(db, 'sync_import', return_value=0), patch.object(device_sync, '_settings_revision', return_value=2):
            device_sync._apply_snapshot(snapshot, 'phone', 'desktop')
        self.assertEqual(config.profile_name, 'Alice')

    def test_blank_remote_name_does_not_erase_existing_name(self):
        config = AppConfig(profile_name='Alice')
        manager = SimpleNamespace(_lock=threading.RLock(), jobs={}, update_config=lambda _: None)
        snapshot = {'schema': device_sync.PROTOCOL, 'settings': {'profile_name': ''}, 'settings_revision': 2, 'settings_revision_mode': 1}
        with patch.object(app, 'app_config', config), patch.object(app, 'config_lock', threading.RLock()), \
             patch.object(app, 'service_downloader', manager), patch.object(app, 'save_config'), \
             patch.object(db, 'sync_import', return_value=0), patch.object(device_sync, '_settings_revision', return_value=1), \
             patch.object(device_sync, '_save_settings_revision'):
            device_sync._apply_snapshot(snapshot, 'phone', 'desktop')
            self.assertEqual(app.app_config.profile_name, 'Alice')


if __name__ == '__main__':
    unittest.main()
