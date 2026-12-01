#!/usr/bin/env python3
"""Coleta o Brasileirão no FotMob e calcula EPA usando build() original de epa.py.

Não altera pesos, parâmetros ou fórmulas do EPA. Gera um JSON independente em
 docs/data/brasileirao-<temporada>.json para não sobrescrever os dados atuais.
"""
from __future__ import annotations
import argparse, json, re, time
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
import requests
from epa import build, W, DRAW, OFF_SHARE, PTS, REPLACEMENT, MIN90

BASE = "https://www.fotmob.com/api/data"
LEAGUE_ID = 268
# Campo principal do EPA -> ID do leaderboard FotMob -> qual valor usar na linha.
STAT_FIELDS = {
    "goals": ("goals", "statValue"),
    "assists": ("goal_assist", "statValue"),
    "xg": ("expected_goals", "statValue"),
    "xa": ("expected_assists", "statValue"),
    "minutes": ("mins_played", "statValue"),
    "tkl": ("total_tackle", "substatValue"),
    "clearances": ("effective_clearance", "substatValue"),
    "blocks": ("outfielder_block", "substatValue"),
    "interceptions": ("interception", "substatValue"),
}


# Posições oficiais do FotMob
POSITION_MAP = {
    "1": "MF",
    "11": "GK",
    "32": "RB",
    "33": "CB",
    "34": "CB",
    "35": "CB",
    "36": "CB",
    "37": "CB",
    "38": "LB",
    "39": "LWB",
    "62": "RWB",
    "64": "DM",
    "65": "DM",
    "66": "DM",
    "68": "LWB",
    "72": "RM",
    "73": "CM",
    "74": "CM",
    "75": "CM",
    "76": "CM",
    "77": "CM",
    "78": "LM",
    "82": "RW",
    "83": "RW",
    "84": "RW",
    "85": "AM",
    "86": "AM",
    "87": "AM",
    "88": "LW",
    "103": "RW",
    "104": "ST",
    "105": "ST",
    "106": "ST",
    "107": "LW",
    "115": "ST",
}

class FotMob:
    def __init__(self, delay=0.55):
        self.delay = max(0.4, float(delay))
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (compatible; EPA data collector)",
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://www.fotmob.com/",
        })
    def get(self, endpoint, params=None):
        time.sleep(self.delay)
        r = self.session.get(f"{BASE}/{endpoint}", params=params or {}, timeout=40)
        r.raise_for_status()
        payload = r.json()
        if not isinstance(payload, dict):
            raise ValueError(f"Resposta inesperada em {endpoint}: {type(payload).__name__}")
        if payload.get("action", {}).get("notFound"):
            raise RuntimeError(f"FotMob retornou notFound em {endpoint}: {r.url}")
        return payload



# Consulta a posição oficial do jogador no perfil do FotMob.
# O cache evita consultar o mesmo jogador mais de uma vez.
POSITION_PROFILE_CACHE = {}

def resolve_position(client, player_id, position_id):
    mapped = POSITION_MAP.get(str(position_id))

    if mapped:
        return mapped

    cache_key = str(player_id)

    if cache_key in POSITION_PROFILE_CACHE:
        return POSITION_PROFILE_CACHE[cache_key]

    if client is None:
        # modo snapshot: sem acesso à API; posição fica em "—" quando o ID não está mapeado
        POSITION_PROFILE_CACHE[cache_key] = "—"
        return "—"

    try:
        profile = client.get("playerData", {"id": player_id})
        description = profile.get("positionDescription", {})
        positions = description.get("positions", [])

        primary = next(
            (p for p in positions if p.get("isMainPosition")),
            positions[0] if positions else None
        )

        if primary:
            position = primary.get("strPosShort", {}).get("label")
        else:
            position = description.get("primaryPosition", {}).get("label")

        generic_positions = {
            "goalkeeper": "GK",
            "defender": "DEF",
            "midfielder": "MF",
            "forward": "FWD"
        }

        if position:
            position = generic_positions.get(
                position.lower(),
                position.upper()
            )
        else:
            position = "—"

    except Exception as e:
        print(f"Não foi possível identificar posição do jogador {player_id}: {e}")
        position = "—"

    POSITION_PROFILE_CACHE[cache_key] = position
    return position


