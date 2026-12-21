'use strict';
const lamp=document.getElementById('lamp'), state=document.getElementById('state');
const choices=Array.from(document.querySelectorAll('[data-color]'));
let timer;
function show(button,detail){
  lamp.className=button.dataset.color;
  state.textContent=button.textContent+' · '+detail;
}
for(const button of choices) button.onclick=()=>{
  clearInterval(timer);
  show(button,'steady');
};
document.getElementById('auto').onclick=()=>{
  clearInterval(timer);
  const start=Date.now();
  const tick=()=>{
    const t=Math.floor((Date.now()-start)/1000);
    show(choices[Math.floor(t/40)%choices.length],(40-t%40)+'s remaining');
  };
  tick();timer=setInterval(tick,250);
};
for(const dim of ['width','height']){
  const slider=document.getElementById(dim);
  slider.oninput=()=>{lamp.style[dim]=slider.value+'px';};
}
