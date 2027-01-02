const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../static/app.js'), 'utf8');
const helper = source.slice(source.indexOf('async function stopMonochromeOnBackendError('),
  source.indexOf('function reconnectMonochromeAfterBuffer('));

test('current provider IDs route through the shared browser stream endpoint', () => {
  const context = {};
  vm.createContext(context);
  vm.runInContext(source.slice(source.indexOf('function isMonochromeDirectStreamUrl('),
    source.indexOf('function knownTrackDurationSeconds(')), context);
  for (const provider of ['newapi', 'fallback', 'fallback2', 'default', 'pooh', 'senl', 'x']) {
    const url = `https://api.jukebox.work/v2/play/${provider}%3Afixture_123`;
    assert.equal(context.browserAudioStreamUrl(url),
      `/api/monochrome/stream?url=${encodeURIComponent(url)}`);
  }
  assert.equal(context.isMonochromeDirectStreamUrl('https://api.jukebox.work.evil/v2/play/default%3A123'), false);
});

function fixture(response) {
  const state = { playbackRequestId: 7, currentStreamUrl: 'fixture-stream',
    directStreamReconnectTimer: 1, audioBuffering: true, autoplayWanted: true };
  const calls = [];
  const context = { state, api: async () => response,
    clearTimeout: () => calls.push('timer-cleared'),
    setPlayerStatus: message => calls.push(message),
    logMonochromePlaybackActivity: () => {}, syncPlayPauseButton: () => {} };
  vm.createContext(context);
  vm.runInContext(helper + '\nglobalThis.check = stopMonochromeOnBackendError;', context);
  return { state, calls, check: context.check,
    audio: { pause: () => calls.push('paused') } };
}

test('upstream error stops retries and displays real failure', async () => {
  const f = fixture({ error: 'Fixture upstream rejection' });
  assert.equal(await f.check(f.audio, 7, 'fixture-stream'), true);
  assert.equal(f.state.monochromeFailedRequestId, 7);
  assert.equal(f.state.audioBuffering, false);
  assert.equal(f.state.autoplayWanted, false);
  assert.deepEqual(f.calls, ['timer-cleared', 'paused', 'Fixture upstream rejection']);
});

test('pending transfer is not labeled a decoder failure', async () => {
  const f = fixture({ error: '' });
  assert.equal(await f.check(f.audio, 7, 'fixture-stream'), false);
  assert.equal(f.state.audioBuffering, true);
  assert.deepEqual(f.calls, []);
});

test('late failure cannot stop a newer playback request', async () => {
  const f = fixture({ error: 'Fixture upstream rejection' });
  f.state.playbackRequestId = 8;
  assert.equal(await f.check(f.audio, 7, 'fixture-stream'), true);
  assert.equal(f.state.audioBuffering, true);
  assert.deepEqual(f.calls, []);
});
