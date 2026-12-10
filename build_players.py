#!/usr/bin/env python3
"""Gera os perfis individuais de jogadores a partir dos JSONs de EPA por liga/temporada.

Saída (em docs/data/jogadores/):
  index.json        lista compacta para busca
  shard-XX.json     perfis completos (64 arquivos), com carreira, percentis e perfis/similares
"""
import json, os, re, unicodedata, zlib, collections

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, 'docs', 'data')
OUT = os.path.join(DATA, 'jogadores')
NSHARD = 64
MIN90 = 5  # amostra mínima para entrar no grupo de comparação dos percentis

# (slug, rótulo, arquivos [(arquivo, ano de início, rótulo da temporada)])
def euro(slug, label):
    return (slug, label, [(f'{slug}-{y}-{y+1}.json', y, f'{y}/{str(y+1)[2:]}') for y in (2026, 2025, 2024, 2023)])
LEAGUES = [
    ('premier-league', 'Premier League', [('../data.json', 2026, '2026/27'), ('2025-26.json', 2025, '2025/26'),
                                          ('2024-25.json', 2024, '2024/25'), ('2023-24.json', 2023, '2023/24')]),
    ('brasileirao', 'Brasileirão', [(f'brasileirao-{y}.json', y, str(y)) for y in (2026, 2025, 2024, 2023)]),
    euro('bundesliga', 'Bundesliga'), euro('laliga', 'La Liga'), euro('serie-a', 'Serie A'),
    euro('ligue-1', 'Ligue 1'), euro('belgica', 'Pro League'),
]
GRP = {'GK': 'G', 'CB': 'D', 'RB': 'D', 'LB': 'D', 'RWB': 'D', 'LWB': 'D', 'DF': 'D',
       'DM': 'M', 'CM': 'M', 'AM': 'M', 'RM': 'M', 'LM': 'M', 'MF': 'M',
       'RW': 'A', 'LW': 'A', 'ST': 'A', 'FW': 'A'}
GNAME = {'G': 'goleiros', 'D': 'defensores', 'M': 'meio-campistas', 'A': 'atacantes'}


def norm(s):
    s = unicodedata.normalize('NFKD', s or '')
    s = ''.join(c for c in s if not unicodedata.combining(c)).lower()
    return ' '.join(re.sub(r'[^a-z0-9 ]+', ' ', s).split())


TEAMFIX = {'Man City': 'Manchester City', 'Man Utd': 'Manchester United', 'Spurs': 'Tottenham Hotspur', 'Newcastle': 'Newcastle United',
           "Nott'm Forest": 'Nottingham Forest', 'Wolves': 'Wolverhampton Wanderers', 'Brighton': 'Brighton & Hove Albion',
           'West Ham': 'West Ham United', 'Leeds': 'Leeds United', 'Bournemouth': 'AFC Bournemouth'}


def short_season(label):  # '2025/26' -> '25/26'; '2026' -> '2026'
    return label[2:] if '/' in label else label


def pct_of(v, pool):
    if v is None or not pool:
        return None
    lo = sum(1 for x in pool if x < v)
    eq = sum(1 for x in pool if x == v)
    return round(100 * (lo + 0.5 * eq) / len(pool))


def metrics(p):
    n = p['n90'] or 0
    return {'e90': p.get('epa90'), 'paa': p.get('paa'),
            'oe90': (p['oepa'] / n) if n else None, 'de90': (p['depa'] / n) if n else None,
            'e': p.get('epa'), 'n': n}


