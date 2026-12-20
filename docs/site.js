'use strict';
const get = selector => document.querySelector(selector);
const menu = get('.menu');
function showMenu(open) {
  get('nav').classList.toggle('open', open);
  menu.setAttribute('aria-expanded', String(open));
}
menu.onclick = () => showMenu(menu.getAttribute('aria-expanded') !== 'true');
document.addEventListener('click', event => {
  if (!menu.contains(event.target)) showMenu(false);
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && menu.getAttribute('aria-expanded') === 'true') {
    showMenu(false);
    menu.focus();
  }
});

const film = get('dialog');
const video = get('video');
get('#watch').onclick = () => {
  film.showModal();
  video.play().catch(() => { /* Native controls remain available. */ });
};
get('#close').onclick = () => film.close();
film.onclick = e => {
  const r = film.getBoundingClientRect();
  if (e.target === film && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) film.close();
};
film.onclose = () => video.pause();

function switchGroup(selector, onChange) {
  const buttons = document.querySelectorAll(selector);
  for (const button of buttons) button.onclick = () => {
    for (const item of buttons) item.setAttribute('aria-pressed',String(item === button));
    onChange(button.dataset);
  };
}
switchGroup('[data-case]', data => {
  for (const article of document.querySelectorAll('.case')) article.hidden = article.id !== data.case;
});
const dots = get('#dots');
for (let i=0; i<100; i++) dots.append(document.createElement('i'));
const primary = get('#rate-note').textContent;
switchGroup('[data-n]', ({n}) => {
  const assessed = n === '78';
  dots.classList.toggle('assessed',assessed);
  get('#fraction').textContent = assessed ? '32 / 78 ≈ 41%' : '32 / 100 = 32%';
  get('#rate-note').textContent = assessed ?
    'The secondary analysis includes only the 78 students assessed. The same 32 responders now account for about 41%.' : primary;
});

// Student t density with 50 degrees of freedom, rescaled to fit the plot.
function curve(a,b) {
  const points=[];
  for(let i=a;i<=b;i++) {
    const x=250+i*.6;
    const y=180-156*Math.pow(1+(i/100)**2/50,-25.5);
    points.push(x.toFixed(1)+','+y.toFixed(2));
  }
  return 'M'+points.join(' L');
}
get('#density').setAttribute('d',curve(-400,400));
get('#tails').setAttribute('d',curve(-400,-83)+' V180H10Z '+curve(83,400)+' V180H299.8Z');

// Fixed example outcomes from examples/objections.json.
const cases=[
  ['No source lines', 'Insufficient', 'The reviewer supplied no citation. Ask for the source before treating this as an error.'],
  ['32 / 100 × 100 = 41', 'Insufficient', 'The citation is real, but the arithmetic fails. 32 divided by 100 is 32%.'],
  ['32 / 100 × 100 = 32', 'Contradicted (advisory)', 'The calculation supports the paper. The model’s objection survives as advice, but the verifier withholds a verdict. Withdraw the objection and clarify the abstract.']
];
function checkObjection() {
  const [math,suggestion,explanation]=cases[get('#proof').selectedIndex];
  get('#math').textContent=math;
  get('#proposal').textContent=suggestion;
  get('#explain').textContent=explanation;
}
get('#proof').onchange=checkObjection;
checkObjection();

const command=get('#command');
const prefix=command.textContent.slice(0,-'codex'.length);
function selectAgent() {command.textContent=prefix+get('#agent').value;}
get('#agent').onchange=selectAgent;
selectAgent();
for(const button of document.querySelectorAll('[data-copy]')) {
  const label=button.querySelector('span');
  const initial=label.textContent;
  label.setAttribute('aria-live','polite');
  let timer;
  button.onclick=async()=>{
    const code=document.getElementById(button.dataset.copy);
    try {
      await navigator.clipboard.writeText(code.textContent);
      label.textContent='Copied ✓';
    } catch {
      const range=document.createRange();
      range.selectNodeContents(code);
      const selection=getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      label.textContent='Selected — copy manually';
    }
    clearTimeout(timer);
    timer=setTimeout(()=>{label.textContent=initial;},2400);
  };
}

