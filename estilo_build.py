"""Percentis de estilo de jogo, arquétipo e jogadores parecidos, a partir das estatísticas do FotMob.
Só os resultados derivados são publicados (percentis, arquétipo e similaridade), nunca os números brutos por jogador."""
import json, os, glob, collections
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(ROOT, 'data', 'fotmob', 'estilo')
KIND = {'GK': 'G', 'CB': 'CB', 'DF': 'CB', 'RB': 'FB', 'LB': 'FB', 'RWB': 'FB', 'LWB': 'FB', 'DM': 'DM', 'CM': 'CM', 'MF': 'CM',
        'RM': 'CM', 'LM': 'CM', 'AM': 'AM', 'RW': 'W', 'LW': 'W', 'ST': 'ST', 'FW': 'ST'}
GROUP = {'G': 'G', 'CB': 'D', 'FB': 'D', 'DM': 'M', 'CM': 'M', 'AM': 'M', 'W': 'A', 'ST': 'A'}
# (rótulo, chave, invertido) por grupo; chaves alternativas separadas por '|' (usa a primeira disponível)
SHOW = {
    'A': [('xG/90', 'xg'), ('xA/90', 'xa'), ('Chutes/90', 'chutes'), ('Chutes no alvo/90', 'chutesgol'), ('Chances criadas/90', 'chancescri'),
          ('Grandes chances criadas/90', 'grandeschancescri'), ('Dribles certos/90', 'dribles'), ('Passes certos/90', 'passes'),
          ('Recuperações no ataque/90', 'recupataque|recup'), ('Desarmes/90', 'desarmes')],
    'M': [('xG/90', 'xg'), ('xA/90', 'xa'), ('Chances criadas/90', 'chancescri'), ('Dribles certos/90', 'dribles'), ('Passes certos/90', 'passes'),
          ('Lançamentos certos/90', 'lancamentos'), ('Passes que quebram linha/90', 'quebralinha'), ('Desarmes/90', 'desarmes'),
          ('Interceptações/90', 'intercep'), ('Recuperações/90', 'recup')],
    'D': [('Desarmes/90', 'desarmes'), ('Interceptações/90', 'intercep'), ('Cortes/90', 'cortes'), ('Bloqueios/90', 'bloqueios'),
          ('Recuperações/90', 'recup'), ('Passes certos/90', 'passes'), ('Lançamentos certos/90', 'lancamentos'),
          ('Passes que quebram linha/90', 'quebralinha'), ('xA/90', 'xa'), ('Chances criadas/90', 'chancescri'), ('Dribles certos/90', 'dribles')],
    'G': [('Defesas/90', 'defesas'), ('% de defesas', 'pctdefesas'), ('Gols evitados', 'golsevit'), ('Cruzamentos retirados/90', 'cruzamentos'),
          ('Ações de líbero/90', 'libero'), ('Passes certos/90', 'passes')],
}
INVERT = {'golssof'}
FEATS = {'D': ['xg', 'xa', 'chutes', 'chancescri', 'dribles', 'passes', 'lancamentos', 'desarmes', 'intercep', 'cortes', 'bloqueios', 'recup', 'faltas'],
         'M': ['xg', 'xa', 'chutes', 'chutesgol', 'chancescri', 'grandeschancescri', 'dribles', 'passes', 'lancamentos', 'desarmes', 'intercep', 'cortes', 'bloqueios', 'recup', 'faltas'],
         'A': ['xg', 'xa', 'chutes', 'chutesgol', 'chancescri', 'grandeschancescri', 'dribles', 'passes', 'lancamentos', 'desarmes', 'intercep', 'recup', 'faltas'],
         'G': ['defesas', 'pctdefesas', 'cruzamentos', 'libero', 'passes']}
# arquétipos: kind -> lista de (nome, [chaves])
ARQ = {
    'ST': [('Centroavante finalizador', ['xg', 'chutes', 'chutesgol']), ('Centroavante criador', ['xa', 'chancescri', 'grandeschancescri']),
           ('Centroavante driblador', ['dribles']), ('Centroavante de pressão', ['recupataque', 'recup', 'desarmes']), ('Pivô construtor', ['passes', 'lancamentos'])],
    'W': [('Ponta finalizador', ['xg', 'chutes', 'chutesgol']), ('Ponta criador', ['xa', 'chancescri', 'grandeschancescri']),
          ('Ponta driblador', ['dribles']), ('Ponta de pressão', ['recupataque', 'recup', 'desarmes']), ('Ponta construtor', ['passes', 'lancamentos'])],
    'AM': [('Meia finalizador', ['xg', 'chutes', 'chutesgol']), ('Meia criador', ['xa', 'chancescri', 'grandeschancescri']),
           ('Meia driblador', ['dribles']), ('Meia de pressão', ['recupataque', 'recup', 'desarmes']), ('Meia armador', ['passes', 'lancamentos', 'quebralinha'])],
    'CM': [('Meia chegador', ['xg', 'chutes']), ('Meia criador', ['xa', 'chancescri', 'grandeschancescri']), ('Meia driblador', ['dribles']),
           ('Volante destruidor', ['desarmes', 'intercep', 'recup']), ('Meia armador', ['passes', 'lancamentos', 'quebralinha'])],
    'DM': [('Volante chegador', ['xg', 'chutes']), ('Volante criador', ['xa', 'chancescri']), ('Volante destruidor', ['desarmes', 'intercep', 'recup']),
           ('Volante armador', ['passes', 'lancamentos', 'quebralinha']), ('Volante de cobertura', ['cortes', 'bloqueios', 'intercep'])],
    'CB': [('Zagueiro marcador', ['desarmes', 'intercep']), ('Zagueiro de área', ['cortes', 'bloqueios']),
           ('Zagueiro de saída de bola', ['passes', 'lancamentos', 'quebralinha'])],
    'FB': [('Lateral ofensivo', ['xa', 'chancescri', 'dribles']), ('Lateral defensivo', ['desarmes', 'intercep', 'cortes']),
           ('Lateral construtor', ['passes', 'quebralinha', 'lancamentos'])],
    'G': [('Goleiro líbero', ['libero', 'passes']), ('Goleiro de bolas aéreas', ['cruzamentos']), ('Goleiro pegador', ['defesas', 'pctdefesas', 'golsevit'])],
}
MIN_PCT, MIN_SIM, PAR = 300, 600, 900


