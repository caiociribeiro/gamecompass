from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from neo4j import GraphDatabase
from neo4j.exceptions import DriverError, Neo4jError

from app.core.config import settings
from app.auth_routes import router as auth_router
from app.http_headers import DefaultHeaders
from app.catalog_routes import router as catalog_router
from app.interaction_routes import router as interaction_router
from app.recommendation_routes import router as recommendation_router
from app.services.steam import SteamClient
from app.services.users import UserStore


@asynccontextmanager
async def lifespan(app: FastAPI):
    # O driver é criado uma vez e reutilizado durante a vida da aplicação.
    app.state.neo4j_driver = GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
        connection_timeout=5,
        max_transaction_retry_time=5,
    )
    app.state.user_store = UserStore(app.state.neo4j_driver, settings.neo4j_database)
    app.state.steam_client = SteamClient()
    try:
        yield
    finally:
        app.state.steam_client.close()
        app.state.neo4j_driver.close()


app = FastAPI(
    title=settings.app_name,
    description="API inicial do sistema de recomendação de jogos GameCompass.",
    version="0.2.0",
    lifespan=lifespan,
)
# As sugestões chegam a uns 480 KB com o catálogo de 250 jogos; comprimidas, ficam perto de 50 KB.
# Nível 5: quase o mesmo tamanho do 9, com bem menos processador.
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=5)
app.add_middleware(DefaultHeaders)


@app.exception_handler(RequestValidationError)
async def invalid_request(_request, exc: RequestValidationError):
    """Igual à resposta padrão, mas sem repetir o que foi enviado: o campo recusado pode ser uma senha."""
    detail = [{"type": error["type"], "loc": error["loc"], "msg": error["msg"]} for error in exc.errors()]
    return JSONResponse({"detail": detail}, status_code=422)


app.include_router(auth_router)
app.include_router(interaction_router)
app.include_router(catalog_router)
app.include_router(recommendation_router)


@app.get("/", tags=["Geral"])
def root():
    return {"name": settings.app_name, "version": app.version}


@app.get("/health", tags=["Saúde"])
def health():
    return {"status": "ok"}


@app.get("/health/neo4j", tags=["Saúde"])
def neo4j_health():
    try:
        with app.state.neo4j_driver.session(database=settings.neo4j_database) as session:
            result = session.run("RETURN 1 AS status")
            record = result.single()
            if record is None or record["status"] != 1:
                raise HTTPException(
                    status_code=503,
                    detail="Neo4j respondeu com resultado inesperado.",
                )
        return {"status": "ok", "database": "neo4j"}
    except HTTPException:
        raise
    except (DriverError, Neo4jError, OSError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Não foi possível conectar ao Neo4j.",
        ) from exc
