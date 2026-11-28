const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(require('node:path').join(__dirname, '../static/app.js'), 'utf8');
const start = source.indexOf('function refreshRecentTracksView()');
const end = source.indexOf('// Mirrors bindStatsEntityContextMenus', start);
assert(start >= 0 && end > start);
const calls = [];
const elements = { recentTracksGrid: {}, fullRecentTracks: {}, queueRecentList: {}, queuePanel: {hidden: false} };
function renderHomePage() {}
const state = { catalog: {recent_tracks: [{title: 'New'}, {title: 'Old'}]}, viewStack: [{render: renderHomePage}] };
const ctx = vm.createContext({ state, renderHomePage, $: id => elements[id] || null,
  uniqueRecentTracks: tracks => tracks, renderCards: (id, tracks) => calls.push([id, tracks[0].title]),
  bindRecentTrackContextMenus: (id) => calls.push(['bind', id]),
  renderTrackList: (id, tracks) => calls.push([id, tracks[0].title]),
  renderQueueTracks: (id, tracks) => calls.push([id, tracks[0].title]),
  redrawCatalogPage: () => calls.push(['redraw']) });
vm.runInContext(source.slice(start, end), ctx);
ctx.refreshRecentTracksView();
assert.deepEqual(calls, [['recentTracksGrid','New'], ['bind','recentTracksGrid'], ['fullRecentTracks','New'], ['queueRecentList','New']]);
calls.length = 0; delete elements.recentTracksGrid; delete elements.fullRecentTracks; delete elements.queueRecentList;
ctx.refreshRecentTracksView();
assert.deepEqual(calls, [['redraw']], 'first recent track creates the Home section');
const selection = source.slice(source.indexOf('async function selectMusicItem('), source.indexOf('if (contextList && contextList.length)', source.indexOf('async function selectMusicItem(')));
assert.match(selection, /state\.catalog\.recent_tracks\s*=[\s\S]*refreshRecentTracksView\(\)/, 'selection immediately refreshes history');
console.log('Recent history refreshes visible grids, list and queue');
