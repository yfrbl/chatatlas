"""Presentation and keyboard interactions for archive views."""

CSS = """
.tools,.thread-search,.info,.local-query,.record,.numbers>div,.history{border:1px solid var(--sel);border-radius:16px;padding:14px 16px;margin:12px 0}
.tools,.thread-search{display:flex;align-items:center;gap:12px}
.tools{flex-wrap:wrap;font-size:14px}
.tools input:not([type=hidden],[type=checkbox]),.thread-search input[type=search]{flex:1;min-width:80px}
.tools select{max-width:100%}.tools select,.pill,.tools button,.tools a{font:500 14px system-ui;background:var(--bubble);border:none;border-radius:20px;padding:8px 13px;color:var(--fg);display:inline-block}
.tree summary:before{content:"› ";color:var(--muted)}.tree details[open]>summary:before{content:"⌄ "}.tree details,.tree div{padding:9px 14px;border-left:1px solid var(--sel)}.tree summary{font-weight:550}.tree b{margin-right:12px}.tree a{margin:6px 0}.tools input[type=checkbox]{width:auto}.tools label{display:flex;gap:7px;align-items:center}
.pill:hover,.tools a:hover,.record:hover,.tools button:hover,.resize:hover,.resize:focus-visible{background:var(--hover)}
.tools .chosen,.tools button{background:var(--fg);color:var(--bg)}
.tools button:hover{color:var(--fg)}
.info summary{font-weight:550}.info summary:after{content:'＋';float:right}.info[open] summary:after{content:'−'}
dl{display:grid;grid-template-columns:minmax(100px,32%) 1fr;gap:12px}
dd{margin:0;min-width:0}dt{color:var(--muted)}
.record,.numbers>div{display:grid;gap:5px}.record strong{font-size:15px}
.local-query{width:100%}.embedded{width:100%;height:65vh;border:0;margin-top:16px}audio.embedded{height:60px}
.crumb a{text-decoration:underline}.crumb{margin:16px 0}
.numbers{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}.numbers strong{font-size:clamp(18px,3vw,30px);letter-spacing:-.7px}
.bar{display:grid;grid-template-columns:minmax(120px,38%) 1fr 60px 48px;align-items:center;gap:8px;padding:7px 0;border-bottom:1px solid var(--line)}
.bar b,.bar small{text-align:right;font-variant-numeric:tabular-nums}
meter{width:100%;min-width:0;accent-color:#159b76}.history meter{width:65%}
meter::-webkit-meter-optimum-value{background:#159b76}
.heat{display:grid;grid-auto-flow:column;grid-template-rows:repeat(7,1fr);gap:3px}
.heat i{background:light-dark(#02805a,#48e0ad);aspect-ratio:1;border-radius:2px}
.resize{position:absolute;top:0;right:-3px;height:100%;width:7px;touch-action:none;cursor:col-resize}
.thread-search{position:sticky;top:58px;background:var(--bg);z-index:1;margin-bottom:24px;padding:8px 14px}
.thread-search a{font-size:20px}.thread-search small{white-space:nowrap}
#match{scroll-margin-top:135px}#match .message{outline:2px solid #269c823b;outline-offset:6px;border-radius:12px}
mark{background:#ffdf81;color:#171717;border-radius:3px}
@media(min-width:761px){:root{--width:min(var(--panel,260px),45vw)}}
@media(max-width:760px){.resize{display:none}.bar{grid-template-columns:35% 1fr 44px 42px;gap:4px;font-size:12px}.numbers>div{padding:10px}.numbers{gap:4px}.heat{gap:1px}.numbers small{font-size:11px}}
"""
JS = r"""
const grip=document.querySelector('.resize');
function resizePanel(px){
 const width=Math.max(210,Math.min(520,px));
 document.documentElement.style.setProperty('--panel',width+'px');
 grip.setAttribute('aria-valuenow',width);
 localStorage.panelWidth=width;
}
resizePanel(Number(localStorage.panelWidth)||260);
grip.onpointerdown=e=>{grip.setPointerCapture(e.pointerId);e.preventDefault()};
grip.onpointermove=e=>{if(grip.hasPointerCapture(e.pointerId))resizePanel(e.clientX)};
grip.ondblclick=()=>resizePanel(260);
grip.onkeydown=e=>{
 if(['ArrowRight','ArrowLeft','Home'].includes(e.key)){
  e.preventDefault();
  resizePanel(e.key==='Home'?260:Number(localStorage.panelWidth)+(e.key==='ArrowRight'?12:-12));
 }
};
const localQuery=document.querySelector('.local-query');
if(localQuery)localQuery.oninput=()=>{
 for(const a of document.querySelectorAll('.record'))a.hidden=!a.textContent.toLowerCase().includes(localQuery.value.toLowerCase());
};
const matchArticle=document.querySelector('#match');
if(matchArticle){
 const query=document.querySelector('.thread-search input[name=find]').value;
 const walker=document.createTreeWalker(matchArticle.querySelector('.message'),NodeFilter.SHOW_TEXT);
 const nodes=[];
 while(walker.nextNode())nodes.push(walker.currentNode);
 const pattern=new RegExp(query.replace(/[.*+?^{}$()|[\]\\]/g,'\\$&'),'giu');
 for(const node of nodes){
  if(node.parentElement.closest('button,.model,math'))continue;
  const txt=node.data,frag=document.createDocumentFragment();
  let start=0;
  for(const hit of txt.matchAll(pattern)){
   const mark=document.createElement('mark');
   mark.textContent=hit[0];
   frag.append(txt.slice(start,hit.index),mark);
   start=hit.index+hit[0].length;
  }
  if(start){frag.append(txt.slice(start));node.replaceWith(frag)}
 }
 const first=matchArticle.querySelector('mark');
 if(first?.closest('details'))first.closest('details').open=true;
 (first||matchArticle).scrollIntoView({block:'center'});
}
"""
