import copy
import base64
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import friends
import recovery_secret


class FriendsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.records = {}

    def tearDown(self):
        self.temp.cleanup()

    def call(self, user, fn, *args):
        with patch.object(friends, 'app_data_dir', return_value=self.root / user), \
             patch.object(recovery_secret, 'get_or_create', return_value={
                 'secret': friends._b(friends.hashlib.sha256(user.encode()).digest()), 'store': 'test'}), \
             patch.object(friends, 'start'), \
             patch.object(friends, '_put', side_effect=self.put), \
             patch.object(friends, '_get', side_effect=self.get):
            return fn(*args)

    def put(self, seed, salt, value):
        self.records[(friends._record_keys(seed)[0], salt)] = value

    def get(self, public, salt, timeout=5):
        return self.records.get((public, salt), '')

    def test_invitation_messages_activity_and_encrypted_backup(self):
        self.call('alice', friends.update_profile, 'Alice', True)
        self.call('bob', friends.update_profile, 'Bob', True)
        link = self.call('alice', friends.create_invite)
        self.assertNotIn('signing_seed', link)
        bob = self.call('bob', friends.add_friend, link)
        alice_id = bob['friends'][0]['id']
        self.call('bob', friends._cycle)
        self.call('alice', friends._cycle)
        alice = self.call('alice', friends.status)
        bob_id = alice['friends'][0]['id']
        self.assertEqual(alice['friends'][0]['name'], 'Bob')
        self.assertTrue(alice['friends'][0]['incoming_only'])
        self.call('alice', friends.accept_sender, bob_id)
        self.call('alice', friends.set_activity, {'title': 'Song', 'artist': 'Artist', 'album': 'Album', 'artwork_url': 'https://example.org/cover.jpg'})
        self.call('alice', friends.send_message, bob_id, 'Hello Bob')
        self.call('alice', friends.send_message, bob_id, '', {'title': 'Song', 'artist': 'Artist', 'spotify_id': 'abc123'})
        self.call('alice', friends._cycle)
        self.call('bob', friends._cycle)
        received = self.call('bob', friends.status)['friends'][0]
        self.assertEqual(received['status'], 'connected')
        self.assertEqual(received['activity']['title'], 'Song')
        self.assertEqual(received['activity']['artwork_url'], 'https://example.org/cover.jpg')
        self.assertEqual(received['messages'][0]['text'], 'Hello Bob')
        self.assertEqual(received['messages'][1]['track']['spotify_id'], 'abc123')
        self.assertNotIn('Hello Bob', ' '.join(self.records.values()))
        self.call('bob', friends._cycle)
        self.call('alice', friends._cycle)
        self.assertTrue(self.call('alice', friends.status)['friends'][0]['messages'][0]['delivered'])
        self.call('alice', friends.update_profile, 'Alice', False)
        self.call('alice', friends._cycle)
        self.call('bob', friends._cycle)
        self.assertIsNone(self.call('bob', friends.status)['friends'][0]['activity'])
        backup = self.call('alice', friends.export_backup, 'strong password')
        self.assertNotIn('Alice', str(backup))
        with self.assertRaises(ValueError):
            self.call('restored', friends.import_backup, backup, 'wrong password')
        restored = self.call('restored', friends.import_backup, backup, 'strong password')
        self.assertEqual(restored['id'], alice_id)
        self.assertEqual(restored['friends'][0]['id'], bob_id)

    def test_fake_https_and_existing_custom_invites(self):
        self.call('alice', friends.update_profile, 'Alice', True)
        link = self.call('alice', friends.create_invite)
        self.assertTrue(link.startswith('https://mindinguflac.example.com/friend#'))
        payload = link.split('#', 1)[1]
        self.assertEqual(friends.parse_invite(link), friends.parse_invite('mindinguflac://friend/' + payload))
        self.assertEqual(friends.parse_invite(link), friends.parse_invite('Alice invited you to MindinguNet\n' + link))
        with self.assertRaises(ValueError):
            friends.parse_invite(link.replace('mindinguflac.example.com', 'attacker.example.com'))

    def test_new_friend_and_message_notify_only_once(self):
        events = []
        with patch.object(friends, '_event_callback', lambda *event: events.append(event)):
            self.call('alice', friends.update_profile, 'Alice', True)
            self.call('bob', friends.update_profile, 'Bob', True)
            link = self.call('alice', friends.create_invite)
            bob = self.call('bob', friends.add_friend, link)
            alice_id = bob['friends'][0]['id']
            self.call('bob', friends._cycle)
            self.call('alice', friends._cycle)
            self.assertEqual([event[0] for event in events], ['friend'])
            self.call('bob', friends.send_message, alice_id, 'Hello Alice')
            self.call('bob', friends._cycle)
            self.call('alice', friends._cycle)
            self.call('alice', friends._cycle)
            messages = [event for event in events if event[0] == 'message']
            self.assertEqual(len(messages), 1)
            self.assertEqual(messages[0][1], 'Bob')
            self.assertEqual(messages[0][3], 'Hello Alice')

    def test_reused_invitation_receives_first_dm_before_adding_sender(self):
        self.call('alice', friends.update_profile, 'Alice', True)
        link = self.call('alice', friends.create_invite)
        for sender in ('bob', 'carol'):
            self.call(sender, friends.update_profile, sender, True)
            recipient = self.call(sender, friends.add_friend, link)['friends'][0]['id']
            self.call(sender, friends.send_message, recipient, 'Hello')
            self.call(sender, friends._cycle)
            self.call('alice', friends._cycle)
            thread = self.call('alice', friends.status)['friends'][-1]
            self.assertEqual(thread['name'], sender)
            self.assertTrue(thread['incoming_only'])
            self.assertEqual(thread['messages'][0]['text'], 'Hello')
            saved = self.call('alice', friends.accept_sender, thread['id'])['friends'][-1]
            self.assertFalse(saved.get('incoming_only'))
            self.assertEqual(saved['messages'], thread['messages'])

    def test_tampered_friend_request_is_rejected(self):
        self.call('alice', friends.update_profile, 'Alice', True)
        self.call('bob', friends.update_profile, 'Bob', True)
        link = self.call('alice', friends.create_invite)
        self.call('bob', friends.add_friend, link)
        self.call('bob', friends._cycle)
        key = next(key for key in self.records if key[1] == b"request")
        self.records[key] = self.records[key].replace('"signature":"', '"signature":"A')
        self.call('alice', friends._cycle)
        self.assertEqual(self.call('alice', friends.status)['friends'], [])

    def test_offline_queue_survives_restart_and_history_trimming(self):
        self.call('alice', friends.update_profile, 'Alice', True)
        self.call('bob', friends.update_profile, 'Bob', True)
        invitation = self.call('alice', friends.create_invite)
        bob = self.call('bob', friends.add_friend, invitation)
        alice_id = bob['friends'][0]['id']
        for i in range(105):
            self.call('bob', friends.send_message, alice_id, f'message {i}')
        # Reading the persisted state simulates restarting the sender.
        pending = self.call('bob', friends.status)['friends'][0]['messages']
        self.assertEqual(len(pending), 105)
        self.assertTrue(all(not message['delivered'] for message in pending))
        self.call('bob', friends._cycle)
        self.call('alice', friends._cycle)
        self.call('alice', friends._cycle)
        self.call('bob', friends._cycle)
        received = self.call('alice', friends.status)['friends'][0]['messages']
        self.assertEqual(received[0]['text'], 'message 0')

    def test_offline_recipient_can_read_published_batch_after_sender_closes(self):
        self.call('alice', friends.update_profile, 'Alice', True)
        self.call('bob', friends.update_profile, 'Bob', True)
        invitation = self.call('alice', friends.create_invite)
        alice_id = self.call('bob', friends.add_friend, invitation)['friends'][0]['id']
        for text in ('first', 'second', 'third'):
            self.call('bob', friends.send_message, alice_id, text)
        self.call('bob', friends._cycle)  # Bob publishes, then goes offline.
        self.call('alice', friends._cycle)
        received = self.call('alice', friends.status)['friends'][0]['messages']
        self.assertEqual([message['text'] for message in received], ['first', 'second', 'third'])

    def test_paired_empty_phone_adopts_desktop_identity_and_merges_queue(self):
        self.call('desktop', friends.update_profile, 'Alice', True)
        self.call('phone', friends.update_profile, 'Alice', True)
        desktop = self.call('desktop', friends.paired_export)
        self.call('phone', friends.paired_import, desktop, True)
        self.assertEqual(self.call('phone', friends.status)['id'], self.call('desktop', friends.status)['id'])
        self.call('bob', friends.update_profile, 'Bob', True)
        link = self.call('bob', friends.create_invite)
        bob_id = self.call('phone', friends.add_friend, link)['friends'][0]['id']
        self.call('phone', friends.send_message, bob_id, 'Offline message')
        self.call('desktop', friends.paired_import, self.call('phone', friends.paired_export), False)
        stored = self.call('desktop', friends.status)['friends'][0]
        self.assertEqual(stored['id'], bob_id)
        self.assertEqual(stored['messages'][0]['text'], 'Offline message')

    def test_paired_devices_do_not_overwrite_two_established_identities(self):
        self.call('alice', friends.update_profile, 'Alice', True)
        self.call('bob', friends.update_profile, 'Bob', True)
        self.call('charlie', friends.update_profile, 'Charlie', True)
        self.call('alice', friends.add_friend, self.call('charlie', friends.create_invite))
        self.call('bob', friends.add_friend, self.call('charlie', friends.create_invite))
        identity = self.call('bob', friends.status)['id']
        self.call('bob', friends.paired_import, self.call('alice', friends.paired_export), True)
        self.assertEqual(self.call('bob', friends.status)['id'], identity)

    def test_same_system_recovery_secret_restores_identity(self):
        identity = self.call('alice', friends.status)['id']
        # Simulate loss of local app data while the system credential remains.
        (self.root / 'alice' / 'friends' / 'state.json').unlink()
        self.assertEqual(self.call('alice', friends.status)['id'], identity)

    def test_friend_profile_photo_and_description_are_cached_offline(self):
        from PIL import Image
        output = io.BytesIO()
        Image.new('RGB', (24, 24), 'green').save(output, 'WEBP')
        photo = 'data:image/webp;base64,' + base64.b64encode(output.getvalue()).decode()
        self.call('alice', friends.update_profile, 'Alice', True, 'Music lover', photo)
        self.call('bob', friends.update_profile, 'Bob', True)
        self.call('bob', friends.add_friend, self.call('alice', friends.create_invite))
        self.call('bob', friends._cycle)
        self.call('alice', friends._cycle)
        self.call('bob', friends._cycle)
        received = self.call('bob', friends.status)['friends'][0]
        self.assertEqual(received['bio'], 'Music lover')
        self.assertEqual(received['photo'], photo)
        self.records.clear()  # Peer network goes away; saved profile still exists.
        self.assertEqual(self.call('bob', friends.status)['friends'][0]['photo'], photo)

    def test_jam_invitation_join_and_host_playback_are_shared(self):
        self.call('alice', friends.update_profile, 'Alice', True)
        self.call('bob', friends.update_profile, 'Bob', True)
        link = self.call('alice', friends.create_invite)
        alice_id = self.call('bob', friends.add_friend, link)['friends'][0]['id']
        self.call('bob', friends._cycle)
        self.call('alice', friends._cycle)
        bob_id = self.call('alice', friends.status)['friends'][0]['id']
        host = self.call('alice', friends.start_jam, bob_id)
        jam_id = host['jam_host']['id']
        self.call('alice', friends.update_jam, jam_id,
                  {'title': 'Song', 'artist': 'Artist', 'spotify_id': 'track123'}, 32.0, True)
        self.call('alice', friends._cycle)
        self.call('bob', friends._cycle)
        received = self.call('bob', friends.status)['friends'][0]
        self.assertEqual(received['messages'][0]['jam_id'], jam_id)
        self.assertEqual(received['jam']['track']['spotify_id'], 'track123')
        self.assertEqual(received['jam']['position'], 32.0)
        self.call('bob', friends.join_jam, alice_id, jam_id)
        self.call('bob', friends._cycle)
        self.call('alice', friends._cycle)
        self.assertEqual(self.call('alice', friends.status)['friends'][0]['joining'], jam_id)
        self.call('bob', friends.leave_jam)
        self.assertIsNone(self.call('bob', friends.status)['jam_joined'])
        self.assertEqual(self.call('alice', friends.status)['jam_host']['id'], jam_id)
        self.call('bob', friends.join_jam, alice_id, jam_id)
        self.call('alice', friends.leave_jam)
        self.call('alice', friends._cycle)
        self.call('bob', friends._cycle)
        self.assertIsNone(self.call('bob', friends.status)['jam_joined'])
        with self.assertRaisesRegex(ValueError, 'ended'):
            self.call('bob', friends.join_jam, alice_id, jam_id)

    def test_jam_shared_queue_and_guest_attribution(self):
        self.call('alice', friends.update_profile, 'Alice', True)
        self.call('bob', friends.update_profile, 'Bob', True)
        link = self.call('alice', friends.create_invite)
        alice_id = self.call('bob', friends.add_friend, link)['friends'][0]['id']
        self.call('bob', friends._cycle)
        self.call('alice', friends._cycle)
        bob_id = self.call('alice', friends.status)['friends'][0]['id']
        jam_id = self.call('alice', friends.start_jam, bob_id)['jam_host']['id']
        track = {'title': 'First', 'artist': 'Artist', 'spotify_id': 'abc123'}
        queue = [{'id': f'entry-{i}', 'track': {**track, 'title': f'Song {i}'}, 'added_by': 'Alice', 'added_by_id': alice_id} for i in range(30)]
        self.call('alice', friends.update_jam, jam_id, track, 12, True, queue, 'entry-0')
        self.call('alice', friends._cycle)
        self.call('bob', friends._cycle)
        peer = self.call('bob', friends.status)['friends'][0]
        self.assertEqual(len(peer['jam']['queue']), 30)
        self.assertEqual(peer['jam']['current_id'], 'entry-0')
        self.call('bob', friends.join_jam, alice_id, jam_id)
        self.call('bob', friends.add_to_jam, {'title': 'Bob song', 'artist': 'Bob artist'})
        self.call('bob', friends._cycle)
        self.call('alice', friends._cycle)
        host = self.call('alice', friends.status)['jam_host']
        self.assertEqual(host['queue'][-1]['track']['title'], 'Bob song')
        self.assertEqual(host['queue'][-1]['added_by'], 'Bob')
        self.call('alice', friends.update_jam, jam_id, track, 20, True, queue, 'entry-0')
        self.call('alice', friends._cycle)
        self.call('bob', friends._cycle)
        self.assertEqual(self.call('bob', friends.status)['friends'][0]['jam']['queue'][-1]['added_by'], 'Bob')

    def test_message_deletion_is_queued_and_synced_after_reconnect(self):
        self.call('alice', friends.update_profile, 'Alice', True)
        self.call('bob', friends.update_profile, 'Bob', True)
        link = self.call('alice', friends.create_invite)
        alice_id = self.call('bob', friends.add_friend, link)['friends'][0]['id']
        self.call('bob', friends._cycle)
        self.call('alice', friends._cycle)
        self.call('alice', friends._cycle)
        self.call('bob', friends._cycle)
        self.call('bob', friends.send_message, alice_id, 'Private text')
        message_id = self.call('bob', friends.status)['friends'][0]['messages'][0]['id']
        self.call('bob', friends._cycle)
        self.call('alice', friends._cycle)
        self.assertEqual(self.call('alice', friends.status)['friends'][0]['messages'][0]['text'], 'Private text')
        self.call('bob', friends.delete_message, alice_id, message_id)
        queued = self.call('bob', friends.status)['friends'][0]['messages'][0]
        self.assertTrue(queued['deleted'])
        self.assertFalse(queued['deletion_delivered'])
        self.call('bob', friends._cycle)
        self.call('alice', friends._cycle)
        received = self.call('alice', friends.status)['friends'][0]['messages'][0]
        self.assertTrue(received['deleted'])
        self.assertEqual(received['text'], '')
        self.call('alice', friends._cycle)
        self.call('bob', friends._cycle)
        self.assertTrue(self.call('bob', friends.status)['friends'][0]['messages'][0]['deletion_delivered'])
        with self.assertRaises(ValueError):
            self.call('alice', friends.delete_message, self.call('alice', friends.status)['friends'][0]['id'], message_id)


if __name__ == '__main__':
    unittest.main()
