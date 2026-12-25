(function(){'use strict';
var C=window.WL_LOGIN||{},$=function(i){return document.getElementById(i)};
var ch=C.email?'email':'sms',step='send',busy=false,timer=null;
var f=$('otpForm');if(!f)return;
function msg(t,ok){var m=$('msg');if(!t){m.hidden=true;return}m.hidden=false;m.textContent=t;m.className='msg'+(ok?' ok':'')}
function target(){return ch==='email'?$('emailIn').value.trim():$('mobileIn').value.trim()}
document.querySelectorAll('.seg button').forEach(function(b){b.addEventListener('click',function(){if(step!=='send')return;ch=b.getAttribute('data-ch');
 document.querySelectorAll('.seg button').forEach(function(x){x.classList.toggle('on',x===b);x.setAttribute('aria-selected',x===b)});
 $('emailRow').hidden=ch!=='email';$('smsRow').hidden=ch!=='sms';msg('')})});
function setStep(s){step=s;var c=s==='code';$('codeRow').hidden=!c;$('resendBtn').hidden=!c;$('changeBtn').hidden=!c;
 $('emailRow').hidden=c||ch!=='email';$('smsRow').hidden=c||ch!=='sms';var seg=document.querySelector('.seg');if(seg)seg.hidden=c;
 $('goBtn').textContent=c?'Verify and sign in':'Send code';if(c)setTimeout(function(){$('codeIn').focus()},50)}
async function post(u,b){var r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b),credentials:'same-origin'});var j={};try{j=await r.json()}catch(e){}return{ok:r.ok,j:j}}
function cool(n){var b=$('resendBtn');clearInterval(timer);b.disabled=true;var left=n;b.textContent='Resend code in '+left+'s';
 timer=setInterval(function(){left--;if(left<=0){clearInterval(timer);b.disabled=false;b.textContent='Resend code'}else b.textContent='Resend code in '+left+'s'},1000)}
async function send(){if(C.needName&&!$('nameIn').value.trim()){msg('Please enter your full name.');$('nameIn').focus();return}
 if(!target()){msg(ch==='email'?'Please enter your email address.':'Please enter your mobile number.');return}
 busy=true;$('goBtn').disabled=true;msg('');
 var r=await post('/auth/otp/send',{channel:ch,target:target(),invite:C.invite});busy=false;$('goBtn').disabled=false;
 if(!r.ok){msg(r.j.error||'Something went wrong.');return}
 $('sentTo').textContent='We sent a code to '+r.j.sentTo+'. It expires in '+Math.round((r.j.ttl||300)/60)+' minutes.';
 if(r.j.isNew&&!C.needName&&ch==='sms'){C.needName=true;$('nameRow').hidden=false}
 setStep('code');cool(30)}
async function verify(){var code=$('codeIn').value.replace(/\D/g,'');if(code.length!==6){msg('Please enter the 6-digit code.');return}
 busy=true;$('goBtn').disabled=true;msg('');
 var r=await post('/auth/otp/verify',{channel:ch,target:target(),code:code,name:$('nameIn').value.trim(),invite:C.invite,next:C.next});
 busy=false;$('goBtn').disabled=false;
 if(r.ok){msg('Signed in. Opening…',true);location.href=r.j.redirect||'/portal';return}
 if(r.j.needName){C.needName=true;$('nameRow').hidden=false;$('nameIn').focus()}
 msg(r.j.error||'Something went wrong.')}
f.addEventListener('submit',function(e){e.preventDefault();if(busy)return;if(step==='send')send();else verify()});
$('resendBtn').addEventListener('click',function(){setStep('send');send()});
$('changeBtn').addEventListener('click',function(){clearInterval(timer);$('codeIn').value='';msg('');setStep('send')});
$('codeIn').addEventListener('input',function(){var v=this.value.replace(/\D/g,'').slice(0,6);this.value=v;if(v.length===6&&!busy)verify()});
})();