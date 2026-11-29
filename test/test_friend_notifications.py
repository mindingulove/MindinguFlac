import sys
import types
import unittest
from unittest.mock import patch

import app
import desktop
import friends


class FriendNotificationsTests(unittest.TestCase):
    def test_macos_incoming_message_creates_native_notification(self):
        class NSObject:
            @classmethod
            def alloc(cls): return cls()
            def init(self): return self
        class Content(NSObject):
            def setTitle_(self, value): self.title = value
            def setBody_(self, value): self.body = value
            def setSound_(self, value): pass
            def setUserInfo_(self, value): self.info = value
        class Center:
            def __init__(self): self.requests = []
            def setDelegate_(self, value): self.delegate = value
            def requestAuthorizationWithOptions_completionHandler_(self, options, callback): callback(True, None)
            def addNotificationRequest_withCompletionHandler_(self, request, callback): self.requests.append(request)
        center = Center()
        notifications = types.SimpleNamespace(
            UNAuthorizationOptionAlert=1, UNAuthorizationOptionSound=2,
            UNNotificationPresentationOptionBanner=4, UNNotificationPresentationOptionSound=8,
            UNMutableNotificationContent=Content,
            UNNotificationRequest=types.SimpleNamespace(requestWithIdentifier_content_trigger_=lambda key, content, trigger: content),
            UNUserNotificationCenter=types.SimpleNamespace(currentNotificationCenter=lambda: center))
        modules = {'objc': types.SimpleNamespace(), 'Foundation': types.SimpleNamespace(NSObject=NSObject),
                   'UserNotifications': notifications}
        with patch.dict(sys.modules, modules), patch.object(desktop.sys, 'platform', 'darwin'), \
             patch.object(friends, '_event_callback', None), patch.object(app, '_system_notification_fn', None):
            desktop.install_system_notifications(types.SimpleNamespace())
            friends.notify_event('message', 'Bob', 'friend-id', 'Hello Alice')
        self.assertEqual(len(center.requests), 1)
        self.assertEqual(center.requests[0].title, 'Bob')
        self.assertEqual(center.requests[0].body, 'Hello Alice')
        self.assertEqual(center.requests[0].info['url'], 'mindinguflac://notification/friend-id')


if __name__ == '__main__':
    unittest.main()
