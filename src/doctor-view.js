/* AI doctor card: latest report, one step for the owner, fixes waiting for approval (hub-doctor.py) */
(function(){
var after=document.getElementById('pz')||document.querySelector('.hero');if(!after)return;
var box=document.createElement('section');box.id='dr';box.className='glass';box.setAttribute('aria-label','AI doctor');
box.innerHTML='<h3>AI doctor</h3><div id="drb" aria-live="polite"><p class="mut">Loading…</p></div><div class="msg" id="drs" role="status"></div>';
after.parentNode.insertBefore(box,after.nextSibling);
var $=function(i){return document.getElementById(i)},busy=false,last='';
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function nm(h){return h?(window.hostName?hostName(h):h):'either Mac'}
var WHAT={'remount-nas':'Reconnect the NAS','restart-dashboard-server':'Restart the dashboard helper','rebuild-dashboard':'Rebuild the dashboard','run-mirror':'Run the Google Drive backup now','move-unsorted':'Move a file out of Unsorted','add-topic':'Add a topic to the download queue','mark-nothing-new':'Mark a run as "nothing new" (not a failure)'};
function when(ts){if(!ts)return'';var d=new Date(ts*1000),m=Math.round((Date.now()/1000-ts)/60);
return d.toLocaleString([], {weekday:'short',hour:'numeric',minute:'2-digit'})+(m<120?' ('+m+' min ago)':'')}
function draw(d){var h;
if(!d||!d.ts){h='<p class="mut">No report yet. The doctor wakes only when something looks wrong, plus a short summary each morning and evening (Philippine time).</p>'}
else{h='<p class="when">'+esc(when(d.ts))+' · checked from '+esc(nm(d.by))+'</p><p class="sum">'+esc(d.summary)+'</p>';
if(d.owner_action)h+='<p class="you"><b>For you:</b> '+esc(d.owner_action)+'</p>';
if(d.findings&&d.findings.length)h+='<ul>'+d.findings.map(function(f){return'<li>'+esc(f)+'</li>'}).join('')+'</ul>';
(d.proposals||[]).forEach(function(p){var w=p.status==='waiting for approval';
h+='<div class="fix'+(w?' w':'')+'"><div><b>'+esc(WHAT[p.action]||p.action)+'</b>'+(p.args&&p.args.length?' <code>'+esc(p.args.join(' → '))+'</code>':'')+' <span class="mut">on '+esc(nm(p.host))+'</span><br><span class="why">'+esc(p.why)+'</span><br><em>'+esc(p.status)+'</em></div>'
+(w?'<button class="btn p" data-id="'+esc(p.id)+'">APPROVE</button>':'')+'</div>'});
if(d.body)h+='<details><summary>Full report</summary><pre>'+esc(d.body)+'</pre></details>'}
if(h!==last){var op=box.querySelector('details[open]');$('drb').innerHTML=h;last=h;if(op&&box.querySelector('details'))box.querySelector('details').open=true}
[].forEach.call(box.querySelectorAll('button[data-id]'),function(b){b.disabled=busy})}
function load(){if(location.protocol==='file:'){$('drs').textContent='Open the dashboard at http://127.0.0.1:8787 to see the doctor.';return}
fetch('/api/doctor').then(function(r){if(!r.ok)throw 0;return r.json()}).then(draw).catch(function(){$('drs').textContent='The dashboard helper is not answering. Retrying…'})}
box.addEventListener('click',function(ev){var id=ev.target.dataset&&ev.target.dataset.id;if(!id||busy)return;busy=true;draw();$('drs').textContent='Approving…';
fetch('/api/doctor/approve',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:id})}).then(function(r){return r.json()}).then(function(d){
if(d.error)throw d.error;$('drs').textContent='Approved. The bot does it within 2 minutes; the result shows here.'}).catch(function(e){$('drs').textContent='Not approved: '+(typeof e==='string'?e:'the dashboard helper is not answering.')}).then(function(){busy=false;last='';load()})});
load();setInterval(load,15000)})();