def val(obj):
    if isinstance(obj, dict): return obj.get("value")
    return obj

def season_id_from_catalog(payload, season_name):
    data = payload.get("data", payload)
    seasons = data.get("seasons", [])
    for s in seasons:
        if str(s.get("name", "")).strip() == str(season_name).strip():
            return s.get("id")
    # Compatibilidade com respostas que usem outra chave de nome.
    for s in seasons:
        label = str(s.get("name") or s.get("seasonName") or s.get("title") or "")
        if label.startswith(str(season_name)):
            return s.get("id")
    raise RuntimeError(f"Temporada {season_name} não encontrada no catálogo. Temporadas: {seasons}")

def get_rows(payload):
    data = payload.get("data", payload)
    rows = data.get("statsData", [])
    if not isinstance(rows, list):
        raise RuntimeError("FotMob não retornou statsData como lista.")
    return rows

def find_standing_rows(obj):
    """Localiza table.all / table.total em respostas com pequenas variações de formato."""
    found = []
    def walk(x):
        if isinstance(x, dict):
            table = x.get("table")
            if isinstance(table, dict):
                for key in ("all", "total", "overall"):
                    rows = table.get(key)
                    if isinstance(rows, list) and rows and all(isinstance(r, dict) for r in rows):
                        if any(any(k in r for k in ("wins", "draws", "losses", "played")) for r in rows):
                            found.append(rows)
            # Algumas respostas expõem a tabela diretamente.
            if isinstance(x.get("all"), list):
                rows=x["all"]
                if rows and all(isinstance(r,dict) for r in rows) and any("wins" in r for r in rows):
                    found.append(rows)
            for v in x.values(): walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    walk(obj)
    return max(found, key=len) if found else []

def team_identity(row):
    team = row.get("team") or row.get("participant") or row.get("teamData") or {}
    if isinstance(team, dict):
        tid = team.get("id") or team.get("teamId") or row.get("teamId") or row.get("id")
        name = team.get("name") or team.get("shortName") or row.get("teamName") or row.get("name")
    else:
        tid = row.get("teamId") or row.get("id")
        name = str(team) if team else row.get("teamName")
    return tid, name

def parse_records(league_payload):
    rows = find_standing_rows(league_payload)
    rec, names = {}, {}
    for row in rows:
        tid, name = team_identity(row)
        wins = row.get("wins", row.get("W"))
        draws = row.get("draws", row.get("D"))
        losses = row.get("losses", row.get("L"))
        if tid is None or wins is None or draws is None or losses is None:
            continue
        rec[str(tid)] = [int(wins), int(draws), int(losses)]
        if name: names[str(tid)] = name
    if not rec:
        raise RuntimeError(
            "Não consegui localizar a tabela com vitórias/empates/derrotas na resposta de /leagues. "
            "O coletor parou para não calcular EPA com resultados incorretos. "
            "A resposta bruta foi salva em data/fotmob/raw_league_response.json."
        )
    return rec, names

# ---------------------------------------------------------------------------
# Defesa de quem NÃO aparece nos rankings defensivos do FotMob.
# Os rankings listam só jogadores "qualificados" (cerca de metade do elenco); quem
# ficou de fora vinha como 0. A página do jogador (playerStats) traz os totais da
# temporada para qualquer um.
# ---------------------------------------------------------------------------
DEF_FIELDS = ("tkl", "clearances", "blocks", "interceptions")
PAGE_TITLES = {"tkl": "tackles", "interceptions": "interceptions",
               "blocks": "blocked scoring attempt", "clearances": "clearances"}
MIN90_FETCH = 1.0   # só busca na página quem tem pelo menos 1 jogo de 90 minutos
CACHE_DIR = Path("data/fotmob/cache")


