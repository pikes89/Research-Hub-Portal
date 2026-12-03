/* Download control: Pause / Stop now / Resume, per Mac (hub-pause.py does the work) */
(function(){
var hero=document.querySelector('.hero');if(!hero)return;
var box=document.createElement('section');box.id='pz';box.className='glass';box.setAttribute('aria-label','Download control');
box.innerHTML='<h3>Download control</h3><div class="macs" id="pzm" aria-live="polite"></div><div class="ctl">'
+'<label>Which Mac<select id="pzt"><option value="both">Both Macs</option></select></label>'
+'<label>For how long<select id="pzd"><option value="manual">Until I press Resume</option><option value="1h">1 hour</option><option value="3h">3 hours</option><option value="tomorrow">Until tomorrow 8 AM PH</option></select></label>'
+'<button class="btn" data-a="pause">PAUSE</button><button class="btn stop" data-a="stop">STOP NOW</button><button class="btn p" data-a="resume">RESUME</button></div><div class="msg" id="pzs" role="status"></div>';
hero.parentNode.insertBefore(box,hero.nextSibling);
var $=function(i){return document.getElementById(i)},M=[],busy=false;
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function nm(h){return window.hostName?hostName(h):h}
function say(t){$('pzs').textContent=t}
function btns(){var t=$('pzt').value,s=M.filter(function(m){return t==='both'||m.host===t});
[].forEach.call(box.querySelectorAll('.btn'),function(b){b.disabled=busy||!M.length||(b.dataset.a==='resume'&&!s.some(function(m){return m.paused}))})}
function draw(){var sel=$('pzt'),v=sel.value,o='<option value="both">Both Macs</option>'+M.map(function(m){return'<option value="'+esc(m.host)+'">'+esc(nm(m.host))+(m.me?' (this Mac)':'')+'</option>'}).join('');
if(sel.dataset.o!==o){sel.innerHTML=o;sel.dataset.o=o;sel.value=v;if(!sel.value)sel.value='both'}
var h=M.map(function(m){var late=!m.confirmed,c=m.safe?'safe':m.paused||late?'wait':'on',
t=m.paused?m.text.charAt(0).toUpperCase()+m.text.slice(1):'On schedule',
e=late?'Waiting for this Mac to confirm'+(m.heard?' (last heard '+Math.max(0,Math.round((Date.now()/1000-m.heard)/60))+' min ago)':''):m.safe?'✓ Safe to restart or sleep':m.paused&&m.running?(m.stop?'Stopping after the current file…':'Finishing the current run…'):m.running?'Downloading now':'';
return'<div class="mac '+c+'"><b>'+esc(nm(m.host))+'</b><span>'+esc(t)+'</span><em>'+esc(e)+'</em></div>'}).join('');
if($('pzm').dataset.h!==h){$('pzm').innerHTML=h;$('pzm').dataset.h=h}btns()}
function load(){if(location.protocol==='file:'){say('Open the dashboard at http://127.0.0.1:8787 to use these buttons.');btns();return}
fetch('/api/pause').then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(d){M=d.macs;draw()}).catch(function(){say('The dashboard helper is not answering. Retrying…')})}
$('pzt').onchange=btns;
box.addEventListener('click',function(ev){var a=ev.target.dataset&&ev.target.dataset.a;if(!a||busy)return;busy=true;btns();say('Saving…');
fetch('/api/pause',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:a,target:$('pzt').value,duration:$('pzd').value})}).then(function(r){return r.json()}).then(function(d){
if(d.error)throw d.error;M=d.macs;say({pause:'Paused. A run in progress finishes first.',stop:'Stopping. A run in progress ends after the file it is on.',resume:'Resumed. Downloads start at the next scheduled hourly check.'}[a]+(M.some(function(m){return!m.confirmed})?' The other Mac usually confirms within 10 minutes, if it is awake.':''))})
.catch(function(e){say('Not saved: '+(typeof e==='string'?e:'the dashboard helper is not answering.'))}).then(function(){busy=false;draw()})});
btns();load();setInterval(load,5000)})();
