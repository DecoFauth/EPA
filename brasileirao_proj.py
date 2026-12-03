# Modelo de projeção do Brasileirão
# Implementação separada do modelo original da Premier League.

import math
import random
import bisect
import datetime
import json
import requests
import os

K = 5
BASIS = "xg"


def pmf(l, n=10):
    p = [math.exp(-l)]
    for k in range(1, n + 1):
        p.append(p[-1] * l / k)
    return p


def probs(lh, la):
    ph, pa = pmf(lh), pmf(la)
    w = d = 0.0

    for i, x in enumerate(ph):
        for j, y in enumerate(pa):
            if i > j:
                w += x * y
            elif i == j:
                d += x * y

    t = sum(ph) * sum(pa)
    return w / t, d / t, 1 - (w + d) / t


def ratings(T, k=K, basis=BASIS):
    def tot(s):
        if basis == "xg":
            return s["xgf"], s["xga"]
        if basis == "gols":
            return s["gf"], s["ga"]
        return (s["xgf"] + s["gf"]) / 2, (s["xga"] + s["ga"]) / 2

    N = sum(s["n"] for s in T.values())

    if N == 0:
        return {t: (1.0, 1.0) for t in T}

    mf = sum(tot(s)[0] for s in T.values()) / N
    ma = sum(tot(s)[1] for s in T.values()) / N

    return {
        t: (
            ((tot(s)[0] + k * mf) / (s["n"] + k)) / mf,
            ((tot(s)[1] + k * ma) / (s["n"] + k)) / ma
        )
        for t, s in T.items()
    }


