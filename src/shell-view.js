/* Layout shell (2027-01-01): turns the long single column into four sections (Overview, Library, Requests, Open data)
   with a working sidebar menu. It only MOVES existing elements; every number, chart, table and control stays.
   Runs last, after the other *-view.js files have built their cards. */
(function(){
var main=document.querySelector('main'),aside=document.querySelector('aside');if(!main||main.dataset.shell)return;main.dataset.shell='1';
var $=function(s,r){return(r||document).querySelector(s)};
function card(h){var all=main.querySelectorAll('.card');for(var i=0;i<all.length;i++){var t=all[i].querySelector(':scope>h2,:scope>.lmhead>h2');if(t&&t.textContent.toLowerCase().indexOf(h)>=0)return all[i]}return null}
function el(tag,cls,html){var e=document.createElement(tag);if(cls)e.className=cls;if(html)e.innerHTML=html;return e}
var SECTIONS=[['ov','Overview','Both Macs, live download, key numbers and anything waiting for you'],
  ['lib','Library','Coverage, gaps, topics, years and every statistic'],
  ['rq','Requests','Ask for new topics to download'],
  ['od','Open data','Public series you may reuse, with attribution']];
var S={};SECTIONS.forEach(function(x){var s=el('section','sx');s.id='sx-'+x[0];s.setAttribute('aria-labelledby','sxt-'+x[0]);
  s.innerHTML='<header class="sxh"><h2 class="sxt" id="sxt-'+x[0]+'">'+x[1]+'</h2><p class="sxd">'+x[2]+'</p></header><div class="sxg"></div>';S[x[0]]=s.querySelector('.sxg')});
function put(sec,node,span,extra){if(!node)return null;node.classList.add('sxi');node.style.gridColumn='span '+span;if(extra)node.classList.add(extra);S[sec].appendChild(node);return node}
var top=$('main>.top'),host=$('#hostbar'),hero=$('main>.hero'),pz=$('#pz'),dr=$('#dr'),kpis=$('main>.grid'),r2=$('main>.row.r2'),lm=$('#lm'),
    req=card('request downloads'),od=card('open data'),row2=$('main>.row2'),libc=row2&&row2.children[0],side=row2&&row2.children[1];
// sticky header: search + actions (+ section menu on small screens)
if(top){top.classList.add('sxtop');var mn=el('nav','mnav');mn.setAttribute('aria-label','Sections');
  mn.innerHTML=SECTIONS.map(function(x){return'<a href="#sx-'+x[0]+'">'+x[1]+'</a>'}).join('');top.appendChild(mn)}
// Overview: status first, then numbers, then what needs attention and the controls
put('ov',host,12);put('ov',hero,12);put('ov',kpis,12);put('ov',dr,7,'sxatt');put('ov',pz,5,'sxctl');
// Library: map, then topics + years side by side, storage strip, then the full table
put('lib',lm,12);
if(r2){put('lib',r2,12)}
if(side){var strip=el('div','sxstrip');strip.id='storage';[].slice.call(side.children).forEach(function(c){c.style.marginBottom='0';strip.appendChild(c)});put('lib',strip,12)}
if(libc){put('lib',libc,12)}
put('rq',$('#sg'),12);put('rq',req,12);put('od',od,12);
// title: Pikes89 Research Library, with a heartbeat glow and a pulse line (static when the system asks for less motion)
var ttl=el('header','brand','<h1 class="brandt"><span>Pikes89</span> Research Library</h1>'
  +'<svg class="ecg" viewBox="0 0 240 40" aria-hidden="true" focusable="false"><polyline points="0,22 70,22 82,22 90,8 98,34 106,4 114,30 122,22 240,22"/></svg>'
  +'<p class="brandd">Portal archive, open data and the bots that keep them current</p>');
document.title='Pikes89 Research Library';
SECTIONS.forEach(function(x){main.insertBefore(S[x[0]].parentNode,null)});
main.insertBefore(ttl,main.firstChild);   // the leftover sweep below skips it, so it stays at the very top
// hide / show: every section and every major window, remembered on this computer
var FK='rh_fold',F={};try{F=JSON.parse(localStorage.getItem(FK)||'{}')||{}}catch(e){}
function save(){try{localStorage.setItem(FK,JSON.stringify(F))}catch(e){}}
function tog(btn,node,key,label){var set=function(c){node.classList.toggle('collapsed',c);btn.setAttribute('aria-expanded',!c);btn.title=(c?'Show ':'Hide ')+label;
    btn.setAttribute('aria-label',(c?'Show ':'Hide ')+label);btn.querySelector('span').textContent=c?'Show':'Hide'};
  set(!!F[key]);btn.onclick=function(){var c=!node.classList.contains('collapsed');F[key]=c;if(!c)delete F[key];save();set(c);if(!c)try{dispatchEvent(new Event('resize'))}catch(e){}}}
var ICON='<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg><span>Hide</span>';
SECTIONS.forEach(function(x){var s=S[x[0]].parentNode,h=s.querySelector('.sxh'),b=el('button','wtog sxtog',ICON);b.type='button';h.appendChild(b);tog(b,s,'sx-'+x[0],x[1]+' section')});
[].forEach.call(main.querySelectorAll('#pz,#dr,#lm,#sg,.sxg>.card,.row.r2>.card,.sxstrip>.card'),function(c){
  var hd=c.querySelector(':scope>h2,:scope>h3,:scope>.lmhead,:scope>.sgh');if(!hd||c.querySelector(':scope>.wtog'))return;hd.classList.add('keep');
  var name=(hd.querySelector('h2,h3')||hd).textContent.replace(/^\/\/\s*/,'').trim(),key='w-'+(c.id||name.toLowerCase().replace(/[^a-z]+/g,'-'));
  var b=el('button','wtog',ICON);b.type='button';c.classList.add('foldable');c.appendChild(b);tog(b,c,key,name)});

if(row2&&!row2.children.length)row2.remove();
// anything left over (future cards) goes to the end of the Library section rather than disappearing
[].slice.call(main.children).forEach(function(c){if(c.classList.contains('sx')||c===top||c===ttl)return;if(c.tagName==='SCRIPT'||c.tagName==='STYLE')return;put('lib',c,12)});
// Topics legend: show the 8 largest, the rest behind a button (all counts stay in the page)
var leg=$('#leg');if(leg&&leg.children.length>9){var n=leg.children.length;leg.classList.add('fold');
  var b=el('button','btn sm fold-b','Show all '+n+' topics');b.type='button';b.setAttribute('aria-expanded','false');
  b.onclick=function(){var o=leg.classList.toggle('all');b.textContent=o?'Show fewer':'Show all '+n+' topics';b.setAttribute('aria-expanded',o)};leg.parentNode.appendChild(b)}
// Open data: 12 series at a time (filters still search all of them)
var odb=$('#od');if(odb){odb.classList.add('fold');var ob=el('button','btn sm fold-b');ob.type='button';odb.parentNode.appendChild(ob);
  var lab=function(){var g=odb.querySelector('.odg'),n=g?g.children.length:0;ob.hidden=n<=12;
    ob.textContent=odb.classList.contains('all')?'Show fewer':'Show all '+n+' series';ob.setAttribute('aria-expanded',odb.classList.contains('all'))};
  ob.onclick=function(){odb.classList.toggle('all');lab();if(!odb.classList.contains('all'))odb.scrollIntoView({block:'start'})};
  new MutationObserver(lab).observe(odb,{childList:true,subtree:true});lab()}
// Sidebar: a real menu. Section links jump and highlight; 'later' features stay listed but are marked as not yet available
if(aside){var links=[].slice.call(aside.querySelectorAll('a'));
  var nav=el('nav','sxnav');nav.setAttribute('aria-label','Dashboard sections');
  nav.innerHTML=SECTIONS.map(function(x){return'<a href="#sx-'+x[0]+'" data-sx="'+x[0]+'">'+x[1]+'</a>'}).join('');
  var first=links[0];if(first)first.parentNode.insertBefore(nav,first);
  var later=el('small','','Coming later');var lg=el('div','sxlater');
  links.forEach(function(a){var t=a.textContent.replace(/^[>\s]+/,'').trim(),lo=t.toLowerCase();
    if(lo==='library'||lo==='requests'){a.remove();return}
    if(/collections|saved searches|ask ai|zotero/.test(lo)){var s=el('span','soon',t.replace(/\s*\(later\)/i,'')+' <i>later</i>');s.setAttribute('aria-disabled','true');lg.appendChild(s);a.remove();return}
    if(/nas|cloud mirror/.test(lo)&&a.getAttribute('href')==='#'){a.href='#storage'}});
  if(lg.children.length){aside.appendChild(later);aside.appendChild(lg)}
  var rqa=nav.querySelector('[data-sx=rq]');var badge=function(n){var b=rqa.querySelector('.nb');if(!n){if(b)b.remove();return}
    if(!b){b=el('span','nb');rqa.appendChild(b)}b.textContent=n;b.title=n+' recommended topics waiting for approval'};
  document.addEventListener('sg-count',function(e){badge(e.detail)});if(window.SG_OPEN)badge(window.SG_OPEN);
  var navs=[].slice.call(document.querySelectorAll('.sxnav a,.mnav a'));
  // highlight: the last section whose top has passed under the header (the last one when the page bottom is reached)
  var mark=function(id){navs.forEach(function(a){var on=a.getAttribute('href')==='#'+id;a.classList.toggle('on',on);if(on)a.setAttribute('aria-current','true');else a.removeAttribute('aria-current')})};
  var lock=0;var spy=function(){if(Date.now()<lock)return;var hh=(top?top.offsetHeight:0)+40,cur=SECTIONS[0][0];
    SECTIONS.forEach(function(x){if(document.getElementById('sx-'+x[0]).getBoundingClientRect().top<=hh)cur=x[0]});
    if(innerHeight+scrollY>=document.documentElement.scrollHeight-4)cur=SECTIONS[SECTIONS.length-1][0];mark('sx-'+cur)};
  var tk=0;addEventListener('scroll',function(){if(!tk){tk=1;requestAnimationFrame(function(){tk=0;spy()})}},{passive:true});
  navs.forEach(function(a){a.addEventListener('click',function(){mark(a.getAttribute('href').slice(1));lock=Date.now()+1600})});spy()}
// libmap card measures its width when drawn: redraw once it sits in its final place
try{window.dispatchEvent(new Event('resize'))}catch(e){}
document.documentElement.classList.add('shell')})();
