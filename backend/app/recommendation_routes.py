"""Cálculo autoritativo de recomendações e comparação de um jogo."""

import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from neo4j.exceptions import DriverError, Neo4jError

from .auth_routes import database, optional_user, store_of
from .core.config import settings
from .catalog_routes import context_or_pending, game_collection, discover_collection, load_game
from .schemas.recommendations import ComparisonInput, RecommendationInput, SteamID
from .services.hardware import read_hardware, matching_context, MANUAL_SCORE_VERSION
from .services.recommendation_engine import ENGINE_VERSION, MIN_AFFINITY, build_recommendations, describe_match
from .services.below_cut import below_cut
from .services.suggestion_history import snapshot
from .services.reaction_learning import ENGINE_VERSION as LEARNING_ENGINE, MAX_REACTIONS, learn
from .services.upgrade_advisor import upgrade_options

router = APIRouter(prefix='/api', tags=['Recomendações'])
ANCHOR_GONE = 'Um dos seus jogos âncora não está disponível na Steam. Escolha outro jogo nas âncoras.'
ANCHORS_GONE = 'Seus jogos âncora não estão disponíveis na Steam. Escolha outros jogos nas âncoras.'


def calculation_context(request, profile):
    if profile.hardware is None:
        context = context_or_pending(request)
        hardware = {'CPU': [], 'GPU': []}
        return hardware, context
    try:
        hardware = read_hardware(request.app.state.neo4j_driver, settings.neo4j_database)
        context = matching_context(hardware)
    except (DriverError, Neo4jError, OSError, ValueError) as exc:
        raise HTTPException(503, 'Não foi possível consultar o hardware para calcular a comparação.') from exc
    for kind, identifier in [('CPU', profile.hardware.cpuId), ('GPU', profile.hardware.gpuId)]:
        if not any(part['id'] == identifier for part in hardware[kind]):
            raise HTTPException(422, f'A peça de {kind} não está mais no catálogo. Selecione novamente seu hardware.')
    return hardware, context


def selected_anchors(request, profile, context):
    if not profile.anchorIds:
        return [], []
    try:
        result = game_collection(request, profile.anchorIds, context=context)
    except HTTPException as exc:
        if exc.status_code == 404:
            raise HTTPException(422, ANCHORS_GONE) from exc
        raise
    actual = {game['id'] for game in result['items']}
    if any(issue.get('status') == 404 for issue in result['issues']):
        raise HTTPException(422, ANCHOR_GONE)
    if any(identifier not in actual for identifier in profile.anchorIds):
        raise HTTPException(503, 'Não foi possível consultar todos os jogos âncora. Tente novamente.')
    return result['items'], result['issues']


def calculation_metadata(context, engine=ENGINE_VERSION):
    return {'engine_version': engine, 'minimum_affinity': MIN_AFFINITY,
        'score_version': MANUAL_SCORE_VERSION,
        'hardware_sha256': context['hardware_sha256'] if context else None,
        'curation_sha256': context['curation_sha256'] if context else None}


MAX_LIKED_ANCHORS = 10


def interaction_context(request, profile, context):
    """Aplica as reações da conta da sessão (se houver).

    rules_v1: curtidas (até MAX_LIKED_ANCHORS) viram âncoras extras e não curtidos saem da lista.
    rules_v2: com reações suficientes, as MAX_REACTIONS mais recentes ensinam quais gêneros e temáticas sobem ou descem.
    Sem sessão o resultado é o do rules_v1 puro. As reações nunca vêm do corpo da requisição.
    """
    user = optional_user(request)
    reactions = database(lambda: store_of(request).list_interactions(user['id'])) if user else []
    reacted = {item['gameId']: item['reaction'] for item in reactions if item['reaction']}
    disliked = [item['gameId'] for item in reactions if item['reaction'] == 'disliked']
    recent = [item for item in reactions if item['reaction']][:MAX_REACTIONS]
    # As âncoras extras seguem a regra do rules_v1 (as curtidas mais recentes), mesmo além das MAX_REACTIONS.
    liked_ids = [item['gameId'] for item in reactions if item['reaction'] == 'liked'
                 and item['gameId'] not in profile.anchorIds][:MAX_LIKED_ANCHORS]
    wanted = list(dict.fromkeys([*liked_ids, *(item['gameId'] for item in recent)]))
    games, issues = [], []
    if wanted:
        try:
            found = game_collection(request, wanted, context=context)
            games, issues = found['items'], found['issues']
        except HTTPException:
            issues = [{'appid': '', 'message': 'Não foi possível carregar os jogos avaliados; a afinidade usou só as âncoras.'}]
    by_id = {game['id']: game for game in games}
    liked_games = [by_id[item['gameId']] for item in recent if item['reaction'] == 'liked' and item['gameId'] in by_id]
    disliked_games = [by_id[item['gameId']] for item in recent if item['reaction'] == 'disliked' and item['gameId'] in by_id]
    liked = [appid for appid in liked_ids if appid in by_id]
    learning = learn(liked_games, disliked_games)
    extras = [by_id[appid] for appid in liked]
    return {'user': {**profile.model_dump(), 'likedIds': liked, 'dislikedIds': disliked,
                     **({'learning': learning} if learning else {})},
            'games': extras, 'engine': LEARNING_ENGINE if learning else ENGINE_VERSION,
            'issues': issues, 'reacted': reacted, 'account': user,
            'summary': {'authenticated': user is not None, 'likedAnchors': liked, 'hidden': disliked,
                        **({'learning': {'reactions': learning['reactions']}} if learning else {})}}