// Local CLI capture. Playback advances at reading speed, independently of the measured durations.
const operations = JSON.parse(get('#operations').textContent);
const stages = [
  ['Initialize','Indexed','Open the manuscript.','Veridex turns the draft into numbered text so later claims can point back to the exact source.',o=>[['Input','response-study.md'],['Source',o.split(',')[0]],['Created','paper.md · review_log.json']]],
  ['Screen','8 candidates','Find passages to check.','Screening identifies statements and table rows worth reading. These are leads, not confirmed errors.',o=>o.candidates.filter(c=>[21,22].includes(c.line)).map(c=>['Line '+c.line,c.excerpt.split('|').filter(Boolean).map(v=>v.trim()).join(' · ')])],
  ['Recalculate','2 alerts','Check both results.','One alert needs context. The other needs the original statistical output. Neither should trigger an automatic correction.',o=>[['Lines 7 & 15','41% vs. 32% · Check the denominators.'],['Line 15',o.audits.find(a=>a.kind==='test').quote],['Expected p','0.4077–0.4133 after rounding']]],
  ['Test objections','Advisory','Challenge the criticism.','Three proposals dispute the 32% rate. Even the correct arithmetic supports the paper, leaving insufficient evidence for the objection.',o=>o.map((r,i)=>['Proposal '+(i+1),r.reason+' → '+r.verdict])],
  ['Audit','Review needed','Hand off to a reviewer.','The command finished, but the review is incomplete. The agent still needs to verify the central claim, inspect all sources and complete the host review before export.',()=>[['Coverage','Unread passages remain'],['Host review','Pending'],['Report','Not exported']]]
];
const eventList=get('#events');
const rows=operations.map(({elapsed_ms},i)=>{
  const button=document.createElement('button');
  button.dataset.step=i;
  button.innerHTML='<span class="node">0'+(i+1)+'</span><span>'+stages[i][0]+'</span><small>'+elapsed_ms+' ms</small>';
  button.onclick=()=>seek(i);
  eventList.append(button);
  return button;
});
let current=0, timer=null;
const play=get('#play');
function stop(){
  clearTimeout(timer);
  timer=null;
  play.textContent=current===rows.length-1?'↺ Replay':'▶ Play';
  get('.console').classList.remove('playing');
}
function renderStep(i) {
  current=i;
  const {command,output,elapsed_ms}=operations[i];
  const [,status,title,summary,makeFacts]=stages[i];
  rows.forEach((button,j)=>{
    button.setAttribute('aria-pressed',String(j===i));
    button.classList.toggle('past',j<i);
    button.firstChild.textContent=j<i?'✓':'0'+(j+1);
  });
  get('#position').textContent=(i+1)+' / '+rows.length;
  get('#op-id').textContent='OP · 0'+(i+1)+'  /  '+elapsed_ms+' ms';
  get('#status').textContent=status;
  get('#op-title').textContent=title;
  get('#op-summary').textContent=summary;
  get('#op-cmd').textContent=command;
  get('#raw').textContent=typeof output==='string'?output:JSON.stringify(output,null,2);
  get('#raw').scrollTop=0;
  get('#facts').replaceChildren(...makeFacts(output).map(pair=>{
    const row=document.createElement('div');
    for(const text of pair){
      const span=document.createElement('span');
      span.textContent=text;
      row.append(span);
    }
    return row;
  }));
  get('.playline div').style.width=((i+1)/rows.length*100)+'%';
  get('#prev').disabled=i===0;
  get('#next').disabled=i===rows.length-1;
  get('#time').textContent='Recorded CLI time · '+(operations.reduce((n,row)=>n+row.elapsed_ms,0)/1000).toFixed(2)+' s total';
}
function seek(i){renderStep(i);stop();}
function schedule(){
  if(current===rows.length-1){stop();return;}
  play.textContent='Ⅱ Pause';
  get('.console').classList.add('playing');
  timer=setTimeout(()=>{renderStep(current+1);schedule()},5000/Number(get('#speed').value));
}
play.onclick=()=>{
  if(timer!==null){stop();return;}
  if(current===rows.length-1)renderStep(0);
  schedule();
};
get('#speed').onchange=()=>{if(timer!==null){clearTimeout(timer);schedule();}};
get('#prev').onclick=()=>seek(current-1);
get('#next').onclick=()=>seek(current+1);
function setView(raw){
  stop();
  get('#raw').hidden=!raw;
  get('#facts').hidden=raw;
  get('#summary-view').setAttribute('aria-pressed',String(!raw));
  get('#raw-view').setAttribute('aria-pressed',String(raw));
}
get('#summary-view').onclick=()=>setView(false);
get('#raw-view').onclick=()=>setView(true);
document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});
seek(0);

