"""Cabeçalhos das respostas: cache das listas públicas e os padrões de segurança da API."""

import hashlib

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from starlette.datastructures import MutableHeaders

# Catálogo e preços mudam poucas vezes por dia; 5 minutos evitam baixar a mesma lista a cada página.
PUBLIC_CACHE = "public, max-age=300"


def public_json(request: Request, payload: dict) -> Response:
    """Lista igual para todo mundo: o navegador a guarda e depois só confirma, pelo ETag, se ela mudou."""
    response = JSONResponse(payload)
    # Fraco (W/) porque a compressão muda os bytes enviados, mas não o conteúdo.
    etag = f'W/"{hashlib.sha256(response.body).hexdigest()[:32]}"'
    headers = {"Cache-Control": PUBLIC_CACHE, "ETag": etag}
    known = {item.strip().removeprefix("W/") for item in request.headers.get("if-none-match", "").split(",")}
    if "*" in known or etag.removeprefix("W/") in known:
        return Response(status_code=304, headers=headers)
    response.headers.update(headers)
    return response


class DefaultHeaders:
    """O que não declara cache não é guardado: quase tudo na API depende da conta ou do momento."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("Cache-Control", "no-store")
                headers["X-Content-Type-Options"] = "nosniff"
            await send(message)

        await self.app(scope, receive, send_with_headers)
