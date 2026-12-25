(function(){'use strict';
var CSRF=document.querySelector('meta[name=csrf]').content,S=null,TAB=(location.hash||'#people').slice(1),FILTER='';
var app=document.getElementById('app'),modal=document.getElementById('modal');
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')}
function toast(t){var x=document.getElementById('toast');x.textContent=t;x.hidden=false;clearTimeout(toast.t);toast.t=setTimeout(function(){x.hidden=true},2600)}
async function api(path,body){var o=body===undefined?{credentials:'same-origin'}:{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-WL-CSRF':CSRF},body:JSON.stringify(body)};
 var r=await fetch('/admin/api/'+path,o),j={};try{j=await r.json()}catch(e){}if(!r.ok)throw new Error(j.error||('Error '+r.status));if(j.state)S=j.state;return j}
async function act(path,body,okMsg){try{var j=await api(path,body);render();toast(j.message||okMsg||'Saved');return j}catch(e){toast(e.message);throw e}}
function gname(id){var g=S.groups.find(function(x){return x.id===id});return g?g.name:'?'}
function bname(id){var b=S.bots.find(function(x){return x.id===id});return b?b.name:'?'}
function isPending(p){return p.status==='pending'||p.groups.some(function(g){return g.status==='pending'})}
function pill(p){if(p.status==='removed')return'<span class="pill bad">Removed</span>';if(isPending(p))return'<span class="pill pend">Pending</span>';return p.admin?'<span class="pill priv">Admin</span>':'<span class="pill pub">Active</span>'}
var METHOD={'email-otp':'Email code','mobile-otp':'Mobile code',microsoft:'Microsoft 365',google:'Google','added-by-admin':'Added by admin',seed:'Owner'};
function render(){
 var pend=S.people.filter(isPending).length;
 var tabs=[['people','People',pend],['groups','Groups'],['bots','Bots'],['invites','Invite links'],['kblog','Knowledge log']];
 var h='<div class="tabs" role="tablist">'+tabs.map(function(t){return'<button type="button" data-tab="'+t[0]+'" class="'+(TAB===t[0]?'on':'')+'">'+t[1]+(t[2]?'<span class="badge">'+t[2]+'</span>':'')+'</button>'}).join('')+'</div>';
 h+=({people:people,groups:groups,bots:bots,invites:invites,kblog:kblog}[TAB]||people)();
 app.innerHTML=h;
 app.querySelectorAll('[data-tab]').forEach(function(b){b.onclick=function(){TAB=b.dataset.tab;location.hash=TAB;FILTER='';render()}});
 app.querySelectorAll('[data-act]').forEach(function(b){b.onclick=function(){handlers[b.dataset.act](b.dataset.id?+b.dataset.id:null,b)}});
 var kf=document.getElementById('kbf');if(kf)kf.onchange=function(){KBF=kf.value;render()};
 var fi=document.getElementById('filter');if(fi){fi.oninput=function(){FILTER=fi.value;var pos=fi.selectionStart;render();var n=document.getElementById('filter');n.focus();n.setSelectionRange(pos,pos)}}
}
function personCard(p){
 var who=[p.email,p.mobile?('+'+p.mobile.slice(0,2)+' '+p.mobile.slice(2)):''].filter(Boolean).join(' · ');
 var chips=p.groups.map(function(g){return'<span class="chip'+(g.status==='pending'?' pend':'')+'">'+esc(g.name)+(g.status==='pending'?' · pending':'')+'</span>'}).join('');
 var a='';if(isPending(p))a+='<button class="btn pri" data-act="approve" data-id="'+p.id+'">Approve</button>';
 a+='<button class="btn" data-act="editPerson" data-id="'+p.id+'">Edit</button>';
 if(!p.admin){a+=p.status==='removed'?'<button class="btn" data-act="restore" data-id="'+p.id+'">Restore</button><button class="btn danger" data-act="del" data-id="'+p.id+'">Delete</button>':'<button class="btn danger" data-act="remove" data-id="'+p.id+'">Remove</button>'}
 return'<div class="item"><div class="item-h"><span class="av">'+esc(p.initials)+'</span><div class="item-b"><strong>'+esc(p.name||'(no name)')+'</strong><div class="meta">'+esc(who)+'</div>'+
  '<div class="meta">Joined '+esc(p.joined)+' · '+esc(METHOD[p.method]||p.method||'')+(p.last?' · last sign-in '+esc(p.last):'')+'</div><div class="chips">'+chips+'</div></div>'+pill(p)+'</div><div class="acts">'+a+'</div></div>'}
function people(){
 var f=FILTER.toLowerCase(),list=S.people.filter(function(p){return!f||[p.name,p.email,p.mobile].concat(p.groups.map(function(g){return g.name})).join(' ').toLowerCase().indexOf(f)>=0});
 var pend=list.filter(isPending),rest=list.filter(function(p){return!isPending(p)});
 var m=S.methods,ms=[['email','Email code'],['sms','Mobile code (MSG91)'],['microsoft','Microsoft 365'],['google','Google']].map(function(x){return'<span class="pill '+(m[x[0]]?'pub':'mut')+'">'+x[1]+(m[x[0]]?' · on':' · not set up')+'</span>'}).join('');
 var h='<div class="methods">'+ms+'</div><div class="bar"><input id="filter" placeholder="Search name, email, number or group" value="'+esc(FILTER)+'"><button class="btn-primary" data-act="newPerson">Add person</button></div>';
 if(pend.length)h+='<div class="sec-h"><h2>Waiting for approval</h2></div><div class="list">'+pend.map(personCard).join('')+'</div>';
 h+='<div class="sec-h"><h2>People</h2><span class="meta">'+rest.length+'</span></div><div class="list">'+(rest.map(personCard).join('')||'<p class="empty">Nobody yet.</p>')+'</div>';return h}
function groups(){
 return'<div class="bar"><span class="meta" style="flex:1">A person sees the bots their groups allow. Public bots are open to everyone.</span><button class="btn-primary" data-act="newGroup">New group</button></div><div class="list">'+
 S.groups.map(function(g){return'<div class="item"><div class="item-h"><span class="av" style="background:#75513F">'+esc(g.name.slice(0,2).toUpperCase())+'</span><div class="item-b"><strong>'+esc(g.name)+'</strong><div class="meta">'+g.members+' active member'+(g.members===1?'':'s')+(g.description?' · '+esc(g.description):'')+'</div><div class="chips">'+
 (g.bot_ids.map(function(b){return'<span class="chip">'+esc(bname(b))+'</span>'}).join('')||'<span class="meta">No private bots yet</span>')+'</div></div></div><div class="acts"><button class="btn" data-act="editGroup" data-id="'+g.id+'">Edit</button><button class="btn pri" data-act="inviteFor" data-id="'+g.id+'">Invite link</button><button class="btn danger" data-act="delGroup" data-id="'+g.id+'">Delete</button></div></div>'}).join('')+'</div>'}
function bots(){
 return'<div class="bar"><span class="meta" style="flex:1">Each bot is a Dify app. Its API key stays on the server.</span><button class="btn-primary" data-act="newBot">Add bot</button></div><div class="list">'+
 S.bots.map(function(b){return'<div class="item"><div class="item-h"><span class="av" style="border-radius:12px;background:#75513F">'+esc(b.name.slice(0,2).toUpperCase())+'</span><div class="item-b"><strong>'+esc(b.name)+'</strong><div class="meta">'+esc(b.description||'')+'</div><div class="meta">Link: '+esc(b.visibility==='public'&&b.public_url?S.origin+b.public_url:S.origin+'/portal/chat/'+b.slug)+' · key '+esc(b.key_hint||'not set')+'</div><div class="chips">'+
 (b.visibility==='public'?'<span class="chip">Everyone</span>':(b.group_ids.map(function(g){return'<span class="chip">'+esc(gname(g))+'</span>'}).join('')||'<span class="meta">No groups yet, so nobody can use it</span>'))+'</div>'+kbInfo(b)+'</div>'+
 (b.enabled?(b.visibility==='public'?'<span class="pill pub">Public</span>':'<span class="pill priv">Private</span>'):'<span class="pill mut">Off</span>')+'</div><div class="acts"><button class="btn" data-act="editBot" data-id="'+b.id+'">Edit</button><button class="btn" data-act="testBot" data-id="'+b.id+'">Test connection</button>'+(b.dataset_list.length?'<a class="btn" href="/portal/knowledge/'+esc(b.slug)+'">Update knowledge</a>':'')+(b.slug==='airbot'?'':'<button class="btn danger" data-act="delBot" data-id="'+b.id+'">Delete</button>')+'</div></div>'}).join('')+'</div>'}
var KBL=null,KBF='';
var KBACT={uploaded:'Uploaded',created:'Created','edited':'Edited','replaced file':'Replaced file',enabled:'Turned on',disabled:'Turned off',deleted:'Deleted'};
function kbRow(r,showBot){return'<div class="item"><div class="item-h"><span class="av">'+esc((r.who_name||'?').split(' ').map(function(x){return x[0]}).slice(0,2).join('').toUpperCase())+'</span><div class="item-b"><strong>'+esc(KBACT[r.action]||r.action)+': '+esc(r.doc_name)+'</strong><div class="meta">'+esc(r.who_name)+' · '+esc(r.who_contact)+'</div><div class="meta">'+esc(r.when)+(showBot?' · '+esc(r.bot_name):'')+(r.detail?' · '+esc(r.detail):'')+'</div></div><span class="pill '+(r.action==='deleted'?'bad':r.action==='disabled'?'mut':'priv')+'">'+esc(KBACT[r.action]||r.action)+'</span></div></div>'}
function kblog(){if(!KBL){api('kblog').then(function(j){KBL=j.rows;render()}).catch(function(e){toast(e.message)});return'<p class="empty">Loading…</p>'}
 var names=[];KBL.forEach(function(r){if(names.indexOf(r.bot_name)<0)names.push(r.bot_name)});
 var rows=KBL.filter(function(r){return!KBF||r.bot_name===KBF});
 return'<div class="bar"><select id="kbf" aria-label="Filter by bot"><option value="">All bots</option>'+names.map(function(n){return'<option'+(n===KBF?' selected':'')+'>'+esc(n)+'</option>'}).join('')+'</select><button class="btn" data-act="kbReload">Refresh</button></div><div class="list">'+(rows.map(function(r){return kbRow(r,true)}).join('')||'<p class="empty">No knowledge changes yet.</p>')+'</div>'}
var STATE={active:['pub','Active'],expired:['mut','Expired'],revoked:['bad','Revoked'],full:['mut','Full']};
function invites(){
 return'<div class="bar"><span class="meta" style="flex:1">Anyone who signs in through a link joins its group.</span><button class="btn-primary" data-act="newInvite">New invite link</button></div><div class="list">'+
 (S.invites.map(function(i){var st=STATE[i.state]||['mut',i.state];return'<div class="item"><div class="item-h"><div class="item-b"><strong>'+esc(i.label||i.group_name)+'</strong><div class="meta">Group: '+esc(i.group_name)+' · '+(i.auto_approve?'Auto-approve':'Needs approval')+'</div><div class="meta">Sign-ups '+i.uses+(i.max_uses?' / '+i.max_uses:'')+' · expires '+esc(i.expires)+' · created '+esc(i.created)+'</div></div><span class="pill '+st[0]+'">'+st[1]+'</span></div>'+
 (i.state==='active'?'<div class="linkbox"><input readonly value="'+esc(i.url)+'" aria-label="Invite link"><button class="btn pri" data-act="copy" data-id="'+i.id+'">Copy</button></div><div class="acts"><button class="btn" data-act="qr" data-id="'+i.id+'">QR code</button><button class="btn" data-act="share" data-id="'+i.id+'">Share</button><button class="btn danger" data-act="revoke" data-id="'+i.id+'">Revoke</button></div>':'')+'</div>'}).join('')||'<p class="empty">No invite links yet.</p>')+'</div>'}
function sheet(title,inner,onSave,saveLabel){
 modal.innerHTML='<div class="sheet" role="dialog" aria-modal="true" aria-label="'+esc(title)+'"><h2>'+esc(title)+'</h2><form id="mf" novalidate>'+inner+'<p id="mErr" class="msg" hidden></p>'+(onSave?'<button class="btn-primary" type="submit">'+esc(saveLabel||'Save')+'</button>':'')+'<button class="btn-text" type="button" id="mClose">'+(onSave?'Cancel':'Close')+'</button></form></div>';
 modal.hidden=false;var f=document.getElementById('mf');document.getElementById('mClose').onclick=close;modal.onclick=function(e){if(e.target===modal)close()};
 f.onsubmit=async function(e){e.preventDefault();if(!onSave)return;var b=f.querySelector('[type=submit]');b.disabled=true;try{await onSave(f);close()}catch(err){var m=document.getElementById('mErr');m.hidden=false;m.textContent=err.message}b.disabled=false};
 var fi=f.querySelector('input:not([type=checkbox]):not([type=radio]),select');if(fi&&onSave)setTimeout(function(){fi.focus()},50)}
function close(){modal.hidden=true;modal.innerHTML=''}
document.addEventListener('keydown',function(e){if(e.key==='Escape'&&!modal.hidden)close()});
function checks(name,items,sel){return'<div class="checks">'+items.map(function(x){return'<label><input type="checkbox" name="'+name+'" value="'+x.id+'"'+(sel.indexOf(x.id)>=0?' checked':'')+'>'+esc(x.name)+'</label>'}).join('')+'</div>'}
function vals(f,name){return Array.prototype.map.call(f.querySelectorAll('input[name='+name+']:checked'),function(x){return+x.value})}
function v(f,n){var e=f.elements[n];return e?e.value:''}
function personForm(p){p=p||{groups:[]};
 sheet(p.id?'Edit person':'Add person','<label class="lbl">Full name</label><input name="name" value="'+esc(p.name||'')+'" maxlength="60"><label class="lbl">Email</label><input name="email" type="email" value="'+esc(p.email||'')+'"><label class="lbl">Mobile number</label><input name="mobile" type="tel" value="'+esc(p.mobile?p.mobile.slice(2):'')+'" placeholder="10-digit number"><p class="hint">They can sign in with either one.</p><label class="lbl">Groups</label>'+checks('g',S.groups,p.groups.map(function(g){return g.id})),
 async function(f){await act('person',{id:p.id,name:v(f,'name'),email:v(f,'email'),mobile:v(f,'mobile'),group_ids:vals(f,'g')})})}
function groupForm(g){g=g||{bot_ids:[]};var priv=S.bots.filter(function(b){return b.visibility!=='public'});
 sheet(g.id?'Edit group':'New group','<label class="lbl">Group name</label><input name="name" value="'+esc(g.name||'')+'" maxlength="60"><label class="lbl">Description (optional)</label><input name="description" value="'+esc(g.description||'')+'"><label class="lbl">Private bots this group can use</label>'+(priv.length?checks('b',priv,g.bot_ids):'<p class="hint">No private bots yet. Add one in the Bots tab.</p>'),
 async function(f){await act('group',{id:g.id,name:v(f,'name'),description:v(f,'description'),bot_ids:vals(f,'b')})})}
function kbInfo(b){var ed=b.editor_person_ids.map(function(id){var p=S.people.find(function(x){return x.id===id});return'<span class="chip">'+esc(p?p.name:'?')+'</span>'}).concat(b.editor_group_ids.map(function(g){return'<span class="chip">'+esc(gname(g))+' (group)</span>'})).join('');
 return'<div class="meta" style="margin-top:8px"><strong>Knowledge:</strong> '+(b.dataset_list.length?b.dataset_list.length+' knowledge base'+(b.dataset_list.length>1?'s':'')+' linked':'not linked')+'</div><div class="chips">'+(ed||'<span class="meta">Editors: admin only</span>')+'</div>'}
function botForm(b){b=b||{visibility:'private',enabled:1,group_ids:[],starters:'[]',dataset_list:[],editor_person_ids:[],editor_group_ids:[]};var st=[];try{st=JSON.parse(b.starters||'[]')}catch(e){}
 sheet(b.id?'Edit bot':'Add bot','<label class="lbl">Bot name</label><input name="name" value="'+esc(b.name||'')+'" maxlength="60" placeholder="e.g. R&D Firmware Bot"><label class="lbl">Short name for the link</label><input name="slug" value="'+esc(b.slug||'')+'" placeholder="e.g. rnd-firmware"'+(b.slug==='airbot'?' readonly':'')+'>'+
 '<label class="lbl">Description</label><input name="description" value="'+esc(b.description||'')+'"><label class="lbl">Dify app ID (optional)</label><input name="dify_app_id" value="'+esc(b.dify_app_id||'')+'">'+
 '<label class="lbl">Dify API key</label><input name="api_key" autocomplete="off" placeholder="'+(b.key_hint?'Saved ('+esc(b.key_hint)+'). Leave empty to keep it':'app-…')+'"><p class="hint">In Dify: open the app → API Access → API Key. It is stored on the server only.</p>'+
 '<label class="lbl">Who can use it</label><select name="visibility"><option value="private"'+(b.visibility!=='public'?' selected':'')+'>Private: only the groups below, after sign-in</option><option value="public"'+(b.visibility==='public'?' selected':'')+'>Public: anyone, no sign-in</option></select>'+
 '<label class="lbl">Groups (for private bots)</label>'+checks('g',S.groups,b.group_ids)+
 '<label class="lbl">Suggested questions (one per line, optional)</label><textarea name="starters">'+esc(st.join('\n'))+'</textarea>'+
 '<label class="lbl">Status</label><select name="enabled"><option value="1"'+(b.enabled?' selected':'')+'>On</option><option value="0"'+(!b.enabled?' selected':'')+'>Off</option></select>'+
 '<h3 id="kbSettings" style="margin:22px 0 4px">Knowledge editing</h3><p class="hint">Editors can add, edit, turn off and delete documents in this bot\'s knowledge base. You can always edit every bot.</p>'+
 '<label class="lbl">Dify knowledge base ID(s)</label><textarea name="dataset_ids" rows="2" placeholder="e.g. 0917b189-0b90-4b52-bbd6-80703448a07b (one per line)">'+esc((b.dataset_list||[]).join('\n'))+'</textarea><p class="hint">In Dify: Knowledge → open the knowledge base → the ID is in the page address.</p>'+
 '<label class="lbl">Knowledge editors: people</label><input id="epFilter" placeholder="Search people" style="min-height:40px;margin-bottom:6px">'+checks('ep',S.people.filter(function(p){return p.status!=='removed'&&!p.admin}),b.editor_person_ids||[])+
 '<label class="lbl">Knowledge editors: whole groups</label>'+checks('eg',S.groups,b.editor_group_ids||[]),
 async function(f){await act('bot',{id:b.id,name:v(f,'name'),slug:v(f,'slug'),description:v(f,'description'),dify_app_id:v(f,'dify_app_id'),api_key:v(f,'api_key'),visibility:v(f,'visibility'),enabled:v(f,'enabled')==='1',group_ids:vals(f,'g'),starters:v(f,'starters').split('\n'),public_url:b.public_url||'',dataset_ids:v(f,'dataset_ids'),editor_person_ids:vals(f,'ep'),editor_group_ids:vals(f,'eg')})});
 var ef=document.getElementById('epFilter');if(ef)ef.oninput=function(){var t=ef.value.toLowerCase();ef.nextElementSibling.querySelectorAll('label').forEach(function(l){l.hidden=t&&l.textContent.toLowerCase().indexOf(t)<0})}}
function inviteForm(gid){var d=new Date(Date.now()+30*864e5),iso=d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
 sheet('New invite link','<label class="lbl">Group</label><select name="group_id">'+S.groups.map(function(g){return'<option value="'+g.id+'"'+(g.id===gid?' selected':'')+'>'+esc(g.name)+'</option>'}).join('')+'</select>'+
 '<label class="lbl">Label (optional)</label><input name="label" placeholder="e.g. Surat electricians meet"><div class="row2"><div><label class="lbl">Expires on</label><input name="expires" type="date" value="'+iso+'"></div><div><label class="lbl">Max sign-ups</label><input name="max_uses" type="number" min="1" placeholder="No limit"></div></div>'+
 '<label class="lbl">When someone signs up</label><div class="checks"><label><input type="radio" name="ap" value="1" checked>Give access straight away</label><label><input type="radio" name="ap" value="0">Wait for my approval</label></div>',
 async function(f){var j=await act('invite',{group_id:+v(f,'group_id'),label:v(f,'label'),expires:v(f,'expires'),max_uses:v(f,'max_uses'),auto_approve:f.querySelector('input[name=ap]:checked').value==='1'},'Invite link created');setTimeout(function(){showQR(j.id)},50)},'Create link')}
function inv(id){return S.invites.find(function(x){return x.id===id})}
function showQR(id){var i=inv(id);if(!i)return;var qr=qrcode(0,'M');qr.addData(i.url);qr.make();var src=qr.createDataURL(8,4);
 sheet('Invite: '+(i.label||i.group_name),'<p class="meta">Scan to join <strong>'+esc(i.group_name)+'</strong>. Expires '+esc(i.expires)+'.</p><div class="qr"><img alt="QR code for the invite link" src="'+src+'"></div><div class="linkbox"><input readonly value="'+esc(i.url)+'"><button type="button" class="btn pri" id="qcopy">Copy</button></div><a class="btn-primary" download="whitelion-invite-'+esc(i.group_name.replace(/\W+/g,'-').toLowerCase())+'.png" href="'+src+'">Download QR</a>');
 document.getElementById('qcopy').onclick=function(){copy(i.url)}}
function copy(t){if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(t).then(function(){toast('Link copied')})}else{var a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();try{document.execCommand('copy');toast('Link copied')}catch(e){toast('Copy failed, long-press the link')}a.remove()}}
function confirmDo(text,fn){sheet('Please confirm','<p>'+esc(text)+'</p>',fn,'Yes, continue')}
var handlers={
 kbReload:function(){KBL=null;render()},
 newPerson:function(){personForm()},editPerson:function(id){personForm(S.people.find(function(p){return p.id===id}))},
 approve:function(id){act('person/approve',{id:id},'Approved')},
 remove:function(id){var p=S.people.find(function(x){return x.id===id});confirmDo('Remove '+p.name+'? They will be signed out and lose access to all bots.',function(){return act('person/remove',{id:id},'Removed')})},
 restore:function(id){act('person/restore',{id:id},'Restored')},
 del:function(id){var p=S.people.find(function(x){return x.id===id});confirmDo('Delete '+p.name+' permanently?',function(){return act('person/delete',{id:id},'Deleted')})},
 newGroup:function(){groupForm()},editGroup:function(id){groupForm(S.groups.find(function(g){return g.id===id}))},
 delGroup:function(id){confirmDo('Delete the group '+gname(id)+'? Members lose the bots this group gives.',function(){return act('group/delete',{id:id},'Deleted')})},
 inviteFor:function(id){TAB='invites';location.hash='invites';render();inviteForm(id)},
 newBot:function(){botForm()},editBot:function(id){botForm(S.bots.find(function(b){return b.id===id}))},
 testBot:function(id){act('bot/test',{id:id}).catch(function(){})},
 delBot:function(id){confirmDo('Delete the bot '+bname(id)+' from the panel? The Dify app itself is not touched.',function(){return act('bot/delete',{id:id},'Deleted')})},
 newInvite:function(){inviteForm()},copy:function(id){copy(inv(id).url)},qr:function(id){showQR(id)},
 share:function(id){var i=inv(id);if(navigator.share)navigator.share({title:'Join Whitelion bots',text:'Sign in to the Whitelion bots for '+i.group_name+':',url:i.url}).catch(function(){});else copy(i.url)},
 revoke:function(id){confirmDo('Revoke this link? Nobody new can join with it. People who already joined keep their access.',function(){return act('invite/revoke',{id:id},'Revoked')})}
};
api('state').then(function(j){S=j;render()}).catch(function(e){app.innerHTML='<p class="empty">'+esc(e.message)+'</p>'});
})();