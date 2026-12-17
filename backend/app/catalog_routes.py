"""Rotas de leitura para o frontend conectado."""

import json
import re
import time
from typing import Literal
from fastapi import APIRouter, HTTPException, Query, Request
from neo4j.exceptions import DriverError, Neo4jError

from .auth_routes import optional_user, store_of
from .core.config import settings
from .http_headers import public_json
from .services.hardware import ROOT, read_hardware, matching_context
from .services.steam import SteamError, game_preview, normalize_game, steam_image
from .services.game_graph import read_graph_games, refresh_requirements, search_graph_titles, similar_games
from .services.prices import SOURCE as PRICE_SOURCE, best_offers, read_prices

router = APIRouter(prefix="/api", tags=["Catálogo"])
_UNSET = object()


@router.get("/hardware")
def hardware(request: Request):
    try:
        return public_json(request, read_hardware(request.app.state.neo4j_driver, settings.neo4j_database))
    except (DriverError, Neo4jError, OSError, ValueError) as exc:
        raise HTTPException(503, "Não foi possível consultar o catálogo de hardware no Neo4j.") from exc


def context_or_pending(request):
    try:
        return matching_context(read_hardware(request.app.state.neo4j_driver, settings.neo4j_database))
    except (DriverError, Neo4jError, OSError, ValueError):
        return None


@router.get("/games")
def games(request: Request, appids: str = ""):
    identifiers = appids.split(",") if appids else []
    if len(identifiers) > 30 or any(not re.fullmatch(r"[1-9][0-9]{0,9}", appid) for appid in identifiers):
        raise HTTPException(422, "Informe até trinta identificadores válidos.")
    if not identifiers:
        return {"items": [], "issues": [], "source": "steam", "hardware_available": None}
    return game_collection(request, list(dict.fromkeys(identifiers)))


def game_collection(request, appids, *, context=_UNSET):
    if context is _UNSET:
        context = context_or_pending(request)
    try:
        stored = []
        issues = []
        try:
            stored = read_graph_games(request.app.state.neo4j_driver, settings.neo4j_database, ids=appids)
        except (DriverError, Neo4jError, OSError, ValueError):
            issues.append({"appid": "", "message": "Catálogo de jogos indisponível no Neo4j; consulta direta à Steam."})
        by_id = {game["id"]: refresh_requirements(game, context) for game in stored}
        missing = [appid for appid in appids if appid not in by_id]
        snapshots, steam_issues = request.app.state.steam_client.get_many(missing) if missing else ([], [])
        issues.extend(steam_issues)
        by_id.update({str(snapshot.data["steam_appid"]): normalize_game(snapshot, context) for snapshot in snapshots})
        if not by_id:
            if steam_issues and all(issue.get("status") == 404 for issue in steam_issues):
                raise HTTPException(404, "Nenhum dos jogos pedidos está disponível na Steam.")
            raise HTTPException(503, "A Steam não retornou jogos. Tente novamente em alguns instantes.")
        source = "mixed" if stored and snapshots else "neo4j" if stored else "steam"
        return {"items": [by_id[appid] for appid in appids if appid in by_id],
                "issues": issues, "source": source, "hardware_available": context is not None}
    except SteamError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.get("/games/search")
def search_games(request: Request, q: str = Query(min_length=2, max_length=100),
                 source: Literal["all", "catalog"] = "all"):
    """Catálogo primeiro; a Steam só completa a lista e, se falhar, não derruba o que o catálogo achou.

    Com source=catalog a resposta sai na hora, sem esperar a Steam; a tela usa as duas consultas juntas.
    """
    if not 2 <= len(" ".join(q.split())) <= 100:
        raise HTTPException(422, "Digite de 2 a 100 caracteres para pesquisar.")
    try:
        found = search_graph_titles(request.app.state.neo4j_driver, settings.neo4j_database, q)
    except (DriverError, Neo4jError, OSError, ValueError) as exc:
        if source == "catalog":
            raise HTTPException(503, "Não foi possível consultar o catálogo de jogos no Neo4j.") from exc
        found = []
    if source == "catalog":
        return {"items": found, "source": "neo4j", "issues": []}
    try:
        steam = request.app.state.steam_client.search(q)["items"]
    except SteamError as exc:
        if not found:
            raise HTTPException(exc.status_code, str(exc)) from exc
        return {"items": found, "source": "neo4j",
                "issues": [{"appid": "", "message": "A busca na Steam falhou; mostrando só os jogos do catálogo."}]}
    known = {item["id"] for item in found}
    extra = [item for item in steam if item["id"] not in known]
    source = "mixed" if found and extra else "neo4j" if found else "steam"
    return {"items": (found + extra)[:20], "source": source, "issues": []}