def classificar_vagas(ranking, resultados=None):
    """
    Distribui as vagas continentais de 2027 conforme os REC
    do Brasileirão e da Copa do Brasil de 2026.

    ranking: 20 clubes em ordem final.
    resultados: JSON de resultados continentais.

    Precedência operacional:
    quando o vice da Copa já está nos grupos, aplica-se
    primeiro o art. 4º, §8º do REC da Copa do Brasil.
    """

    resultados = resultados or {}

    if len(ranking) != 20 or len(set(ranking)) != 20:
        raise ValueError("O ranking precisa conter 20 clubes únicos.")

    chaves = (
        "libertadores_champion",
        "sulamericana_champion",
        "copa_brasil_champion",
        "copa_brasil_runner_up",
    )

    # Campeões continentais podem ser de outros países e, portanto,
    # não precisam aparecer no ranking do Brasileirão. Só os finalistas
    # da Copa do Brasil precisam pertencer à Série A brasileira.
    for chave in ("copa_brasil_champion", "copa_brasil_runner_up"):
        clube = resultados.get(chave)
        if clube is not None and clube not in ranking:
            raise ValueError(
                f"{chave}: clube não encontrado no ranking: {clube}"
            )

    campeao_lib = resultados.get("libertadores_champion")
    campeao_sula = resultados.get("sulamericana_champion")
    campeao_copa = resultados.get("copa_brasil_champion")
    vice_copa = resultados.get("copa_brasil_runner_up")

    if campeao_copa and campeao_copa == vice_copa:
        raise ValueError("Campeão e vice da Copa não podem ser iguais.")

    ordem = {clube: i for i, clube in enumerate(ranking)}

    # Os quatro últimos não podem disputar as competições de 2027.
    rebaixados = set(ranking[-4:])
    elegiveis = [t for t in ranking if t not in rebaixados]

    # Campeões continentais elegíveis recebem vaga direta nos grupos.
    continentais = {
        t for t in (campeao_lib, campeao_sula)
        if t is not None and t in elegiveis
    }

    # Vagas nacionais: 4 nos grupos e 1 na fase preliminar. Quem já tem vaga
    # por outro caminho (campeões continentais, Copa do Brasil) não ocupa vaga
    # nacional; ela desce para o próximo clube elegível.
    cota_grupos = 4
    cota_prelim = 1

    def vagas_nacionais(fixos_grupos, fixos_prelim, cg, cp):
        grupos_n = []
        for clube in elegiveis:
            if len(grupos_n) < cg and clube not in fixos_grupos:
                grupos_n.append(clube)
        prelim_n = []
        for clube in elegiveis:
            if (len(prelim_n) < cp and clube not in fixos_grupos
                    and clube not in fixos_prelim and clube not in grupos_n):
                prelim_n.append(clube)
        return grupos_n, prelim_n

    fixos_grupos = set(continentais)
    fixos_prelim = set()
    grupos_n, prelim_n = vagas_nacionais(fixos_grupos, fixos_prelim, cota_grupos, cota_prelim)

    # Copa do Brasil (REC Copa, art. 4º): campeão vai aos grupos e o vice à fase
    # preliminar. §1º: se o campeão já tem grupos por outro caminho (título
    # continental ou G4 do Brasileirão), a vaga direta passa ao vice e a vaga
    # preliminar volta ao Brasileirão. §2º e §4º: quem estava na preliminar
    # nacional usa a vaga da Copa e libera a nacional. §3º: vice já nos grupos
    # devolve a vaga preliminar ao Brasileirão. Rebaixados não usam vagas.
    # A Copa só é distribuída quando campeão e vice são conhecidos.
    if campeao_copa is not None and vice_copa is not None:
        campeao_elegivel = campeao_copa in elegiveis
        vice_elegivel = vice_copa in elegiveis
        campeao_tem_grupos = campeao_copa in fixos_grupos or campeao_copa in grupos_n
        vice_tem_grupos = vice_copa in fixos_grupos or vice_copa in grupos_n

        if campeao_elegivel and not campeao_tem_grupos:
            fixos_grupos.add(campeao_copa)
            direta_para_vice = False
        else:
            direta_para_vice = True

        if direta_para_vice:
            cota_prelim += 1
            if vice_elegivel and not vice_tem_grupos:
                fixos_grupos.add(vice_copa)
            else:
                cota_grupos += 1
        else:
            if vice_elegivel and not vice_tem_grupos:
                fixos_prelim.add(vice_copa)
            else:
                cota_prelim += 1

    grupos_n, prelim_n = vagas_nacionais(fixos_grupos, fixos_prelim, cota_grupos, cota_prelim)
    grupos = set(fixos_grupos) | set(grupos_n)
    preliminar = (set(fixos_prelim) | set(prelim_n)) - grupos

    # Sul-Americana: seis melhores elegíveis fora da Libertadores.
    sulamericana = [
        clube for clube in elegiveis
        if clube not in grupos and clube not in preliminar
    ][:6]

    return {
        "grupos": sorted(grupos, key=lambda t: ordem[t]),
        "preliminar": sorted(preliminar, key=lambda t: ordem[t]),
        "libertadores": sorted(grupos | preliminar, key=lambda t: ordem[t]),
        "sulamericana": sulamericana,
        "rebaixados": sorted(rebaixados, key=lambda t: ordem[t]),
    }


