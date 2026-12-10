(function(){
const c=document.querySelector('.ctl');if(!c||!document.getElementById('min'))return;
const F=[['f_epa90','EPA/90 mín.','epa90',.01],['f_paa','PAA/90 mín.','paa',.01],['f_epa','EPA mín.','epa',.1],['f_oepa','Ataque mín.','oepa',.1],['f_depa','Defesa mín.','depa',.1]];
const r=document.createElement('div');r.className='ctl xf';
r.innerHTML=F.map(([i,l])=>`<label class="mu">${l} <input id="${i}" type="number" step="any" placeholder="–"></label>`).join('')+
'<label class="mu chk"><input id="f_pos" type="checkbox"> Acima da reposição (PAA &gt; 0)</label><label class="mu chk"><input id="f_nogk" type="checkbox" checked> Sem goleiros</label><button type="button" id="f_clr">Limpar filtros</button>';
c.after(r);
const v=i=>{const x=document.getElementById(i).value;return x===''?null:Number(x)};
window.XF=p=>{for(const[i,,k]of F){const m=v(i);if(m!=null&&!(p[k]>=m))return false}
if(document.getElementById('f_pos').checked&&!(p.paa>0))return false;
if(document.getElementById('f_nogk').checked&&(p.pos==='GK'))return false;return true};
const go=()=>{if(typeof render==='function')render()};
r.addEventListener('input',go);
document.getElementById('f_clr').onclick=()=>{r.querySelectorAll('input[type=number]').forEach(x=>x.value='');r.querySelectorAll('input[type=checkbox]').forEach(x=>x.checked=x.id==='f_nogk');go()};
})();
