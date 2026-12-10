// Idade dos jogadores nas tabelas. Temporada em andamento: idade hoje; temporadas passadas: idade no fim da temporada.
(function(){
  var norm=function(s){return (s||'').normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase().replace(/[^a-z0-9 ]+/g,' ').replace(/\s+/g,' ').trim()};
  var I=null;
  function age(dob,ref){if(!dob)return null;var y=+dob.slice(0,4),m=+dob.slice(5,7),d=+dob.slice(8,10),a=ref.getFullYear()-y;if(ref.getMonth()+1<m||(ref.getMonth()+1===m&&ref.getDate()<d))a--;return a}
  function refDate(sel){var o=sel.options[sel.selectedIndex];if(sel.selectedIndex===0)return new Date();
    var y=+(String(sel.value).match(/20\d\d/)||[0])[0],br=/brasileirao/.test(location.pathname);return br?new Date(y,11,31):new Date(y+1,5,30)}
  window.EPAAge={
    age:age,
    apply:function(D,sel){if(!I||!D||!sel)return;var ref=refDate(sel),key=sel.value+'|'+ref.toDateString();if(D._ageKey===key)return;D._ageKey=key;
      D.players.forEach(function(p){var dob=p.fotmob_id?I.d[p.fotmob_id]:null;if(!dob)dob=I.n[norm(p.full||p.name)+'|'+p.team];p.age=age(dob,ref)})}
  };
  fetch('data/idades.json').then(function(r){return r.json()}).then(function(j){I=j;if(typeof render==='function')render()}).catch(function(){});
})();