def project(done, left, T, k=K, basis=BASIS, sims=5000, seed=1, continental_results=None):
    R = ratings(T, k, basis)

    mu_h = sum(x[2] for x in done) / len(done)
    mu_a = sum(x[3] for x in done) / len(done)

    pts = {t: 0 for t in T}
    gd = {t: 0 for t in T}

    for h, a, gh, ga in done:
        gd[h] += gh - ga
        gd[a] += ga - gh

        if gh > ga:
            pts[h] += 3
        elif gh < ga:
            pts[a] += 3
        else:
            pts[h] += 1
            pts[a] += 1

    exp = dict(pts)
    fx = []

    for h, a in left:
        lh = mu_h * R[h][0] * R[a][1]
        la = mu_a * R[a][0] * R[h][1]

        pw, pd, pl = probs(lh, la)

        exp[h] += 3 * pw + pd
        exp[a] += 3 * pl + pd

        if sims:
            fx.append((
                h, a,
                [sum(pmf(lh)[:i + 1]) for i in range(11)],
                [sum(pmf(la)[:i + 1]) for i in range(11)]
            ))

    out = {"pts": pts, "exp": exp, "R": R}

    if not sims:
        return out

    rng = random.Random(seed)
    names = list(T)

    # Final da Copa do Brasil ainda não disputada: sorteia o campeão em cada
    # simulação (vitória no tempo normal + metade dos empates, que vão a
    # prorrogação/pênaltis), para que as vagas da Copa entrem nas probabilidades.
    finalistas = None
    p_primeiro = 0.5
    cr = continental_results or {}
    if (cr.get("copa_brasil_finalists") and not cr.get("copa_brasil_champion")
            and len(cr["copa_brasil_finalists"]) == 2
            and all(f in T for f in cr["copa_brasil_finalists"])):
        finalistas = list(cr["copa_brasil_finalists"])
        f1, f2 = finalistas
        mu_n = (mu_h + mu_a) / 2
        pw_f, pd_f, _ = probs(mu_n * R[f1][0] * R[f2][1], mu_n * R[f2][0] * R[f1][1])
        p_primeiro = pw_f + 0.5 * pd_f

    tit = {t: 0 for t in names}
    top4 = dict(tit)
    grupos = dict(tit)
    libertadores = dict(tit)
    prelib = dict(tit)
    sula = dict(tit)
    rel = dict(tit)
    fin = {t: [] for t in names}

    for _ in range(sims):
        p, g = dict(pts), dict(gd)

        for h, a, ch, ca in fx:
            x = min(bisect.bisect(ch, rng.random()), 10)
            y = min(bisect.bisect(ca, rng.random()), 10)

            g[h] += x - y
            g[a] += y - x

            if x > y:
                p[h] += 3
            elif x < y:
                p[a] += 3
            else:
                p[h] += 1
                p[a] += 1

        ranking = sorted(
            names,
            key=lambda t: (-p[t], -g[t], rng.random())
        )

        res_sim = continental_results
        if finalistas:
            res_sim = dict(continental_results)
            if rng.random() < p_primeiro:
                res_sim["copa_brasil_champion"], res_sim["copa_brasil_runner_up"] = finalistas
            else:
                res_sim["copa_brasil_runner_up"], res_sim["copa_brasil_champion"] = finalistas
        vagas = classificar_vagas(ranking, res_sim)

        grupos_sim = set(vagas["grupos"])
        libertadores_sim = set(vagas["libertadores"])
        prelim_sim = set(vagas["preliminar"])
        sula_sim = set(vagas["sulamericana"])

        for i, t in enumerate(ranking):
            fin[t].append(p[t])
            tit[t] += i == 0
            top4[t] += i < 4
            grupos[t] += t in grupos_sim
            libertadores[t] += t in libertadores_sim
            prelib[t] += t in prelim_sim
            sula[t] += t in sula_sim
            rel[t] += t in vagas["rebaixados"]

    out["teams"] = []

    for t in names:
        v = sorted(fin[t])

        out["teams"].append({
            "team": t,
            "j": T[t]["n"],
            "pts": pts[t],
            "gd": gd[t],
            "exp": round(sum(v) / sims, 1),
            "lo": v[int(sims * .1)],
            "hi": v[int(sims * .9)],
            "title": round(tit[t] / sims, 4),
            "top4": round(top4[t] / sims, 4),
            "grupos": round(grupos[t] / sims, 4),
            "libertadores": round(libertadores[t] / sims, 4),
            "prelib": round(prelib[t] / sims, 4),
            "sula": round(sula[t] / sims, 4),
            "rel": round(rel[t] / sims, 4),
            "att": round(R[t][0], 3),
            "dfn": round(R[t][1], 3)
        })

    out["teams"].sort(key=lambda r: -r["exp"])

    return out


