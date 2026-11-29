
import argparse
import json
from pathlib import Path

import requests

ARQUIVO = Path("docs/data/resultados-continentais.json")

COMPETICOES = {
    "libertadores": {
        "id": 45,
        "ccode": "INT",
        "campos": {
            "winner": "libertadores_champion"
        }
    },
    "sulamericana": {
        "id": 299,
        "ccode": "INT",
        "campos": {
            "winner": "sulamericana_champion"
        }
    },
    "copa_brasil": {
        "id": 9067,
        "ccode": "BRA",
        "campos": {
            "winner": "copa_brasil_champion",
            "loser": "copa_brasil_runner_up"
        }
    }
}

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}


def carregar_json(season):
    if ARQUIVO.exists():
        with open(ARQUIVO, "r", encoding="utf-8") as f:
            dados = json.load(f)
    else:
        dados = {}

    dados.setdefault("season", season)
    dados.setdefault("manual_overrides", {})
    dados.setdefault("sources", {})

    return dados


def nome_time(valor):
    if isinstance(valor, str):
        return valor.strip() or None

    if isinstance(valor, dict):
        nome = valor.get("name") or valor.get("title")
        if nome:
            return str(nome).strip()

    return None


def buscar_temporada(competicao_id, ccode, season):
    url = "https://www.fotmob.com/api/data/leagues"

    resposta = requests.get(
        url,
        params={"id": competicao_id, "ccode3": ccode},
        headers=HEADERS,
        timeout=30
    )
    resposta.raise_for_status()

    dados = resposta.json()

    temporadas = dados.get("seasons", [])

    for temporada in temporadas:
        nome_temporada = str(temporada.get("seasonName", "")).strip()

        if nome_temporada == str(season):
            return temporada

    return None


def atualizar(season):
    dados = carregar_json(season)

    # 1) Aplica primeiro os resultados confirmados manualmente.
    # Eles não dependem de a temporada estar disponível no FotMob.
    for nome, config in COMPETICOES.items():
        for campo_json in config["campos"].values():
            manual = dados["manual_overrides"].get(campo_json)
            if manual:
                dados[campo_json] = manual
                dados["sources"][campo_json] = "manual"
                print(f"{campo_json}: {manual} (correção manual)")

    # 2) Consulta o FotMob apenas para campos sem correção manual.
    for nome, config in COMPETICOES.items():
        print(f"\\nConsultando {nome}...")

        campos_pendentes = {
            campo_fotmob: campo_json
            for campo_fotmob, campo_json in config["campos"].items()
            if not dados["manual_overrides"].get(campo_json)
        }

        if not campos_pendentes:
            print("Todos os resultados desta competição já foram definidos manualmente.")
            continue

        try:
            temporada = buscar_temporada(
                config["id"],
                config["ccode"],
                season
            )

            if not temporada:
                print(f"Temporada {season} ainda não disponível no FotMob.")
                continue

            for campo_fotmob, campo_json in campos_pendentes.items():
                valor = nome_time(temporada.get(campo_fotmob))

                if not valor:
                    print(f"{campo_json}: resultado ainda não confirmado.")
                    continue

                dados[campo_json] = valor
                dados["sources"][campo_json] = "FotMob"
                print(f"{campo_json}: {valor}")

        except Exception as erro:
            print(f"Erro ao consultar {nome}: {erro}")
            print("Os dados anteriores serão preservados.")

    dados["season"] = season

    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)

    with open(ARQUIVO, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)

    print("\\nArquivo atualizado:", ARQUIVO)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--season", type=int, default=2026)
    args = parser.parse_args()

    atualizar(args.season)
