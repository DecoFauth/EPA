// Gráfico de distribuição (um ponto por jogador) com seletor de métrica e resumo.
// Uso: EPADist.mount(container, {hl}) e EPADist.update(rows) ; ou EPADist.update(rows, {hl}) para destacar um jogador.
(function(){
  var M=[
    ['epa90','EPA/90',3,function(p){return p.epa90}],
    ['paa','PAA/90',3,function(p){return p.paa}],
    ['epa','EPA total',2,function(p){return p.epa}],
    ['oe90','Ataque/90',3,function(p){return p.n90?p.oepa/p.n90:null}],
    ['de90','Defesa/90',3,function(p){return p.n90?p.depa/p.n90:null}],
    ['n90','Jogos de 90 min',1,function(p){return p.n90}],
    ['age','Idade',1,function(p){return p.age}]
  ];
  var st={key:'epa90',rows:[],hl:null,el:null,sel:null,svg:null,sum:null};
  var esc=function(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})};
  var fmt=function(v,n){return v==null||!isFinite(v)?'–':(v>0&&n!==1&&0?'+':'')+Number(v).toFixed(n)};
  var href=function(p){return 'jogador.html?'+(p.fotmob_id?'id=f'+p.fotmob_id:'q='+encodeURIComponent(p.full||p.name))};
  var meta=function(){return M.filter(function(m){return m[0]===st.key})[0]};
  function quant(a,q){if(!a.length)return null;var i=(a.length-1)*q,lo=Math.floor(i),hi=Math.ceil(i);return a[lo]+(a[hi]-a[lo])*(i-lo)}
  function nice(lo,hi,n){var span=(hi-lo)||1,raw=span/n,pw=Math.pow(10,Math.floor(Math.log10(raw))),f=raw/pw,s=f<1.5?1:f<3?2:f<7?5:10,step=s*pw,t=[];for(var v=Math.ceil(lo/step)*step;v<=hi+1e-9;v+=step)t.push(+v.toFixed(10));return t}
  function draw(){
    var m=meta(),d=[],i,r;
    for(i=0;i<st.rows.length;i++){r=st.rows[i];var v=m[3](r);if(v!=null&&isFinite(v))d.push({v:v,p:r})}
    var vals=d.map(function(x){return x.v}).sort(function(a,b){return a-b}),n=vals.length;
    var mean=n?vals.reduce(function(a,b){return a+b},0)/n:null,med=quant(vals,.5),p90=quant(vals,.9);
    st.sum.innerHTML=[['Média',mean],['Mediana',med],['Top 10%',p90]].map(function(x){return '<div><span>'+x[0]+'</span><b>'+fmt(x[1],m[2])+'</b></div>'}).join('')+'<div><span>Jogadores</span><b>'+n+'</b></div>';
    var W=st.svg.parentNode.clientWidth||700,padL=14,padR=14,H0=170,axis=22;
    if(!n){st.svg.setAttribute('viewBox','0 0 '+W+' 60');st.svg.innerHTML='<text x="'+W/2+'" y="34" text-anchor="middle" class="dl">Nenhum jogador com esses filtros.</text>';return}
    var lo=vals[0],hi=vals[n-1];if(hi===lo){lo-=1;hi+=1}
    var pad=(hi-lo)*.03;lo-=pad;hi+=pad;
    var dia=9,bins,mx,cnt;
    for(;dia>=2.6;dia-=.4){var nb=Math.max(1,Math.floor((W-padL-padR)/dia));cnt=new Array(nb).fill(0);d.forEach(function(x){x.b=Math.min(nb-1,Math.floor((x.v-lo)/(hi-lo)*nb))});d.forEach(function(x){cnt[x.b]++});mx=Math.max.apply(null,cnt);if(mx*dia<=H0)break}
    var nb2=cnt.length,bw=(W-padL-padR)/nb2,H=Math.max(40,mx*dia)+axis+6,base=H-axis,seen=new Array(nb2).fill(0),out='';
    d.sort(function(a,b){return a.v-b.v});
    var X=function(v){return padL+(v-lo)/(hi-lo)*(W-padL-padR)};
    nice(lo,hi,7).forEach(function(t){var x=X(t);out+='<line x1="'+x+'" x2="'+x+'" y1="4" y2="'+base+'" class="dg"/><text x="'+x+'" y="'+(H-5)+'" text-anchor="middle" class="dl">'+(t>0&&m[0]!=='n90'&&m[0]!=='epa'?'+':'')+(Math.abs(t)<1e-9?0:t)+'</text>'});
    var hlx=null;
    d.forEach(function(x){var b=x.b,cx=padL+bw*(b+.5),cy=base-dia*(seen[b]++)-dia/2,h=st.hl&&st.hl(x.p),tip=esc(x.p.name)+(x.p.team?' · '+esc(x.p.team):'')+' · '+fmt(x.v,m[2]);
      var c='<circle cx="'+cx.toFixed(1)+'" cy="'+cy.toFixed(1)+'" r="'+(h?Math.max(dia*.9,4.2):dia*.42).toFixed(2)+'" class="'+(h?'dh':'dd')+'"><title>'+tip+'</title></circle>';
      if(h){hlx={x:cx,y:cy,svg:c};}else out+='<a href="'+href(x.p)+'">'+c+'</a>'});
    if(mean!=null){var mx2=X(mean);out+='<line x1="'+mx2+'" x2="'+mx2+'" y1="4" y2="'+base+'" class="dm"/>'}
    if(hlx)out+=hlx.svg;
    st.svg.setAttribute('viewBox','0 0 '+W+' '+H);st.svg.style.height=H+'px';st.svg.innerHTML=out;
  }
  function mount(host,opt){
    if(st.el)return;opt=opt||{};st.hl=opt.hl||null;
    var el=document.createElement('details');el.className='card dist';el.open=true;
    el.innerHTML='<summary><h2>Distribuição</h2></summary><div class="dtop"><select aria-label="Métrica">'+M.map(function(m){return '<option value="'+m[0]+'">'+m[1]+'</option>'}).join('')+'</select><span class="mu" id="dnote">'+esc(opt.note||'Cada ponto é um jogador; a linha tracejada é a média.')+'</span></div><div class="dsvg"><svg role="img" aria-label="Distribuição dos jogadores"></svg></div><div class="dsum"></div>';
    st.el=el;st.sel=el.querySelector('select');st.svg=el.querySelector('svg');st.sum=el.querySelector('.dsum');
    st.sel.onchange=function(){st.key=st.sel.value;draw()};
    host(el);
    var t;window.addEventListener('resize',function(){clearTimeout(t);t=setTimeout(draw,120)});
    el.addEventListener('toggle',function(){if(el.open)draw()});
  }
  window.EPADist={mount:mount,
    update:function(rows,opt){
      if(!st.el)mount(function(el){var a=document.querySelector('.ctl.xf')||document.querySelector('.ctl');var w=document.getElementById('table')||document.getElementById('t');if(w)w.parentNode.insertBefore(el,w);else if(a)a.after(el)});
      st.rows=rows||[];if(opt&&'hl' in opt)st.hl=opt.hl;if(st.el.open)draw();
    },
    place:function(c){if(!st.el)mount(function(el){c.appendChild(el)});else c.appendChild(st.el)},
    setNote:function(s){var e=document.getElementById('dnote');if(e)e.textContent=s}};
})();