def test_classificacao():
    """Testa a distribuição das vagas sem depender de dados do FotMob."""
    ranking = [f"Time {i}" for i in range(1, 21)]

    def check(nome, resultados, grupos, preliminar):
        resultado = classificar_vagas(ranking, resultados)
        assert resultado["grupos"] == grupos, (
            f"{nome}: grupos inesperados: {resultado['grupos']}"
        )
        assert resultado["preliminar"] == preliminar, (
            f"{nome}: preliminar inesperada: {resultado['preliminar']}"
        )
        assert len(resultado["sulamericana"]) == 6, nome
        assert not (set(resultado["libertadores"]) &
                    set(resultado["sulamericana"])), nome
        assert not (set(resultado["libertadores"]) &
                    set(resultado["rebaixados"])), nome
        return resultado

    # Cenário sem campeões ou finalistas informados.
    check(
        "base",
        {},
        ranking[:4],
        [ranking[4]]
    )

    # Campeão da Copa no G4; vice na 5ª posição (REC Copa, art. 4º, §1º):
    # a vaga direta da Copa passa ao vice, que sai da preliminar nacional;
    # a preliminar da Copa volta ao Brasileirão.
    check(
        "campeao da Copa no G4",
        {
            "copa_brasil_champion": ranking[0],
            "copa_brasil_runner_up": ranking[4],
        },
        ranking[:5],
        [ranking[5], ranking[6]],
    )

    # Campeão da Copa em 5º: usa a vaga direta da Copa.
    check(
        "campeao da Copa em 5o",
        {
            "copa_brasil_champion": ranking[4],
            "copa_brasil_runner_up": ranking[5],
        },
        ranking[:5],
        [ranking[5], ranking[6]],
    )

    # Vice já tem vaga nos grupos (REC Copa, art. 4º, §3º): só a vaga
    # preliminar do vice retorna ao Brasileirão; o campeão, fora das vagas
    # nacionais, usa a vaga direta da Copa.
    check(
        "vice da Copa no G4",
        {
            "copa_brasil_champion": ranking[9],
            "copa_brasil_runner_up": ranking[0],
        },
        ranking[:4] + [ranking[9]],
        [ranking[4], ranking[5]],
    )

    # Campeão continental no G4: vaga nacional redistribuída.
    check(
        "campeao continental no G4",
        {"libertadores_champion": ranking[0]},
        ranking[:5],
        [ranking[5]],
    )

    # Campeão continental rebaixado não recebe vaga de 2027.
    check(
        "campeao continental rebaixado",
        {"libertadores_champion": ranking[17]},
        ranking[:4],
        [ranking[4]],
    )

    # Campeão da Sul-Americana estrangeiro não faz parte do ranking
    # brasileiro e não deve interromper a projeção.
    estrangeiro = check(
        "campeao da Sul-Americana estrangeiro",
        {"sulamericana_champion": "Boca Juniors"},
        ranking[:4],
        [ranking[4]],
    )
    assert "Boca Juniors" not in estrangeiro["libertadores"]

    # Cenários divulgados para 2026: Palmeiras (2º, já no G4) e Grêmio (finalista).
    # Palmeiras campeão e Grêmio fora do Z4: Grêmio nos grupos; 5º e 6º na preliminar.
    check(
        "Palmeiras campeao, Gremio a salvo",
        {"copa_brasil_champion": ranking[1], "copa_brasil_runner_up": ranking[12]},
        ranking[:4] + [ranking[12]],
        [ranking[4], ranking[5]],
    )
    # Palmeiras campeão e Grêmio rebaixado: 5º nos grupos; 6º e 7º na preliminar.
    check(
        "Palmeiras campeao, Gremio rebaixado",
        {"copa_brasil_champion": ranking[1], "copa_brasil_runner_up": ranking[17]},
        ranking[:5],
        [ranking[5], ranking[6]],
    )
    # Grêmio campeão e a salvo: Grêmio nos grupos; 5º e 6º na preliminar.
    check(
        "Gremio campeao, a salvo",
        {"copa_brasil_champion": ranking[12], "copa_brasil_runner_up": ranking[1]},
        ranking[:4] + [ranking[12]],
        [ranking[4], ranking[5]],
    )

    # Varredura combinatória: qualquer par de finalistas da Copa,
    # com diferentes campeões continentais ou sem campeões.
    opcoes = [None] + ranking
    total = 0

    for campeao_copa, vice_copa in (
        (a, b) for a in ranking for b in ranking if a != b
    ):
        for campeao_lib in opcoes:
            for campeao_sula in opcoes:
                if campeao_lib is not None and campeao_lib == campeao_sula:
                    continue

                resultados = {
                    "copa_brasil_champion": campeao_copa,
                    "copa_brasil_runner_up": vice_copa,
                    "libertadores_champion": campeao_lib,
                    "sulamericana_champion": campeao_sula,
                }
                r = classificar_vagas(ranking, resultados)

                grupos = set(r["grupos"])
                preliminar = set(r["preliminar"])
                libertadores = set(r["libertadores"])
                sula = set(r["sulamericana"])
                rebaixados = set(r["rebaixados"])

                assert grupos.isdisjoint(preliminar)
                assert libertadores == grupos | preliminar
                assert libertadores.isdisjoint(sula)
                assert libertadores.isdisjoint(rebaixados)
                assert sula.isdisjoint(rebaixados)
                assert len(sula) == 6
                total += 1

    print("Testes de cenários específicos: OK")
    print(f"Combinações verificadas: {total:,}")
    print("Integridade das vagas: OK")
    return True


