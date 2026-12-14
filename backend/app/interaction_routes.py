"""Visualizações, reações (curtir/não curtir) e lista quero jogar do usuário da sessão em jogos do catálogo."""

import time

from fastapi import APIRouter, Depends, HTTPException, Request

from .auth_routes import authenticated, database, same_origin, store_of
from .schemas.auth import ReactionInput, WishlistInput
from .schemas.recommendations import SteamID

router = APIRouter(prefix='/api/me', tags=['Interações'], dependencies=[Depends(same_origin)])
NOT_IN_CATALOG = 'Esse jogo não está no catálogo do GameCompass.'


@router.get('/interactions')
def interactions(request: Request):
    user, _ = authenticated(request)
    return {'items': database(lambda: store_of(request).list_interactions(user['id']))}


@router.post('/games/{appid}/view')
def view(appid: SteamID, request: Request):
    user, _ = authenticated(request)
    found = database(lambda: store_of(request).record_view(user_id=user['id'], game_id=appid, now=int(time.time())))
    if found is None:
        raise HTTPException(404, NOT_IN_CATALOG)
    return found


@router.put('/games/{appid}/reaction')
def reaction(appid: SteamID, payload: ReactionInput, request: Request):
    user, _ = authenticated(request)
    found = database(lambda: store_of(request).set_reaction(
        user_id=user['id'], game_id=appid, reaction=payload.reaction, now=int(time.time())))
    if found is None:
        raise HTTPException(404, NOT_IN_CATALOG)
    return found


@router.put('/games/{appid}/wishlist')
def wishlist(appid: SteamID, payload: WishlistInput, request: Request):
    user, _ = authenticated(request)
    found = database(lambda: store_of(request).set_wishlist(
        user_id=user['id'], game_id=appid, saved=payload.saved, now=int(time.time())))
    if found is None:
        raise HTTPException(404, NOT_IN_CATALOG)
    return found


@router.get('/suggestions')
def suggestions(request: Request):
    """Histórico de sugestões da conta, do cálculo mais recente ao mais antigo."""
    user, _ = authenticated(request)
    return {'items': database(lambda: store_of(request).list_suggestions(user['id']))}


@router.delete('/suggestions')
def clear_suggestions(request: Request):
    user, _ = authenticated(request)
    return {'removed': database(lambda: store_of(request).clear_suggestions(user['id']))}


@router.delete('/interactions')
def clear(request: Request):
    user, _ = authenticated(request)
    return {'removed': database(lambda: store_of(request).clear_interactions(user['id']))}
