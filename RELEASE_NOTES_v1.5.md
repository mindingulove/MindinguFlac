# Mindinguflac 1.5

Meet **MindinguNet**, the Mindinguflac network for friends. Create a profile, share a profile card, find friends nearby, exchange messages and music, and see the listening activity friends choose to share.

Start a **Mindingu Jam** to share a queue and synchronize playback. Everyone plays from their own music source on their own device.

MindinguNet uses the public BitTorrent DHT for encrypted peer exchange. Messages wait on the sender's device until delivery. Devices may need to reconnect for messages to be delivered. Keep an encrypted identity backup and recovery password; credential sync between platforms is not guaranteed.

Videos are cached only when enabled in Cache settings or saved for offline listening. Android profile sharing opens the system share sheet for messaging and email apps.

Choose **Share with a friend** from a song's menu to send a song card directly in a MindinguNet conversation. Messages wait for delivery if a friend is offline. Android profile photo selection now opens the system file picker.

Profile invitations use a placeholder HTTPS address for messaging apps, without hosting a website. On Android, enable `mindinguflac.example.com` under supported links when prompted, or later via **Profile → Set up invitation links**. Each recipient must enable it on their own device. If the link does not open in the app, scan the QR code on the profile card with the QR-focused scanner instead.

Friend invitations now wait for the app's friend handler to load and update the friend list immediately. MindinguNet displays native notifications for incoming messages, new friends and nearby requests while its peer is running.