@router.get("/games/anchors")
def anchor_suggestions(request: Request):
    """Seleção editorial de nomes e capas; não seleciona âncoras nem lê hardware."""
    try:
        selection = json.loads((ROOT / "data/catalog/anchor_suggestions.json").read_text(encoding="utf-8"))
        appids = selection.get("appids") if isinstance(selection, dict) else None
        if (not isinstance(appids, list) or not 1 <= len(appids) <= 12
            or any(not isinstance(appid, str) or not re.fullmatch(r"[1-9][0-9]{0,9}", appid) for appid in appids)
            or len(set(appids)) != len(appids)):
            raise ValueError("Seleção de jogos inválida.")
    except (OSError, ValueError, UnicodeError) as exc:
        raise HTTPException(503, "As sugestões de âncoras estão indisponíveis. Use a busca pelo nome.") from exc
    try:
        stored = read_graph_games(request.app.state.neo4j_driver, settings.neo4j_database, ids=appids)
    except (DriverError, Neo4jError, OSError, ValueError):
        stored = []
    by_id = {game["id"]: {"id": game["id"], "title": game["title"], "image_url": steam_image(game.get("image_url")),
                          "age_rating": game.get("age_rating"),
                          "store_url": f"https://store.steampowered.com/app/{game['id']}/", "source": game.get("source")}
             for game in stored}
    missing = [appid for appid in appids if appid not in by_id]
    try:
        snapshots, issues = request.app.state.steam_client.get_many(missing) if missing else ([], [])
    except SteamError as exc:
        if not by_id:
            raise HTTPException(exc.status_code, str(exc)) from exc
        snapshots, issues = [], [{"appid": appid, "message": str(exc)} for appid in missing]
    by_id.update({str(snapshot.data["steam_appid"]): {**game_preview(snapshot), "source": snapshot.source}
                  for snapshot in snapshots})
    if not by_id:
        raise HTTPException(503, "Não foi possível carregar as sugestões da Steam. Tente novamente.")
    source = "mixed" if stored and snapshots else "neo4j" if stored else "steam"
    result = {"items": [by_id[appid] for appid in appids if appid in by_id],
              "issues": issues, "source": source, "selection": "editorial"}
    # Lista incompleta não fica guardada: a próxima visita tenta de novo.
    return result if issues else public_json(request, result)


def named_filters(value):
    if not value:
        return []
    parts = [part.strip() for part in value.split(",")]
    if len(parts) > 20 or any(not part or len(part) > 80 for part in parts):
        raise HTTPException(422, "Filtros de gênero ou temática inválidos.")
    return list(dict.fromkeys(parts))


@router.get("/games/discover")
def discover_games(request: Request, anchor_ids: str = Query(default="", max_length=40),
    genres: str = Query(default="", max_length=1600), tags: str = Query(default="", max_length=1600)):
    anchors = anchor_ids.split(",") if anchor_ids else []
    if len(anchors) > 3 or any(not re.fullmatch(r"[1-9][0-9]{0,9}", appid) for appid in anchors):
        raise HTTPException(422, "Informe até três âncoras válidas.")
    genre_names, tag_names = named_filters(genres), named_filters(tags)
    return discover_collection(request, anchors, genre_names, tag_names)


