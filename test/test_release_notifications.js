const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(require('node:path').join(__dirname, '../static/app.js'), 'utf8');
const start = source.indexOf('async function checkForReleaseUpdate()');
const end = source.indexOf('\nfunction requestYoutubeLoginAndRetry(', start);
assert(start >= 0 && end > start);
let current = null, calls = [], action;
const context = vm.createContext({ IS_ANDROID:false, localStorage:{getItem:()=>current,setItem:(_,v)=>{current=v;}},
 api: async (path) => {calls.push(path); return path === '/api/update/check' ? {available:true,version:'1.4.5',url:'https://github.com/mindingulove/MindinguFlac/releases/tag/v1.4.5'} : {ok:true};},
 showActionToast: (_, label, callback) => {assert.equal(label,'View release'); action=callback;}, hideActionToast:()=>{} });
vm.runInContext(source.slice(start,end), context);
(async()=>{ await context.checkForReleaseUpdate(); assert.equal(current,'1.4.5'); assert(calls.includes('/api/system/notify')); action(); assert(calls.includes('/api/system/open-url')); calls=[]; await context.checkForReleaseUpdate(); assert.deepEqual(calls,['/api/update/check']); context.IS_ANDROID=true; calls=[]; await context.checkForReleaseUpdate(); assert.deepEqual(calls,[]); console.log('Release notification announces once and opens release page'); })().catch(e=>{console.error(e);process.exitCode=1;});
