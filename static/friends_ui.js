/* Decentralized profile, invitations and listening activity. */
(() => {
  let snapshot = null, snapshotRevision = 0, nearbySnapshot = {peers:[],requests:[],outgoing:[]}, currentChat = '', pendingJamId = '', pendingFriendLink = '', lastPublished = '', polling = false, jamBusy = false, jamPublishing = false, draftPhoto = '', savedQueue = null, appliedQueueHash = '';
  const node = document.createElement('div');
  node.innerHTML = `
    <div class="friends-scrim" id="friendsScrim" hidden></div>
    <div class="mindingu-jam-bar" id="jamBar" hidden><div id="jamSummary" class="jam-summary"></div><button type="button" id="jamLeave" class="jam-leave" aria-label="Leave Mindingu Jam">×</button></div>
    <aside class="friends-panel friends-profile-panel" id="profilePanel" aria-label="Profile" hidden>
      <div class="friends-head"><div class="friends-avatar" id="profileAvatar">?</div><div class="friends-profile-title"><h2 id="profileName">Your profile</h2><span>MindinguNet</span></div><button class="friends-close" data-close-friends aria-label="Close">×</button></div>
      <div class="friends-profile-content" id="profileContent">
      <div class="friends-nav">
        <button id="profileEdit"><i class="bi bi-person"></i> Edit profile</button>
        <button id="profileActivity"><i class="bi bi-broadcast"></i> <span>Listening activity</span></button>
        <button id="profileAdd"><i class="bi bi-person-plus"></i> Add friend</button>
        <button id="profileNearby"><i class="bi bi-wifi"></i> Find nearby friends</button>
        <button id="profileShare"><i class="bi bi-share"></i> Share my profile</button>
        <button id="profileLinkSettings"><i class="bi bi-link-45deg"></i> Set up invitation links</button>
        <button id="profileBackup"><i class="bi bi-key"></i> Back up or restore identity</button>
        <label id="peerPreference" hidden><span>Keep MindinguNet online</span><span class="settings-toggle"><input type="checkbox" role="switch" id="peerEnabled"><span class="settings-toggle-track" aria-hidden="true"></span></span></label>
        <button id="profileSettings"><i class="bi bi-gear"></i> Settings</button>
      </div>
      <div class="friends-section-title"><span>Friends</span><span id="profileNetwork" class="friends-muted"></span></div><div id="profileFriends"></div>
      <div class="friends-section-title"><span>Nearby</span></div><div id="nearbyFriends"></div>
      <p class="friends-muted" id="profileSyncWarning" hidden></p>
      <div id="profileMessagesSection" hidden><div class="friends-section-title"><span>Messages</span></div><div id="profileMessages"></div></div>
      </div>
    </aside>
    <aside class="friends-panel friends-activity-panel" id="activityPanel" aria-label="Listening activity" hidden>
      <div class="friends-head"><h2>Listening activity</h2><button class="friends-close" data-close-friends aria-label="Close">×</button></div><div id="activityFriends"></div>
    </aside>
    <dialog class="friends-overlay-dialog" id="profileDialog"><h2>Welcome to MindinguNet</h2><p>Choose the name your friends will see.</p><form id="profileForm"><input id="profileNameInput" maxlength="40" required placeholder="Your name" autocomplete="nickname"><textarea id="profileBioInput" maxlength="120" placeholder="Your description (optional)" aria-label="Profile description"></textarea><div class="friends-avatar" id="profilePhotoPreview" aria-label="Profile photo preview">?</div><label class="friends-photo-picker">Profile photo <input id="profilePhotoInput" type="file" accept="image/*"></label><button type="button" id="profilePhotoRemove" class="friends-text-button">Remove photo</button><p><label><input id="profileSharing" type="checkbox" style="width:auto"> Share my listening activity with friends</label></p><div class="friends-dialog-actions"><button type="button" class="secondary" data-close-dialog>Cancel</button><button type="submit">Save</button></div></form></dialog>
    <dialog class="friends-overlay-dialog" id="friendInviteDialog"><h2>Add a friend</h2><p>Paste a Mindinguflac profile invitation, or scan their QR code.</p><form id="friendInviteForm"><textarea id="friendInviteInput" placeholder="Mindinguflac invitation link" required></textarea><div class="friends-dialog-actions"><button type="button" class="secondary" data-close-dialog>Cancel</button><button type="button" class="secondary" id="friendScan">Scan</button><button type="submit">Add friend</button></div></form></dialog>
    <dialog class="friends-overlay-dialog" id="friendShareDialog"><div class="friends-head"><h2>Share with a friend</h2><button type="button" class="friends-close" data-close-dialog aria-label="Close">×</button></div><p id="friendShareSong"></p><div id="friendShareList" class="friend-share-list"></div><div class="friends-dialog-actions"><button type="button" class="secondary" data-close-dialog>Cancel</button></div></dialog>
    <dialog class="friends-overlay-dialog" id="friendLinkSettingsDialog"><h2>Open friend invitations</h2><p>To open invitations from WhatsApp, enable “Open supported links” and add <strong>mindinguflac.example.com</strong> in Android settings. This is a placeholder address; MindinguNet does not use a website or server.</p><div class="friends-dialog-actions"><button type="button" class="secondary" data-close-dialog>Not now</button><button type="button" id="friendLinkSettingsOpen">Open settings</button></div></dialog>
    <dialog class="friends-overlay-dialog" id="nearbyRequestDialog"><h2>Friend request</h2><p id="nearbyRequestText"></p><div class="friends-dialog-actions"><button type="button" class="secondary" id="nearbyDecline">Decline</button><button type="button" id="nearbyAccept">Accept</button></div></dialog>
    <dialog class="friends-overlay-dialog jam-join-dialog" id="jamJoinDialog"><div class="jam-join-avatar friends-avatar" id="jamJoinAvatar">?</div><h2 id="jamJoinTitle">Join Mindingu Jam?</h2><p><i class="bi bi-headphones"></i> Listen on this device</p><p class="friends-muted">Everyone plays the same queue from their own music sources.</p><div class="friends-dialog-actions"><button type="button" class="secondary" data-close-dialog>Cancel</button><button type="button" id="jamJoinConfirm">Join</button></div></dialog>
    <dialog class="friends-overlay-dialog" id="jamInviteDialog"><div class="friends-head"><h2>Invite friends to your Jam</h2><button type="button" class="friends-close" data-close-dialog aria-label="Close">×</button></div><div id="jamInviteFriends"></div><div class="friends-dialog-actions"><button type="button" class="secondary" data-close-dialog>Done</button></div></dialog>
    <dialog class="friends-overlay-dialog" id="friendProfileDialog"><div class="friends-head"><div class="friends-avatar" id="friendProfileAvatar">?</div><h2 id="friendProfileName">Friend</h2><button type="button" class="friends-close" data-close-dialog aria-label="Close">×</button></div><p id="friendProfileBio"></p><p id="friendProfileSeen"></p><h3>Latest listening</h3><div id="friendProfileActivity"></div><div class="friends-dialog-actions"><button type="button" class="secondary" id="friendProfileMessage">Messages</button><button type="button" id="friendProfileJam">Invite to Mindingu Jam</button></div></dialog>
    <dialog class="friends-overlay-dialog" id="friendBackupDialog"><h2>Back up your identity</h2><p>Your device generates and protects a recovery password. Save the encrypted backup too; transfer both to restore on a different platform.</p><form id="friendBackupForm"><input id="friendBackupPassword" type="text" minlength="8" required placeholder="Recovery password" autocomplete="new-password"><div class="friends-dialog-actions"><button type="button" class="secondary" data-close-dialog>Cancel</button><button type="submit">Create backup</button></div></form><p id="friendBackupResult" class="friends-muted"></p><textarea id="friendBackupData" placeholder="Paste an encrypted backup here to restore" aria-label="Encrypted backup"></textarea><div class="friends-dialog-actions"><button type="button" class="secondary" id="friendBackupRestore">Restore backup</button></div></dialog>`;
  document.body.appendChild(node);
  const $f = id => document.getElementById(id);
  const post = async (path, data) => {
    snapshotRevision++;
    try {return await api(`/api/friends/${path}`, {method:'POST', body:JSON.stringify(data)});}
    finally {snapshotRevision++;}
  };
  const ago = timestamp => {
    if (!timestamp) return 'No activity yet';
    const elapsed = Math.max(0, Math.floor(Date.now()/1000 - Number(timestamp)));
    if (elapsed < 60) return 'Just now';
    if (elapsed < 3600) return `${Math.floor(elapsed/60)} min ago`;
    if (elapsed < 86400) return `${Math.floor(elapsed/3600)} hr ago`;
    return new Date(Number(timestamp)*1000).toLocaleDateString();
  };
  const initials = name => String(name || '?').trim().charAt(0).toUpperCase() || '?';
  const safePhoto = value => /^data:image\/webp;base64,[A-Za-z0-9+/=]+$/.test(value || '') ? value : '';
  function compactProfileWebp(value){
    if(!value.startsWith('data:image/webp;base64,'))return value;
    try {
      const raw=atob(value.slice(value.indexOf(',')+1)),bytes=Uint8Array.from(raw,c=>c.charCodeAt(0));
      const input=new DataView(bytes.buffer),parts=[];let size=12;
      for(let offset=12;offset+8<=bytes.length;){
        const length=input.getUint32(offset+4,true),end=offset+8+length+(length&1);
        if(end>bytes.length)throw Error('Invalid WebP');
        const type=String.fromCharCode(...bytes.subarray(offset,offset+4));
        if(type!=='ICCP'){
          const part=bytes.slice(offset,end);
          if(type==='VP8X' && length>=1)part[8]&=~0x20;
          parts.push(part);size+=part.length;
        }
        offset=end;
      }
      const result=new Uint8Array(size);result.set(bytes.subarray(0,12));new DataView(result.buffer).setUint32(4,size-8,true);
      let offset=12;for(const part of parts){result.set(part,offset);offset+=part.length;}
      return 'data:image/webp;base64,'+btoa(String.fromCharCode(...result));
    }catch(_){return value;}
  }
  function setAvatar(element,name,photo){const url=safePhoto(photo);element.textContent=url?'':initials(name);element.style.backgroundImage=url?`url('${url}')`:'';}
  function avatarMarkup(name,photo){const url=safePhoto(photo);return `<span class="friends-avatar"${url ? ` style="background-image:url('${url}')"` : ''}>${url?'':esc(initials(name))}</span>`;}
  function loadCardImage(src){return new Promise((resolve,reject)=>{const image=new Image();image.onload=()=>resolve(image);image.onerror=()=>reject(new Error('Could not prepare profile card.'));image.src=src;});}
  async function makeProfileCard(qrData){
    const canvas=document.createElement('canvas');canvas.width=720;canvas.height=1080;
    const ctx=canvas.getContext('2d'),gradient=ctx.createLinearGradient(0,0,720,1080);
    gradient.addColorStop(0,'#1d4933');gradient.addColorStop(1,'#080e0b');ctx.fillStyle=gradient;ctx.fillRect(0,0,720,1080);
    ctx.fillStyle='#b7f0c7';ctx.font='bold 25px sans-serif';ctx.textAlign='center';ctx.fillText('MINDINGUNET',360,78);
    ctx.beginPath();ctx.arc(360,250,118,0,Math.PI*2);ctx.fillStyle='#80dba1';ctx.fill();
    if(safePhoto(snapshot?.photo)){
      const image=await loadCardImage(snapshot.photo);ctx.save();ctx.beginPath();ctx.arc(360,250,116,0,Math.PI*2);ctx.clip();ctx.drawImage(image,244,134,232,232);ctx.restore();
    } else {ctx.fillStyle='#0b2915';ctx.font='bold 125px sans-serif';ctx.fillText(initials(snapshot?.name),360,292);}
    ctx.fillStyle='#fff';ctx.font='bold 50px sans-serif';ctx.fillText(String(snapshot?.name || 'Mindinguflac user').slice(0,25),360,445,630);
    ctx.fillStyle='#bdd1c2';ctx.font='25px sans-serif';ctx.fillText('Add me as a friend',360,495);
    ctx.fillStyle='#fff';ctx.fillRect(156,550,408,408);const qr=await loadCardImage(qrData);ctx.imageSmoothingEnabled=false;ctx.drawImage(qr,170,564,380,380);
    ctx.fillStyle='#d7e9dc';ctx.font='22px sans-serif';ctx.fillText('Scan to connect on Mindinguflac',360,1010);
    return canvas;
  }
  const trayAnimations=new WeakMap();
  function setTrayVisible(element, visible) {
    const previous=trayAnimations.get(element);
    if(previous?.visible===visible || (!previous && element.hidden===!visible))return;
    const scrim=element.id==='friendsScrim';
    const property=scrim?'opacity':'transform';
    const outside=scrim?'0':'translateX(100%)';
    const inside=scrim?'1':'translateX(0)';
    const from=element.hidden?outside:getComputedStyle(element)[property];
    previous?.animation.cancel();
    trayAnimations.delete(element);
    element.inert=!visible;
    if(matchMedia('(prefers-reduced-motion: reduce)').matches || !element.animate){
      element.hidden=!visible;
      return;
    }
    element.hidden=false;
    const animation=element.animate([{[property]:from},{[property]:visible?inside:outside}],
      {duration:visible?200:160,easing:visible?'ease-out':'ease-in'});
    trayAnimations.set(element,{visible,animation});
    animation.onfinish=()=>{
      if(trayAnimations.get(element)?.animation!==animation)return;
      element.hidden=!visible;
      trayAnimations.delete(element);
    };
  }
  function closePanels(){
    for(const id of ['profilePanel','activityPanel','friendsScrim'])setTrayVisible($f(id),false);
  }
  function openPanel(id){
    for(const panel of ['profilePanel','activityPanel'])setTrayVisible($f(panel),panel===id);
    setTrayVisible($f('friendsScrim'),true);
    refresh();
  }
  function showDialog(id){ closePanels(); $f(id).showModal(); }
  function enableProfileSwipe(){
    const panel=$f('profilePanel');let startX=0,startY=0,shift=0,dragging=false,tracking=false;
    panel.addEventListener('touchstart',event=>{
      if(event.touches.length!==1)return;
      startX=event.touches[0].clientX;startY=event.touches[0].clientY;shift=0;dragging=false;tracking=true;
      panel.style.transition='none';
    },{passive:true});
    panel.addEventListener('touchmove',event=>{
      if(!tracking || event.touches.length!==1)return;
      const dx=event.touches[0].clientX-startX,dy=event.touches[0].clientY-startY;
      if(!dragging){
        if(Math.abs(dy)>12 && Math.abs(dy)>Math.abs(dx)){tracking=false;return;}
        if(dx>12 && dx>Math.abs(dy)*1.25)dragging=true;
      }
      if(dragging){shift=Math.max(0,dx);panel.style.transform=`translateX(${shift}px)`;if(event.cancelable)event.preventDefault();}
    },{passive:false});
    function finish(){
      if(dragging && shift>Math.min(110,panel.offsetWidth*.3))closePanels();
      panel.style.transition='';panel.style.transform='';tracking=false;dragging=false;shift=0;
    }
    panel.addEventListener('touchend',finish,{passive:true});
    panel.addEventListener('touchcancel',()=>{tracking=false;dragging=false;shift=0;panel.style.transition='';panel.style.transform='';},{passive:true});
  }
  enableProfileSwipe();
  function render(){
    if (!snapshot) return;
    $f('profileName').textContent = snapshot.name || 'Your profile';
    setAvatar($f('profileAvatar'),snapshot.name,snapshot.photo);
    setAvatar($f('profileButton'),snapshot.name,snapshot.photo);
    $f('profileNetwork').textContent = ({online:'Peer network connected',connecting:'Connecting…',starting:'Connecting…',unavailable:'Network unavailable'})[snapshot.network] || '';
    $f('profileSyncWarning').textContent=snapshot.sync_warning || '';
    $f('profileSyncWarning').hidden=!snapshot.sync_warning;
    const friends = snapshot.friends || [];
    const items = friends.filter(friend=>!friend.incoming_only).map(friend => {
      const activity=friend.activity, detail=activity?.title ? `${activity.title} · ${activity.artist || ''}` : (friend.status === 'pending' ? 'Waiting for connection' : 'No activity yet');
      return `<button type="button" class="friends-person" data-friend="${esc(friend.id)}">${avatarMarkup(friend.name,friend.photo)}<span class="friends-info"><strong>${esc(friend.name)}</strong><span>${esc(detail)}</span>${activity?.album ? `<span>${esc(activity.album)}</span>` : ''}</span><span class="friends-time">${activity?.time ? esc(ago(activity.time)) : ''}</span></button>`;
    }).join('');
    const empty='<p class="friends-muted">No friends yet. Share your profile or add an invitation.</p>';
    $f('profileFriends').innerHTML=items || empty;
    $f('activityFriends').innerHTML=items || empty;
    const nearby=(nearbySnapshot.peers || []).filter(peer=>!friends.some(friend=>friend.id===peer.id));
    $f('nearbyFriends').innerHTML=nearby.length ? nearby.map(peer=>{
      const pending=(nearbySnapshot.outgoing || []).some(request=>request.id===peer.id);
      return `<button type="button" class="friends-person" data-nearby="${esc(peer.id)}">${avatarMarkup(peer.name,'')}<span class="friends-info"><strong>${esc(peer.name)}</strong><span>${pending?'Request sent':'On your Wi-Fi'}</span></span><i class="bi bi-person-plus"></i></button>`;
    }).join('') : '<p class="friends-muted">No nearby devices found.</p>';
    const request=nearbySnapshot.requests?.[0],dialog=$f('nearbyRequestDialog');
    if(request && !dialog.open && !document.querySelector('dialog[open]')){
      dialog.dataset.requestId=request.request_id;$f('nearbyRequestText').textContent=`${request.name} wants to add you as a friend.`;dialog.showModal();
    }
    const showMessages=IS_ANDROID || friends.some(friend=>friend.incoming_only && friend.messages?.length);
    $f('profileMessagesSection').hidden=!showMessages;
    if(showMessages) {
      const withMessages=friends.filter(f=>f.messages?.length).sort((a,b)=>
        Number(b.messages.at(-1)?.time || 0)-Number(a.messages.at(-1)?.time || 0));
      $f('profileMessages').innerHTML=withMessages.map(friend=>{
        const message=friend.messages.at(-1);
        return `<button type="button" class="friends-person" data-friend="${esc(friend.id)}">${avatarMarkup(friend.name,friend.photo)}<span class="friends-info"><strong>${esc(friend.name)}</strong><span>${esc(message.text || (message.track ? 'Shared a song' : 'Message deleted'))}</span></span><span class="friends-time">${esc(ago(message.time))}</span></button>`;
      }).join('') || '<p class="friends-muted">No messages yet.</p>';
    }
    if ($f('friendChatPage')) renderChat();
    const profileDialog=$f('friendProfileDialog');
    if(profileDialog.open)renderFriendProfile(profileDialog.dataset.friendId);
  }
  async function refresh(){
    if (polling) return;
    polling=true;
    const revision=snapshotRevision;
    try { const [profile,nearby]=await Promise.all([api('/api/friends'),api('/api/friends/nearby').catch(()=>null)]);
      if(revision===snapshotRevision)snapshot=profile;if(nearby)nearbySnapshot=nearby;render();processPendingFriendLink(); }
    catch(error){ console.warn('Friends unavailable:',error); }
    finally { polling=false; }
  }
  function renderChat(){
    const friend=snapshot?.friends?.find(f=>f.id===currentChat); if(!friend)return;
    $f('friendChatName').textContent=friend.name;
    $f('friendChatAdd').hidden=!friend.incoming_only;
    const messages=friend.messages || [];
    const list=$f('friendChatMessages'), nearBottom=list.scrollHeight-list.scrollTop-list.clientHeight<80;
    list.innerHTML=messages.length ? messages.map((m,i)=>`<div class="friends-bubble${m.from_me?' mine':''}">${m.deleted ? '<em>Message deleted</em>' : esc(m.text || '')}${m.track && !m.deleted ? `<button type="button" class="friends-track shared-song-card" data-message-track="${i}">${m.track.artwork_url ? `<img src="${esc(m.track.artwork_url)}" alt="">` : '<i class="bi bi-music-note-beamed"></i>'}<span><strong>${esc(m.track.title)}</strong><small>${esc(m.track.artist)}</small></span><i class="bi bi-play-fill"></i></button>` : ''}${m.jam_id && !friend.ended_jams?.includes(m.jam_id) && !m.from_me && !m.deleted ? `<button type="button" class="friends-track" data-join-jam="${esc(m.jam_id)}">Join Mindingu Jam</button>` : ''}<small>${esc(ago(m.time))}${m.from_me ? (m.deleted ? (m.deletion_delivered?' · Deleted':' · Deletion waiting') : (m.delivered?' · Delivered':' · Waiting')) : ''}${m.from_me && !m.deleted ? ` · <button class="friend-delete-message" type="button" data-delete-message="${esc(m.id)}">Delete</button>` : ''}</small></div>`).join('') : '<p class="friends-muted">No messages yet.</p>';
    if(nearBottom)list.scrollTop=list.scrollHeight;
    $f('friendShareTrack').disabled=!state.currentTrack;
  }
  function openChat(friendId){
    closePanels();currentChat=friendId;
    pushPage(()=>{
      currentChat=friendId;
      setActiveView('home');
      $f('pageContent').innerHTML=`<section class="friend-chat-page" id="friendChatPage"><header class="friend-chat-header"><div class="friends-avatar" id="friendChatAvatar">?</div><div><h2 id="friendChatName">Messages</h2><button type="button" id="friendChatAdd" hidden>Add friend</button></div></header><div class="friends-conversation" id="friendChatMessages"></div><form id="friendChatForm" class="friend-chat-form"><input id="friendChatInput" maxlength="180" placeholder="Write a message…" required><button type="button" id="friendShareTrack" title="Share current song" aria-label="Share current song"><i class="bi bi-music-note-beamed"></i></button><button type="submit" aria-label="Send message"><i class="bi bi-send-fill"></i></button></form></section>`;
      const friend=snapshot?.friends?.find(item=>item.id===currentChat);
      if(friend)setAvatar($f('friendChatAvatar'),friend.name,friend.photo);
      $f('friendChatAdd').onclick=async()=>{
        try { snapshot=await post('accept-sender',{friend_id:friendId});render(); }
        catch(error){showToast(error.message || 'Could not add friend');}
      };
      $f('friendChatMessages').onclick=async event=>{
        const deletion=event.target.closest('[data-delete-message]');
        if(deletion){try{snapshot=await post('message/delete',{friend_id:currentChat,message_id:deletion.dataset.deleteMessage});renderChat();}catch(error){showToast(error.message || 'Could not delete message');}return;}
        const join=event.target.closest('[data-join-jam]');
        if(join){pendingJamId=join.dataset.joinJam;const friend=snapshot?.friends?.find(item=>item.id===currentChat);
          setAvatar($f('jamJoinAvatar'),friend?.name,friend?.photo);$f('jamJoinTitle').textContent=`Join ${friend?.name || 'friend'}’s Mindingu Jam?`;
          $f('jamJoinDialog').showModal();return;}
        const button=event.target.closest('[data-message-track]');
        const friend=snapshot?.friends?.find(item=>item.id===currentChat);
        const track=friend?.messages?.[Number(button?.dataset.messageTrack)]?.track;
        if(track)void selectMusicItem({...track,kind:'track',type:'track'},'stream');
      };
      $f('friendShareTrack').onclick=async()=>{try{
        const track=state.currentTrack;if(!track)return;
        snapshot=await post('message',{friend_id:currentChat,track:{title:track.title || track.name,artist:track.artist,album:track.album,spotify_id:track.spotify_id || '',artwork_url:track.artwork_url || ''}});renderChat();
      }catch(error){showToast(error.message || 'Could not share song');}};
      $f('friendChatForm').onsubmit=async event=>{event.preventDefault();try{
        snapshot=await post('message',{friend_id:currentChat,text:$f('friendChatInput').value});$f('friendChatInput').value='';renderChat();
      }catch(error){showToast(error.message || 'Could not send message');}};
      renderChat();
    });
  }
  function messageTrack(track){
    return {title:track?.title || track?.name || track?.metadata?.title || '',
      artist:track?.artist || track?.metadata?.artist || '', album:track?.album || track?.metadata?.album || '',
      spotify_id:String(trackIdentityValue(track,'spotify_id') || '').split(':').pop(),
      artwork_url:track?.artwork_url || track?.metadata?.artwork_url || ''};
  }
  function playFriendTrack(track){
    const item={...track,kind:'track',type:'track'},key=trackKey(item);
    void selectMusicItem(item,'stream');
    if(item.artwork_url)return;
    api('/api/music/enrich',{method:'POST',body:JSON.stringify({tracks:[item]}),timeout:30000})
      .then(result=>{
        const artwork=result?.tracks?.[0]?.artwork_url;
        if(!artwork || !state.currentTrack || trackKey(state.currentTrack)!==key || state.currentTrack.artwork_url)return;
        state.currentTrack.artwork_url=artwork;renderSideCover(state.currentTrack);updateMediaSession(state.currentTrack);
        const player=$f('audioPlayer');
        if(state.nativeAudio?.playing || (player && !player.paused))window.MindinguflacFriends?.recordListening(state.currentTrack);
      }).catch(()=>{});
  }
  async function shareTrack(track){
    const song=messageTrack(track);
    if(!song.title || !song.artist){showToast('Song title and artist are needed to share.');return;}
    closePanels();
    const dialog=$f('friendShareDialog'),list=$f('friendShareList');
    $f('friendShareSong').textContent=`${song.title} · ${song.artist}`;
    list.innerHTML='<p class="friends-muted">Loading friends…</p>';
    if(!dialog.open)dialog.showModal();
    try {
      snapshot=await api('/api/friends');render();
      const people=(snapshot?.friends || []).filter(friend=>!friend.incoming_only);
      list.innerHTML=people.length ? people.map(friend=>`<button type="button" class="friends-person" data-share-friend="${esc(friend.id)}">${avatarMarkup(friend.name,friend.photo)}<span class="friends-info"><strong>${esc(friend.name)}</strong></span><i class="bi bi-send"></i></button>`).join('') : '<p class="friends-muted">No friends yet. Add a friend to share songs.</p>';
      list.onclick=async event=>{
        const button=event.target.closest('[data-share-friend]');if(!button || button.disabled)return;
        list.querySelectorAll('button').forEach(item=>item.disabled=true);
        try {snapshot=await post('message',{friend_id:button.dataset.shareFriend,track:song});dialog.close();render();openChat(button.dataset.shareFriend);showToast('Song sent or queued for delivery.');}
        catch(error){list.querySelectorAll('button').forEach(item=>item.disabled=false);showToast(error.message || 'Could not share song.');}
      };
    }catch(error){list.innerHTML='<p class="friends-muted">Could not load friends. Try again.</p>';showToast(error.message || 'Could not load friends.');}
  }
  function showFriendProfile(friendId){
    $f('friendProfileDialog').dataset.friendId=friendId;
    renderFriendProfile(friendId);
    showDialog('friendProfileDialog');
  }
  function renderFriendProfile(friendId){
    const friend=snapshot?.friends?.find(item=>item.id===friendId);if(!friend)return;
    setAvatar($f('friendProfileAvatar'),friend.name,friend.photo);
    $f('friendProfileName').textContent=friend.name;
    $f('friendProfileBio').textContent=friend.bio || '';
    $f('friendProfileSeen').textContent=friend.last_seen ? `Last connected ${ago(friend.last_seen)}` : 'Waiting for connection';
    const activity=friend.activity;
    $f('friendProfileActivity').innerHTML=activity?.title
      ? `<button type="button" class="friends-track" id="friendProfilePlay"><i class="bi bi-play-fill"></i> ${esc(activity.title)} · ${esc(activity.artist)}<small> ${esc(ago(activity.time))}</small></button>`
      : '<p class="friends-muted">No listening activity received yet.</p>';
    $f('friendProfileMessage').hidden=!IS_ANDROID;
    $f('friendProfileMessage').onclick=()=>{$f('friendProfileDialog').close();openChat(friendId);};
    $f('friendProfileJam').onclick=()=>{ $f('friendProfileDialog').close();void startJam(friendId); };
    $f('friendProfilePlay')?.addEventListener('click',()=>{$f('friendProfileDialog').close();playFriendTrack(activity);});
  }
  function editProfile(){
    $f('profileNameInput').value=snapshot?.name || '';
    $f('profileBioInput').value=snapshot?.bio || '';
    draftPhoto=snapshot?.photo || '';
    setAvatar($f('profilePhotoPreview'),snapshot?.name,draftPhoto);
    $f('profilePhotoInput').value='';
    $f('profileSharing').checked=snapshot?.share_activity !== false;
    showDialog('profileDialog');
  }
  async function addInvite(link){
    try { snapshot=await post('add',{link}); render(); openPanel('profilePanel'); showToast('Friend added. Waiting for peer connection.'); }
    catch(error){ showToast(error.message || 'Could not add friend.',6000); }
  }
  function processPendingFriendLink(){
    if(!pendingFriendLink || !snapshot)return;
    if(!snapshot.name){if(!$f('profileDialog').open)editProfile();return;}
    const link=pendingFriendLink;pendingFriendLink='';void addInvite(link);
  }
  async function startJam(friendId){
    try {snapshot=await post('jam/start',{friend_id:friendId});renderJam();await publishJam();showToast('Mindingu Jam invitation queued.');}
    catch(error){showToast(error.message || 'Could not start Mindingu Jam.');}
  }
  $f('startJamFromDevices').onclick=async()=>{
    try {
      if(!snapshot?.jam_host){snapshot=await post('jam/start',{});renderJam();await publishJam();}
      closeConnectPanel();
      const list=$f('jamInviteFriends');
      list.innerHTML=(snapshot?.friends || []).filter(friend=>!friend.incoming_only).map(friend=>`<button type="button" class="friends-person" data-jam-invite="${esc(friend.id)}">${avatarMarkup(friend.name,friend.photo)}<span class="friends-info"><strong>${esc(friend.name)}</strong></span><span class="friends-time">Invite</span></button>`).join('') || '<p class="friends-muted">Add friends first to invite them.</p>';
      $f('jamInviteDialog').showModal();
    }catch(error){showToast(error.message || 'Could not start Mindingu Jam');}
  };
  $f('jamInviteFriends').onclick=event=>{const id=event.target.closest('[data-jam-invite]')?.dataset.jamInvite;if(id)void startJam(id);};
  $f('jamJoinConfirm').onclick=async()=>{try{
    snapshot=await post('jam/join',{friend_id:currentChat,id:pendingJamId});$f('jamJoinDialog').close();renderJam();void followJam();
  }catch(error){showToast(error.message || 'Could not join Jam');}};
  function renderJam(){
    const host=snapshot?.jam_host, joined=snapshot?.jam_joined;
    if(!joined && savedQueue){
      state.queue=savedQueue.queue;
      state.originalQueue=savedQueue.original;
      state.queueIndex=savedQueue.index;
      savedQueue=null;
      appliedQueueHash='';
      if(!$f('queuePanel').hidden)refreshQueuePanel();
      updateSidebarNextQueue();
    }
    const active=!!(host || joined), remote=$f('remotePlaybackBanner');
    document.body.classList.toggle('has-jam',active);
    $f('jamBar').hidden=!active || !!(remote && !remote.hidden);
    const hostFriend=joined ? snapshot?.friends?.find(item=>item.id===joined.host) : null;
    const name=host ? snapshot?.name : hostFriend?.name;
    const others=(hostFriend?.jam?.participants || []).filter(person=>person.id!==snapshot?.id)
      .map(person=>snapshot?.friends?.find(friend=>friend.id===person.id) || person);
    const people=host ? [{name:snapshot?.name,photo:snapshot?.photo},...(snapshot?.friends || []).filter(f=>f.joining===host.id)]
      : [hostFriend,...others,{name:snapshot?.name,photo:snapshot?.photo}].filter(Boolean);
    const currentJam=host || hostFriend?.jam;
    const currentEntry=currentJam?.queue?.find(entry=>entry.id===currentJam.current_id);
    const label=`${name || 'Friend'}’s Jam${currentEntry?.added_by ? ` · Added by ${currentEntry.added_by}` : ''}`;
    const markup=`<strong>${esc(label)}</strong><span class="jam-avatars">${people.slice(0,3).map(person=>avatarMarkup(person.name,person.photo)).join('')}</span>`;
    $f('jamSummary').innerHTML=markup;
    remote?.querySelector('.remote-jam')?.remove();
    if(active && remote && !remote.hidden){
      const item=document.createElement('span');item.className='remote-jam';
      const title=document.createElement('span');title.className='jam-summary';title.innerHTML=markup;
      const leave=document.createElement('button');leave.type='button';leave.className='jam-leave';leave.textContent='×';
      leave.setAttribute('aria-label','Leave Mindingu Jam');leave.onclick=event=>{event.stopPropagation();$f('jamLeave').click();};
      leave.onkeydown=event=>event.stopPropagation();item.append(title,leave);remote.appendChild(item);
    }
  }
  async function publishJam(){
    if(!snapshot?.jam_host || jamPublishing)return;
    jamPublishing=true;
    try {const audio=$('audioPlayer'), track=state.currentTrack, jam=snapshot.jam_host;
      const knownIds=new Set(state.queue.map(item=>item.jam_entry_id));
      const additions=(jam.queue || [])
        .filter(entry=>entry.pending_host && !knownIds.has(entry.id))
        .map(entry=>({...entry.track,kind:'track',type:'track',jam_entry_id:entry.id,
          jam_added_by:entry.added_by,jam_added_by_id:entry.added_by_id}));
      if(additions.length)enqueueNext(additions);
      if(!state.queue.length && track){state.queue=[track];state.originalQueue=[track];state.queueIndex=0;}
      const queue=(state.queue || []).map(item=>{
        if(!item.jam_entry_id)item.jam_entry_id=globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`;
        return {id:item.jam_entry_id,track:{title:item.title || item.name,artist:item.artist,album:item.album,spotify_id:item.spotify_id || ''},
          added_by:item.jam_added_by || snapshot.name,added_by_id:item.jam_added_by_id || snapshot.id};
      });
      const playing=state.nativeAudio.active ? !!state.nativeAudio.playing : !!audio && !audio.paused;
      const current=state.queue[getQueueIndex()] || (state.queue || []).find(item=>track && trackKey(item)===trackKey(track));
      snapshot=await post('jam/update',{id:jam.id,track:track ? {title:track.title || track.name,artist:track.artist,album:track.album,spotify_id:track.spotify_id || ''}:null,position:currentPlaybackSeconds(),playing,queue,current_id:current?.jam_entry_id || ''});
      renderJam();
    } catch(error){console.warn('Could not publish Jam:',error);} finally {jamPublishing=false;}
  }
  async function followJam(){
    if(jamBusy || !snapshot?.jam_joined)return;
    const joined=snapshot.jam_joined, host=snapshot.friends?.find(friend=>friend.id===joined.host), jam=host?.jam;
    if(!jam || jam.id!==joined.id)return;
    jamBusy=true;
    try {
      if(Array.isArray(jam.queue) && jam.queue_hash!==appliedQueueHash){
        if(!savedQueue)savedQueue={queue:[...state.queue],original:[...state.originalQueue],index:state.queueIndex};
        state.queue=jam.queue.map(entry=>({...entry.track,kind:'track',type:'track',jam_entry_id:entry.id,jam_added_by:entry.added_by,jam_added_by_id:entry.added_by_id}));
        state.originalQueue=[...state.queue];state.queueIndex=state.queue.findIndex(item=>item.jam_entry_id===jam.current_id);
        appliedQueueHash=jam.queue_hash;
        if($('queuePanel') && !$('queuePanel').hidden)refreshQueuePanel();
      }
      if(Array.isArray(jam.queue) && jam.current_id){
        const index=state.queue.findIndex(item=>item.jam_entry_id===jam.current_id);
        if(index>=0)state.queueIndex=index;
      }
      if(!jam.track || !jam.at || Date.now()/1000-jam.at>90)return;
      const target=Math.max(0,Number(jam.position || 0)+(jam.playing ? Math.max(0,Date.now()/1000-Number(jam.at)) : 0));
      if(!state.currentTrack || trackKey(state.currentTrack)!==trackKey(jam.track)){
        state.pendingResumePosition=target;
        await selectMusicItem({...jam.track,kind:'track',type:'track'},'stream');
        return;
      }
      const audio=$('audioPlayer'), local=Number(currentPlaybackSeconds() || 0);
      if(Math.abs(local-target)>3.5 && !state.audioBuffering){
        if(state.nativeAudio.active)await api('/api/native_audio/seek',{method:'POST',body:JSON.stringify({position:target})});
        else if(audio && Number.isFinite(audio.duration) && audio.duration>0)audio.currentTime=Math.min(target,audio.duration);
      }
      const playing=state.nativeAudio.active ? !!state.nativeAudio.playing : !!audio && !audio.paused;
      if(playing!==!!jam.playing && !state.audioBuffering && !$('playPause').disabled)$('playPause').click();
    } catch(error){console.warn('Could not follow Jam:',error);} finally {jamBusy=false;}
  }
  $f('jamLeave').onclick=async()=>{try{
    snapshot=await post('jam/leave',{});
    renderJam();
  }catch(error){showToast(error.message || 'Could not leave Jam');}};
  $f('profileButton').onclick=()=>openPanel('profilePanel');
  $f('friendsActivityButton').onclick=()=>openPanel('activityPanel');
  $f('friendsScrim').onclick=closePanels;
  node.querySelectorAll('[data-close-friends]').forEach(el=>el.onclick=closePanels);
  node.querySelectorAll('[data-close-dialog]').forEach(el=>el.onclick=()=>el.closest('dialog').close());
  const androidPeer=window.MindinguflacAndroid;
  if(androidPeer?.backgroundMessagingEnabled){
    $f('peerPreference').hidden=false;
    $f('peerEnabled').checked=androidPeer.backgroundMessagingEnabled();
    $f('peerEnabled').onchange=event=>androidPeer.setBackgroundMessaging(event.target.checked);
  }
  $f('profileEdit').onclick=editProfile;
  $f('profilePhotoRemove').onclick=()=>{draftPhoto='';$f('profilePhotoInput').value='';setAvatar($f('profilePhotoPreview'),$f('profileNameInput').value,'');showToast('Photo removed when you save.');};
  $f('profilePhotoInput').onchange=async event=>{
    const file=event.target.files?.[0];if(!file)return;
    try {
      if(file.size>10_000_000)throw Error('Choose an image under 10 MB.');
      let image,releaseImage=()=>{};
      if(typeof createImageBitmap==='function'){
        try{image=await createImageBitmap(file);releaseImage=()=>image.close?.();}catch(_){/* Use HTML image decoder below. */}
      }
      if(!image){
        const objectUrl=URL.createObjectURL(file);releaseImage=()=>URL.revokeObjectURL(objectUrl);
        image=await new Promise((resolve,reject)=>{const decoded=new Image();decoded.onload=()=>resolve(decoded);decoded.onerror=()=>reject(Error('Could not read this photo.'));decoded.src=objectUrl;});
      }
      const canvas=document.createElement('canvas'),context=canvas.getContext('2d');
      let result='';
      for(const size of [64,48,40,32,24,20,16,12,8]){
        canvas.width=size;canvas.height=size;const crop=Math.min(image.width,image.height);
        context.drawImage(image,(image.width-crop)/2,(image.height-crop)/2,crop,crop,0,0,size,size);
        for(const quality of [0.28,0.18,0.1,0.05]){
          result=compactProfileWebp(canvas.toDataURL('image/webp',quality));
          if(result.startsWith('data:image/webp;base64,') && Math.floor((result.length-result.indexOf(',')-1)*3/4)<=420)break;
        }
        if(result.startsWith('data:image/webp;base64,') && Math.floor((result.length-result.indexOf(',')-1)*3/4)<=420)break;
      }
      releaseImage();
      if(!result.startsWith('data:image/webp;base64,') || Math.floor((result.length-result.indexOf(',')-1)*3/4)>420)throw Error('Could not prepare photo for the peer network.');
      draftPhoto=result;setAvatar($f('profilePhotoPreview'),$f('profileNameInput').value,draftPhoto);showToast('Photo ready. Save your profile.');
    }catch(error){showToast(error.message || 'Could not use that image.');event.target.value='';}
  };
  $f('profileActivity').onclick=()=>openPanel('activityPanel');
  $f('profileSettings').onclick=()=>{closePanels();pushPage(renderSettings);};
  $f('profileLinkSettings').hidden=!IS_ANDROID;
  $f('profileLinkSettings').onclick=()=>showDialog('friendLinkSettingsDialog');
  $f('friendLinkSettingsOpen').onclick=()=>{ $f('friendLinkSettingsDialog').close();window.MindinguflacAndroid?.openFriendLinkSettings(); };
  let linkPromptShown = false;
  function maybePromptFriendLinks(){
    if(!IS_ANDROID || !androidPeer?.friendLinksEnabled || !snapshot?.name) return;
    const dialog=$f('friendLinkSettingsDialog');
    if(androidPeer.friendLinksEnabled()){
      if(dialog.open) dialog.close();
      return;
    }
    if(linkPromptShown || document.querySelector('dialog[open]')) return;
    linkPromptShown=true;
    showDialog('friendLinkSettingsDialog');
  }
  if(IS_ANDROID) document.addEventListener('visibilitychange',()=>{
    if(!document.hidden) maybePromptFriendLinks();
  });
  $f('profileAdd').onclick=()=>{ $f('friendInviteInput').value='';showDialog('friendInviteDialog'); };
  $f('profileNearby').onclick=()=>{ $f('nearbyFriends').scrollIntoView({behavior:'smooth',block:'center'}); };
  $f('nearbyFriends').onclick=async event=>{
    const id=event.target.closest('[data-nearby]')?.dataset.nearby;if(!id)return;
    try{nearbySnapshot=await post('nearby/request',{friend_id:id});render();showToast('Friend request sent.');}
    catch(error){showToast(error.message || 'Could not send friend request.');}
  };
  for(const [id,accept] of [['nearbyAccept',true],['nearbyDecline',false]])$f(id).onclick=async()=>{
    const dialog=$f('nearbyRequestDialog');
    try{nearbySnapshot=await post('nearby/reply',{request_id:dialog.dataset.requestId,accept});dialog.close();await refresh();}
    catch(error){showToast(error.message || 'Could not respond to friend request.');}
  };
  $f('friendScan').hidden=!IS_ANDROID;
  $f('friendScan').onclick=()=>{ $f('friendInviteDialog').close();window.MindinguflacAndroid?.scanFriendQr(); };
  $f('profileShare').onclick=async()=>{
    try { const {link,qr_data}=await post('invite',{}),canvas=await makeProfileCard(qr_data);closePanels();
      if(window.MindinguflacAndroid?.shareProfileCard)window.MindinguflacAndroid.shareProfileCard(snapshot?.name || 'Friend',link,canvas.toDataURL('image/png'));
      else {
        const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png')),file=new File([blob],'mindingunet-profile.png',{type:'image/png'});
        if(navigator.canShare?.({files:[file]}) && navigator.share)await navigator.share({title:'Add me on MindinguNet',text:link,files:[file]});
        else {const anchor=document.createElement('a');anchor.href=URL.createObjectURL(blob);anchor.download='mindingunet-profile.png';anchor.click();setTimeout(()=>URL.revokeObjectURL(anchor.href),1000);await navigator.clipboard.writeText(link);showToast('Profile card saved and invitation copied.');}
      }
    } catch(error){ if(error.name!=='AbortError')showToast(error.message || 'Could not share profile'); }
  };
  $f('profileForm').onsubmit=async event=>{event.preventDefault();try{
    snapshot=await post('profile',{name:$f('profileNameInput').value,bio:$f('profileBioInput').value,photo:draftPhoto,share_activity:$f('profileSharing').checked});
    if(state.settings)state.settings.profile_name=snapshot.name;
    post('recovery',{}).catch(error=>console.warn('Recovery credential unavailable:',error));
    $f('profileDialog').close();render();processPendingFriendLink();maybePromptFriendLinks();
  }catch(error){showToast(error.message || 'Could not save profile');}};
  $f('friendInviteForm').onsubmit=event=>{event.preventDefault();const link=$f('friendInviteInput').value;$f('friendInviteDialog').close();void addInvite(link);};
  $f('profileBackup').onclick=async()=>{
    $f('friendBackupPassword').value='';$f('friendBackupData').value='';$f('friendBackupResult').textContent='Loading recovery password…';showDialog('friendBackupDialog');
    try {const result=await post('recovery',{});$f('friendBackupPassword').value=result.secret;
      $f('friendBackupResult').textContent=snapshot?.recovery_source === result.store
        ? `Identity recovery password is in ${result.store}${result.cloud_sync_requested ? '' : ' on this device'}. Save your encrypted backup separately.`
        : `Password protected by ${result.store}. Save both the encrypted backup and password to restore this identity.`;
    } catch(error){$f('friendBackupResult').textContent=error.message || 'Enter a recovery password.';}
  };
  $f('friendBackupForm').onsubmit=async event=>{event.preventDefault();try{
    const backup=await post('backup',{password:$f('friendBackupPassword').value});$f('friendBackupData').value=JSON.stringify(backup);
    await navigator.clipboard.writeText($f('friendBackupData').value);$f('friendBackupResult').textContent='Encrypted backup copied. Save it and the recovery password securely.';
  }catch(error){$f('friendBackupResult').textContent=error.message || 'Could not create backup';}};
  $f('friendBackupRestore').onclick=async()=>{try{
    const backup=JSON.parse($f('friendBackupData').value);snapshot=await post('restore',{backup,password:$f('friendBackupPassword').value});
    if(state.settings)state.settings.profile_name=snapshot.name;
    $f('friendBackupDialog').close();render();showToast('Identity restored');
  }catch(error){$f('friendBackupResult').textContent=error.message || 'Could not restore backup';}};
  $f('profileFriends').addEventListener('click',event=>{
    const id=event.target.closest('[data-friend]')?.dataset.friend;if(id)showFriendProfile(id);
  });
  $f('profileMessages').addEventListener('click',event=>{
    const button=event.target.closest('[data-friend]');if(!button)return;
    openChat(button.dataset.friend);
  });
  $f('activityFriends').addEventListener('click',event=>{
    const id=event.target.closest('[data-friend]')?.dataset.friend;
    const track=snapshot?.friends?.find(friend=>friend.id===id)?.activity;
    if(!track?.title || !track.artist){showToast('No song available to play.');return;}
    closePanels();playFriendTrack(track);
  });
  const pairingHandler=window.handleDevicePairingUrl;
  window.handleDevicePairingUrl=value=>{
    const link=String(value || '');
    if(link.startsWith('mindinguflac://friend/') || link.startsWith('https://mindinguflac.example.com/friend#')){pendingFriendLink=link;processPendingFriendLink();if(!snapshot)void refresh();return true;}
    return pairingHandler?.(value) || false;
  };
  window.MindinguflacFriends={updateBanner:renderJam,shareTrack,openFromNotification(friendId){
    void api('/api/friends').then(profile=>{
      snapshotRevision++;snapshot=profile;render();
      if((snapshot.friends || []).some(friend=>friend.id===friendId))openChat(friendId);
      else openPanel('profilePanel');
    }).catch(()=>{openPanel('profilePanel');});
    return true;
  },enqueueGuestTracks(tracks){
    if(!snapshot?.jam_joined)return false;
    Promise.all(tracks.map(track=>post('jam/add',{track:{title:track.title || track.name,artist:track.artist,album:track.album,spotify_id:track.spotify_id || ''}})))
      .then(()=>showToast('Added to Mindingu Jam queue.')).catch(error=>showToast(error.message || 'Could not add to Jam queue.'));
    return true;
  },recordListening(track){
    if(!track || !snapshot?.name)return;
    const item=messageTrack(track),key=`${trackKey(track)}|${item.artwork_url}`;if(key===lastPublished)return;lastPublished=key;
    post('activity',{track:item}).catch(()=>{lastPublished='';});
  }};
  refresh().then(()=>{if(snapshot && !snapshot.name && !$f('profileDialog').open)editProfile();else maybePromptFriendLinks();renderJam();});
  let lastJamUpdate = 0;
  setInterval(async()=>{
    await refresh();renderJam();
    const pendingGuestSongs=snapshot?.jam_host?.queue?.some(entry=>entry.pending_host);
    if(pendingGuestSongs || Date.now()-lastJamUpdate>=8000){lastJamUpdate=Date.now();if(snapshot?.jam_host)void publishJam();if(snapshot?.jam_joined)void followJam();}
  },3000);
})();
