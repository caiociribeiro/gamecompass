"""Lê somente o índice manual carregado no Neo4j, sem escrever no grafo."""

from collections import OrderedDict
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys
from threading import Lock

ROOT = Path(os.getenv("GAMECOMPASS_ROOT", Path(__file__).resolve().parents[3]))
PIPELINE = ROOT / "scripts"
if str(PIPELINE) not in sys.path:
    sys.path.insert(0, str(PIPELINE))

from hardware_catalog import MANUAL_SCORE_VERSION, read_catalog
from hardware_matcher import normalize_name, read_aliases
from process_requirements import process_requirements
from regex_parser import clean_html
from extract_steam_requirements import extract_os_text, is_empty_requirement_text, is_notes_only_requirement_text
from requirements_curation import apply_curation, read_curation


QUERY = """
CALL () {
    MATCH (h:CPU) WHERE h.score_version = $version
    RETURN 'CPU' AS component_type, h.name AS name,
           h.performance_score AS performance_score, h.score_version AS score_version
    UNION ALL
    MATCH (h:GPU) WHERE h.score_version = $version
    RETURN 'GPU' AS component_type, h.name AS name,
           h.performance_score AS performance_score, h.score_version AS score_version
}
RETURN component_type, name, performance_score, score_version
ORDER BY component_type, name
"""


def read_hardware(driver, database: str) -> dict:
    def query(tx):
        return tx.run(QUERY, version=MANUAL_SCORE_VERSION).data()

    with driver.session(database=database, default_access_mode="READ") as session:
        rows = session.execute_read(query)

    result = {"CPU": [], "GPU": [], "score_version": MANUAL_SCORE_VERSION, "source": "neo4j"}
    seen = set()
    for row in rows:
        kind, name, score = row["component_type"], row["name"], row["performance_score"]
        if (
            kind not in ("CPU", "GPU") or not isinstance(name, str) or not name.strip()
            or row["score_version"] != MANUAL_SCORE_VERSION
            or (score is not None and (type(score) is not int or score <= 0))
        ):
            raise ValueError("O catálogo manual no Neo4j contém um registro inválido.")
        key = (kind, normalize_name(name))
        if key in seen:
            raise ValueError("Há nomes duplicados após a normalização do catálogo.")
        seen.add(key)
        vendor = next((v for v in ("Intel", "AMD", "NVIDIA") if name.startswith(v + " ")), "Outro")
        result[kind].append({
            "id": name, "name": name, "vendor": vendor,
            "performance_score": score, "score_version": row["score_version"],
        })
    return result


CATALOG_FILES = {
    "catalog": "data/catalog/hardware_manual_v1.csv",
    "aliases": "data/catalog/hardware_aliases.json",
    "curation": "data/catalog/requirements_curation.json",
}
_FILES_CACHE: dict = {}


def _file_stamp() -> tuple:
    stats = [(ROOT / path).stat() for path in CATALOG_FILES.values()]
    return tuple((stat.st_mtime_ns, stat.st_size) for stat in stats)


def catalog_files() -> dict:
    """Índice, aliases e curadoria versionados, lidos uma vez por processo e relidos se algum arquivo mudar."""
    stamp = _file_stamp()
    cached = _FILES_CACHE.get("value")
    if cached and cached[0] == stamp:
        return cached[1]
    paths = {name: ROOT / path for name, path in CATALOG_FILES.items()}
    records = read_catalog(paths["catalog"], catalog_format="manual")
    identities = {(r["component_type"], normalize_name(r["name"])): r for r in records}
    value = {
        "aliases": read_aliases(paths["aliases"], identities),
        "curation": read_curation(paths["curation"], identities),
        **{f"{name}_sha256": hashlib.sha256(path.read_bytes()).hexdigest() for name, path in paths.items()},
    }
    _FILES_CACHE["value"] = (stamp, value)
    return value


def matching_context(hardware: dict) -> dict:
    """Usa as notas do banco; os arquivos versionados validam apenas aliases."""
    files = catalog_files()
    catalog = {
        (kind, normalize_name(part["name"])): {**part, "component_type": kind}
        for kind in ("CPU", "GPU") for part in hardware[kind]
    }
    # Uma identidade ainda não carregada permanece desconhecida no banco.
    aliases = {key: target for key, target in files["aliases"].items() if target in catalog}
    return {
        "catalog": catalog, "aliases": aliases, "curation": files["curation"],
        "curation_sha256": files["curation_sha256"], "catalog_sha256": files["catalog_sha256"],
        "aliases_sha256": files["aliases_sha256"],
        "hardware_sha256": hashlib.sha256(json.dumps(hardware, sort_keys=True).encode()).hexdigest(),
    }


REQUIREMENTS_CACHE_SIZE = 4096
_REQUIREMENTS_CACHE: "OrderedDict[tuple, dict | None]" = OrderedDict()
_REQUIREMENTS_LOCK = Lock()
CONTEXT_KEYS = ("catalog_sha256", "aliases_sha256", "curation_sha256", "hardware_sha256")


def requirements_block(html: object, context: dict | None, *, appid: str = "",
                       platform: str = "", level: str = "") -> dict | None:
    """Interpretação de um bloco de requisitos, guardada por processo.

    A chave inclui o texto, o jogo, o nível e os hashes de tudo o que entra no cálculo (índice,
    aliases, curadoria e notas atuais do banco). Cada chamada recebe uma cópia própria.
    """
    if context is None or not isinstance(html, str):
        return _requirements_block(html, context, appid=appid, platform=platform, level=level)
    key = (html, appid, platform, level, *(context.get(name) for name in CONTEXT_KEYS))
    with _REQUIREMENTS_LOCK:
        if key in _REQUIREMENTS_CACHE:
            _REQUIREMENTS_CACHE.move_to_end(key)
            return deepcopy(_REQUIREMENTS_CACHE[key])
    block = _requirements_block(html, context, appid=appid, platform=platform, level=level)
    with _REQUIREMENTS_LOCK:
        _REQUIREMENTS_CACHE[key] = deepcopy(block)
        while len(_REQUIREMENTS_CACHE) > REQUIREMENTS_CACHE_SIZE:
            _REQUIREMENTS_CACHE.popitem(last=False)
    return block


def _requirements_block(html: object, context: dict | None, *, appid: str = "",
                        platform: str = "", level: str = "") -> dict | None:
    if not isinstance(html, str) or not html.strip():
        return None
    text = clean_html(html)
    if is_empty_requirement_text(text):
        return None
    if context is None:
        result = process_requirements(html, {}, {}, catalog_format="manual")
        result["issues"].append("Catálogo de hardware indisponível para esta consulta.")
        result["status"] = "needs_review"
    else:
        result = process_requirements(html, context["catalog"], context["aliases"], catalog_format="manual")
        result = apply_curation(result, appid, platform, level, context.get("curation", {}),
                                context["catalog"], context["aliases"])
    try:
        os_text = extract_os_text(text)
    except ValueError as exc:
        os_text = None
        result["issues"].append(str(exc))
        result["status"] = "needs_review"
    # O texto será exibido como texto React, sem injetar HTML da Steam.
    return {**{key: result[key] for key in ("curation", "original_requirements", "original_hardware", "original_issues") if key in result},
            **({"requirements_kind": "notes_only"} if is_notes_only_requirement_text(text) else {}),
            "text": text, "os_text": os_text, "status": result["status"],
            "requirements": result["requirements"], "issues": result["issues"],
            "hardware": result["hardware"], "score_version": MANUAL_SCORE_VERSION}
