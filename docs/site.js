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

// This guided case uses the public sample manuscript, with no live inference.
const stages = [
  ['paper.md',get('#step-title').textContent,get('#step-body').textContent],
  ['review_log.json','Follow the discrepancy.','The agent records the mismatch as an open question. It follows the claim from the abstract to Table 1 and checks the study population in Methods.'],
  ['Local arithmetic','Recalculate both rates.','The agent checks each numerator against its denominator. Both rates hold up. The abstract leaves out which population it describes.'],
  ['Evidence check','Try to disprove the criticism.','Before keeping a review point, the agent searches for counterevidence. The study’s primary analysis supports 32%, so the objection should be withdrawn.'],
  ['review.md','Write a specific revision.','After checking the evidence and auditing the draft, the agent proposes wording that preserves both estimates. Review the report and its evidence log before deciding what to change.']
];
const stepButtons = [...document.querySelectorAll('[data-step]')];
let activeStep=0;
function goToStep(index) {
  activeStep=index;
  const [file,title,description]=stages[index];
  stepButtons.forEach((button,i)=>button.setAttribute('aria-pressed',String(i===index)));
  document.querySelectorAll('[data-sheet]').forEach((sheet,i)=>sheet.hidden=i!==index);
  get('#filename').textContent=file;
  get('#step-title').textContent=title;
  get('#step-body').textContent=description;
  get('#step-count').textContent='Step 0'+(index+1)+' / 05';
  get('#prev').disabled=index===0;
  get('#next').textContent=index===4?'Replay ↺':'Next step →';
}
stepButtons.forEach((button,index)=>button.onclick=()=>goToStep(index));
get('#prev').onclick=()=>goToStep(Math.max(0,activeStep-1));
get('#next').onclick=()=>goToStep((activeStep+1)%stages.length);

// Inline counts keep the chart usable from a local copy as well as GitHub Pages.
const counts=JSON.parse(get('#counts').textContent);
const percent=(n,d)=>(100*n/d).toFixed(1)+'%';
function showScores(){
  const run=get('#run').value;
  const field=get('#field').value;
  const [total,positive,tp,fp,abstentions]=counts[run][field];
  const controls=total-positive,tn=controls-fp;
  const baseline=counts.paired_before[field];
  const strategy={
    paired_before:'The earlier search returned two keyword matches per target, with at most four lines of context.',
    paired_after:'The updated search checks individual clauses and retrieves four matches across them. A fresh review looks for mistaken assumptions and alternative readings.',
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
    'Compared with the previous workflow, this run caught '+difference(tp-baseline[2],'errors')+
    ' and raised '+difference(fp-baseline[3],'false alerts')+'.';
  set('takeaway',change+' The agent abstained on '+abstentions+' comments. These count as no alert.');
}
get('#run').onchange=showScores;
get('#field').onchange=showScores;
showScores();
