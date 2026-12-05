// Menu comum a todas as páginas: seletor de liga + abas (jogadores, projeção, goleiros).
// A liga e a aba são detectadas pelo nome do arquivo da página.
(function(){
  var L={
    pl:{nome:'Premier League',jog:'index.html',proj:'projecao.html',gol:'goleiros.html'},
    br:{nome:'Brasileirão Série A',jog:'brasileirao.html',proj:'projecao-brasileirao.html'},
    bl:{nome:'Bundesliga',jog:'bundesliga.html',proj:'projecao-bundesliga.html'},
    ll:{nome:'La Liga',jog:'laliga.html',proj:'projecao-laliga.html'},
    sa:{nome:'Serie A',jog:'serie-a.html',proj:'projecao-serie-a.html'},
    l1:{nome:'Ligue 1',jog:'ligue-1.html',proj:'projecao-ligue-1.html'},
    be:{nome:'Pro League (Bélgica)',jog:'belgica.html',proj:'projecao-belgica.html'}
  };
  var f=(location.pathname.split('/').pop()||'index.html').toLowerCase();
  if(f==='premier-league.html')f='index.html';
  var liga='pl',aba='jog';
  Object.keys(L).forEach(function(k){['jog','proj','gol'].forEach(function(a){if(L[k][a]===f){liga=k;aba=a;}});});
  if(f==='perfis.html')aba='';
  var abas=[['jog','EPA dos jogadores'],['proj','Projeção dos times'],['gol','Goleiros']];
  var st=document.createElement('style');
  st.textContent='#nav{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:8px 0 10px}'+
    '#nav select{background:var(--bg);color:var(--fg);border:1px solid var(--bd);border-radius:6px;padding:6px 8px;font:inherit;font-weight:600}'+
    '#nav a{padding:5px 10px;border:1px solid var(--bd);border-radius:6px;text-decoration:none;color:var(--ac);font-size:13px}'+
    '#nav a.on{background:var(--ac);color:var(--bg);border-color:var(--ac)}';
  document.head.appendChild(st);
  var el=document.getElementById('nav');if(!el)return;
  var h='<select id="liga" aria-label="Liga">'+Object.keys(L).map(function(k){return '<option value="'+k+'"'+(k===liga?' selected':'')+'>'+L[k].nome+'</option>';}).join('')+'</select>';
  abas.forEach(function(x){if(L[liga][x[0]])h+='<a href="'+L[liga][x[0]]+'"'+(x[0]===aba?' class="on"':'')+'>'+x[1]+'</a>';});
  h+='<a href="perfis.html"'+(f==='perfis.html'?' class="on"':'')+'>Perfis e similares</a>';
  el.innerHTML=h;
  document.getElementById('liga').addEventListener('change',function(e){var n=e.target.value;location.href=L[n][aba]||L[n].jog;});
})();
