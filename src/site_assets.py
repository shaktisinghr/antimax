"""Inline stylesheet and script for the static site (no external requests, no build step)."""

CSS = r"""
:root{--bg:#f6f7fb;--bg2:#eef0f7;--card:rgba(255,255,255,.82);--line:rgba(15,23,42,.09);--text:#0f172a;
--muted:#5b6478;--accent:#6d5dfc;--accent2:#00b3a4;--warn:#d97706;--bad:#dc2626;--good:#059669;
--shadow:0 1px 2px rgba(15,23,42,.05),0 8px 24px rgba(15,23,42,.06);--radius:16px;
--font:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
[data-theme=dark]{--bg:#0b0d17;--bg2:#121527;--card:rgba(23,27,48,.78);--line:rgba(148,163,184,.14);
--text:#e7e9f3;--muted:#98a1b8;--accent:#8b7dff;--accent2:#2dd4bf;--shadow:0 1px 2px rgba(0,0,0,.3),0 10px 30px rgba(0,0,0,.35)}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#0b0d17;--bg2:#121527;--card:rgba(23,27,48,.78);
--line:rgba(148,163,184,.14);--text:#e7e9f3;--muted:#98a1b8;--accent:#8b7dff;--accent2:#2dd4bf;
--shadow:0 1px 2px rgba(0,0,0,.3),0 10px 30px rgba(0,0,0,.35)}}
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:72px}
body{margin:0;font-family:var(--font);color:var(--text);background:var(--bg);line-height:1.55;
-webkit-font-smoothing:antialiased;transition:background .3s,color .3s;overflow-x:clip}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
.wrap{max-width:1200px;margin:0 auto;padding:0 20px}
.topbar{position:sticky;top:0;z-index:20;backdrop-filter:saturate(180%) blur(14px);
background:color-mix(in srgb,var(--bg) 72%,transparent);border-bottom:1px solid var(--line)}
.topbar .wrap{display:flex;align-items:center;gap:16px;height:60px}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;color:var(--text);letter-spacing:-.01em}
.brand:hover{text-decoration:none}.logo{width:28px;height:28px;border-radius:8px;
background:conic-gradient(from 200deg,var(--accent),var(--accent2),var(--accent));box-shadow:0 4px 14px rgba(109,93,252,.4)}
.nav{display:flex;gap:4px;margin-left:auto;overflow-x:auto;scrollbar-width:none}
.nav a{color:var(--muted);padding:6px 12px;border-radius:999px;font-size:.9rem;white-space:nowrap}
.nav a:hover{color:var(--text);background:var(--bg2);text-decoration:none}
.iconbtn{border:1px solid var(--line);background:var(--card);color:var(--text);width:38px;height:38px;
border-radius:10px;cursor:pointer;display:grid;place-items:center;flex:none}
.iconbtn svg{width:18px;height:18px}
.hero{position:relative;overflow:hidden;padding:64px 0 40px;isolation:isolate}
.blob{position:absolute;border-radius:50%;filter:blur(70px);opacity:.45;z-index:-1;animation:float 18s ease-in-out infinite}
.blob.b1{width:420px;height:420px;background:var(--accent);top:-160px;left:-80px}
.blob.b2{width:360px;height:360px;background:var(--accent2);top:-60px;right:-100px;animation-delay:-6s}
.blob.b3{width:300px;height:300px;background:#f472b6;bottom:-200px;left:40%;opacity:.25;animation-delay:-12s}
@keyframes float{0%,100%{transform:translate(0,0) scale(1)}33%{transform:translate(30px,-20px) scale(1.06)}66%{transform:translate(-20px,20px) scale(.96)}}
.eyebrow{display:inline-flex;gap:8px;align-items:center;font-size:.8rem;color:var(--muted);
border:1px solid var(--line);background:var(--card);padding:4px 12px;border-radius:999px}
.dot{width:8px;height:8px;border-radius:50%;background:var(--good);box-shadow:0 0 0 0 rgba(5,150,105,.6);animation:pulse 2s infinite}
@keyframes pulse{70%{box-shadow:0 0 0 8px rgba(5,150,105,0)}100%{box-shadow:0 0 0 0 rgba(5,150,105,0)}}
h1{font-size:clamp(2rem,5vw,3.4rem);line-height:1.08;letter-spacing:-.03em;margin:18px 0 12px}
.grad{background:linear-gradient(90deg,var(--accent),var(--accent2));-webkit-background-clip:text;background-clip:text;color:transparent}
.lede{font-size:1.1rem;color:var(--muted);max-width:52rem;margin:0}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:14px;margin-top:32px}
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow);backdrop-filter:blur(10px)}
.kpi{padding:18px 20px}.kpi b{display:block;font-size:1.9rem;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.kpi span{color:var(--muted);font-size:.85rem}
.kpi b .count-anim{color:inherit;font-size:inherit}
.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
section{padding:36px 0}h2{font-size:1.6rem;letter-spacing:-.02em;margin:0 0 6px}
.sub{color:var(--muted);margin:0 0 20px}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:24px;padding:6px;border-radius:14px;background:var(--bg2);width:fit-content;max-width:100%}
.tab{border:0;background:transparent;color:var(--muted);font:inherit;font-weight:600;padding:9px 16px;border-radius:10px;cursor:pointer;transition:all .2s}
.tab:hover{color:var(--text)}.tab[aria-selected=true]{background:var(--card);color:var(--text);box-shadow:var(--shadow)}
.tab i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:8px;background:var(--c)}
.board{margin-bottom:48px}.js .board[hidden]{display:none}
.subtabs{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 18px}
.stab{border:1px solid var(--line);background:var(--card);color:var(--muted);font:inherit;font-size:.88rem;font-weight:600;
padding:6px 14px;border-radius:999px;cursor:pointer;transition:all .2s}
.stab:hover{color:var(--text);border-color:var(--c)}.stab[aria-selected=true]{background:var(--c);border-color:var(--c);color:#fff}
.js .subpanel[hidden]{display:none}section.subpanel{padding:0}.subdesc{margin:0 0 14px}
.notice{padding:16px 20px;margin-bottom:14px;border-left:4px solid var(--c)}
.board-head{display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px;align-items:end;margin-bottom:18px}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{display:inline-flex;align-items:center;gap:6px;font-size:.78rem;padding:3px 10px;border-radius:999px;
border:1px solid var(--line);background:var(--bg2);color:var(--muted);white-space:nowrap}
.chip.src{font-weight:600}.chip.miss{color:var(--bad);border-color:color-mix(in srgb,var(--bad) 30%,transparent)}
.podium{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-bottom:14px}
.pod{padding:18px 44px 18px 18px;display:flex;align-items:center;gap:16px;position:relative;overflow:hidden;transition:transform .25s,box-shadow .25s}
.pod:hover{transform:translateY(-3px)}
.pod .medal{position:absolute;top:10px;right:14px;font-size:1.6rem;opacity:.9}
.pod .name{font-weight:700;word-break:break-word;line-height:1.3}.pod small{color:var(--muted)}
.ring{width:72px;height:72px;flex:none}.ring circle{fill:none;stroke-width:8}
.ring .track{stroke:var(--bg2)}.ring .val{stroke:var(--c);stroke-linecap:round;transform:rotate(-90deg);transform-origin:50% 50%;
transition:stroke-dashoffset 1.4s cubic-bezier(.2,.8,.2,1)}
.ring text{font:700 17px var(--font);fill:var(--text);text-anchor:middle;dominant-baseline:central}
.js .reveal:not(.in) .ring .val{stroke-dashoffset:264!important}
.grid2{display:grid;grid-template-columns:1.4fr 1fr;gap:14px;margin-bottom:14px}
figure{margin:0;padding:18px 20px}figcaption{font-weight:700;margin-bottom:12px;display:flex;justify-content:space-between;gap:8px}
figcaption span{color:var(--muted);font-weight:400;font-size:.85rem}
.bars{display:grid;gap:7px}.bar{display:grid;grid-template-columns:minmax(0,38%) 1fr 48px;gap:10px;align-items:center;font-size:.85rem}
.bar .l{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--muted)}
.bar .t{height:12px;border-radius:999px;background:var(--bg2);overflow:hidden}
.bar .t i{display:block;height:100%;width:var(--w);border-radius:inherit;background:linear-gradient(90deg,var(--c),color-mix(in srgb,var(--c) 55%,var(--accent2)));
transition:width 1.1s cubic-bezier(.2,.8,.2,1);transition-delay:calc(var(--i) * 60ms)}
.js .reveal:not(.in) .bar .t i{width:0}
.bar b{text-align:right;font-variant-numeric:tabular-nums}
.hist{display:flex;align-items:flex-end;gap:5px;height:150px;padding-top:6px}
.hist span{flex:1;height:100%;display:flex;align-items:flex-end;cursor:default}
.hist i{display:block;width:100%;height:max(var(--h),2px);border-radius:6px 6px 2px 2px;
background:linear-gradient(180deg,var(--c),color-mix(in srgb,var(--c) 45%,transparent));opacity:.9;
transition:height .9s cubic-bezier(.2,.8,.2,1),opacity .2s;transition-delay:calc(var(--i) * 50ms)}
.hist span:hover i{opacity:1}.js .reveal:not(.in) .hist i{height:2px}
.axis{display:flex;justify-content:space-between;font-size:.72rem;color:var(--muted);margin-top:6px}
.nowrap{white-space:nowrap}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:12px;text-align:center}
.stats div{background:var(--bg2);border-radius:10px;padding:8px}.stats b{display:block;font-size:1.1rem}.stats span{font-size:.75rem;color:var(--muted)}
.table-card{padding:0;overflow:hidden}
.toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;padding:14px 16px;border-bottom:1px solid var(--line)}
.search{flex:1;min-width:200px;position:relative}.search input{width:100%;font:inherit;color:var(--text);background:var(--bg2);
border:1px solid transparent;border-radius:10px;padding:9px 12px 9px 36px;outline:none;transition:border .2s}
.search input:focus{border-color:var(--accent)}.search svg{position:absolute;left:11px;top:50%;width:16px;height:16px;transform:translateY(-50%);color:var(--muted)}
.count{color:var(--muted);font-size:.85rem}
.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:.9rem}
th,td{padding:10px 14px;text-align:left;border-bottom:1px solid var(--line);vertical-align:middle}
th{font-size:.75rem;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);font-weight:600;background:var(--bg2);position:sticky;top:0}
th button{all:unset;cursor:pointer;display:inline-flex;gap:4px;align-items:center}th button:after{content:"\2195" / "";opacity:.35}
th[aria-sort=ascending] button:after{content:"\2191" / "";opacity:1}th[aria-sort=descending] button:after{content:"\2193" / "";opacity:1}
tbody tr{transition:background .15s}tbody tr:hover{background:color-mix(in srgb,var(--accent) 6%,transparent)}
tr.low{opacity:.6}td.rank{font-weight:700;font-variant-numeric:tabular-nums;width:3rem}
td.model{font-weight:600;word-break:break-word;min-width:12rem}
.score{display:flex;align-items:center;gap:10px;min-width:9rem}.score b{font-variant-numeric:tabular-nums;width:3.2rem}
.score .t{flex:1;height:6px;border-radius:999px;background:var(--bg2);overflow:hidden}.score .t i{display:block;height:100%;width:var(--w);background:var(--c);border-radius:inherit}
.num{font-variant-numeric:tabular-nums}.ev{display:flex;flex-wrap:wrap;gap:4px}
.more{display:block;margin:0 auto;border:1px solid var(--line);background:var(--card);color:var(--text);font:inherit;font-weight:600;
padding:9px 18px;border-radius:10px;cursor:pointer;margin:14px auto}.more:hover{border-color:var(--accent)}
.badge{font-size:.7rem;padding:2px 8px;border-radius:999px;background:color-mix(in srgb,var(--warn) 15%,transparent);color:var(--warn);font-weight:600}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:14px}
.src-card{padding:18px 20px}.src-card h3{margin:0 0 4px;font-size:1.05rem;display:flex;align-items:center;gap:8px}
.src-card p{margin:4px 0;color:var(--muted);font-size:.88rem}.src-card code{font-family:var(--mono);font-size:.8rem}
.status{width:10px;height:10px;border-radius:50%;background:var(--good)}.status.bad{background:var(--bad)}
.trend{width:100%;height:auto}.trend .grid line{stroke:var(--line)}.trend text{font:11px var(--font);fill:var(--muted)}
.trend path{fill:none;stroke-width:2.5;stroke-linecap:round;stroke-linejoin:round}
.trend .brk{stroke:var(--warn);stroke-dasharray:4 4}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:.85rem;color:var(--muted);margin-top:8px}
.legend i{display:inline-block;width:12px;height:3px;border-radius:2px;background:var(--c);margin-right:6px;vertical-align:middle}
details{border:1px solid var(--line);border-radius:12px;padding:12px 16px;background:var(--card);margin-bottom:10px}
summary{cursor:pointer;font-weight:600}details p{color:var(--muted);margin:8px 0 0;font-size:.9rem}
.method p{max-width:60rem}.note{border-left:3px solid var(--accent);padding:8px 14px;background:var(--bg2);border-radius:0 10px 10px 0}
footer{border-top:1px solid var(--line);padding:28px 0 40px;color:var(--muted);font-size:.85rem;overflow-wrap:anywhere}
footer code{font-family:var(--mono);font-size:.78rem}
.reveal{transition:opacity .7s ease,transform .7s cubic-bezier(.2,.8,.2,1)}
.js .reveal:not(.in){opacity:0;transform:translateY(18px)}
@media (max-width:900px){.grid2{grid-template-columns:1fr}.podium{grid-template-columns:1fr}}
@media (max-width:640px){.nav{display:none}.brand{margin-right:auto}.hero{padding:40px 0 24px}th,td{padding:8px 10px}
td.ev-col,th.ev-col{display:none}.kpi b{font-size:1.5rem}}
@media (prefers-reduced-motion:reduce){*,*:before,*:after{animation:none!important;transition:none!important}
.js .reveal:not(.in){opacity:1;transform:none}html{scroll-behavior:auto}}
"""

