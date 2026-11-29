"""Exercise song sharing and profile photo preparation in a browser."""
import functools
import io
import threading
import time
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class FriendShareBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1] / 'static'
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=str(root)))
        cls.server_thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.server_thread.start()
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(headless=True, args=['--no-sandbox'])

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.snapshot = {'name': 'Alice', 'id': 'alice', 'network': 'online', 'share_activity': True,
                         'jam_host': None, 'jam_joined': None, 'friends': [
                             {'id': 'bob', 'name': 'Bob', 'status': 'pending', 'messages': []}]}
        self.sent = []
        self.errors = []

    def page(self, width, android=False):
        page = self.browser.new_page(viewport={'width': width, 'height': 844})
        if android:
            page.add_init_script("window.MindinguflacAndroid={openFriendLinkSettings:()=>window.__openedLinkSettings=true};")
        def route(request):
            suffix = request.request.url.split('/api/friends', 1)[-1]
            if suffix == '/nearby':
                request.fulfill(json={'peers': [], 'requests': [], 'outgoing': []})
                return
            if suffix == '/recovery':
                request.fulfill(json={'secret': 'temporary', 'store': 'test'})
                return
            if suffix == '/profile':
                self.snapshot.update(request.request.post_data_json)
            if suffix == '/message':
                body = request.request.post_data_json
                self.sent.append(body)
                self.snapshot['friends'][0]['messages'].append({'id': 'test', 'from_me': True,
                    'track': body['track'], 'time': time.time(), 'delivered': False})
            if suffix == '/add':
                self.sent.append(request.request.post_data_json)
            if suffix == '/activity':
                self.sent.append(request.request.post_data_json)
            request.fulfill(json=self.snapshot)
        page.route('**/api/**', lambda request: request.fulfill(status=404, json={'error': 'Not used in this test'}))
        page.route('**/api/friends**', route)
        page.on('pageerror', lambda error: self.errors.append(str(error)))
        page.goto(f'http://127.0.0.1:{self.server.server_port}/', wait_until='domcontentloaded')
        page.wait_for_function("document.getElementById('profileButton').textContent === 'A'")
        self.addCleanup(page.close)
        return page

    def test_track_menu_shares_selected_song_with_offline_friend(self):
        for width in (390, 1280):
            with self.subTest(width=width):
                self.snapshot['friends'][0]['messages'] = []
                page = self.page(width)
                page.evaluate("""() => { const e = new MouseEvent('contextmenu', {bubbles:true,cancelable:true,clientX:50,clientY:50});
                    showTrackContextMenu(e,{title:'Song',artist:'Artist',album:'Album',spotify_id:'spotify:track:ABC123',artwork_url:'https://example.org/cover.png'}); }""")
                page.locator('#ctxShareWithFriend').click()
                page.locator('[data-share-friend="bob"]').click()
                page.locator('#friendChatPage').wait_for()
                self.assertEqual(page.locator('#friendChatName').inner_text(), 'Bob')
                self.assertIn('Song', page.locator('.shared-song-card').inner_text())
                self.assertIn('Waiting', page.locator('.friends-bubble').inner_text())
                self.assertEqual(self.sent[-1]['friend_id'], 'bob')
                self.assertEqual(self.sent[-1]['track']['spotify_id'], 'ABC123')
                self.assertEqual(self.sent[-1]['track']['artwork_url'], 'https://example.org/cover.png')
                self.assertFalse(self.errors)

    def test_profile_photo_preview_and_saved_image_decode(self):
        page = self.page(390)
        image = Image.new('RGB', (128, 128))
        image.putdata([((x*37+y*17)%256, (x*11+y*43)%256, (x*29+y*13)%256)
                       for y in range(128) for x in range(128)])
        data = io.BytesIO()
        image.save(data, format='PNG')
        page.locator('#profileButton').click()
        avatar = page.locator('#profileFriends .friends-person .friends-avatar').first
        avatar.wait_for()
        page.wait_for_function("getComputedStyle(document.querySelector('#profileFriends .friends-person .friends-avatar')).display === 'grid'")
        page.wait_for_timeout(50)
        self.assertEqual(avatar.inner_text(), 'B')
        self.assertEqual(page.locator('#profileFriends .friends-person .friends-avatar').first.evaluate("e => getComputedStyle(e).display"), 'grid')
        self.assertEqual(page.locator('#profileFriends .friends-person .friends-avatar').first.evaluate("e => getComputedStyle(e).alignItems + ' ' + getComputedStyle(e).justifyItems"), 'center center')
        page.locator('#profileEdit').click()
        page.evaluate('window.createImageBitmap = undefined')
        page.locator('#profilePhotoInput').set_input_files({'name': 'photo.png', 'mimeType': 'image/png', 'buffer': data.getvalue()})
        page.wait_for_function("document.getElementById('profilePhotoPreview').style.backgroundImage.includes('data:image/webp')")
        page.locator('#profileForm button[type=submit]').click()
        page.locator('#profileDialog').wait_for(state='hidden')
        photo = self.snapshot['photo']
        self.assertTrue(photo.startswith('data:image/webp;base64,'))
        self.assertTrue(page.evaluate("url => new Promise(resolve => { const image = new Image(); image.onload=()=>resolve(image.naturalWidth>0); image.onerror=()=>resolve(false); image.src=url; })", photo))
        self.assertFalse(self.errors)

    def test_android_setup_and_fake_https_invitation_dispatch(self):
        page = self.page(390, android=True)
        page.locator('#friendLinkSettingsDialog[open]').wait_for()
        page.locator('#friendLinkSettingsOpen').click()
        self.assertTrue(page.evaluate('window.__openedLinkSettings'))
        invitation = 'https://mindinguflac.example.com/friend#testpayload'
        self.assertTrue(page.evaluate('link => window.handleDevicePairingUrl(link)', invitation))
        page.wait_for_timeout(100)
        self.assertEqual(self.sent[-1]['link'], invitation)
        self.assertFalse(self.errors)

    def test_stale_refresh_does_not_hide_just_added_friend(self):
        self.snapshot['friends'] = []
        page = self.page(390)
        page.evaluate("""() => {
          window.api = (path, options={}) => {
            if (path === '/api/friends/add') return Promise.resolve({name:'Alice',id:'alice',friends:[{id:'bob',name:'Bob',status:'pending',messages:[]}]});
            if (path === '/api/friends') return new Promise(resolve => { window.__finishOldRefresh = resolve; });
            if (path === '/api/friends/nearby') return Promise.resolve({peers:[],requests:[],outgoing:[]});
            return Promise.resolve({});
          };
        }""")
        page.locator('#profileButton').click()
        page.wait_for_function('typeof window.__finishOldRefresh === "function"')
        page.evaluate("window.handleDevicePairingUrl('https://mindinguflac.example.com/friend#test')")
        page.locator('#profileFriends [data-friend="bob"]').wait_for()
        page.evaluate("window.__finishOldRefresh({name:'Alice',id:'alice',friends:[]})")
        page.wait_for_timeout(100)
        self.assertEqual(page.locator('#profileFriends [data-friend="bob"]').count(), 1)

    def test_profile_header_stays_fixed_while_friends_scroll(self):
        self.snapshot['friends'] = [
            {'id': f'friend-{i}', 'name': f'Friend {i}', 'status': 'connected', 'messages': []}
            for i in range(40)
        ]
        for width in (390, 1280):
            with self.subTest(width=width):
                page = self.page(width)
                page.locator('#profileButton').click()
                before = page.locator('#profileAvatar').bounding_box()
                page.locator('#profileContent').evaluate('(element) => { element.scrollTop = element.scrollHeight; }')
                page.wait_for_timeout(100)
                after = page.locator('#profileAvatar').bounding_box()
                self.assertGreater(page.locator('#profileContent').evaluate('(element) => element.scrollTop'), 0)
                self.assertAlmostEqual(before['y'], after['y'], delta=1)
                self.assertGreaterEqual(after['y'], 20)
                self.assertEqual(page.locator('#profilePanel').evaluate('(element) => element.scrollTop'), 0)

    def test_profile_swipe_right_closes_but_vertical_drag_does_not(self):
        page = self.page(390)
        page.locator('#profileButton').click()
        page.evaluate("""() => {
          const panel=document.getElementById('profileContent');
          const fire=(type,x,y)=>{const e=new Event(type,{bubbles:true,cancelable:true});
            Object.defineProperty(e,'touches',{value:type==='touchend'?[]:[{clientX:x,clientY:y}]});panel.dispatchEvent(e);};
          fire('touchstart',100,200);fire('touchmove',110,300);fire('touchend',110,300);
        }""")
        self.assertTrue(page.locator('#profilePanel').is_visible())
        page.evaluate("""() => {
          const panel=document.getElementById('profileContent');
          const fire=(type,x,y)=>{const e=new Event(type,{bubbles:true,cancelable:true});
            Object.defineProperty(e,'touches',{value:type==='touchend'?[]:[{clientX:x,clientY:y}]});panel.dispatchEvent(e);};
          fire('touchstart',100,200);fire('touchmove',280,205);fire('touchend',280,205);
        }""")
        self.assertFalse(page.locator('#profilePanel').is_visible())
        self.assertFalse(page.locator('#friendsScrim').is_visible())

    def test_android_status_inset_keeps_profile_below_system_icons(self):
        page = self.page(390, android=True)
        page.locator('#friendLinkSettingsDialog[open]').wait_for()
        page.locator('#friendLinkSettingsDialog [data-close-dialog]').click()
        page.evaluate("document.documentElement.style.setProperty('--android-status-overlap','32px')")
        page.locator('#profileButton').click()
        self.assertGreaterEqual(page.locator('#profileAvatar').bounding_box()['y'], 52)

    def test_friend_activity_missing_artwork_loads_it_without_delaying_playback(self):
        self.snapshot['friends'][0]['activity'] = {'title': 'Song', 'artist': 'Artist', 'time': time.time()}
        page = self.page(1280)
        page.route('**/api/music/enrich', lambda request: request.fulfill(json={'tracks': [{'artwork_url': 'https://example.org/cover.jpg'}]}))
        page.evaluate("""() => {
          window.selectMusicItem=async item=>{state.currentTrack=item;window.__selectedSong=item.title;};
          window.renderSideCover=track=>{window.__cover=track.artwork_url;};
          window.updateMediaSession=()=>{};
        }""")
        page.locator('#friendsActivityButton').click()
        page.locator('#activityFriends [data-friend="bob"]').click()
        page.wait_for_function("window.__selectedSong === 'Song'")
        page.wait_for_function("window.__cover === 'https://example.org/cover.jpg'")
        page.wait_for_timeout(100)
        self.assertFalse(self.sent, 'activity must publish only after playback starts')
        page.evaluate('window.MindinguflacFriends.recordListening(state.currentTrack)')
        page.wait_for_timeout(100)
        self.assertEqual(self.sent[-1]['track']['artwork_url'], 'https://example.org/cover.jpg')
        self.assertFalse(self.errors)


if __name__ == '__main__':
    unittest.main()
