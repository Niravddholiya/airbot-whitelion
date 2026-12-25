(function(){'use strict';
var C=window.WL_KB||{},CSRF=document.querySelector('meta[name=csrf]').content,API='/kb-api/'+C.slug+'/';
var app=document.getElementById('kb'),modal=document.getElementById('modal');
var D={docs:null,errors:[],log:null,tab:'docs',filter:'',ds:(C.datasets[0]||{}).id,busy:{},poll:null,upload:null};
var ACCEPT='.pdf,.docx,.md,.markdown,.txt';
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')}
function toast(t){var x=document.getElementById('toast');x.textContent=t;x.hidden=false;clearTimeout(toast.t);toast.t=setTimeout(function(){x.hidden=true},3000)}
async function api(path,body,method){var o={credentials:'same-origin',headers:{}};if(body!==undefined){o.method=method||'POST';o.headers['X-WL-CSRF']=CSRF;o.headers['Content-Type']='application/json';o.body=JSON.stringify(body)}
 var r=await fetch(API+path,o),j={};try{j=await r.json()}catch(e){}if(!r.ok)throw new Error(j.error||('Error '+r.status));return j}
var BUSY={queuing:1,waiting:1,parsing:1,cleaning:1,splitting:1,indexing:1};
function stat(d){if(d.indexing==='error'||d.status==='error')return['bad','Error'];if(BUSY[d.indexing]||BUSY[d.status])return['pend',d.indexing==='waiting'||d.status==='queuing'?'Queued…':'Indexing…'];if(d.status==='paused')return['mut','Paused'];if(!d.enabled)return['mut','Off'];return['pub','Live']}
function anyBusy(){return(D.docs||[]).some(function(d){return BUSY[d.indexing]||BUSY[d.status]})}
async function load(quiet){try{var j=await api('docs');D.docs=j.docs;D.errors=j.errors||[]}catch(e){if(!quiet)toast(e.message)}render();schedule()}
function schedule(){clearTimeout(D.poll);if(anyBusy())D.poll=setTimeout(function(){load(true)},3000)}
async function loadLog(){try{D.log=(await api('log')).rows}catch(e){toast(e.message);D.log=[]}render()}
var KBACT={uploaded:'Uploaded',created:'Created',edited:'Edited','replaced file':'Replaced file',enabled:'Turned on',disabled:'Turned off',deleted:'Deleted'};
function render(){
 var h='<section class="hello"><a class="back" href="'+(C.admin?'/admin#bots':'/portal')+'">&#8249; Back</a><h1>'+esc(C.name)+'</h1><p class="sub">Add, edit, turn off or remove what this bot knows. Changes go live once indexing finishes.</p></section>';
 h+='<div class="tabs" role="tablist"><button type="button" data-tab="docs" class="'+(D.tab==='docs'?'on':'')+'">Documents'+(D.docs?' <span class="badge">'+D.docs.length+'</span>':'')+'</button><button type="button" data-tab="log" class="'+(D.tab==='log'?'on':'')+'">Change log</button></div>';
 h+=D.tab==='docs'?docs():logView();
 app.innerHTML=h;
 app.querySelectorAll('[data-tab]').forEach(function(b){b.onclick=function(){D.tab=b.dataset.tab;if(D.tab==='log')loadLog();render()}});
 app.querySelectorAll('[data-act]').forEach(function(b){b.onclick=function(){H[b.dataset.act](b.dataset.id,b)}});
 var fi=document.getElementById('kbFilter');if(fi)fi.oninput=function(){D.filter=fi.value;var pos=fi.selectionStart;render();var n=document.getElementById('kbFilter');n.focus();n.setSelectionRange(pos,pos)};
 var ds=document.getElementById('kbDs');if(ds)ds.onchange=function(){D.ds=ds.value};
 var up=document.getElementById('kbFile');if(up)up.onchange=function(){if(up.files[0])uploadFile(up.files[0],null)};
}
function docs(){
 var h='';
 if(C.datasets.length>1)h+='<label class="lbl" for="kbDs">Add new documents to</label><select id="kbDs">'+C.datasets.map(function(d){return'<option value="'+esc(d.id)+'"'+(d.id===D.ds?' selected':'')+'>'+esc(d.name)+'</option>'}).join('')+'</select>';
 h+='<div class="kb-actions"><label class="btn-primary kb-up" for="kbFile">Upload file<input id="kbFile" type="file" accept="'+ACCEPT+'" hidden></label><button class="btn-primary kb-new" data-act="newText">New text document</button></div><p class="hint">PDF, Word (.docx), Markdown or text, up to '+C.maxMb+' MB. New documents use the same indexing as the existing ones.</p>';
 if(D.upload)h+='<div class="note"><strong>'+esc(D.upload.name)+'</strong><div class="prog"><i style="width:'+D.upload.pct+'%"></i></div><span class="meta">'+esc(D.upload.msg)+'</span></div>';
 D.errors.forEach(function(e){h+='<div class="note warn">'+esc(e)+'</div>'});
 if(!D.docs)return h+'<p class="empty">Loading documents…</p>';
 var f=D.filter.toLowerCase(),list=D.docs.filter(function(d){return!f||d.name.toLowerCase().indexOf(f)>=0});
 h+='<div class="bar" style="margin-top:14px"><input id="kbFilter" placeholder="Search documents" value="'+esc(D.filter)+'"></div>';
 h+='<div class="list">'+(list.map(function(d){var s=stat(d),b=D.busy[d.id];
  return'<div class="item'+(d.enabled?'':' off')+'"><div class="item-h"><span class="av doc">'+esc((d.ext||'doc').slice(0,4).toUpperCase())+'</span><div class="item-b"><strong>'+esc(d.name)+'</strong><div class="meta">'+(d.words||0).toLocaleString('en-IN')+' words · updated '+esc(d.updated)+(d.by?' by '+esc(d.by):'')+'</div>'+(d.error?'<div class="meta" style="color:#9b2c2c">'+esc(d.error)+'</div>':'')+'</div><span class="pill '+s[0]+'">'+s[1]+'</span></div>'+
  '<div class="acts">'+(d.editable?'<button class="btn" data-act="edit" data-id="'+d.id+'"'+(b?' disabled':'')+'>Edit text</button>':'')+'<button class="btn" data-act="replace" data-id="'+d.id+'"'+(b?' disabled':'')+'>Replace file</button>'+
  '<button class="btn" data-act="toggle" data-id="'+d.id+'"'+(b?' disabled':'')+'>'+(d.enabled?'Turn off':'Turn on')+'</button><button class="btn danger" data-act="del" data-id="'+d.id+'"'+(b?' disabled':'')+'>Delete</button></div></div>'}).join('')||'<p class="empty">No documents yet.</p>')+'</div>';
 return h}
function logView(){if(!D.log)return'<p class="empty">Loading…</p>';
 return'<div class="list">'+(D.log.map(function(r){return'<div class="item"><div class="item-h"><div class="item-b"><strong>'+esc(KBACT[r.action]||r.action)+': '+esc(r.doc_name)+'</strong><div class="meta">'+esc(r.who_name)+' · '+esc(r.who_contact)+'</div><div class="meta">'+esc(r.when)+(r.detail?' · '+esc(r.detail):'')+'</div></div></div></div>'}).join('')||'<p class="empty">No changes yet.</p>')+'</div>'}
function doc(id){return(D.docs||[]).find(function(d){return d.id===id})}
function sheet(title,inner,onSave,saveLabel){
 modal.innerHTML='<div class="sheet kb-sheet" role="dialog" aria-modal="true" aria-label="'+esc(title)+'"><h2>'+esc(title)+'</h2><form id="mf" novalidate>'+inner+'<p id="mErr" class="msg" hidden></p>'+(onSave?'<button class="btn-primary" type="submit">'+esc(saveLabel||'Save')+'</button>':'')+'<button class="btn-text" type="button" id="mClose">Cancel</button></form></div>';
 modal.hidden=false;var f=document.getElementById('mf');document.getElementById('mClose').onclick=close;
 f.onsubmit=async function(e){e.preventDefault();var b=f.querySelector('[type=submit]');b.disabled=true;var m=document.getElementById('mErr');m.hidden=true;try{await onSave(f);close()}catch(err){m.hidden=false;m.textContent=err.message}b.disabled=false}}
function close(){modal.hidden=true;modal.innerHTML=''}
document.addEventListener('keydown',function(e){if(e.key==='Escape'&&!modal.hidden)close()});
function editor(d,text,source){
 sheet(d?'Edit document':'New text document','<label class="lbl">Document name</label><input name="name" maxlength="120" value="'+esc(d?d.name:'')+'" placeholder="e.g. Price list update.md">'+
  (source==='indexed'?'<p class="note warn" style="margin-top:10px">This text was rebuilt from the indexed copy of the original file, so headings or some formatting may be missing. Saving replaces the document with this text.</p>':'')+
  '<label class="lbl">Text (plain text or Markdown)</label><textarea name="text" class="kb-text" spellcheck="true" placeholder="# Heading&#10;&#10;Write the facts the bot should know. Leave a blank line between topics.">'+esc(text||'')+'</textarea><p class="hint">Tip: start each topic with a short heading and keep a blank line between topics.</p>',
  async function(f){var body={name:f.elements.name.value,text:f.elements.text.value,dataset:d?d.dataset:D.ds};if(d)body.doc_id=d.id;
   var j=await api('text',body);toast(d?'Saved. Re-indexing…':'Created. Indexing…');await load(true)},d?'Save changes':'Create document');
 setTimeout(function(){var t=document.querySelector('.kb-text');if(t&&!d)document.querySelector('[name=name]').focus()},50)}
function uploadFile(file,replaceDoc){
 var ext=(file.name.split('.').pop()||'').toLowerCase();
 if(['pdf','docx','md','markdown','txt'].indexOf(ext)<0){toast('Only PDF, DOCX, MD and TXT files');return}
 if(file.size>C.maxMb*1048576){toast('Files can be up to '+C.maxMb+' MB');return}
 var fd=new FormData();fd.append('dataset',replaceDoc?replaceDoc.dataset:D.ds);fd.append('file',file,file.name);
 var x=new XMLHttpRequest();x.open('POST',API+(replaceDoc?'doc/'+replaceDoc.dataset+'/'+replaceDoc.id+'/replace':'upload'));x.setRequestHeader('X-WL-CSRF',CSRF);
 D.upload={name:file.name,pct:2,msg:'Uploading…'};render();
 x.upload.onprogress=function(e){if(e.lengthComputable){D.upload.pct=Math.max(2,Math.round(e.loaded/e.total*90));D.upload.msg=D.upload.pct<90?'Uploading… '+D.upload.pct+'%':'Sending to the knowledge base…';render()}};
 x.onload=function(){var j={};try{j=JSON.parse(x.responseText)}catch(e){}
  if(x.status===200){D.upload={name:file.name,pct:100,msg:'Uploaded. Indexing has started.'};toast('Uploaded. Indexing…');load(true);setTimeout(function(){D.upload=null;render()},4000)}
  else{D.upload=null;render();toast(j.error||('Upload failed ('+x.status+')'))}};
 x.onerror=function(){D.upload=null;render();toast('Upload failed. Check your connection.')};
 x.send(fd)}
function confirmDo(title,text,label,fn){sheet(title,'<p>'+esc(text)+'</p>',fn,label)}
var H={
 newText:function(){editor(null,'','new')},
 edit:async function(id){var d=doc(id);D.busy[id]=1;render();try{var j=await api('doc/'+d.dataset+'/'+id+'/text',{});editor(d,j.text,j.source)}catch(e){toast(e.message)}delete D.busy[id];render()},
 replace:function(id){var d=doc(id),i=document.createElement('input');i.type='file';i.accept=ACCEPT;i.onchange=function(){if(i.files[0])confirmDo('Replace file','Replace "'+d.name+'" with "'+i.files[0].name+'"? The old content is removed from the bot.','Replace',function(){uploadFile(i.files[0],d);return Promise.resolve()})};i.click()},
 toggle:async function(id){var d=doc(id);D.busy[id]=1;render();try{await api('doc/'+d.dataset+'/'+id+'/status',{enabled:!d.enabled});toast(d.enabled?'Turned off. The bot will stop using it.':'Turned on.');await load(true)}catch(e){toast(e.message)}delete D.busy[id];render()},
 del:function(id){var d=doc(id);confirmDo('Delete document','Delete "'+d.name+'" from '+C.name+'? This cannot be undone.','Yes, delete',async function(){await api('doc/'+d.dataset+'/'+id+'/delete',{});toast('Deleted');await load(true)})}
};
load();
})();