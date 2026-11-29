import json
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
import friends
import nearby


class FakeSocket:
    def __init__(self): self.packets = []
    def sendto(self, data, address): self.packets.append((data, address))


class NearbyTests(unittest.TestCase):
    def test_nearby_request_requires_acceptance_and_verifies_signature(self):
        akey, bkey = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
        a = {'id': friends._public(akey), 'exchange': friends._public(X25519PrivateKey.generate()), 'name': 'Alice'}
        b = {'id': friends._public(bkey), 'exchange': friends._public(X25519PrivateKey.generate()), 'name': 'Bob'}
        alice, bob = nearby.NearbyService(), nearby.NearbyService()
        alice.sock, bob.sock = FakeSocket(), FakeSocket()
        alice.identity = lambda: (a, akey)
        bob.identity = lambda: (b, bkey)
        alice.receive(bob.encode(b, bkey, 'hello'), '192.168.1.2')
        self.assertEqual(alice.status()['peers'][0]['name'], 'Bob')
        with patch.object(friends, 'add_verified_nearby') as add, patch.object(friends, 'notify_event') as notify:
            alice.request(b['id'])
            request_packet = alice.sock.packets[0][0]
            bob.receive(request_packet, '192.168.1.1')
            bob.receive(request_packet, '192.168.1.1')
            self.assertEqual(len(bob.status()['requests']), 1)
            notify.assert_called_once_with('request', 'Alice', a['id'], 'Sent you a friend request')
            add.assert_not_called()
            request_id = bob.status()['requests'][0]['request_id']
            bob.reply(request_id, True)
            self.assertEqual(add.call_count, 1)
            alice.receive(bob.sock.packets[0][0], '192.168.1.2')
            self.assertEqual(add.call_count, 2)
            self.assertEqual(notify.call_count, 2)
            notify.assert_called_with('friend', 'Bob', b['id'], 'Accepted your friend request')
        packet = json.loads(alice.encode(a, akey, 'hello'))
        packet['body']['name'] = 'Imposter'
        bob.receive(json.dumps(packet).encode(), '192.168.1.1')
        self.assertFalse(bob.status()['peers'])


if __name__ == '__main__':
    unittest.main()
