/* Library map: what the archive covers (treemap), where it is thin (Topic x Region grid) and how topics relate.
   Data: const LM from libmap.py at build time. Click a box or cell to list those statistics in the Library below. */
(function(){
if(typeof LM==='undefined'||!LM.topics||!LM.topics.length)return;
var card=document.getElementById('lm');if(!card)return;
var TAB='cov',tip=document.createElement('div');tip.className='lmtip';tip.setAttribute('role','tooltip');document.body.appendChild(tip);
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function pct(x){return Math.round(x*100)+'%'}
// freshness ramp (one hue, dark -> bright on the dark panel)
function mix(a,b,t){var p=function(h,i){return parseInt(h.substr(i,2),16)};var c=[1,3,5].map(function(i){return Math.round(p(a,i)+(p(b,i)-p(a,i))*t)});return'rgb('+c.join(',')+')'}
// palette: the chosen dashboard palette (theme-view.js) sets --lm-* colours; without them the original teal look stays exactly as before
var PAL;function pal(){var cs=getComputedStyle(document.documentElement),g=function(n){return cs.getPropertyValue(n).trim()};
 PAL={mode:g('--lm-mode'),lo:g('--lm-lo')||'#1b3140',hi:g('--lm-hi')||'#6fd3d0',dk:g('--lm-ink-dark')||'#0c1220',lt:g('--lm-ink-light')||'#e8eef7',
  ring:g('--lm-ring')||'#0c1220',link:g('--lm-link')||'#6fd3d0',label:g('--lm-label')||'#e8eef7',cats:[1,2,3,4].map(function(i){return g('--lm-c'+i)}),other:g('--lm-other')||'#8a8a8f'}}pal();
function fill(t){return mix(PAL.lo,PAL.hi,Math.max(0,Math.min(1,t)))}
// text colour with the better contrast on a given fill (works for light and dark palettes)
function lum(c){var v=c.charAt(0)==='#'?[1,3,5].map(function(i){return parseInt(c.substr(i,2),16)}):c.replace(/[^0-9,]/g,'').split(',').map(Number);
 v=v.map(function(x){x/=255;return x<=0.03928?x/12.92:Math.pow((x+0.055)/1.055,2.4)});return 0.2126*v[0]+0.7152*v[1]+0.0722*v[2]}
function inkFor(c){var L=lum(c),a=(lum(PAL.lt)+0.05)/(L+0.05),b=(L+0.05)/(lum(PAL.dk)+0.05);return a>=b?PAL.lt:PAL.dk}
function inkOn(t){return inkFor(fill(t))}
var IND={},SH=[0,.2,.34,.1,.27,.4,.05,.3];
// industry colour; topics inside one industry get stepped shades of it (toward the card colour) so neighbours stay apart
function indCol(k,i){var b=k==='Other'||k==='Unsorted'||!(k in IND)?PAL.other:PAL.cats[IND[k]%4];return i?mix(b,PAL.ring,SH[i%SH.length]):b}
// colour spans the library's own range of freshness, so differences show (the key prints the real ends)
var FR=LM.topics.filter(function(t){return t.n>=10}).map(function(t){return t.fresh});if(!FR.length)FR=[0,1];var F0=Math.min.apply(null,FR),F1=Math.max.apply(null,FR);if(F1-F0<0.1){F0=Math.max(0,F1-0.5)}
function fr(x){return(x-F0)/((F1-F0)||1)}
var cv=document.createElement('canvas').getContext('2d');
function fit(txt,px,wt,max,ls){ls=ls||0;cv.font=wt+' '+px+'px '+getComputedStyle(card).fontFamily;var W=function(u){return cv.measureText(u).width+ls*u.length};if(W(txt)<=max)return txt;
for(var n=txt.length-1;n>2;n--){var u=txt.slice(0,n).replace(/[\s&]+$/,'')+'…';if(W(u)<=max)return u}return''}
// squarified treemap (Bruls et al.)
function squarify(items,x,y,w,h){var out=[],tot=items.reduce(function(s,i){return s+i.v},0);if(!tot)return out;
var sc=w*h/tot,rest=items.map(function(i){return{it:i,a:i.v*sc}});
while(rest.length){var short=Math.min(w,h),row=[],best=1e9;
while(rest.length){var r2=row.concat([rest[0]]),s=r2.reduce(function(a,b){return a+b.a},0),mx=Math.max.apply(null,r2.map(function(q){return q.a})),mn=Math.min.apply(null,r2.map(function(q){return q.a})),
worst=Math.max(short*short*mx/(s*s),s*s/(short*short*mn));if(worst>best)break;best=worst;row=r2;rest.shift()}
var s=row.reduce(function(a,b){return a+b.a},0),k=0;
if(w>=h){var cw=s/h;row.forEach(function(q){var ch=q.a/cw;out.push({it:q.it,x:x,y:y+k,w:cw,h:ch});k+=ch});x+=cw;w-=cw}
else{var rh=s/w;row.forEach(function(q){var qw=q.a/rh;out.push({it:q.it,x:x+k,y:y,w:qw,h:rh});k+=qw});y+=rh;h-=rh}}
return out}
function show(ev,html){tip.innerHTML=html;tip.style.display='block';var r=tip.getBoundingClientRect(),x=ev.clientX+14,y=ev.clientY+14;
if(x+r.width>innerWidth-8)x=ev.clientX-r.width-14;if(y+r.height>innerHeight-8)y=ev.clientY-r.height-14;tip.style.left=x+'px';tip.style.top=y+'px'}
function hide(){tip.style.display='none'}
window.lmPick=function(tn,reg){window.LMF={tn:tn||'',reg:reg||''};if(typeof SHOW!=='undefined')SHOW={};
if(typeof f==='function')f();var L=document.getElementById('lib');if(L)L.scrollIntoView({behavior:'smooth',block:'start'})};
function cov(){var W=Math.max(320,card.clientWidth-34),H=Math.round(Math.min(340,Math.max(220,W*0.42)));
var ind={};LM.topics.forEach(function(t){(ind[t.ind]=ind[t.ind]||[]).push(t)});
var groups=Object.keys(ind).map(function(k){return{k:k,v:ind[k].reduce(function(s,t){return s+t.n},0)}}).sort(function(a,b){return b.v-a.v});
var IM=PAL.mode==='industry';IND={};groups.filter(function(g){return g.k!=='Other'}).forEach(function(g,i){IND[g.k]=i});
var s='';squarify(groups,0,0,W,H).forEach(function(g){var pad=2,top=16;
s+='<text class="lmind" x="'+(g.x+4)+'" y="'+(g.y+12)+'">'+esc(fit(g.it.k.toUpperCase(),10,400,g.w-8,1.2))+'</text>';
squarify(ind[g.it.k].slice().sort(function(a,b){return b.n-a.n}).map(function(t,i){return{v:t.n,t:t,i:i}}),g.x+pad,g.y+top,Math.max(1,g.w-2*pad),Math.max(1,g.h-top-pad)).forEach(function(b){
var t=b.it.t,bw=Math.max(0,b.w-2),bh=Math.max(0,b.h-2),bf=IM?indCol(t.ind,b.it.i):fill(fr(t.fresh)),c=inkFor(bf),lab=bw>40&&bh>28;
s+='<g class="lmbox" tabindex="0" role="button" data-tn="'+esc(t.t)+'" data-tip="'+esc('<b>'+esc(t.t)+'</b><br>'+t.n+' statistics · '+pct(t.fresh)+' from the last 3 years<br>newest '+(t.newest||'?')+' · '+t.folders.length+' folder'+(t.folders.length>1?'s':''))+'" aria-label="'+esc(t.t+': '+t.n+' statistics, '+pct(t.fresh)+' recent')+'">'
+'<rect x="'+(b.x+1)+'" y="'+(b.y+1)+'" width="'+bw+'" height="'+bh+'" rx="4" fill="'+bf+'"/>'
+(IM&&bw>14&&bh>10?'<rect x="'+(b.x+5)+'" y="'+(b.y+bh-5)+'" width="'+Math.max(0,bw-8)+'" height="3" rx="1.5" fill="'+c+'" opacity=".25"/><rect x="'+(b.x+5)+'" y="'+(b.y+bh-5)+'" width="'+(Math.max(0,bw-8)*t.fresh).toFixed(1)+'" height="3" rx="1.5" fill="'+c+'"/>':'')
+(lab?'<text x="'+(b.x+7)+'" y="'+(b.y+16)+'" fill="'+c+'" class="lmt">'+esc(fit(t.t,11.5,600,bw-12))+'</text><text x="'+(b.x+7)+'" y="'+(b.y+29)+'" fill="'+c+'" class="lmn">'+esc(fit(t.n+' · '+pct(t.fresh)+' recent',10.5,400,bw-12))+'</text>':'')+'</g>'})});
return '<svg width="'+W+'" height="'+H+'" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Library by industry and topic">'+s+'</svg>'
+(IM?'<div class="lmkey"><span>Box size = number of statistics · colour = industry · bar in each box = share from the last 3 years</span>'
  +groups.map(function(g){return'<span class="lmsw"><i style="background:'+indCol(g.k)+'"></i>'+esc(g.k)+'</span>'}).join('')+'</div>'
 :'<div class="lmkey"><span>Box size = number of statistics · colour = share from the last 3 years</span><span>'+pct(F0)+'</span><i class="lmramp"></i><span>'+pct(F1)+' recent</span></div>')}
function gaps(){var C=LM.cols,mx=1;LM.topics.forEach(function(t){C.forEach(function(c){mx=Math.max(mx,LM.grid[t.t][c])})});
var h='<div class="lmscroll"><table class="lmgrid"><thead><tr><th>Topic</th><th>All</th>'+C.map(function(c){return'<th>'+esc(c.replace('Central and South America','C. & S. America').replace('Australia and Oceania','Oceania'))+'</th>'}).join('')+'</tr></thead><tbody>';
LM.topics.forEach(function(t){h+='<tr><th><a href="#" onclick="lmPick(\''+esc(t.t).replace(/'/g,"\\'")+'\');return false">'+esc(t.t)+'</a></th><td class="lmall">'+t.n+'</td>'+C.map(function(c){var n=LM.grid[t.t][c],v=n?Math.log(n+1)/Math.log(mx+1):0;
return n?'<td class="lmc" style="background:'+fill(0.15+0.85*v)+';color:'+inkOn(0.15+0.85*v)+'" data-tn="'+esc(t.t)+'" data-reg="'+esc(c)+'" data-tip="'+esc('<b>'+esc(t.t)+' · '+esc(c)+'</b><br>'+n+' statistics')+'">'+n+'</td>'
:'<td class="lmc gap" data-tip="'+esc('<b>'+esc(t.t)+' · '+esc(c)+'</b><br>No statistics yet: a gap')+'" aria-label="no statistics">–</td>'}).join('')+'</tr>'});
h+='</tbody></table></div>';var S=LM.suggest||{},g=(S.gaps||[]).slice(0,5),st=S.stale||[];
h+='<p class="lmsum">'+LM.stats.empty+' of '+LM.stats.cells+' topic × region cells are empty. '+(LM.stats.unspecified?LM.stats.unspecified+' statistics name no place. ':'')+'</p>';
if(g.length)h+='<p class="lmsug"><b>Worth adding:</b> '+g.map(function(x){return esc(x.topic+' — '+x.region)}).join(' · ')+'</p>';
if(st.length)h+='<p class="lmsug"><b>Getting old:</b> '+st.map(function(x){return esc(x.topic)+' ('+pct(x.fresh)+' recent)'}).join(' · ')+'</p>';
h+='<p class="lmnote">The AI doctor reads these gaps in its daily topic check and proposes at most 3 targeted topics for your approval.</p>';return h}
function rel(){if(!Object.keys(IND).length){var sz={};LM.topics.forEach(function(t){sz[t.ind]=(sz[t.ind]||0)+t.n});Object.keys(sz).filter(function(k){return k!=='Other'}).sort(function(a,b){return sz[b]-sz[a]}).forEach(function(k,i){IND[k]=i})}var W=Math.max(320,card.clientWidth-34),H=Math.round(Math.min(330,Math.max(240,W*0.42))),cx=W/2,cy=H/2;
var T=LM.topics.filter(function(t){return t.t!=='Unsorted'}).slice().sort(function(a,b){return a.ind<b.ind?-1:a.ind>b.ind?1:b.n-a.n}),P={},mx=Math.max.apply(null,T.map(function(t){return t.n}));
cv.font='600 11.5px '+getComputedStyle(card).fontFamily;var LW=Math.max.apply(null,T.map(function(t){return cv.measureText(t.t).width})),R=Math.max(60,Math.min(H/2-24,W/2-LW-30)),room=W/2-R-28;
T.forEach(function(t,i){var a=-Math.PI/2+i*2*Math.PI/T.length;P[t.t]={x:cx+R*Math.cos(a),y:cy+R*Math.sin(a),a:a,r:5+11*Math.sqrt(t.n/mx),t:t}});
var s='';LM.links.forEach(function(l){var a=P[l.a],b=P[l.b];if(!a||!b)return;
s+='<g class="lmlink" data-tip="'+esc('<b>'+esc(l.a)+' ↔ '+esc(l.b)+'</b><br>shared words: '+esc(l.w.join(', ')))+'"><path d="M'+a.x+' '+a.y+' Q'+cx+' '+cy+' '+b.x+' '+b.y+'" fill="none" stroke="'+PAL.link+'" stroke-opacity="'+(0.35+l.s*2).toFixed(2)+'" stroke-width="'+(1.5+l.s*8).toFixed(1)+'"/><path d="M'+a.x+' '+a.y+' Q'+cx+' '+cy+' '+b.x+' '+b.y+'" fill="none" stroke="transparent" stroke-width="12"/></g>'});
var prev='';T.forEach(function(t){var p=P[t.t],right=Math.cos(p.a)>=0,lx=p.x+(right?1:-1)*(p.r+5);
s+='<g class="lmnode" tabindex="0" role="button" data-tn="'+esc(t.t)+'" data-tip="'+esc('<b>'+esc(t.t)+'</b><br>'+esc(t.ind)+'<br>'+t.n+' statistics')+'"><circle cx="'+p.x+'" cy="'+p.y+'" r="'+p.r+'" fill="'+(PAL.mode==='industry'?indCol(t.ind):fill(fr(t.fresh)))+'" stroke="'+PAL.ring+'" stroke-width="2"/>'
+'<text x="'+lx+'" y="'+(p.y+4)+'" text-anchor="'+(right?'start':'end')+'" class="lmt" fill="'+PAL.label+'">'+esc(fit(t.t,11.5,600,room-Math.abs(Math.sin(p.a))*0))+'</text></g>'});
var lone=T.filter(function(t){return!LM.links.some(function(l){return l.a===t.t||l.b===t.t})}).length;
return '<svg width="'+W+'" height="'+H+'" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Related topics">'+s+'</svg><div class="lmkey"><span>Lines join topics whose statistics share distinctive words and countries (thicker = closer). Hover a line to see the words.'+(lone?' '+lone+' topic'+(lone>1?'s have':' has')+' no close neighbour yet.':'')+'</span></div>'}
function draw(){pal();var tabs=[['cov','Coverage'],['gap','Gaps'],['rel','Related']];
card.innerHTML='<div class="lmhead"><h2>// Library map</h2><div class="lmtabs" role="tablist">'+tabs.map(function(t){return'<button role="tab" aria-selected="'+(TAB===t[0])+'" class="'+(TAB===t[0]?'on':'')+'" data-tab="'+t[0]+'">'+t[1]+'</button>'}).join('')+'</div></div>'
+'<p class="lmsum">'+LM.stats.rows+' statistics · '+LM.topics.length+' topics · '+LM.stats.series+' series with more than one edition. Click any box or cell to list those statistics.</p>'
+'<div class="lmbody" role="tabpanel">'+(TAB==='cov'?cov():TAB==='gap'?gaps():rel())+'</div>'}
card.addEventListener('click',function(e){var b=e.target.closest('[data-tab]');if(b){TAB=b.dataset.tab;hide();draw();return}
var x=e.target.closest('[data-tn]');if(x){hide();lmPick(x.dataset.tn,x.dataset.reg)}});
card.addEventListener('keydown',function(e){if((e.key==='Enter'||e.key===' ')&&e.target.dataset&&e.target.dataset.tn){e.preventDefault();lmPick(e.target.dataset.tn,e.target.dataset.reg)}});
card.addEventListener('mousemove',function(e){var x=e.target.closest('[data-tip]');if(x)show(e,x.dataset.tip);else hide()});
card.addEventListener('mouseleave',hide);
document.addEventListener('rh-theme',function(){draw()});
var rw;addEventListener('resize',function(){clearTimeout(rw);rw=setTimeout(draw,150)});draw()})();
