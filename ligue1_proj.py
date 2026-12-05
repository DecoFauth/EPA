"""Projeção da Ligue 1: mesmo modelo da Premier League (proj.py), com as regras de vagas da liga francesa.
Entrada: snapshot do navegador (fotmob_epa.py --from-snapshot) + xG por time (teamxg.json).
Regras: 1º–3º Liga dos Campeões, 4º–6º Liga Europa e vagas de qualificação (aproximação) (aproximação: ignora vagas extras por copas),
16º repescagem, 17º–18º rebaixados."""
import json, random, bisect, datetime, argparse
from pathlib import Path
from proj import pmf, ratings, K, BASIS

N_UCL, N_EUR_END, PLAYOFF_POS, N_REL = 3, 6, 16, 2


def load(snapshot_file, teamxg_file):
    snap = json.loads(Path(snapshot_file).read_text(encoding="utf-8"))
    xg = json.loads(Path(teamxg_file).read_text(encoding="utf-8"))
    ov = snap["overview"]
    table = ov["table"][0]["data"]["table"]["all"]
    T = {}
    for r in table:
        tid = str(r["id"])
        T[r["name"]] = dict(id=tid, n=int(r["played"]), xgf=float(xg["xgf"][tid]), xga=float(xg["xga"][tid]), gf=0, ga=0)
    ids = {v["id"]: n for n, v in T.items()}
    done, left = [], []
    for m in ov["fixtures"]["allMatches"]:
        st = m["status"]
        if st.get("cancelled"):
            continue
        h, a = ids[str(m["home"]["id"])], ids[str(m["away"]["id"])]
        if st.get("finished"):
            gh, ga = [int(x) for x in st["scoreStr"].split("-")]
            done.append((h, a, gh, ga))
            T[h]["gf"] += gh; T[h]["ga"] += ga; T[a]["gf"] += ga; T[a]["ga"] += gh
        else:
            left.append((h, a))
    return T, done, left


def project(done, left, T, sims=5000, seed=1):
    R = ratings(T, K, BASIS)
    mu_h = sum(x[2] for x in done) / len(done)
    mu_a = sum(x[3] for x in done) / len(done)
    pts, gd = {t: 0 for t in T}, {t: 0 for t in T}
    for h, a, gh, ga in done:
        gd[h] += gh - ga; gd[a] += ga - gh
        if gh > ga: pts[h] += 3
        elif gh < ga: pts[a] += 3
        else: pts[h] += 1; pts[a] += 1
    fx = []
    for h, a in left:
        lh, la = mu_h * R[h][0] * R[a][1], mu_a * R[a][0] * R[h][1]
        fx.append((h, a, [sum(pmf(lh)[:i + 1]) for i in range(11)], [sum(pmf(la)[:i + 1]) for i in range(11)]))
    rng, names = random.Random(seed), list(T)
    n = len(names)
    z = {t: 0 for t in names}
    tit, ucl, eur, playoff, rel = dict(z), dict(z), dict(z), dict(z), dict(z)
    fin = {t: [] for t in names}
    for _ in range(sims):
        p, g = dict(pts), dict(gd)
        for h, a, ch, ca in fx:
            x = min(bisect.bisect(ch, rng.random()), 10); y = min(bisect.bisect(ca, rng.random()), 10)
            g[h] += x - y; g[a] += y - x
            if x > y: p[h] += 3
            elif x < y: p[a] += 3
            else: p[h] += 1; p[a] += 1
        for i, t in enumerate(sorted(names, key=lambda t: (-p[t], -g[t], rng.random()))):
            fin[t].append(p[t])
            tit[t] += i == 0
            ucl[t] += i < N_UCL
            eur[t] += N_UCL <= i < N_EUR_END
            playoff[t] += i == PLAYOFF_POS - 1
            rel[t] += i >= n - N_REL
    out = []
    for t in names:
        v = sorted(fin[t])
        out.append({"team": t, "j": T[t]["n"], "pts": pts[t], "gd": gd[t], "exp": round(sum(v) / sims, 1),
                    "lo": v[int(sims * .1)], "hi": v[int(sims * .9)], "title": round(tit[t] / sims, 4),
                    "top4": round(ucl[t] / sims, 4), "europa": round(eur[t] / sims, 4),
                    "playoff": round(playoff[t] / sims, 4), "rel": round(rel[t] / sims, 4),
                    "att": round(R[t][0], 3), "dfn": round(R[t][1], 3)})
    out.sort(key=lambda r: -r["exp"])
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", required=True)
    ap.add_argument("--teamxg", required=True)
    ap.add_argument("--sims", type=int, default=5000)
    ap.add_argument("--out", default="projecao-ligue-1.json")
    a = ap.parse_args()
    T, done, left = load(a.snapshot, a.teamxg)
    teams = project(done, left, T, sims=a.sims)
    res = {"updated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes"),
           "competition": "Ligue 1", "season": "2026/2027", "games": max(t["n"] for t in T.values()),
           "sims": a.sims, "teams": teams}
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(len(done), "jogos feitos;", len(left), "restantes;", len(teams), "times")
