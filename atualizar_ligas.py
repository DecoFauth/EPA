#!/usr/bin/env python3
"""Atualiza o EPA e a projeção das ligas europeias (Bundesliga, La Liga, Serie A, Ligue 1, Pro League)
direto do FotMob, sem navegador: rankings (data.fotmob.com) + tabela/resultados (página da liga).

Uso: python atualizar_ligas.py [liga ...]     (sem argumentos: todas)
Escreve em docs/data/<liga>-<AAAA>-<AAAA+1>.json, docs/projecao-<liga>.json e teamxg_<liga>_<temporada>.json.
"""
import datetime, json, os, re, shutil, subprocess, sys, tempfile, urllib.parse
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
# slug: (id FotMob, slug de URL, nome da competição, script de projeção, arquivo de projeção)
LIGAS = {
    'bundesliga': (54, 'bundesliga', 'Bundesliga', 'bundesliga_proj.py', 'projecao-bundesliga.json'),
    'laliga': (87, 'laliga', 'La Liga', 'laliga_proj.py', 'projecao-laliga.json'),
    'serie-a': (55, 'serie', 'Serie A', 'seriea_proj.py', 'projecao-serie-a.json'),
    'ligue-1': (53, 'ligue-1', 'Ligue 1', 'ligue1_proj.py', 'projecao-ligue-1.json'),
    'belgica': (40, 'first-division', 'Pro League', 'belgica_proj.py', 'projecao-belgica.json'),
}
ST = ['goals', 'goal_assist', 'expected_goals', 'expected_assists', 'mins_played', 'total_tackle', 'effective_clearance',
      'outfielder_block', 'interception']


def get(u):
    for _ in range(3):
        r = subprocess.run(['curl', '-sSL', '--compressed', '-m', '40', '-A', 'Mozilla/5.0', u], capture_output=True)
        t = r.stdout.decode('utf-8', 'replace')
        if t.strip():
            return t
    raise RuntimeError('sem resposta: ' + u)


def nextdata(u):
    m = re.search(r'__NEXT_DATA__[^>]*>(.*?)</script>', get(u), re.S)
    if not m:
        raise RuntimeError('página sem dados: ' + u)
    return json.loads(m.group(1))['props']['pageProps']


def fmt(v):
    if v is None:
        return ''
    return str(int(v)) if float(v) == int(v) else str(round(v, 2))