def season_short(y, liga):
    return str(y) if liga == 'brasileirao' else f'{str(y)[2:]}/{str(y + 1)[2:]}'


def build(entries):
    """entries: dicts do build_players (l, y, pid, pos, name, full, t, ll). Retorna {(liga, y, id): pf}."""
    known = {}
    for e in entries:
        if e['pid'].startswith('f') and e['pid'][1:].isdigit() and e.get('pos'):
            known[(e['l'], e['y'], int(e['pid'][1:]))] = e
    rows = []  # jogadores-temporada com estatísticas
    for f in sorted(glob.glob(os.path.join(RAW, '*.json'))):
        d = json.load(open(f))
        y = int(d['temporada'][:4])
        for sid, j in d['jogadores'].items():
            sid = int(sid)
            if (j.get('m') or 0) < MIN_PCT or (j['s'].get('passes') is None and j['s'].get('defesas') is None):
                continue
            k = known.get((d['liga'], y, sid))
            rows.append({'l': d['liga'], 'y': y, 'id': sid, 'n': j['n'], 't': j['t'], 'm': j['m'], 's': j['s'], 'pos': j.get('pos') or [],
                         'kind': KIND.get(k['pos']) if k else None})
    # posição FotMob (id numérico) -> tipo, aprendida pelos jogadores com posição conhecida
    votes = collections.defaultdict(collections.Counter)
    for r in rows:
        if r['kind']:
            for p in r['pos']:
                votes[p][r['kind']] += 1
    pmap = {p: c.most_common(1)[0][0] for p, c in votes.items()}
    keep = []
    for r in rows:
        if not r['kind'] and r['pos']:
            r['kind'] = pmap.get(r['pos'][0])
        if r['kind']:
            r['g'] = GROUP[r['kind']]
            keep.append(r)
    rows = keep
    # percentis por liga-temporada-grupo
    pool = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rows:
        for k, v in r['s'].items():
            if v is not None:
                pool[(r['l'], r['y'], r['g'])][k].append(v)
    for k in pool.values():
        for a in k.values():
            a.sort()

    def pct(v, arr, inv=False):
        n = len(arr)
        lo = np.searchsorted(arr, v, 'left'); hi = np.searchsorted(arr, v, 'right')
        p = 100 * (lo + 0.5 * (hi - lo)) / n
        return round(100 - p if inv else p)

    for r in rows:
        P = {}
        pl = pool[(r['l'], r['y'], r['g'])]
        for k, v in r['s'].items():
            if v is not None and len(pl[k]) >= 8:
                P[k] = pct(v, pl[k], k in INVERT)
        r['P'] = P
        shown = []
        for label, keys in SHOW[r['g']]:
            for key in keys.split('|'):
                if key in P:
                    shown.append([label, P[key], round(r['s'][key], 2)]); break
        r['shown'] = shown
        best, bs = None, -1
        for nome, ks in ARQ[r['kind']]:
            vs = [P[k] for k in ks if k in P]
            if vs and sum(vs) / len(vs) > bs:
                best, bs = nome, sum(vs) / len(vs)
        r['arq'] = best if best and bs >= 55 else {'ST': 'Centroavante versátil', 'W': 'Ponta versátil', 'AM': 'Meia versátil', 'CM': 'Meia versátil', 'DM': 'Volante versátil',
                                                    'CB': 'Zagueiro versátil', 'FB': 'Lateral versátil', 'G': 'Goleiro versátil'}[r['kind']]
    # similaridade (cosseno sobre z-scores), dentro do mesmo tipo
    sims = {}
    for kind in ARQ:
        rk = [r for r in rows if r['kind'] == kind and r['m'] >= MIN_SIM]
        if len(rk) < 8:
            continue
        g = GROUP[kind]; fs = FEATS[g]
        X = np.array([[r['s'].get(f) if r['s'].get(f) is not None else np.nan for f in fs] for r in rk], dtype=float)
        ok = np.mean(~np.isnan(X), axis=0) >= .8
        X = X[:, ok]
        mu = np.nanmean(X, axis=0); sd = np.nanstd(X, axis=0); sd[sd == 0] = 1
        Z = np.nan_to_num((X - mu) / sd)
        Z /= np.linalg.norm(Z, axis=1, keepdims=True) + 1e-9
        S = Z @ Z.T
        for i, r in enumerate(rk):
            order = np.argsort(-S[i]); out, seen = [], {r['id']}
            for j in order:
                o = rk[j]
                if o['id'] in seen:
                    continue
                seen.add(o['id'])
                out.append([o['n'], o['l'], o['y'], o['t'], int(round(100 * max(0, S[i, j]))), o['id']])
                if len(out) == 6:
                    break
            sims[(r['l'], r['y'], r['id'])] = out
    res = {}
    for r in rows:
        key = (r['l'], r['y'], r['id'])
        res[key] = {'a': r['arq'], 'p': r['shown'], 's': sims.get(key, []), 'par': r['m'] < PAR, 'src': 'fotmob'}
    return res
