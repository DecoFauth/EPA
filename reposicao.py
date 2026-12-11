"""Nível de reposição por posição, para o PAA/90.

Reposição = EPA/90 médio (ponderado pelos minutos) dos jogadores "de rodízio" da mesma
posição: quem jogou pelo menos 1 jogo de 90 minutos, mas menos de 25% dos jogos da liga.
PAA/90 = EPA/90 do jogador - reposição da posição dele - BETA x (contexto do time - média da liga).
Contexto do time = EPA/90 médio (ponderado por minutos) dos OUTROS jogadores de linha do time. BETA = 0,72, estimado com
314 jogadores que trocaram de clube na mesma liga (o EPA/90 acompanha 72% da diferença de contexto entre o time antigo e o novo).
O resultado é o quanto o jogador adicionaria por 90 min num time mediano, acima de um reserva da posição dele.
Posição com poucos jogadores de rodízio (menos de 8 ou menos de 5 jogos de 90 somados) usa
todos os jogadores de linha como referência. Posição sem grupo ("—") também.
"""
GRUPOS = {"GK": "GK",
          "DF": "D", "CB": "D", "RB": "D", "LB": "D", "RWB": "D", "LWB": "D",
          "MF": "M", "DM": "M", "CM": "M", "AM": "M", "RM": "M", "LM": "M",
          "FW": "A", "RW": "A", "LW": "A", "ST": "A"}
ROTULO = {"D": "Defensores", "M": "Meio-campistas", "A": "Atacantes", "GK": "Goleiros", "TODOS": "Todos (jogadores de linha)"}
FRACAO_ROTULO = 0.25   # "rodízio" = menos de 25% dos jogos
MIN_JOGADORES, MIN_90S = 8, 5.0
BETA = 0.72            # peso do contexto do time (ver acima)
MIN_90S_CONTEXTO = 20.0  # minutos (em 90s) dos colegas para o contexto valer; abaixo disso não há ajuste


def _media(lista):
    w = sum(p["n90"] for p in lista)
    return (sum(p["epa"] for p in lista) / w) if w else None


def aplicar(players, games):
    """Preenche p['paa'] em cada jogador (lista de dicts do build) e devolve {grupo: reposição}."""
    teto = FRACAO_ROTULO * games
    linha = [p for p in players if p["epa90"] is not None and GRUPOS.get(p["pos"]) != "GK"]
    rod = lambda lst: [p for p in lst if 1.0 <= p["n90"] < teto]
    todos = _media(rod(linha)) or _media(linha) or 0.0
    base = {"TODOS": todos}
    for g in ("D", "M", "A"):
        pool = [p for p in players if p["epa90"] is not None and GRUPOS.get(p["pos"]) == g]
        r = rod(pool)
        if len(r) >= MIN_JOGADORES and sum(p["n90"] for p in r) >= MIN_90S:
            base[g] = _media(r)
        else:
            base[g] = todos
    # contexto do time: EPA/90 dos outros jogadores de linha (sem o próprio jogador) relativo à média da liga
    tot, w = {}, {}
    for p in linha:
        tot[p["team"]] = tot.get(p["team"], 0.0) + p["epa90"] * p["n90"]
        w[p["team"]] = w.get(p["team"], 0.0) + p["n90"]
    wl = sum(w.values())
    liga = sum(tot.values()) / wl if wl else 0.0
    for p in players:
        if p["epa90"] is None or GRUPOS.get(p["pos"]) == "GK":
            p["paa"] = None   # goleiros são avaliados na página própria; o EPA de linha não os mede
        else:
            t = p["team"]
            wo = w.get(t, 0.0) - p["n90"]
            ctx = ((tot[t] - p["epa90"] * p["n90"]) / wo - liga) if wo >= MIN_90S_CONTEXTO else 0.0
            p["paa"] = round(p["epa90"] - base[GRUPOS.get(p["pos"], "TODOS")] - BETA * ctx, 4)
    out = {k: round(v, 4) for k, v in base.items()}
    out["beta"] = BETA
    return out
