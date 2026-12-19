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
