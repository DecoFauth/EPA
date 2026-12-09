#!/usr/bin/env python3
"""Métrica de goleiros (gols evitados) para as ligas do FotMob, no mesmo formato da Premier League.

gols evitados = xG sofrido pelo time com o goleiro em campo - gols sofridos.
xG sofrido do goleiro = xG sofrido do time x (minutos do goleiro / minutos do time).
'adj' = valor encolhido por 38 jogos, mesmo K da Premier League.
Saída: docs/data/goleiros-<liga>.json  {"updated":..., "<temporada>": [goleiros]}
"""
import json, os, subprocess, datetime, glob, re, sys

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


def season_label(path):
    m = re.search(r'-(\d{4})(?:-(\d{4}))?\.json$', path)
    return f'{m.group(1)}-{m.group(2)}' if m.group(2) else m.group(1)


def build(lid, sid):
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
    # Goleiros que o ranking de gols sofridos omite (poucos minutos ou minutos divididos): entram só com minutos e xG sofrido
    have = {o['fotmob_id'] for o in out}
    tmin = {}
    for r in cs:
        tmin[r['TeamId']] = tmin.get(r['TeamId'], 0) + (r['MinutesPlayed'] or 0)
    for r in cs:
        tid, mins = r['TeamId'], r['MinutesPlayed']
        if r['ParticiantId'] in have or tid not in teams or not mins:
            continue
        xga, mp = teams[tid]
        out.append({'name': r['ParticipantName'], 'team': r.get('TeamName', str(tid)), 'n90': round(mins / 90, 2), 'saves': None,
                    'gc': None, 'xgc': round(xga * mins / max(mp * 90, tmin[tid]), 2) if mp else None, 'prev': None, 'adj': None,
                    'fotmob_id': r['ParticiantId']})
    return sorted(out, key=lambda x: (x['adj'] is None, -(x['adj'] or 0)))


for lig in (sys.argv[1:] or LIGAS):
    res = {'updated': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='minutes')}
    for p in sorted(glob.glob(os.path.join(D, f'{lig}-[0-9]*.json')), reverse=True):
        meta = json.load(open(p))
        lst = build(meta['source_league_id'], meta['source_season_id'])
        lab = season_label(p)
        print(lig, lab, None if lst is None else len(lst))
        if lst:
            res[lab] = lst
    json.dump(res, open(os.path.join(D, f'goleiros-{lig}.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
