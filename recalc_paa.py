"""Recalcula o PAA/90 (neutro, ajustado ao time) em todos os JSONs de liga já gerados, a partir de epa90/pos/team/n90."""
import json,glob,reposicao
for f in sorted(glob.glob('docs/data/*.json')+['docs/data.json']):
    if any(x in f for x in ('goleiros','idades','jogadores')): continue
    d=json.load(open(f,encoding='utf-8'))
    if not isinstance(d,dict) or 'players' not in d or 'games' not in d: continue
    d['replacement']=reposicao.aplicar(d['players'],d['games'])
    json.dump(d,open(f,'w',encoding='utf-8'),ensure_ascii=False,separators=(',',':') if f.endswith('data.json') else (',',':'))
    print(f,len(d['players']))
