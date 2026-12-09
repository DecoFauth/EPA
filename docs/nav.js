// Cabeçalho comum a todas as páginas: faixa com a marca e as ligas, título da liga e abas
// (jogadores, projeção, goleiros). A liga e a aba são detectadas pelo nome do arquivo.
(function(){
  var L={
    pl:{nome:'Premier League',jog:'index.html',proj:'projecao.html',gol:'goleiros.html'},
    br:{nome:'Brasileirão Série A',curto:'Brasileirão',jog:'brasileirao.html',proj:'projecao-brasileirao.html',gol:'goleiros.html?l=brasileirao'},
    bl:{nome:'Bundesliga',jog:'bundesliga.html',proj:'projecao-bundesliga.html',gol:'goleiros.html?l=bundesliga'},
    ll:{nome:'La Liga',jog:'laliga.html',proj:'projecao-laliga.html',gol:'goleiros.html?l=laliga'},
    sa:{nome:'Serie A',jog:'serie-a.html',proj:'projecao-serie-a.html',gol:'goleiros.html?l=serie-a'},
    l1:{nome:'Ligue 1',jog:'ligue-1.html',proj:'projecao-ligue-1.html',gol:'goleiros.html?l=ligue-1'},
    be:{nome:'Pro League (Bélgica)',curto:'Pro League',jog:'belgica.html',proj:'projecao-belgica.html',gol:'goleiros.html?l=belgica'}
  };
  var f=(location.pathname.split('/').pop()||'index.html').toLowerCase();
  if(f==='premier-league.html')f='index.html';
  var liga='pl',aba='jog';
  var SLUG={'premier-league':'pl',brasileirao:'br',bundesliga:'bl',laliga:'ll','serie-a':'sa','ligue-1':'l1',belgica:'be'};
  Object.keys(L).forEach(function(k){['jog','proj','gol'].forEach(function(a){if(L[k][a]===f){liga=k;aba=a;}});});
  if(f==='goleiros.html'){liga=SLUG[new URLSearchParams(location.search).get('l')]||'pl';aba='gol';}
  var jogp=f==='jogador.html',perfis=f==='perfis.html'||jogp;
  if(perfis)aba='';
  document.body.classList.add(aba==='proj'?'proj':aba==='gol'?'gk':'jog');

  // Faixa superior
  var pitch='<svg class="pitch" viewBox="0 0 400 260" aria-hidden="true"><rect x="2" y="2" width="396" height="256"/><path d="M200 2v256"/><circle cx="200" cy="130" r="46"/><rect x="2" y="70" width="64" height="120"/><rect x="334" y="70" width="64" height="120"/></svg>';
  var rail=Object.keys(L).map(function(k){
    var on=!perfis&&k===liga;
    return '<a href="'+(L[k][aba]||L[k].jog)+'"'+(on?' class="on" aria-current="page"':'')+'>'+(L[k].curto||L[k].nome)+'</a>';
  }).join('');
  var mast=document.createElement('header');
  mast.className='mast';
  mast.innerHTML=pitch+'<div class="mast-in"><a class="brand" href="index.html" aria-label="EPA, página inicial">EPA<small>Desempenho de jogadores e projeção de times</small></a><nav class="rail" aria-label="Ligas">'+rail+'</nav></div>';
  document.body.insertBefore(mast,document.body.firstChild);
  var on=mast.querySelector('.rail a.on');
  if(on&&on.scrollIntoView)try{mast.querySelector('.rail').scrollLeft=Math.max(0,on.offsetLeft-16);}catch(e){}

  // Título: a liga já aparece nas abas, então o título leva só o nome dela
  var h=document.querySelector('h1');
  if(h){var t=h.textContent;
    if(t.indexOf('EPA · ')===0)h.textContent=t.slice(6);
    else if(t.indexOf('Projeção dos times · ')===0)h.textContent=t.slice(21);}

  // Abas
  var abas=[['jog','Jogadores'],['proj','Projeção dos times'],['gol','Goleiros']];
  var el=document.getElementById('nav');if(!el)return;
  var x='';
  abas.forEach(function(a){if(L[liga][a[0]])x+='<a href="'+L[liga][a[0]]+'"'+(a[0]===aba&&!perfis?' class="on"':'')+'>'+a[1]+'</a>';});
  x+='<a href="perfis.html"'+(perfis&&!jogp?' class="on"':'')+'>Perfis e similares</a>';
  x+='<a href="jogador.html"'+(jogp?' class="on"':'')+'>Buscar jogador</a>';
  el.innerHTML=x;

  // Marca tabelas com coluna de posição (#) para o estilo congelar a coluna certa
  var mark=function(){document.querySelectorAll('#t table,#table table').forEach(function(tb){var h=tb.querySelector('th');if(h&&h.textContent.trim().charAt(0)==='#')tb.classList.add('rk');});};
  ['t','table'].forEach(function(i){var w=document.getElementById(i);if(w)new MutationObserver(mark).observe(w,{childList:true});});mark();

  // Mapa de calor nas probabilidades das tabelas de projeção
  var t=document.getElementById('t');
  if(t&&aba==='proj'){
    var paint=function(){
      var ths=[].map.call(t.querySelectorAll('thead th'),function(h){return /Z4|Rebaix/i.test(h.textContent);});
      t.querySelectorAll('tbody tr').forEach(function(tr){
        [].forEach.call(tr.children,function(td,i){
          if(td.hasAttribute('data-p'))return;
          var m=td.textContent.trim().match(/^(<1|>99|\d+)%$/);if(!m)return;
          var v=m[1]==='<1'?.5:m[1]==='>99'?99.5:+m[1];
          td.setAttribute('data-p','');td.style.setProperty('--p',(v/100).toFixed(2));
          if(ths[i])td.classList.add('neg-heat');
        });
      });
    };
    new MutationObserver(paint).observe(t,{childList:true});paint();
  }
})();
