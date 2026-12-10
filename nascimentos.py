#!/usr/bin/env python3
"""Datas de nascimento dos jogadores (FotMob). Incremental: só busca quem ainda não está em data/fotmob/nascimento.json.

Uso: python nascimentos.py [--max N] [--tempo SEGUNDOS]
Os ids vêm dos perfis gerados (docs/data/jogadores) e das estatísticas de estilo (data/fotmob/estilo).
"""
import glob, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
ARQ = os.path.join(ROOT, 'data', 'fotmob', 'nascimento.json')


def ids_alvo():
    ids = set()
    for f in glob.glob(os.path.join(ROOT, 'data', 'fotmob', 'estilo', '*.json')):
        ids.update(int(i) for i in json.load(open(f))['jogadores'])
    for f in glob.glob(os.path.join(ROOT, 'docs', 'data', '*-20*.json')) + glob.glob(os.path.join(ROOT, 'docs', 'data', 'brasileirao-*.json')):
        try:
            for p in json.load(open(f))['players']:
                if p.get('fotmob_id'):
                    ids.add(int(p['fotmob_id']))
        except Exception:
            pass
    return ids


def buscar(i):
    for _ in range(2):
        r = subprocess.run(['curl', '-sSL', '--compressed', '-m', '30', '-A', 'Mozilla/5.0', f'https://www.fotmob.com/players/{i}/x'],
                           capture_output=True)
        m = re.search(rb'__NEXT_DATA__[^>]*>(.*?)</script>', r.stdout, re.S)
        if m:
            try:
                b = json.loads(m.group(1))['props']['pageProps']['data'].get('birthDate') or {}
                t = (b.get('utcTime') or '')[:10]
                return i, (t if re.match(r'\d{4}-\d\d-\d\d', t) else '')
            except Exception:
                pass
    return i, None  # falha: tenta de novo na próxima


if __name__ == '__main__':
    mx = int(sys.argv[sys.argv.index('--max') + 1]) if '--max' in sys.argv else 10**9
    limite = float(sys.argv[sys.argv.index('--tempo') + 1]) if '--tempo' in sys.argv else 1e9
    cache = json.load(open(ARQ)) if os.path.exists(ARQ) else {}
    falta = sorted(i for i in ids_alvo() if str(i) not in cache)[:mx]
    print('faltam', len(falta), 'de', len(ids_alvo()))
    t0, ok = time.time(), 0
    for k in range(0, len(falta), 64):
        if time.time() - t0 > limite:
            break
        with ThreadPoolExecutor(16) as ex:
            for i, d in ex.map(buscar, falta[k:k + 64]):
                if d is not None:
                    cache[str(i)] = d; ok += 1
        os.makedirs(os.path.dirname(ARQ), exist_ok=True)
        json.dump(cache, open(ARQ, 'w'), separators=(',', ':'))
    print('coletados', ok, 'em', round(time.time() - t0), 's; total', len(cache))