entries = []  # um por jogador-temporada
for slug, label, files in LEAGUES:
    for fn, y, slabel in files:
        path = os.path.normpath(os.path.join(DATA, fn))
        if not os.path.exists(path):
            continue
        d = json.load(open(path))
        rows = d['players']
        pools = collections.defaultdict(lambda: collections.defaultdict(list))
        for p in rows:
            g = GRP.get(p['pos'])
            if g and (p['n90'] or 0) >= MIN90:
                for k, v in metrics(p).items():
                    if v is not None:
                        pools[g][k].append(v)
        for p in rows:
            g = GRP.get(p['pos'])
            m = metrics(p)
            pc = {k: pct_of(m[k], pools[g][k]) for k in m} if g else {}
            entries.append(dict(
                l=slug, ll=label, s=slabel, y=y, t=TEAMFIX.get(p['team'], p['team']) if slug == 'premier-league' else p['team'], pos=p['pos'], g=g,
                n90=p['n90'], oe=p['oepa'], de=p['depa'], e=p['epa'], e90=p['epa90'], paa=p['paa'],
                pc=pc, pn=len(pools[g]['e90']) if g else 0,
                name=p['name'], full=p.get('full') or p['name'], fid=p.get('fotmob_id'), rt=p['team']))

# ---- Premier League via FPL não traz fotmob_id: casa com o FotMob por time + minutos (+ sobrenome)
RAWD = os.path.join(ROOT, 'data', 'fotmob', 'estilo')
_raw = {}
for _e in entries:
    if _e['fid'] or _e['l'] != 'premier-league':
        continue
    k = (_e['l'], _e['y'])
    if k not in _raw:
        p_ = os.path.join(RAWD, f"{_e['l']}-{_e['y']}-{_e['y'] + 1}.json")
        _raw[k] = json.load(open(p_))['jogadores'] if os.path.exists(p_) else {}
    mins = (_e['n90'] or 0) * 90
    cand = []
    for sid, j in _raw[k].items():
        if norm(j['t'] or '') != norm(_e['t']) or abs((j.get('m') or 0) - mins) > max(25, .03 * mins):
            continue
        a = set(norm(j['n']).split()); b = set(norm(_e['full']).split()) | set(norm(_e['name']).split())
        cand.append((len(a & b), -abs((j.get('m') or 0) - mins), int(sid)))
    cand.sort(reverse=True)
    if cand and (cand[0][0] > 0 or len(cand) == 1):
        _e['fid'] = cand[0][2]
        _e['semid'] = True  # linha do FPL, sem fotmob_id na origem

# ---- identidade: fotmob_id; sem id, casa pelo nome completo (>=2 palavras) com um id único
by_nn = collections.defaultdict(set)
for e in entries:
    if e['fid']:
        nn = norm(e['full'])
        if nn and len(nn.split()) >= 2:
            by_nn[nn].add(e['fid'])
for e in entries:
    if e['fid']:
        e['pid'] = f"f{e['fid']}"
    else:
        nn = norm(e['full'])
        ids = by_nn.get(nn, set()) if nn and len(nn.split()) >= 2 else set()
        e['pid'] = f"f{next(iter(ids))}" if len(ids) == 1 else 'n-' + (nn or 'x').replace(' ', '-') + '-' + e['l']

# ---- estilo de jogo (FotMob): percentis, arquétipo e parecidos para todos com 300+ minutos
import estilo_build
LBL = {slug: label for slug, label, _ in LEAGUES}
novo = estilo_build.build(entries)
for e in entries:
    if e['pid'].startswith('f') and e['pid'][1:].isdigit():
        pf = novo.get((e['l'], e['y'], int(e['pid'][1:])))
        if pf:
            e['pf_new'] = {'a': pf['a'], 'p': pf['p'], 'par': pf['par'],
                           's': [[n, LBL[l], estilo_build.season_short(y, l), t, sim, f'f{i}'] for n, l, y, t, sim, i in pf['s']]}

# ---- perfis/similares (SofaScore, publicados antes; usados só quando não há estilo novo) anexados por nome+liga+temporada
perfis = {}
pf_path = os.path.join(DATA, 'perfis.json')
if os.path.exists(pf_path):
    for r in json.load(open(pf_path)):
        perfis[(norm(r['nome']), r['liga'], r['temporada'])] = r
pf_idx = collections.defaultdict(list)
for (nn, liga, temp), r in perfis.items():
    pf_idx[(liga, temp)].append((nn, norm(r['time']), r))


