/* Palette picker: Original (each Mac's own colours) · Apex Cobalt (light) · Apex Cobalt Night.
   The choice is remembered per device (localStorage rh_theme); a tiny script in <head> applies it before the page paints. */
(function(){
var SHORT={'':'Original','apex':'Cobalt','apex-night':'Night'};
var P=[['','Original','this Mac\u2019s own colours',['var(--teal)','var(--violet)','var(--sand)']],
       ['apex','Apex Cobalt','light, cobalt and green',['#002F6C','#00A86B','#FFBF00']],
       ['apex-night','Apex Cobalt Night','dark, cobalt and green',['#0A1020','#5B8CFF','#2FD39A']]];
var root=document.documentElement,cur=root.dataset.theme||'';
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function group(cls){var d=document.createElement('div');d.className='palb '+cls;d.setAttribute('role','group');d.setAttribute('aria-label','Colour palette');
 d.innerHTML=P.map(function(p){return'<button type="button" data-pal="'+p[0]+'" title="'+esc(p[1]+': '+p[2])+'"><span class="sw">'+p[3].map(function(c){return'<i style="background:'+c+'"></i>'}).join('')+'</span><span class="pn">'+esc(p[1])+'</span><span class="ps">'+esc(SHORT[p[0]])+'</span></button>'}).join('');return d}
var side=document.createElement('div');side.className='pal';side.innerHTML='<h4>Palette</h4>';side.appendChild(group('pals'));
var aside=document.querySelector('aside'),later=aside&&aside.querySelector('.sxnav');if(aside){if(later&&later.nextSibling)aside.insertBefore(side,later.nextSibling);else aside.appendChild(side)}
var h4=aside&&aside.querySelector('h4');if(h4)side.querySelector('h4').className=h4.className;
var top=document.querySelector('.sxtop');if(top)top.appendChild(group('palm'));
function mark(){[].forEach.call(document.querySelectorAll('[data-pal]'),function(b){b.setAttribute('aria-pressed',b.dataset.pal===cur)})}
function set(t){cur=t;if(t)root.dataset.theme=t;else delete root.dataset.theme;try{if(t)localStorage.setItem('rh_theme',t);else localStorage.removeItem('rh_theme')}catch(e){}
 mark();document.dispatchEvent(new CustomEvent('rh-theme',{detail:t}))}
document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('[data-pal]');if(b)set(b.dataset.pal)});
mark()})();
