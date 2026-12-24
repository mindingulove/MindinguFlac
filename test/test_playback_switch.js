const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../static/app.js"), "utf8");
function definition(name, next) {
  return source.slice(source.indexOf("async function " + name), source.indexOf("\nfunction " + next, source.indexOf("async function " + name)));
}
const state = {playbackRequestId: 1, currentTrack: {title: "A"}, activeJobId: "old"};
const calls = [];
let resolveResponse;
const context = vm.createContext({
  state, encodeURIComponent, trackKey: t => t.title, serviceDownloadPayload: () => ({}),
  setTimeout: callback => callback(),
  api: (route, options) => {
    calls.push([route, options]);
    if (route === "/api/service/cancel") return Promise.resolve();
    return new Promise(resolve => { resolveResponse = resolve; });
  }
});
vm.runInContext(definition("startServiceDownload", "startMonochromeDirectPlayback"), context);
vm.runInContext(definition("watchServiceDownload", "tryStartAudio"), context);

(async () => {
  const start = context.startServiceDownload(state.currentTrack);
  state.playbackRequestId++;
  state.currentTrack = {title: "B"};
  state.activeJobId = "new";
  resolveResponse({id: "old"});
  await start;
  assert.deepEqual(JSON.parse(calls.at(-1)[1].body), {job_id: "old", playback_only: true});
  const watch = context.watchServiceDownload("new", state.currentTrack, "stream", 2);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(calls.at(-1)[0], "/api/service/downloads?job_id=new");
  state.playbackRequestId++;
  state.activeJobId = "third";
  resolveResponse({jobs: [{id: "new", status: "error"}]});
  await watch;
  assert.equal(state.activeJobId, "third");
  assert.equal(state.audioBuffering, undefined);
  console.log("Late start and status responses cannot replace the latest selection.");
})().catch(error => { console.error(error); process.exitCode = 1; });