def discover_collection(request, anchors, genre_names, tag_names, *, context=_UNSET):
    graph_issue = None
    try:
        stored = read_graph_games(request.app.state.neo4j_driver, settings.neo4j_database,
            anchors=anchors, genres=genre_names, tags=tag_names, related=bool(anchors or genre_names or tag_names))
        if stored:
            if context is _UNSET:
                context = context_or_pending(request)
            return {"items": [refresh_requirements(game, context) for game in stored], "issues": [],
                "source": "neo4j", "hardware_available": context is not None,
                "candidate_source": {"type": "neo4j", "relationships": ["HAS_GENRE", "HAS_TAG"]}}
        graph_issue = "Não há jogos relacionados catalogados; usando candidatos da Steam."
    except (DriverError, Neo4jError, OSError, ValueError):
        graph_issue = "Catálogo de jogos indisponível no Neo4j; usando candidatos da Steam."
    try:
        featured = request.app.state.steam_client.featured()
        if not featured["appids"]:
            return {"items": [], "issues": [], "source": "steam", "hardware_available": None}
        result = game_collection(request, featured["appids"], context=context)
        result["candidate_source"] = featured["source"]
        result["issues"].append({"appid": "", "message": graph_issue})
        return result
    except SteamError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


def prices_from_graph(request, ids=()):
    try:
        return read_prices(request.app.state.neo4j_driver, settings.neo4j_database, int(time.time()), ids)
    except (DriverError, Neo4jError, OSError) as exc:
        raise HTTPException(503, "Não foi possível consultar os preços.") from exc


@router.get("/prices")
def prices(request: Request):
    """Menor preço atual de cada jogo do catálogo, entre as lojas consultadas. Vazio quando não há consulta recente."""
    return public_json(request, {"items": best_offers(prices_from_graph(request)), "source": PRICE_SOURCE})


@router.get("/games/{appid}/prices")
def game_prices(appid: str, request: Request):
    """Todas as ofertas válidas de um jogo, da mais barata à mais cara."""
    if not re.fullmatch(r"[1-9][0-9]{0,9}", appid):
        raise HTTPException(422, "Identificador de jogo inválido.")
    found = prices_from_graph(request, [appid]).get(appid)
    return {**(found or {"offers": [], "lowest_ever": None, "checked_at": None}), "source": PRICE_SOURCE}


@router.get("/games/{appid}/similar")
def similar(appid: str, request: Request):
    """Jogos do catálogo com gêneros, temáticas e estúdio em comum; os não curtidos da sessão ficam de fora."""
    if not re.fullmatch(r"[1-9][0-9]{0,9}", appid):
        raise HTTPException(422, "Identificador de jogo inválido.")
    try:
        user = optional_user(request)
        hidden = [item["gameId"] for item in store_of(request).list_interactions(user["id"])
                  if item["reaction"] == "disliked"] if user else []
        items = similar_games(request.app.state.neo4j_driver, settings.neo4j_database, appid, hidden=hidden)
    except (DriverError, Neo4jError, OSError, ValueError) as exc:
        raise HTTPException(503, "Não foi possível consultar jogos parecidos no catálogo.") from exc
    for item in items:
        item["image_url"] = steam_image(item["image_url"])
    return {"items": items, "source": "neo4j"}


@router.get("/games/{appid}")
def game(appid: str, request: Request):
    return load_game(request, appid)


def load_game(request, appid, *, context=_UNSET):
    if not re.fullmatch(r"[1-9][0-9]{0,9}", appid):
        raise HTTPException(422, "Identificador de jogo inválido.")
    if context is _UNSET:
        context = context_or_pending(request)
    try:
        try:
            stored = read_graph_games(request.app.state.neo4j_driver, settings.neo4j_database, ids=[appid])
        except (DriverError, Neo4jError, OSError, ValueError):
            stored = []
        if stored:
            return refresh_requirements(stored[0], context)
        snapshot = request.app.state.steam_client.get(appid)
        return normalize_game(snapshot, context)
    except SteamError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
