# Mindinguflac 1.5

Meet **MindinguNet**, the Mindinguflac network for friends. Create a profile, share a profile card, find friends nearby, exchange messages and music, and see the listening activity friends choose to share.

Start a **Mindingu Jam** to share a queue and synchronize playback. Everyone plays from their own music source on their own device.

MindinguNet uses the public BitTorrent DHT for encrypted peer exchange. Messages wait on the sender's device until delivery. Devices may need to reconnect for messages to be delivered. Keep an encrypted identity backup and recovery password; credential sync between platforms is not guaranteed.

Videos are cached only when enabled in Cache settings or saved for offline listening. Android profile sharing opens the system share sheet for messaging and email apps.

Choose **Share with a friend** from a song's menu to send a song card directly in a MindinguNet conversation. Messages wait for delivery if a friend is offline. Android profile photo selection now opens the system file picker.

Android photo selection now reads system photo-picker URIs, and the profile editor can decode images on WebViews without `createImageBitmap`. Profiles without a photo show the owner's first initial centered in the avatar. Friends' latest listening keeps its artwork, with missing covers filled in after playback starts.

Profile invitations use a placeholder HTTPS address for messaging apps, without hosting a website. On Android, enable `mindinguflac.example.com` under supported links when prompted, or later via **Profile → Set up invitation links**. Each recipient must enable it on their own device. If the link does not open in the app, scan the QR code on the profile card with the QR-focused scanner instead.

Friend invitations now wait for the app's friend handler to load and update the friend list immediately. MindinguNet displays native notifications for incoming messages, new friends and nearby requests while its peer is running.

The profile tray keeps your name and photo fixed below the phone's status bar while the friend list scrolls. Swipe right to close the tray.

Android checks for newer APK build numbers even when the release version remains 1.5. Install this update once manually to enable build-number notifications for future replacements.

Android build 48 lets you receive a first DM before adding the sender. Tap **Add friend** under their name to keep them in your friends list. Chat uses the main back arrow, and outgoing messages publish before the app checks for incoming mail.

Android build 49 enables background messaging by default after you open the app. Disable **Keep MindinguNet online** in the profile tray at any time. Listening activity checks up to four friends at once before scanning invitations, and an open friend profile refreshes when a new song arrives.

Android build 50 uses the Settings switch for background messaging. The desktop listening activity button sits beside the profile avatar, including in narrow windows.

Android resizes the content area when the keyboard opens and accounts for status bar overlap in the search header.

Android build 51 shows guest additions in the host’s Up Next queue as soon as the app receives them, including while the queue is open. Profile and Listening activity trays animate when opening and closing.

When the host leaves a Mindingu Jam, each guest automatically exits when their device receives the end of that session. Leaving as a guest only disconnects that guest. Update the host and guest apps for this behavior.