def pf_find(e):
    cand = pf_idx.get((e['ll'], short_season(e['s'])), [])
    names = {norm(e['full']), norm(e['name'])}
    for nn, _, r in cand:  # nome idêntico
        if nn in names:
            return r
    team = norm(e['t'])
    toks = [set(n.split()) for n in names if n]
    for nn, tm, r in cand:  # mesmo time e nomes compatíveis (ex.: "Gabriel dos Santos Magalhães" x "Gabriel Magalhães")
        if tm != team and tm not in team and team not in tm:
            continue
        a = nn.split()
        for t in toks:
            if len(a) >= 2 and (set(a) <= t or (a[0] in t and a[-1] in t)):
                return r
    return None


for e in entries:
    if 'pf_new' in e:
        e['pf'] = e['pf_new']
        continue
    r = pf_find(e)
    if r:
        e['pf'] = {'a': r.get('arquetipo'), 'p': [[x['stat'], x['pct']] for x in r.get('perfil', [])],
                   's': [[x['nome'], x['liga'], x['temporada'], x['time'], x['sim']] for x in r.get('similares', [])],
                   'par': bool(r.get('parcial'))}

# ---- agrupa por jogador
players = collections.defaultdict(list)
for e in entries:
    players[e['pid']].append(e)

NASC = json.load(open(os.path.join(ROOT, 'data', 'fotmob', 'nascimento.json'))) if os.path.exists(os.path.join(ROOT, 'data', 'fotmob', 'nascimento.json')) else {}
os.makedirs(OUT, exist_ok=True)
for f in os.listdir(OUT):
    os.remove(os.path.join(OUT, f))
shards = collections.defaultdict(dict)
index = []
r1 = lambda v, n=3: None if v is None else round(v, n)
for pid, es in players.items():
    es.sort(key=lambda e: (e['y'], e['l']), reverse=True)  # mais recente primeiro
    last = es[0]
    full = max((e['full'] for e in es), key=len)
    seasons = []
    for e in es:
        s = dict(l=e['l'], ll=e['ll'], s=e['s'], t=e['t'], pos=e['pos'], n=r1(e['n90'], 1), oe=r1(e['oe']), de=r1(e['de']),
                 e=r1(e['e']), e90=r1(e['e90'], 4), paa=r1(e['paa'], 4), pc=e['pc'], pn=e['pn'])
        if 'pf' in e:
            s['pf'] = e['pf']
        seasons.append(s)
    rec = {'name': last['name'], 'full': full, 'seasons': seasons}
    if pid.startswith('f') and NASC.get(pid[1:]):
        rec['nasc'] = NASC[pid[1:]]
    shards[zlib.crc32(pid.encode()) % NSHARD][pid] = rec
    if max((e['n90'] or 0) for e in es) >= 2:
        best = max((e for e in es if e['e90'] is not None), key=lambda e: e['n90'] or 0, default=last)
        index.append([pid, last['name'], full if full != last['name'] else '', last['pos'], last['t'], last['ll'], last['s'],
                      r1(last['e90'], 3)])

for i in range(NSHARD):
    json.dump(shards.get(i, {}), open(os.path.join(OUT, f'shard-{i:02d}.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
index.sort(key=lambda r: (-(r[7] or -9)))
json.dump({'n': NSHARD, 'players': index}, open(os.path.join(OUT, 'index.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
print('jogadores', len(players), 'no índice', len(index), 'entradas', len(entries),
      'com perfis', sum(1 for e in entries if 'pf' in e))

# datas de nascimento para as tabelas: por fotmob_id e, na Premier League (FPL), por nome+time
usados = {int(e['fid']) for e in entries if e['fid']}
idades = {'d': {str(i): NASC[str(i)] for i in sorted(usados) if NASC.get(str(i))}, 'n': {}}
for e in entries:
    if e.get('semid') and e['fid'] and NASC.get(str(e['fid'])):
        idades['n'][norm(e['full']) + '|' + e['rt']] = NASC[str(e['fid'])]
json.dump(idades, open(os.path.join(DATA, 'idades.json'), 'w'), separators=(',', ':'))
print('idades', len(idades['d']), 'por nome', len(idades['n']))
