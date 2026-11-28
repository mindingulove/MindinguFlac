const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('static/app.js', 'utf8');
const html = fs.readFileSync('static/index.html', 'utf8');
const section = (start, end) => source.slice(source.indexOf(start), source.indexOf(end, source.indexOf(start)));
const shared = [], nodes = new Map();
const context = vm.createContext({
  IS_ANDROID: true, window: {MindinguflacAndroid: {share: value => shared.push(value)}},
  navigator: {}, showToast: value => shared.push(value),
  $: id => { if (!nodes.has(id)) nodes.set(id, {style: {}}); return nodes.get(id); },
  trackIdentityValue: (track, key) => track[key] || '',
  menu: {hidden: false},
});
vm.runInContext(section('async function shareContextLink(', '// The row\'s own library button'), context);
const setup = vm.runInContext(`(track) => { ${section('  const trackShareMenu =', '  const btnCopySpotify =')} }`, context);
for (const id of ['ctxShareTrackAndroid', 'ctxShareAlbumAndroid', 'ctxShareArtistAndroid']) {
  assert.ok(html.includes(`id="${id}"`), `${id} exists in Android menu`);
}
setup({title: 'Song', spotify_id: 'abc123'});
assert.equal(nodes.get('ctxShareMenuItem').style.display, 'none');
assert.equal(nodes.get('ctxShareTrackAndroid').style.display, 'flex');
nodes.get('ctxShareTrackAndroid').onclick();
assert.equal(shared.pop(), 'Song\nhttps://open.spotify.com/track/abc123');
assert.equal(context.menu.hidden, true);
setup({title: 'Video', youtube_url: 'https://youtu.be/abcdefghijk'});
nodes.get('ctxShareTrackAndroid').onclick();
assert.equal(shared.pop(), 'Video\nhttps://youtu.be/abcdefghijk');
setup({title: 'Missing'});
nodes.get('ctxShareTrackAndroid').onclick();
assert.equal(shared.pop(), 'No public link available to share.');
context.IS_ANDROID = false;
setup({title: 'Song', spotify_id: 'abc123'});
assert.equal(nodes.get('ctxShareMenuItem').style.display, '');
assert.equal(nodes.get('ctxShareTrackAndroid').style.display, 'none');
console.log('Android opens native share directly; desktop keeps its existing menu');