def with_reactions(matches, reacted):
    return [{**match, 'reaction': reacted.get(match['game']['id'])} for match in matches]


# Usados só na ficha do jogo, que os busca em GET /api/games/{id}. Nas listas, eram dois terços da resposta.
DETAIL_FIELDS = frozenset(('platforms', 'source', 'genre_source', 'tag_source', 'hardware_source', 'issues'))


def for_list(game):
    return {field: value for field, value in game.items() if field not in DETAIL_FIELDS}


def matches_for_list(matches, reacted):
    return [{**match, 'game': for_list(match['game'])} for match in with_reactions(matches, reacted)]


@router.post('/recommendations')
def recommendations(profile: RecommendationInput, request: Request):
    hardware, context = calculation_context(request, profile)
    anchors, issues = selected_anchors(request, profile, context)
    candidates = discover_collection(request, profile.anchorIds, profile.genres, profile.themes, context=context)
    reactions = interaction_context(request, profile, context)
    # O grafo/Steam resolve o conteúdo. Dados de jogos e scores não vêm do corpo HTTP.
    by_id = {game['id']: game for game in candidates['items']}
    by_id.update({game['id']: game for game in reactions['games']})
    by_id.update({game['id']: game for game in anchors})
    result = build_recommendations(reactions['user'], list(by_id.values()), hardware)
    # Fora do rules_v1: só conta quantos jogos de `excluded` passariam a rodar com uma peça trocada.
    upgrades = upgrade_options(reactions['user'], result['excluded'], hardware)
    # Também fora do rules_v1: os candidatos que não chegaram ao corte de afinidade, com o motivo.
    below = below_cut(reactions['user'], list(by_id.values()), hardware)
    result = {group: matches_for_list(matches, reactions['reacted']) for group, matches in result.items()}
    history_issues = record_history(request, reactions['account'], profile, result, reactions['engine'])
    # JSONResponse direto: tudo aqui já é JSON, e a conversão automática do FastAPI percorreria a resposta inteira.
    return JSONResponse({**result, 'upgrades': upgrades, 'below': below, 'anchors': [for_list(game) for game in anchors],
        'issues': [*issues, *candidates['issues'], *reactions['issues'], *history_issues],
        'source': candidates.get('source', 'steam'), 'calculation': calculation_metadata(context, reactions['engine']),
        'interactions': reactions['summary']})


def record_history(request, account, profile, result, engine):
    """Com conta, guarda um retrato do resultado no histórico. Uma falha aqui não derruba as sugestões."""
    if not account:
        return []
    now = int(time.time())
    try:
        store_of(request).record_suggestions(
            user_id=account['id'], run=snapshot(profile.model_dump(), result, engine, now), now=now)
    except (DriverError, Neo4jError, OSError):
        return [{'appid': '', 'message': 'As sugestões não foram guardadas no histórico desta vez.'}]
    return []


@router.post('/games/{appid}/comparison')
def comparison(appid: SteamID, profile: ComparisonInput, request: Request):
    hardware, context = calculation_context(request, profile)
    anchors, issues = selected_anchors(request, profile, context)
    game = load_game(request, appid, context=context)
    reactions = interaction_context(request, profile, context)
    games = list({item['id']: item for item in [*reactions['games'], *anchors, game]}.values())
    match = describe_match(reactions['user'], game, games, hardware)
    return {'match': with_reactions([match], reactions['reacted'])[0],
            'issues': [*issues, *reactions['issues']], 'calculation': calculation_metadata(context, reactions['engine']),
            'interactions': reactions['summary']}
