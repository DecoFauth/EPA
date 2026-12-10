#!/usr/bin/env python3
"""Métrica de goleiros (gols evitados) para as ligas do FotMob, no mesmo formato da Premier League.

gols evitados = xG sofrido pelo time com o goleiro em campo - gols sofridos.
xG sofrido do goleiro = xG sofrido do time x (minutos do goleiro / minutos do time).
'adj' = valor encolhido por 38 jogos, mesmo K da Premier League.
Saída: docs/data/goleiros-<liga>.json  {"updated":..., "<temporada>": [goleiros]}
"""
import json, os, subprocess, datetime, glob, re, sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(ROOT, 'docs', 'data')
GK_K = 141
LIGAS = ['bundesliga', 'laliga', 'serie-a', 'ligue-1', 'belgica', 'brasileirao']


def get(lid, sid, stat):
    out = subprocess.run(['curl', '-sS', '--compressed', '-A', 'Mozilla/5.0', '-f',
                          f'https://data.fotmob.com/stats/{lid}/season/{sid}/{stat}.json'], capture_output=True, text=True)
    if out.returncode:
        return None
    try:
        return json.loads(out.stdout)['TopLists'][0]['StatList']
    except Exception:
        return None


SLUG = {'bundesliga': 'bundesliga', 'laliga': 'laliga', 'serie-a': 'serie', 'ligue-1': 'ligue-1', 'belgica': 'first-division', 'brasileirao': 'serie'}


def page(url):
    t = subprocess.run(['curl', '-sSL', '--compressed', '-A', 'Mozilla/5.0', url], capture_output=True, text=True).stdout
    m = re.search(r'__NEXT_DATA__[^>]*>(.*?)</script>', t, re.S)
    return json.loads(m.group(1))['props']['pageProps'] if m else None


def match_gks(url):
    """Goleiros de uma partida: {id: (nome, time, minutos, defesas, gols sofridos)}."""
    pp = page('https://www.fotmob.com/match/' + url.split('#')[1])
    res = {}
    for v in ((pp or {}).get('content', {}).get('playerStats') or {}).values():
        if not v.get('isGoalkeeper') or not v.get('stats'):
            continue
        top = v['stats'][0]['stats']
        g = lambda k: (top.get(k) or {}).get('stat', {}).get('value') or 0
        if g('Minutes played'):
            res[v['id']] = (v['name'], v['teamId'], g('Minutes played'), g('Saves'), g('Goals conceded'))
    return res


def team_gks(lig, lid, season_param, team_ids):
    """Soma, jogo a jogo, minutos/defesas/gols sofridos dos goleiros dos times pedidos."""
    pp = page(f'https://www.fotmob.com/leagues/{lid}/overview/{SLUG[lig]}?season={season_param}')
    if not pp:
        return {}
    ms = [m for m in pp['fixtures']['allMatches'] if m['status'].get('finished') and
          (int(m['home']['id']) in team_ids or int(m['away']['id']) in team_ids)]
    tot = {}
    with ThreadPoolExecutor(8) as ex:
        for r in ex.map(lambda m: match_gks(m['pageUrl']), ms):
            for pid, (nm, tid, mins, sv, gc) in r.items():
                if tid in team_ids:
                    a = tot.setdefault(pid, [nm, tid, 0, 0, 0])
                    a[2] += mins; a[3] += sv; a[4] += gc
    return tot


def season_label(path):
    m = re.search(r'-(\d{4})(?:-(\d{4}))?\.json$', path)
    return f'{m.group(1)}-{m.group(2)}' if m.group(2) else m.group(1)


def build(lid, sid, lig=None, season_param=None):
    gc, sv, tx = get(lid, sid, 'goals_conceded'), get(lid, sid, 'saves'), get(lid, sid, 'expected_goals_conceded_team')
    cs = get(lid, sid, 'clean_sheet') or []
    if not (gc and tx):
        return None
    teams = {t['TeamId']: (t['StatValue'], t['MatchesPlayed']) for t in tx}
    saves = {r['ParticiantId']: r['SubStatValue'] for r in (sv or [])}
    out = []
    for r in gc:
        tid, mins = r['TeamId'], r['MinutesPlayed']
        if tid not in teams or not mins:
            continue
        xga, mp = teams[tid]
        n90 = mins / 90
        xgc = xga * mins / (mp * 90) if mp else 0
        g = int(r['SubStatValue'])
        prev = xgc - g
        out.append({'name': r['ParticipantName'], 'team': r['TeamName'] if 'TeamName' in r else str(tid), 'n90': round(n90, 2),
                    'saves': int(saves.get(r['ParticiantId'], 0)), 'gc': g, 'xgc': round(xgc, 2), 'prev': round(prev, 2),
                    'adj': round(38 * prev / (n90 + GK_K), 2), 'fotmob_id': r['ParticiantId']})
    # Goleiros que o ranking de gols sofridos omite (poucos minutos ou minutos divididos): somados jogo a jogo
    have = {o['fotmob_id'] for o in out}
    miss = [r for r in cs if r['ParticiantId'] not in have and r['TeamId'] in teams and r['MinutesPlayed']]
    if miss and lig:
        tids = {r['TeamId'] for r in miss}
        tot = team_gks(lig, lid, season_param, tids)
        tmin = {}
        for pid, (nm, tid, mins, sv, g) in tot.items():
            tmin[tid] = tmin.get(tid, 0) + mins
        names = {r['TeamId']: r.get('TeamName', str(r['TeamId'])) for r in cs}
        for pid, (nm, tid, mins, sv, g) in tot.items():
            if pid in have or mins < 1:
                continue
            xga, mp = teams[tid]
            xgc = xga * mins / max(mp * 90, tmin[tid])
            out.append({'name': nm, 'team': names.get(tid, str(tid)), 'n90': round(mins / 90, 2), 'saves': int(sv), 'gc': int(g),
                        'xgc': round(xgc, 2), 'prev': round(xgc - g, 2), 'adj': round(38 * (xgc - g) / (mins / 90 + GK_K), 2),
                        'fotmob_id': pid})
    return sorted(out, key=lambda x: (x['adj'] is None, -(x['adj'] or 0)))


ATUAL = '--atual' in sys.argv  # só a temporada mais recente (rotina diária); preserva as anteriores
for lig in ([a for a in sys.argv[1:] if not a.startswith('--')] or LIGAS):
    dest = os.path.join(D, f'goleiros-{lig}.json')
    res = json.load(open(dest)) if ATUAL and os.path.exists(dest) else {}
    res['updated'] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='minutes')
    arqs = sorted(glob.glob(os.path.join(D, f'{lig}-[0-9]*.json')), reverse=True)
    for p in (arqs[:1] if ATUAL else arqs):
        meta = json.load(open(p))
        sp = season_label(p)
        lst = build(meta['source_league_id'], meta['source_season_id'], lig, sp.replace('-', '%2F'))
        print(lig, sp, None if lst is None else len(lst))
        if lst:
            res[sp] = lst
    json.dump(res, open(dest, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
