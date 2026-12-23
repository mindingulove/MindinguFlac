const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const source = fs.readFileSync('static/friends_ui.js','utf8');
const block = source.slice(source.indexOf('  let linkPromptShown'), source.indexOf("  $f('profileAdd').onclick"));
function session(enabled) {
  const dialog = {open:false, close(){ this.open = false; }};
  const env = {IS_ANDROID:true, snapshot:{name:'Listener'}, enabled, calls:0,
    androidPeer:{friendLinksEnabled:()=>env.enabled}, $f:()=>dialog,
    document:{querySelector:()=>dialog.open,addEventListener:(_,fn)=>env.resume=fn},
    showDialog:()=>{env.calls++; dialog.open=true;}, dialog};
  vm.runInNewContext(block,env);
  env.maybePromptFriendLinks();
  return env;
}
const ready = session(true);
assert.equal(ready.calls,0);
const pending = session(false);
assert.equal(pending.calls,1);
pending.enabled=true;
pending.resume();
assert.equal(pending.dialog.open,false);
const declined = session(false);
declined.dialog.close();
declined.resume();
assert.equal(declined.calls,1);
console.log('Invitation links prompt respects setup, return from settings and dismissal.');
