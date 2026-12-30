"""
demo_js.py — the browser side of DANTE's self-running demo (docs/DEMO.md). Inserted into the dashboard and
into every role window by dante/webform.py.
demo_js.py — браузерна частина самостійного демо Данте (docs/DEMO.md). Вставляється у веб-панель і в кожне
вікно ролі з dante/webform.py.

EN: FETCH_JS wraps fetch() (as before: adds the page token). On a page opened with ``?demo=1`` it first starts a
    demo session (POST /api/demo/start) and then sends every request with ``X-Dante-Demo``, so the server
    answers from the temporary sandbox (dante/demo.py) and never from the real handlers. A page without
    ``?demo=1`` forgets any old demo session, so the normal dashboard always shows real data.
    DEMO_JS is the runner: it walks the steps on the REAL page — highlights the element, types into the real
    field, clicks the real button (same onclick handler a person triggers) and checks the visible result.
UA: FETCH_JS обгортає fetch() (як і раніше: додає токен сторінки). На сторінці з ``?demo=1`` спершу починає
    демо-сесію (POST /api/demo/start), а далі шле кожен запит із ``X-Dante-Demo``, тож сервер відповідає з
    тимчасової пісочниці (dante/demo.py) і ніколи — справжніми обробниками. Сторінка без ``?demo=1``
    забуває стару демо-сесію, тож звичайна панель завжди показує справжні дані.
    DEMO_JS — виконавець: проходить кроки на СПРАВЖНІЙ сторінці — підсвічує елемент, друкує у справжнє поле,
    натискає справжню кнопку (той самий обробник onclick, що й людина) і перевіряє видимий результат.

Hooks for tests (jsdom) / гачки для тестів: window.DANTE_DEMO_FAST (no pauses), window.DANTE_DEMO_MANUAL (no
auto-run), window.DANTE_DEMO_NAV(url) (instead of a real page change). Query: &fast=1, &manual=1.
"""

FETCH_JS = r"""(()=>{const tk=document.querySelector('meta[name="dante-token"]').content;const f0=window.fetch.bind(window);
const ss=window.sessionStorage,demoOn=new URLSearchParams(location.search).get('demo')==='1',K='dante-demo-';
const hdr=sid=>({'X-Dante-Token':tk,'X-Dante-Demo':sid,'Content-Type':'application/json'});
let ready=Promise.resolve('');
if(!demoOn){const old=ss.getItem(K+'sid');if(old){['sid','step','paused','log','done'].forEach(k=>ss.removeItem(K+k));
 f0('/api/demo/cleanup',{method:'POST',headers:hdr(old),body:'{}'}).catch(()=>{});}}
else if(!ss.getItem(K+'sid')){ready=f0('/api/demo/start',{method:'POST',headers:{'X-Dante-Token':tk,'Content-Type':'application/json'},body:'{}'})
 .then(r=>{if(!r.ok)throw new Error('демо не почалось: '+r.status);return r.json();})
 .then(j=>{ss.setItem(K+'sid',j.sid);ss.setItem(K+'step','0');ss.setItem(K+'log','[]');ss.removeItem(K+'done');return j.sid;});}
window.__demo={on:demoOn,ready:ready,f0:f0,hdr:hdr};
window.fetch=(u,o={})=>ready.then(()=>{const sid=ss.getItem(K+'sid');if(demoOn&&!sid)throw new Error('демо завершено');
 o=Object.assign({},o);o.headers=Object.assign({},o.headers||{},{'X-Dante-Token':tk},demoOn?{'X-Dante-Demo':sid}:{});return f0(u,o);});})();"""

