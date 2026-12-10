#!/usr/bin/env python3
"""Coleta, no FotMob, as estatísticas por jogador usadas no estilo de jogo (percentis e similares).
Saída bruta: data/fotmob/estilo/<liga>-<temporada>.json (não publicada no site).
"""
import json, os, re, subprocess, sys, datetime
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'data', 'fotmob', 'estilo')
LIGAS = {  # slug: (id, slug do FotMob, [parâmetros de temporada])
    'premier-league': (47, 'premier-league', ['2026%2F2027', '2025%2F2026', '2024%2F2025', '2023%2F2024']),
    'bundesliga': (54, 'bundesliga', ['2026%2F2027', '2025%2F2026', '2024%2F2025', '2023%2F2024']),
    'laliga': (87, 'laliga', ['2026%2F2027', '2025%2F2026', '2024%2F2025', '2023%2F2024']),
    'serie-a': (55, 'serie', ['2026%2F2027', '2025%2F2026', '2024%2F2025', '2023%2F2024']),
    'ligue-1': (53, 'ligue-1', ['2026%2F2027', '2025%2F2026', '2024%2F2025', '2023%2F2024']),
    'belgica': (40, 'first-division', ['2026%2F2027', '2025%2F2026', '2024%2F2025', '2023%2F2024']),
    'brasileirao': (268, 'serie', ['2026', '2025', '2024', '2023']),
}
# nome do ranking no FotMob -> (chave, tipo): 'p90' já vem por 90 min; 'tot' é total (dividimos pelos minutos); 'abs' fica como está
BOARDS = {
    'expected_goals_per_90': ('xg', 'p90'), 'expected_assists_per_90': ('xa', 'p90'), 'goals_per_90': ('gols', 'p90'),
    'total_scoring_att': ('chutes', 'p90'), 'ontarget_scoring_att': ('chutesgol', 'p90'),
    'total_att_assist': ('chancescri', 'tot'), 'big_chance_created': ('grandeschancescri', 'tot'),
    'won_contest': ('dribles', 'p90'), 'accurate_pass': ('passes', 'p90'), 'accurate_long_balls': ('lancamentos', 'p90'),
    'lbp_total': ('quebralinha', 'p90'), 'total_tackle': ('desarmes', 'p90'), 'interception': ('intercep', 'p90'),
    'effective_clearance': ('cortes', 'p90'), 'outfielder_block': ('bloqueios', 'p90'), 'ball_recovery': ('recup', 'p90'),
    'poss_won_att_3rd': ('recupataque', 'p90'), 'defensive_contributions': ('acoesdef', 'p90'), 'fouls': ('faltas', 'p90'),
    'saves': ('defesas', 'p90'), '_save_percentage': ('pctdefesas', 'abs'), '_goals_prevented': ('golsevit', 'tot'),
    'goals_conceded': ('golssof', 'p90'), 'total_high_claim': ('cruzamentos', 'p90'), 'total_keeper_sweeper': ('libero', 'p90'),
    'mins_played': ('min', 'abs'),
}


def curl(url):
    r = subprocess.run(['curl', '-sSL', '--compressed', '-A', 'Mozilla/5.0', url], capture_output=True, text=True)
    return r.stdout


def board(url):
    try:
        return json.loads(curl(url))['TopLists'][0]['StatList']
    except Exception:
        return None


def coletar(slug, lid, fslug, season):
    t = curl(f'https://www.fotmob.com/leagues/{lid}/stats/{fslug}?season={season}')
    m = re.search(r'__NEXT_DATA__[^>]*>(.*?)</script>', t, re.S)
    if not m:
        return None
    pl = json.loads(m.group(1))['props']['pageProps'].get('stats', {}).get('players') or []
    urls = {x['name']: x['fetchAllUrl'] for x in pl if x['name'] in BOARDS}
    with ThreadPoolExecutor(8) as ex:
        res = dict(zip(urls, ex.map(board, urls.values())))
    jog = {}
    for nome, rows in res.items():
        if not rows:
            continue
        chave, tipo = BOARDS[nome]
        for r in rows:
            j = jog.setdefault(r['ParticiantId'], {'n': r['ParticipantName'], 't': r.get('TeamName'), 'pos': r.get('Positions'), 's': {}})
            if r.get('Positions') and not j['pos']:
                j['pos'] = r['Positions']
            mins = r.get('MinutesPlayed') or 0
            v = r['StatValue']
            if tipo == 'tot':
                if chave in ('chancescri', 'grandeschancescri'):
                    j['s'][chave + '_tot'] = v
                else:
                    j['s'][chave] = v
            else:
                j['s'][chave] = v
            if mins:
                j['m'] = max(j.get('m', 0), mins)
    for j in jog.values():  # totais -> por 90
        m = j.get('m') or 0
        for k in ('chancescri', 'grandeschancescri'):
            if k + '_tot' in j['s']:
                j['s'][k] = round(j['s'].pop(k + '_tot') * 90 / m, 3) if m else None
    return {'liga': slug, 'temporada': season.replace('%2F', '-'), 'coletado': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='minutes'),
            'boards': len(urls), 'jogadores': jog}


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    atual = '--atual' in sys.argv  # só a temporada mais recente
    alvo = [a for a in sys.argv[1:] if not a.startswith('--')] or list(LIGAS)
    for slug in alvo:
        lid, fslug, temps = LIGAS[slug]
        for s in (temps[:1] if atual else temps):
            d = coletar(slug, lid, fslug, s)
            if not d:
                print(slug, s, 'falhou'); continue
            json.dump(d, open(os.path.join(OUT, f"{slug}-{d['temporada']}.json"), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            print(slug, d['temporada'], 'boards', d['boards'], 'jogadores', len(d['jogadores']))