def find_entry(stat_seasons, season_name, league_id):
    """Código (entryId) da liga/temporada na lista de temporadas do jogador."""
    for s in stat_seasons or []:
        if str(s.get("seasonName")) == str(season_name):
            for t in s.get("tournaments", []):
                if t.get("tournamentId") == league_id:
                    return t.get("entryId")
    return None


def parse_defense(payload):
    """Extrai os quatro totais defensivos de uma resposta playerStats."""
    found = {}

    def walk(o):
        if isinstance(o, dict):
            title = str(o.get("title", "")).strip().lower()
            if "statValue" in o:
                for field, want in PAGE_TITLES.items():
                    if title == want and field not in found:
                        try:
                            found[field] = float(o["statValue"])
                        except (TypeError, ValueError):
                            pass
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(payload)
    return found


def fetch_player_defense(client, player_id, season_name, league_id):
    """Totais defensivos da temporada na página do jogador. None = sem registro dessa liga/temporada."""
    profile = client.get("playerData", {"id": player_id})
    entry = find_entry(profile.get("statSeasons"), season_name, league_id)
    if entry is None:
        return None
    return parse_defense(client.get("playerStats", {"playerId": player_id, "seasonId": entry}))


def complete_defense(client, players, season_name, league_id, ttl_days=None, max_fail=0.03):
    cache_file = CACHE_DIR / f"player_defense_{season_name}.json"
    cache = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.exists() else {}
    today = datetime.now(timezone.utc).date()
    todo = []
    for p in players.values():
        miss = [k for k in DEF_FIELDS if k not in p["source"]]
        if not miss or POSITION_MAP.get(str(p.get("position_id"))) == "GK":
            continue
        if p["source"].get("minutes", 0) / 90 < MIN90_FETCH:
            continue
        todo.append((p, miss))
    print(f"      defesa ausente nos rankings: {len(todo)} jogadores com 1+ jogo de 90")
    fetched = reused = no_data = failed = 0
    for p, miss in todo:
        c = cache.get(str(p["fotmob_id"]))
        fresh = c is not None and (ttl_days is None or (today - date.fromisoformat(c["fetched"])).days <= ttl_days)
        if fresh:
            reused += 1
        else:
            try:
                got = fetch_player_defense(client, p["fotmob_id"], season_name, league_id)
            except Exception as e:
                failed += 1
                print(f"      falha em {p['name']} ({p['fotmob_id']}): {e}")
                continue
            ok = got is not None and all(k in got for k in DEF_FIELDS)
            c = {"fetched": today.isoformat(), "no_data": not ok, **(got if ok else {})}
            cache[str(p["fotmob_id"])] = c
            fetched += 1
        if c.get("no_data"):
            no_data += 1          # sem registro ou resposta incompleta: NÃO preenche com zero inventado
            continue
        for k in miss:
            p["source"][k] = float(c[k])
        p["defense_completed"] = True
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(cache, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    print(f"      página do jogador: {fetched} buscados, {reused} do cache, {no_data} sem dados completos, {failed} falhas")
    if todo and failed / len(todo) > max_fail:
        raise RuntimeError(f"{season_name}: {failed} de {len(todo)} consultas falharam; cálculo interrompido para não gravar zeros incorretos.")
    return {"completed": sum(1 for p, _ in todo if p.get("defense_completed")), "no_data": no_data}


def validate_against_lists(client, players, season_name, league_id, n):
    """Compara os totais da página do jogador com os dos rankings, para quem aparece nos dois."""
    cand = sorted((p for p in players.values()
                   if all(k in p["source"] for k in DEF_FIELDS) and p["source"].get("minutes", 0) / 90 >= 10
                   and POSITION_MAP.get(str(p.get("position_id"))) != "GK"), key=lambda p: p["fotmob_id"])
    cand = cand[::max(1, len(cand) // n)][:n]
    ratios = {k: [] for k in DEF_FIELDS}
    for p in cand:
        got = fetch_player_defense(client, p["fotmob_id"], season_name, league_id)
        for k in DEF_FIELDS:
            if got and k in got and p["source"][k] > 0:
                ratios[k].append(got[k] / p["source"][k])
    print(f"      VALIDAÇÃO ({len(cand)} jogadores presentes nos dois): razão página/ranking (1,00 = igual)")
    for k, v in ratios.items():
        if v:
            v = sorted(v)
            m = v[len(v) // 2]
            print(f"        {k:14s} n={len(v):2d} mediana={m:.2f} mín={v[0]:.2f} máx={v[-1]:.2f}" + ("   <-- ATENÇÃO: definições diferentes" if abs(m - 1) > 0.1 else ""))


def apply_snapshot_defense(players, snapshot):
    """Completa a defesa com os totais da página do jogador coletados no navegador (snapshot)."""
    extra = snapshot.get("defense_from_player_page", {})
    completed = no_data = 0
    for p in players.values():
        miss = [k for k in DEF_FIELDS if k not in p["source"]]
        if not miss or POSITION_MAP.get(str(p.get("position_id"))) == "GK":
            continue
        if p["source"].get("minutes", 0) / 90 < MIN90_FETCH:
            continue
        if "tkl" in p["source"]:
            continue   # está nos rankings (qualificado): os rankings só listam valores >= 1, então ausência = 0 de fato
        got = extra.get(str(p["fotmob_id"]))
        if got and all(k in got for k in DEF_FIELDS):
            for k in miss:
                p["source"][k] = float(got[k])
            p["defense_completed"] = True
            completed += 1
        else:
            no_data += 1          # sem dado: NÃO preenche com zero inventado
    print(f"      defesa pelo snapshot: {completed} completados, {no_data} sem dados completos")
    return {"completed": completed, "no_data": no_data}


def disambiguate(epa_players):
    """Nomes repetidos no mesmo time ganham a posição (ou um número) para não colidirem."""
    for rodada in (0, 1):
        cnt = Counter((p["name"], p["team"]) for p in epa_players)
        idx = Counter()
        for p in epa_players:
            k = (p["name"], p["team"])
            if cnt[k] > 1:
                idx[k] += 1
                p["name"] = p["full"] = (f'{p["name"]} ({p["pos"]})' if rodada == 0 else f'{p["name"]} #{idx[k]}')


def process_season(client, season_name, league_id, out_dir, validate=0, fetch_missing=True, cache_ttl_days=None, snapshot=None, slug="brasileirao", competition="Brasileirão Série A"):
    safe_season=str(season_name).replace("/","-")
    raw=Path("data/fotmob/raw")/f"{slug}_{safe_season}"
    raw.mkdir(parents=True,exist_ok=True)
    print(f"\n========== {competition.upper()} {season_name} ==========")
    print(f"[1/4] Identificando temporada {season_name}...")
    if snapshot is not None:
        if str(snapshot.get("seasonName")) != str(season_name) or int(snapshot.get("league", league_id)) != int(league_id):
            raise RuntimeError(f"Snapshot é de {snapshot.get('seasonName')} / liga {snapshot.get('league')}, não de {season_name} / {league_id}.")
        season_id=int(snapshot["seasonId"])
        print(f"      Modo snapshot (coletado em {snapshot.get('collectedAt')}). ID interno FotMob: {season_id}")
    else:
        season_catalog=client.get("leagueseasondeepstats",{"id":league_id,"type":"players"})
        (raw/"season_catalog.json").write_text(json.dumps(season_catalog,ensure_ascii=False,indent=2),encoding="utf-8")
        season_id=season_id_from_catalog(season_catalog,season_name)
        print(f"      ID interno FotMob: {season_id}")

    print("[2/4] Baixando estatísticas dos jogadores...")
    players={}
    for field,(stat_id,value_key) in STAT_FIELDS.items():
        if snapshot is not None:
            if stat_id not in snapshot["stats"]: raise RuntimeError(f"Snapshot sem a estatística {stat_id}.")
            rows=snapshot["stats"][stat_id]
        else:
            payload=client.get("leagueseasondeepstats",{"id":league_id,"season":season_id,"type":"players","stat":stat_id})
            (raw/f"{stat_id}.json").write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
            rows=get_rows(payload)
        print(f"      {field}: {len(rows)} linhas")
        for row in rows:
            pid=row.get("id")
            if pid is None: continue
            player=players.setdefault(str(pid),{"fotmob_id":pid,"name":row.get("name"),"team_id":row.get("teamId"),"position_id":row.get("position"),"source":{}})
            raw_value=val(row.get(value_key))
            if raw_value is not None: player["source"][field]=float(raw_value)
            if player.get("team_id") is None: player["team_id"]=row.get("teamId")
            if player.get("position_id") is None: player["position_id"]=row.get("position")
    players={pid:player for pid,player in players.items() if player["source"].get("minutes",0)>0}
    if not players: raise RuntimeError(f"Nenhum jogador com minutos foi retornado para {season_name}.")

    completion = {"completed": 0, "no_data": 0}
    if snapshot is not None:
        completion = apply_snapshot_defense(players, snapshot)
    else:
        if validate:
            validate_against_lists(client, players, season_name, league_id, validate)
        if fetch_missing:
            print("      Completando defesa de jogadores ausentes dos rankings...")
            completion = complete_defense(client, players, season_name, league_id, cache_ttl_days)

    print("[3/4] Baixando tabela e resultados da temporada...")
    if snapshot is not None:
        overview_file=raw/"league_overview.json"
        if snapshot.get("overview"):
            league=snapshot["overview"]
        elif overview_file.exists():
            league=json.loads(overview_file.read_text(encoding="utf-8"))
        else:
            raise RuntimeError(f"Falta {overview_file} (tabela e calendário coletados no navegador).")
    else:
        league=client.get("leagues",{"id":league_id,"season":season_name})
        (raw/"league_overview.json").write_text(json.dumps(league,ensure_ascii=False,indent=2),encoding="utf-8")
    rec_by_id,team_names=parse_records(league)
    team_ids={str(player.get("team_id")) for player in players.values() if player.get("team_id") is not None}
    missing=team_ids-set(rec_by_id)
    if missing: raise RuntimeError(f"{season_name}: tabela sem W/D/L para teamId(s): {sorted(missing)}")
    rec={}
    for tid in team_ids:
        team_name=team_names.get(tid)
        if not team_name: raise RuntimeError(f"{season_name}: nome não identificado para teamId {tid}; cálculo interrompido.")
        rec[team_name]=rec_by_id[tid]

    epa_players=[]
    for player in players.values():
        source=player["source"]
        team=team_names.get(str(player["team_id"]))
        if not team: raise RuntimeError(f"Time ausente para jogador {player['name']} ({player['fotmob_id']}).")
        epa_players.append({"fotmob_id":player["fotmob_id"],"name":player["name"],"full":player["name"],"pos":resolve_position(client, player["fotmob_id"], player.get("position_id")),"team":team,
            "n90":source.get("minutes",0)/90,"goals":source.get("goals",0),"assists":source.get("assists",0),
            "xg":source.get("xg",0),"xa":source.get("xa",0),"tkl":source.get("tkl",0),
            "clr":source.get("clearances",0)+source.get("blocks",0)+source.get("interceptions",0),"_dc":bool(player.get("defense_completed"))})
    disambiguate(epa_players)
    assert W==dict(goals=.5,assists=.3,xg=.1,xa=.1,tkl=.3,clr=.23)
    assert (DRAW,OFF_SHARE,PTS,REPLACEMENT,MIN90)==(.33,.5,3,.013,1.0)
    result=build(epa_players,rec)

    # Adiciona IDs ao resultado sem alterar os cálculos do EPA
    ids_por_jogador = {
        (p["name"], p["team"]): p["fotmob_id"]
        for p in epa_players
    }
    dc_ids = {p["fotmob_id"] for p in epa_players if p.get("_dc")}
    for p in result["players"]:
        p["fotmob_id"] = ids_por_jogador.get((p["name"], p["team"]))
        if p["fotmob_id"] in dc_ids:
            p["dc"] = 1

    result.update({"competition":competition,"season":str(season_name),"source":"FotMob","collection_mode":"browser_snapshot" if snapshot is not None else "api","snapshot_collected_at":(snapshot or {}).get("collectedAt"),
        "source_league_id":league_id,"source_season_id":season_id,
        "methodology":"EPA original preservado; fonte e mapeamento dos dados FotMob.",
        "coverage":{"players_with_minutes":len(epa_players),"teams":len(rec),"team_results":"FotMob league table","defense_completed_from_player_page":completion["completed"],"defense_no_complete_data":completion["no_data"]},
        "notes":["Os rankings defensivos do FotMob listam só jogadores qualificados; os totais de quem ficou de fora vêm da página do jogador (campo dc=1). Quem não teve dados completos ali continua com defesa 0 (veja coverage.defense_no_complete_data).",
        "Nomes repetidos no mesmo time ganham a posição ou um número, para não colidirem.",
        "effective_clearance ainda requer validação de equivalência com clearances do provedor anterior."]})
    out_dir.mkdir(parents=True,exist_ok=True)
    outfile=out_dir/f"{slug}-{safe_season}.json"
    outfile.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    print("[4/4] Concluído.")
    print(f"Arquivo: {outfile}")
    print(f"Jogadores: {len(epa_players)} | Times: {len(rec)} | Partidas equivalentes por time: {result['games']}")
    return {"season":str(season_name),"players":len(epa_players),"teams":len(rec),"games":result["games"],"file":str(outfile)}

def main():
    ap=argparse.ArgumentParser(description="Coleta várias temporadas do Brasileirão e calcula o EPA original.")
    ap.add_argument("--season",default=None,help="Uma temporada (compatibilidade com versão anterior).")
    ap.add_argument("--seasons",default="2026,2025,2024,2023",help="Temporadas separadas por vírgula. Padrão: 2026,2025,2024,2023.")
    ap.add_argument("--league-id",type=int,default=LEAGUE_ID)
    ap.add_argument("--league-slug",default="brasileirao",help="Prefixo dos arquivos de saída (ex.: bundesliga).")
    ap.add_argument("--competition",default="Brasileirão Série A",help="Nome da competição gravado no JSON.")
    ap.add_argument("--delay",type=float,default=0.55)
    ap.add_argument("--out",type=Path,default=Path("docs/data"))
    ap.add_argument("--validate",type=int,default=0,help="Compara N jogadores presentes nos rankings com a página do jogador e imprime as razões.")
    ap.add_argument("--no-fetch-missing",action="store_true",help="Não completa a defesa pela página do jogador (comportamento antigo).")
    ap.add_argument("--from-snapshot",type=Path,default=None,help="Usa um arquivo coletado no navegador (fotmob_AAAA_completo.json) em vez da API. Exige data/fotmob/raw/brasileirao_AAAA/league_overview.json.")
    ap.add_argument("--cache-ttl",type=int,default=5,help="Dias de validade do cache da temporada em andamento (as anteriores não expiram).")
    args=ap.parse_args()
    seasons=[args.season] if args.season else [x.strip() for x in args.seasons.split(",") if x.strip()]
    if not seasons: raise SystemExit("Nenhuma temporada informada.")
    snapshot=None
    if args.from_snapshot:
        snapshot=json.loads(args.from_snapshot.read_text(encoding="utf-8"))
        seasons=[str(snapshot["seasonName"])]
        client=None
    else:
        client=FotMob(args.delay)
    completed=[]
    ano_atual=datetime.now(timezone.utc).year
    for season in seasons:
        ttl=args.cache_ttl if str(season)==str(ano_atual) else None
        completed.append(process_season(client,season,args.league_id,args.out,validate=args.validate,fetch_missing=not args.no_fetch_missing,cache_ttl_days=ttl,snapshot=snapshot,slug=args.league_slug,competition=args.competition))
    print("\n========== RESUMO GERAL ==========")
    for item in completed: print(f"{item['season']}: {item['players']} jogadores | {item['teams']} times | {item['games']} jogos/time")
    print(f"Temporadas concluídas: {len(completed)} de {len(seasons)}")
    print("EPA: fórmula original preservada em todas as temporadas.")

if __name__=="__main__":
    main()