DEMO_JS = r"""/* ---- DANTE demo runner (docs/DEMO.md) / виконавець демо ---- */
const DEMO_TASK='Зроби функцію suma(список), яка рахує суму чисел, і тест до неї';
function demoStart(){const ss=sessionStorage,sid=ss.getItem('dante-demo-sid');
 if(sid){window.__demo.f0('/api/demo/cleanup',{method:'POST',headers:window.__demo.hdr(sid),body:'{}'}).catch(()=>{});}
 ['sid','step','paused','log','done'].forEach(k=>ss.removeItem('dante-demo-'+k));
 const fast=window.DANTE_DEMO_FAST||new URLSearchParams(location.search).get('fast')==='1';
 (window.DANTE_DEMO_NAV||(u=>{location.href=u;}))('/?demo=1'+(fast?'&fast=1':''));}
(()=>{const D=window.__demo;if(!D||!D.on)return;
const ss=sessionStorage,K='dante-demo-',q=new URLSearchParams(location.search),$=s=>document.querySelector(s);
const PG=document.body.getAttribute('data-page')||'main',ROLE=document.body.getAttribute('data-role')||'';
const HERE=PG==='role'?'role:'+ROLE:'main';
const fast=!!window.DANTE_DEMO_FAST||q.get('fast')==='1',manual=!!window.DANTE_DEMO_MANUAL||q.get('manual')==='1';
const go=u=>(window.DANTE_DEMO_NAV||(x=>{location.href=x;}))(u);
const sleep=ms=>new Promise(r=>setTimeout(r,fast?0:ms));
let st={};
const msgs=sel=>[...document.querySelectorAll(sel+' .msg')].map(m=>m.textContent);
const mark=sel=>{st[sel]=msgs(sel).length;};const newMsg=(sel,re)=>msgs(sel).slice(st[sel]||0).some(t=>re.test(t));
async function until(cond,ms){const t0=Date.now();while(!cond()){if(Date.now()-t0>(ms||20000))throw new Error('не дочекався результату');
 await new Promise(r=>setTimeout(r,fast?15:120));}}
async function typeInto(el,text){hl(el);el.focus&&el.focus();if(fast){el.value=text;return;}el.value='';
 for(const ch of text){el.value+=ch;await new Promise(r=>setTimeout(r,28));}}
async function press(el,cond){hl(el);await sleep(500);el.click();await until(cond);}
const S=[
 {p:'main',el:'#bar',t:'Це головна панель Данте — «пульт». Зараз увімкнено демо: усе відбувається в тимчасовій пісочниці, справжні теки, ключі й моделі ШІ не чіпаються.',
  run:async()=>{await refresh();},ok:()=>/демо/.test($('#bar').textContent)},
 {p:'main',el:'#in',t:'Пишу завдання в поле розмови з Данте — як це зробила б людина.',
  run:async()=>{await typeInto($('#in'),DEMO_TASK);},ok:()=>$('#in').value===DEMO_TASK},
 {p:'main',el:'#btn-send',t:'Натискаю «Надіслати»: Керманич читає завдання, складає план і призначає ролі (відповідь підставна, без ШІ).',
  run:async()=>{mark('#chat');await press($('#btn-send'),()=>newMsg('#chat',/Залізниця/));},ok:()=>newMsg('#chat',/Залізниця[\s\S]*Чумак/)},
 {p:'main',el:'#btn-railway',t:'Віддаю завдання на виконання: кнопка «🚂 Залізниці» ставить його в чергу.',
  run:async()=>{await typeInto($('#in'),DEMO_TASK);mark('#chat');await press($('#btn-railway'),()=>newMsg('#chat',/черг/));await refresh();},
  ok:()=>/у черзі: 1/.test($('#bar').textContent)},
 {p:'main',el:'#projects',t:'Залізниця бере задачу з черги (у житті — сама, фоном): пише код і тест у пісочниці й справді запускає тест.',
  run:async()=>{const r=await fetch('/api/demo/engine',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});st.engine=await r.json();
   await projects();await refresh();},ok:()=>/demo-suma/.test($('#projects').textContent)&&/готово/.test($('#projects').textContent)},
 {p:'main',el:'#railway',t:'Звіт рейсу Залізниці: тести пройдено, видно справжній вивід запуску.',
  run:async()=>{await refresh();},ok:()=>/пройдено/.test($('#railway').textContent)&&/OK/.test($('#railway').textContent)},
 {p:'main',el:'#drop',t:'Кидаю файл у поле «📎»: Данте зберігає його (тут — у пісочниці) і показує перші рядки.',
  run:async()=>{const f=new File(['Нотатки до задачі suma:\n- порожній список дає 0\n- не число — помилка\n'],'demo-notatky.txt',{type:'text/plain'});
   hl($('#drop'));await sleep(500);mark('#chat');$('#drop').ondrop({preventDefault(){},dataTransfer:{files:[f]}});await until(()=>newMsg('#chat',/Перші рядки/));},
  ok:()=>newMsg('#chat',/Перші рядки[\s\S]*порожній список/)},
 {p:'main',el:'a[href="/role/chumak"]',t:'Відкриваю вікно ролі «Чумак»: у кожної ролі своє вікно з розмовою і звітом.',
  run:async()=>{await sleep(300);},ok:()=>!!$('a[href="/role/chumak"]')},
 {p:'role:chumak',el:'#btn-rsend',t:'Питаю Чумака, де стане в пригоді результат.',
  run:async()=>{await typeInto($('#rin'),'Де стане в пригоді наш приклад suma?');mark('#rchat');await press($('#btn-rsend'),()=>newMsg('#rchat',/demo-suma/));},
  ok:()=>newMsg('#rchat',/demo-suma/)},
 {p:'role:chumak',el:'#btn-rrun',t:'Вписую проєкт і натискаю «Зібрати звіт» — Чумак готує звіт.',
  run:async()=>{await typeInto($('#rproj'),'demo-suma');await typeInto($('#rabout'),'функція суми для навчального прикладу');
   await press($('#btn-rrun'),()=>/звіт/.test($('#rstate').textContent));await rrep();},ok:()=>/demo-suma/.test($('#rrep').textContent)&&/пройдено/.test($('#rrep').textContent)},
 {p:'main',el:'#chumak',t:'Повертаюсь на панель: звіт Чумака видно й у його картці.',
  run:async()=>{await refresh();},ok:()=>/demo-suma/.test($('#chumak').textContent)},
 {p:'main',el:'#demo-panel',t:'Прибираю за собою: видаляю тимчасову пісочницю — код, чергу, файл, звіти й розмови демо.',
  run:async()=>{const r=await fetch('/api/demo/cleanup',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});st.clean=await r.json();},
  ok:()=>!!(st.clean&&st.clean.removed===true)},
];
let idx=Math.max(0,Math.min(S.length,+(ss.getItem(K+'step')||0))),paused=manual||ss.getItem(K+'paused')==='1',busy=false,timer=null;
const log=()=>{try{return JSON.parse(ss.getItem(K+'log')||'[]');}catch(e){return [];}};
const save=()=>{ss.setItem(K+'step',String(idx));ss.setItem(K+'paused',paused?'1':'0');};
const urlOf=s=>(s.p==='main'?'/':'/role/'+s.p.slice(5))+'?demo=1'+(fast?'&fast=1':'');
function hl(el){document.querySelectorAll('.demo-hl').forEach(x=>x.classList.remove('demo-hl'));
 if(typeof el==='string')el=$(el);if(el){el.classList.add('demo-hl');try{el.scrollIntoView({behavior:fast?'auto':'smooth',block:'center'});}catch(e){}}}
document.body.classList.add('demo-on');const sb=$('#demo-start');if(sb)sb.disabled=true;
const P=document.createElement('div');P.id='demo-panel';P.setAttribute('role','region');P.setAttribute('aria-label','Демо');
P.innerHTML='<div id="demo-cap">🎬 Демо готується…</div><div id="demo-res"></div><div class="row">'+
 '<button id="demo-back" title="Повторити попередній крок">⏮ Крок назад</button><button id="demo-pause">⏸ Пауза</button>'+
 '<button id="demo-next" title="Наступний крок">⏭ Далі</button><button id="demo-exit">✖ Вийти з демо</button></div>';
document.body.appendChild(P);
const cap=$('#demo-cap'),res=$('#demo-res'),bP=$('#demo-pause');
const esc2=t=>String(t).replace(/&/g,'&amp;').replace(/</g,'&lt;');
function showRes(){const L=log(),okN=L.filter(x=>x&&x.ok).length;res.textContent='Перевірено кроків: '+okN+' з '+S.length+(L.some(x=>x&&!x.ok)?' · є помилки ✗':'');}
function paint(){bP.textContent=paused?'▶ Продовжити':'⏸ Пауза';}
function say(i,s,mark){cap.innerHTML='<b>Крок '+(i+1)+' з '+S.length+':</b> '+esc2(s.t)+(mark?' '+mark:'');}
const API={steps:S.map((s,i)=>({n:i+1,page:s.p,title:s.t})),get idx(){return idx;},get paused(){return paused;},get busy(){return busy;},log,done:false};
window.DANTE_DEMO=API;
async function runStep(){if(busy)return;clearTimeout(timer);
 if(idx>=S.length)return finish();const s=S[idx];
 if(s.p!==HERE){save();go(urlOf(s));return;}
 busy=true;save();say(idx,s,'⏳');hl(s.el);await sleep(700);let ok=false,err='';
 try{await s.run();ok=!!s.ok();}catch(e){err=String(e&&e.message||e);}
 const L=log();L[idx]={n:idx+1,title:s.t,ok:ok,err:err};ss.setItem(K+'log',JSON.stringify(L));
 say(idx,s,ok?'✅':'❌ '+esc2(err||'результат не той'));showRes();busy=false;
 if(idx===S.length-1&&ok){idx++;save();return finish();}
 if(!paused)timer=setTimeout(advance,fast?0:3200);}
function advance(){if(busy)return;clearTimeout(timer);idx=Math.min(S.length,idx+1);save();runStep();}
function back(){if(busy)return;clearTimeout(timer);idx=Math.max(0,idx-1);save();runStep();}
function finish(){const L=log(),okN=L.filter(x=>x&&x.ok).length;API.done=true;ss.setItem(K+'done',okN===S.length?'ok':'fail');
 ss.removeItem(K+'sid');hl(null);
 cap.innerHTML='<b>Демо завершено.</b> Успішних кроків: '+okN+' з '+S.length+'. Пісочницю прибрано; справжня панель повернеться сама (або натисни «Вийти з демо»).';
 showRes();if(!fast&&!manual)timer=setTimeout(exit,9000);}
async function exit(){clearTimeout(timer);paused=true;const sid=ss.getItem(K+'sid');
 if(sid){try{await D.f0('/api/demo/cleanup',{method:'POST',headers:D.hdr(sid),body:'{}'});}catch(e){}}
 ['sid','step','paused','log','done'].forEach(k=>ss.removeItem(K+k));API.exited=true;go('/');}
bP.onclick=()=>{paused=!paused;save();paint();if(!paused&&!busy){if(log()[idx])advance();else runStep();}else clearTimeout(timer);};
$('#demo-next').onclick=()=>{if(!busy){if(log()[idx]||idx>=S.length)advance();else runStep();}};
$('#demo-back').onclick=back;$('#demo-exit').onclick=exit;
API.next=()=>$('#demo-next').onclick();API.back=back;API.exit=exit;
paint();
D.ready.then(()=>{if(idx>=S.length)return finish();say(idx,S[idx],paused?'(пауза — натисни «⏭ Далі» або «▶ Продовжити»)':'');showRes();if(!paused)runStep();})
 .catch(e=>{cap.textContent='Демо не почалось: '+(e&&e.message||e)+'. Натисни «Вийти з демо».';});
})();"""