def coletar(lk, lid, sl, tmp):
    """Temporada em andamento: jogadores, time xG, tabela e resultados. Retorna (rótulo, id da temporada, nº de partidas)."""
    pp = nextdata(f'https://www.fotmob.com/leagues/{lid}/stats/{sl}')
    season = pp['details']['selectedSeason']  # ex.: 2026/2027
    sid = None
    for x in pp['stats']['players']:
        if x['name'] == 'goals':
            sid = int(re.search(r'/season/(\d+)/', x['fetchAllUrl']).group(1))
    if not sid:
        raise RuntimeError('id da temporada não encontrado')
    base = f'https://data.fotmob.com/stats/{lid}/season/{sid}'
    with ThreadPoolExecutor(8) as ex:
        names = ST + ['expected_goals_team', 'expected_goals_conceded_team']
        data = dict(zip(names, ex.map(lambda n: json.loads(get(f'{base}/{n}.json'))['TopLists'][0]['StatList'], names)))
    P = {}
    for st in ST:
        for r in data[st]:
            d = P.setdefault(r['ParticiantId'], dict(name=r['ParticipantName'], tid=r['TeamId'], pos=(r.get('Positions') or [''])[0],
                                                     min=r.get('MinutesPlayed'), v={}))
            d['v'][st] = r['SubStatValue'] if st in ST[5:] else r['StatValue']
            if st == 'mins_played':
                d['min'] = r['StatValue']
    tag = os.path.join(tmp, lk)
    tx = {'xgf': {str(r['TeamId']): round(r['StatValue'], 1) for r in data['expected_goals_team']},
          'xga': {str(r['TeamId']): round(r['StatValue'], 1) for r in data['expected_goals_conceded_team']}}
    json.dump(tx, open(f'{tag}_teamxg.json', 'w'))
    rows = []
    for pid, d in P.items():
        v = d['v']
        rows.append('|'.join([str(pid), d['name'], str(d['tid']), str(d['pos']), fmt(v.get('goals')), fmt(v.get('goal_assist')),
                              fmt(v.get('expected_goals')), fmt(v.get('expected_assists')), fmt(d['min'] or v.get('mins_played')),
                              fmt(v.get('total_tackle')), fmt(v.get('effective_clearance')), fmt(v.get('outfielder_block')),
                              fmt(v.get('interception')), '0']))
    rows.sort(key=lambda x: -float(x.split('|')[8] or 0))
    open(f'{tag}_players.txt', 'w', encoding='utf-8').write('\n'.join(rows) + '\n')
    nd = nextdata(f'https://www.fotmob.com/leagues/{lid}/overview/{sl}?season={urllib.parse.quote(season, safe="")}')
    res, teams = [], {}
    for m in nd['fixtures']['allMatches']:
        if m['status'].get('finished') and not m['status'].get('cancelled') and m['status'].get('scoreStr'):
            a, b = [x.strip() for x in m['status']['scoreStr'].split('-')]
            res.append(f"{m['home']['id']}|{m['away']['id']}|{a}-{b}")
            teams[int(m['home']['id'])] = m['home']['name']; teams[int(m['away']['id'])] = m['away']['name']
    open(f'{tag}_results.txt', 'w').write('\n'.join(res) + '\n')
    try:
        T = nd['table'][0]['data']['table']['all']
    except Exception:
        T = None
    if T:
        tr = [f"{t['idx']}|{t['id']}|{t['name']}|{t['played']}|{t['wins']}|{t['draws']}|{t['losses']}|{t['scoresStr']}|{t['pts']}" for t in T]
    else:  # sem tabela (ex.: Pro League com fases): monta pelos resultados
        st = {}
        for r in res:
            h_, a_, sc = r.split('|'); g1, g2 = map(int, sc.split('-')); h_, a_ = int(h_), int(a_)
            for t, gf, ga in ((h_, g1, g2), (a_, g2, g1)):
                d = st.setdefault(t, [0, 0, 0, 0, 0, 0]); d[0] += 1; d[4] += gf; d[5] += ga
                if gf > ga: d[1] += 1
                elif gf == ga: d[2] += 1
                else: d[3] += 1
        order = sorted(st, key=lambda t: (-(st[t][1] * 3 + st[t][2]), -(st[t][4] - st[t][5]), -st[t][4]))
        tr = [f"{i + 1}|{t}|{teams[t]}|{st[t][0]}|{st[t][1]}|{st[t][2]}|{st[t][3]}|{st[t][4]}-{st[t][5]}|{st[t][1] * 3 + st[t][2]}"
              for i, t in enumerate(order)]
    open(f'{tag}_table.txt', 'w', encoding='utf-8').write('\n'.join(tr) + '\n')
    if len(rows) < 100 or len(tr) < 8:
        raise RuntimeError(f'dados incompletos ({len(rows)} jogadores, {len(tr)} times)')
    return season, sid, len(res)


def atualizar(lk):
    lid, sl, nome, proj, projout = LIGAS[lk]
    tmp = tempfile.mkdtemp(prefix=f'epa_{lk}_')
    try:
        season, sid, n = coletar(lk, lid, sl, tmp)
        ano = int(season[:4])
        col = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
        env = dict(os.environ, PYTHONPATH=ROOT)
        subprocess.run([PY, os.path.join(ROOT, 'build_snap.py'), lk, str(lid), season, str(sid), col], cwd=tmp, check=True, env=env)
        snap = os.path.join(tmp, f'{lk}_snap.json')
        out = os.path.join(tmp, 'out')
        subprocess.run([PY, os.path.join(ROOT, 'fotmob_epa.py'), '--from-snapshot', snap, '--league-id', str(lid), '--league-slug', lk,
                        '--competition', nome, '--out', out, '--no-fetch-missing', '--seasons', str(ano)], cwd=tmp, check=True, env=env)
        saida = f'{lk}-{ano}-{ano + 1}.json'
        shutil.copy(os.path.join(out, saida), os.path.join(ROOT, 'docs', 'data', saida))
        txg = os.path.join(ROOT, f'teamxg_{lk}_{ano}-{str(ano + 1)[2:]}.json')
        shutil.copy(os.path.join(tmp, f'{lk}_teamxg.json'), txg)
        subprocess.run([PY, os.path.join(ROOT, proj), '--snapshot', snap, '--teamxg', txg, '--out', os.path.join(ROOT, 'docs', projout)],
                       cwd=tmp, check=True, env=env)
        print(lk, season, 'ok,', n, 'jogos')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    falhas = []
    for lk in (sys.argv[1:] or list(LIGAS)):
        try:
            atualizar(lk)
        except Exception as e:  # uma liga com problema não derruba as outras
            print(lk, 'FALHOU:', e); falhas.append(lk)
    sys.exit(1 if falhas else 0)
