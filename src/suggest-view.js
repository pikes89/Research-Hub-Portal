/* Recommended topics: the library's gaps and ageing topics as ready-made download topics, one Approve click each.
   List: libmap.py (built into the page and served by /api/topics); Approve: /api/topic/approve -> the bot adds it to the queue. */
(function(){
var host=document.querySelector('main');if(!host)return;
var box=document.createElement('div');box.className='card sg';box.id='sg';
box.innerHTML='<div class="sgh"><h2>// Recommended topics</h2><span class="note" id="sgc"></span></div>'
 +'<p class="note sgi">Picked from the Library map: big topics with no data for a region yet, and topics whose data is getting old. Approve adds it to the download queue; the next scheduled runs fetch it.</p>'
 +'<p class="note sgfull" id="sgf" hidden>The download queue already has 20 active topics. Approved topics wait there and start on their own as soon as a topic reaches its limit.</p>'+'<div id="sgl" aria-live="polite"><p class="note">Loading…</p></div><div class="msg" id="sgm" role="status"></div>';
host.appendChild(box);
var $=function(i){return document.getElementById(i)},busy='',last='';
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function fallback(){return{ready:((typeof LM!=='undefined'&&LM.suggest&&LM.suggest.ready)||[]),offline:true}}
function draw(d){var R=d.ready||[],open=R.filter(function(r){return!r.status||r.status==='failed'}).length;
 window.SG_OPEN=open;document.dispatchEvent(new CustomEvent('sg-count',{detail:open}));
 $('sgf').hidden=!(d.active>=(d.cap||20)&&open);
 $('sgc').textContent=R.length?(open+' waiting · '+(R.length-open)+' done'+(d.active!=null?' · queue '+d.active+'/'+(d.cap||20)+' active':'')):'';
 var h=R.length?'<ul class="sgl">'+R.map(function(r){var st=r.status||'',ok=st==='added'||st==='in queue'||st==='waiting for a slot',wait=st.indexOf('approved')===0;
   return'<li class="'+(ok?'ok':wait?'wait':st==='failed'?'bad':'')+'"><div class="sgt"><b>'+esc(r.name)+'</b><span class="sgk">'+(r.kind==='gap'?'fills a gap':'refresh')+'</span>'
   +'<span class="note">'+esc(r.why)+(st==='failed'&&r.info?' · not added: '+esc(r.info):'')+'</span></div>'
   +(ok?'<span class="sgs">✓ '+esc(st)+'</span>':wait?'<span class="sgs">'+esc(st)+'</span>':'<button class="btn p sm" data-id="'+esc(r.id)+'"'+(busy||d.offline?' disabled':'')+'>APPROVE</button>')+'</li>'}).join('')+'</ul>'
   :'<p class="note">No recommendations right now: every big topic has data for every region.</p>';
 if(h!==last){$('sgl').innerHTML=h;last=h}}
function load(){if(location.protocol==='file:'){draw(fallback());$('sgm').textContent='Open the dashboard at http://127.0.0.1:8787 to approve.';return}
 fetch('/api/topics').then(function(r){if(!r.ok)throw 0;return r.json()}).then(draw).catch(function(){draw(fallback());$('sgm').textContent='The dashboard helper is not answering. Retrying…'})}
box.addEventListener('click',function(e){var id=e.target.dataset&&e.target.dataset.id;if(!id||busy)return;busy=id;e.target.disabled=true;e.target.textContent='…';$('sgm').textContent='Approving…';
 fetch('/api/topic/approve',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:id})}).then(function(r){return r.json()}).then(function(d){
  if(d.error)throw d.error;$('sgm').textContent='Approved. The bot adds it to the download queue within 2 minutes.'}).catch(function(x){$('sgm').textContent='Not approved: '+(typeof x==='string'?x:'the dashboard helper did not answer')})
 .then(function(){busy='';last='';load()})});
load();setInterval(load,15000)})();