JS = r"""
(function(){
var root=document.documentElement;root.classList.add('js');
var stored=null;try{stored=localStorage.getItem('theme')}catch(e){}
if(stored)root.setAttribute('data-theme',stored);
var tbtn=document.getElementById('theme');
function current(){var t=root.getAttribute('data-theme');if(t)return t;
return matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'}
if(tbtn)tbtn.addEventListener('click',function(){var n=current()==='dark'?'light':'dark';
root.setAttribute('data-theme',n);try{localStorage.setItem('theme',n)}catch(e){}});
var io='IntersectionObserver'in window?new IntersectionObserver(function(es){es.forEach(function(e){
if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target)}})},{threshold:.12}):null;
document.querySelectorAll('.reveal').forEach(function(el){io?io.observe(el):el.classList.add('in')});
document.querySelectorAll('[data-count]').forEach(function(el){var end=+el.getAttribute('data-count'),t0=null,done=false;
if(document.hidden||matchMedia('(prefers-reduced-motion: reduce)').matches)return;
// Keep the true value in the DOM for assistive tech and page snapshots; only a decorative copy counts up.
var real=document.createElement('span'),anim=document.createElement('span');
real.className='sr-only';real.textContent=el.textContent;anim.className='count-anim';anim.setAttribute('aria-hidden','true');
anim.textContent='0';el.textContent='';el.appendChild(real);el.appendChild(anim);
function finish(){if(done)return;done=true;el.textContent=real.textContent}
function step(t){if(done)return;t0=t0||t;var p=Math.min((t-t0)/900,1);
if(p<1){anim.textContent=Math.round(end*(1-Math.pow(1-p,3))).toLocaleString();requestAnimationFrame(step)}else finish()}
// requestAnimationFrame pauses in hidden tabs, so never leave a partial count on screen.
requestAnimationFrame(step);setTimeout(finish,1000);
document.addEventListener('visibilitychange',function(){if(document.hidden)finish()})});
var tabs=[].slice.call(document.querySelectorAll('.tab'));
document.querySelectorAll('.subtabs').forEach(function(bar){var st=[].slice.call(bar.querySelectorAll('.stab'));
function pick(t){st.forEach(function(o){var on=o===t,p=document.getElementById(o.getAttribute('aria-controls'));
o.setAttribute('aria-selected',on);o.tabIndex=on?0:-1;if(p){p.hidden=!on;if(on)p.querySelectorAll('.reveal').forEach(function(r){
r.classList.add('in')})}})}
st.forEach(function(t,i){t.addEventListener('click',function(){pick(t)});t.addEventListener('keydown',function(e){
var d=e.key==='ArrowRight'?1:e.key==='ArrowLeft'?-1:0;if(d){var n=st[(i+d+st.length)%st.length];n.focus();pick(n)}})});
if(st.length)pick(bar.querySelector('[data-default]')||st[0])});
function show(id,push){tabs.forEach(function(t){var on=t.getAttribute('aria-controls')===id;
t.setAttribute('aria-selected',on);t.tabIndex=on?0:-1;var p=document.getElementById(t.getAttribute('aria-controls'));
if(p){p.hidden=!on;if(on)p.querySelectorAll('.reveal').forEach(function(r){r.classList.remove('in');
requestAnimationFrame(function(){requestAnimationFrame(function(){r.classList.add('in')})})})}});
if(push&&history.replaceState)history.replaceState(null,'','#'+id)}
tabs.forEach(function(t,i){t.addEventListener('click',function(){show(t.getAttribute('aria-controls'),true)});
t.addEventListener('keydown',function(e){var d=e.key==='ArrowRight'?1:e.key==='ArrowLeft'?-1:0;
if(d){var n=tabs[(i+d+tabs.length)%tabs.length];n.focus();n.click()}})});
if(tabs.length){var h=location.hash.slice(1);
show(tabs.some(function(t){return t.getAttribute('aria-controls')===h})?h:tabs[0].getAttribute('aria-controls'),false);
addEventListener('hashchange',function(){var id=location.hash.slice(1);
if(tabs.some(function(t){return t.getAttribute('aria-controls')===id})){show(id,false);
document.getElementById(id).scrollIntoView()}})}
document.querySelectorAll('[data-table]').forEach(function(card){
var tbody=card.querySelector('tbody'),rows=[].slice.call(tbody.rows),q=card.querySelector('input'),
cnt=card.querySelector('.count'),btn=card.querySelector('.more'),LIMIT=25,all=false;
function apply(){var term=(q&&q.value||'').trim().toLowerCase(),shown=0,match=0;
rows.forEach(function(r){var ok=!term||r.getAttribute('data-model').indexOf(term)>-1;if(ok)match++;
var vis=ok&&(all||term||match<=LIMIT);r.hidden=!vis;if(vis)shown++});
if(cnt)cnt.textContent=shown+' of '+rows.length+' models';
if(btn){btn.hidden=!!term||rows.length<=LIMIT;btn.textContent=all?'Show top '+LIMIT:'Show all '+rows.length+' models'}}
if(q)q.addEventListener('input',apply);if(btn)btn.addEventListener('click',function(){all=!all;apply()});
card.querySelectorAll('th[data-key]').forEach(function(th){th.querySelector('button').addEventListener('click',function(){
var k=th.getAttribute('data-key'),dir=th.getAttribute('aria-sort')==='descending'?'ascending':'descending';
card.querySelectorAll('th[data-key]').forEach(function(o){o.removeAttribute('aria-sort')});th.setAttribute('aria-sort',dir);
var s=dir==='ascending'?1:-1;rows.sort(function(a,b){var x=a.getAttribute('data-'+k),y=b.getAttribute('data-'+k);
var nx=parseFloat(x),ny=parseFloat(y);return(isNaN(nx)||isNaN(ny)?x.localeCompare(y):nx-ny)*s});
rows.forEach(function(r){tbody.appendChild(r)});apply()})});apply()});
})();
"""
