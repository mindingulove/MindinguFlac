"""Real DOM regression: album track titles select tracks instead of reopening the album."""
from pathlib import Path
from playwright.sync_api import sync_playwright

source = (Path(__file__).resolve().parents[1] / 'static/app.js').read_text()
start = source.index('function renderTrackList(')
end = source.index('// Artist & Album Individual Pages', start)
track_list = source[start:end]

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    for width in (390, 1280):
        page = browser.new_page(viewport={'width': width, 'height': 800})
        page.set_content('<div id="rows"></div>')
        page.add_script_tag(content='''
          const $ = id => document.getElementById(id);
          const state = {currentTrack:null}; const libraryDownloadErrors = new Map();
          const esc = s => String(s || '').replaceAll('&','&amp;').replaceAll('<','&lt;');
          const trackKey = x => x.title; const isTrackItem = x => x.type === 'track';
          const trackPlaysValue = () => 0; const playableQueueItem = () => true;
          const artistLinkHtml = x => `<span>${esc(x.artist)}</span>`;
          const albumLinkHtml = (x,t) => `<button type="button" data-open-album>${esc(t)}</button>`;
          const syncActiveTrackRows = () => {}; const bindLibraryButtons = () => {};
          const bindEntityLinks = root => root.querySelectorAll('[data-open-album]').forEach(el => el.onclick = e => {e.stopPropagation(); window.albumOpens++;});
          const selectMusicItem = item => { window.selected = item.title; }; window.albumOpens=0;
        ''' + track_list)
        track = {'type':'track','title':'Song','artist':'Artist','album':'Album','offline':True}
        page.evaluate('(track) => renderTrackList("rows", [track], "album")', track)
        assert page.locator('.track-main [data-open-album]').count() == 0
        page.locator('.track-main strong').click()
        assert page.evaluate('window.selected') == 'Song'
        assert page.evaluate('window.albumOpens') == 0
        page.evaluate('(track) => renderTrackList("rows", [track], "artist")', track)
        assert page.locator('.track-main [data-open-album]').count() == 1
        page.locator('.track-main [data-open-album]').click()
        assert page.evaluate('window.albumOpens') == 1
        page.close()
    browser.close()
print('Album title selects track on phone and desktop; artist track title retains album link')