SEASON_IDS = {
    2026: 1000000388,
    2025: 25077,
    2024: 22978,
    2023: 18982
}

FOTMOB_BASE = "https://data.fotmob.com/stats/268/season"


def fetch_team_stat(season_id, stat):
    url = f"{FOTMOB_BASE}/{season_id}/{stat}.json"

    response = requests.get(url, timeout=30)
    response.raise_for_status()

    data = response.json()
    records = data["TopLists"][0]["StatList"]

    return {
        str(item["TeamId"]): float(item["StatValue"])
        for item in records
    }


def load_season(season):
    arquivo = (
        f"data/fotmob/raw/brasileirao_{season}/league_overview.json"
    )

    with open(arquivo, encoding="utf-8") as f:
        overview = json.load(f)

    matches = overview["fixtures"]["allMatches"]
    table = overview["table"][0]["data"]["table"]["all"]

    season_id = SEASON_IDS[season]

    xgf = fetch_team_stat(season_id, "expected_goals_team")
    xga = fetch_team_stat(season_id, "expected_goals_conceded_team")

    teams = {}

    for team in table:
        team_id = str(team["id"])
        name = team["name"]

        teams[team_id] = {
            "name": name,
            "n": int(team["played"]),
            "xgf": xgf[team_id],
            "xga": xga[team_id],
            "gf": 0,
            "ga": 0
        }

    done = []
    left = []

    for match in matches:
        if match["status"].get("cancelled"):
            continue

        home_id = str(match["home"]["id"])
        away_id = str(match["away"]["id"])

        home = teams[home_id]["name"]
        away = teams[away_id]["name"]

        if match["status"].get("finished"):
            score = match["status"]["scoreStr"]
            gh, ga = [
                int(value.strip())
                for value in score.split("-")
            ]

            done.append((home, away, gh, ga))

            teams[home_id]["gf"] += gh
            teams[home_id]["ga"] += ga
            teams[away_id]["gf"] += ga
            teams[away_id]["ga"] += gh

        else:
            left.append((home, away))

    T = {team["name"]: team for team in teams.values()}

    return {
        "season": season,
        "teams": T,
        "done": done,
        "left": left
    }


def generate_projection(season=2026, sims=5000):
    data = load_season(season)

    continental_results = None

    if season == 2026:
        resultados_path = (
            __import__("pathlib").Path(
                "docs/data/resultados-continentais.json"
            )
        )

        if resultados_path.exists():
            with resultados_path.open(
                "r", encoding="utf-8"
            ) as f:
                continental_results = json.load(f)

    result = project(
        data["done"],
        data["left"],
        data["teams"],
        sims=sims,
        continental_results=continental_results
    )

    output = {
        "updated": datetime.datetime.now(
            datetime.timezone.utc
        ).isoformat(timespec="minutes"),
        "competition": "Brasileirão Série A",
        "season": season,
        "games": max(team["n"] for team in data["teams"].values()),
        "sims": sims,
        "teams": result["teams"]
    }

    output_path = (
        __import__("pathlib").Path("docs/projecao-brasileirao.json")
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)

    output_path.write_text(
        json.dumps(output, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print(f"Projeção de {season} gerada com sucesso!")
    print(f"Arquivo: {output_path}")
    print(f"Times: {len(output['teams'])}")
    print(f"Jogos por time: {output['games']}")
    print(f"Simulações: {sims}")

    return output


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--season", type=int, default=2026)
    parser.add_argument("--sims", type=int, default=5000)
    parser.add_argument(
        "--test-classification",
        action="store_true",
        help="Testa as regras de classificação sem carregar dados do FotMob."
    )
    args = parser.parse_args()

    if args.test_classification:
        test_classificacao()
    else:
        generate_projection(args.season, args.sims)