// Inline counts keep the chart usable from a local copy as well as GitHub Pages.
const counts=JSON.parse(get('#counts').textContent);
const percent=(n,d)=>(100*n/d).toFixed(1)+'%';
function showScores(){
  const run=get('#run').value;
  const field=get('#field').value;
  const [total,positive,tp,fp,abstentions]=counts[run][field];
  const controls=total-positive,tn=controls-fp;
  const baseline=counts.paired_before[field];
  get('#comparisons').replaceChildren(...Object.entries(counts).map(([key,group],index)=>{
    const [size,errors,hits,wrong]=group[field];
    const accuracy=percent(size-errors-wrong+hits,size);
    const row=document.createElement('button');
    row.setAttribute('aria-pressed',String(key===run));
    row.innerHTML='<span>'+get('#run').options[index].textContent+'</span><span class="compare-bar"><i style="width:'+accuracy+'"></i></span><b>'+accuracy+'</b><small>'+hits+' caught · '+wrong+' false alerts</small>';
    row.setAttribute('aria-label',row.firstChild.textContent+', '+accuracy+' accuracy, '+row.lastChild.textContent);
    row.onclick=()=>{get('#run').value=key;showScores();get('#comparisons').children[index].focus({preventScroll:true});};
    return row;
  }));
  const strategy={
    paired_before:'The earlier search returned two keyword matches per target, with at most four lines of context.',
    paired_after:'The updated search checks individual clauses and retrieves four matches across them. A fresh review looks for mistaken assumptions and alternative readings.',
    single:'A single Astra pass screened all 744 comments using the revised evidence plan.',
    paired:'The experimental workflow combined full-text and excerpt reviews for 740 comments. Four had only an excerpt review after a provider refusal.',
    referee:'A third review rechecks objections proposed by either earlier pass. Errors missed by both passes stay out of reach.'
  };
  const set=(id,value)=>{get('#'+id).textContent=value};
  set('strategy',strategy[run]);
  set('acc',percent(tp+tn,total));
  set('acc-n',(tp+tn)+' of '+total+' decisions correct');
  set('precision',percent(tp,tp+fp));
  set('precision-n',tp+' of '+(tp+fp)+' alerts matched errors');
  set('recall',percent(tp,positive));
  set('recall-n',tp+' of '+positive+' errors flagged');
  set('hits',tp+' errors caught');
  set('misses',(positive-tp)+' missed');
  set('false',fp+' false alerts');
  set('true',tn+' correct comments unflagged');
  get('#caught').style.width=percent(tp,positive);
  get('#incorrect').style.width=percent(fp,controls);
  const difference=(n,kind)=>n===0?'the same number of '+kind:
    Math.abs(n)+(n>0?' more ':' fewer ')+(Math.abs(n)===1?kind.slice(0,-1):kind);
  const change=run==='paired_before'?'This run is the comparison baseline.':
    'Compared with the original baseline, this run caught '+difference(tp-baseline[2],'errors')+
    ' and raised '+difference(fp-baseline[3],'false alerts')+'.';
  set('takeaway',change+' The agent abstained on '+abstentions+' comments. These count as no alert.');
}
get('#run').onchange=showScores;
get('#field').onchange=showScores;
showScores();
