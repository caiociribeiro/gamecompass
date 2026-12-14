"""Histórico de sugestões: um retrato de cada cálculo feito com conta.

Fica fora do rules_v1: só lê o resultado pronto. Cada retrato guarda o perfil usado (gêneros, temáticas,
âncoras e computador) e os jogos sugeridos com a afinidade, em listas paralelas, porque o Neo4j não guarda
mapas aninhados. Um cálculo igual ao último não cria retrato novo: a página busca sugestões sozinha a cada
visita, e o histórico só deve mudar quando o resultado muda.
"""

import hashlib
import json

MAX_PER_GROUP = 30
KEEP_RUNS = 20
HARDWARE_FIELDS = (("cpuId", "hw_cpu"), ("gpuId", "hw_gpu"), ("ramGb", "hw_ram_gb"), ("os", "hw_os"),
                   ("windowsVersion", "hw_windows_version"))


def snapshot(profile: dict, result: dict, engine_version: str, now: int) -> dict:
    """Propriedades do retrato. Campos vazios ficam de fora (o Neo4j não guarda null)."""
    groups = {name: result.get(name, [])[:MAX_PER_GROUP] for name in ("items", "pending")}
    run = {
        "created_at": now, "last_seen_at": now, "engine_version": engine_version,
        "genres": list(profile.get("genres") or []), "themes": list(profile.get("themes") or []),
        "anchor_ids": list(profile.get("anchorIds") or []),
        "item_ids": [match["game"]["id"] for match in groups["items"]],
        "item_affinities": [int(match["affinity"]) for match in groups["items"]],
        "pending_ids": [match["game"]["id"] for match in groups["pending"]],
        "pending_affinities": [int(match["affinity"]) for match in groups["pending"]],
        "excluded_count": len(result.get("excluded", [])),
    }
    hardware = profile.get("hardware") or {}
    for field, prop in HARDWARE_FIELDS:
        if hardware.get(field) not in (None, ""):
            run[prop] = hardware[field]
    run["signature"] = signature(run)
    return run


def signature(run: dict) -> str:
    """Identifica o resultado e o perfil, sem as datas: dois cálculos iguais têm a mesma assinatura."""
    stable = {key: value for key, value in run.items() if key not in ("created_at", "last_seen_at", "signature", "id")}
    return hashlib.sha256(json.dumps(stable, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def game_ids(run: dict) -> set[str]:
    return {*run.get("item_ids", []), *run.get("pending_ids", []), *run.get("anchor_ids", [])}


def run_from(run: dict, titles: dict[str, str]) -> dict:
    """Formato público de um retrato, com os nomes dos jogos que ainda estão no catálogo."""
    def games(ids_key: str, affinity_key: str):
        return [{"id": gid, "title": titles.get(gid), "affinity": affinity}
                for gid, affinity in zip(run.get(ids_key, []), run.get(affinity_key, []))]
    hardware = None
    if run.get("hw_cpu") and run.get("hw_gpu"):
        hardware = {field: run[prop] for field, prop in HARDWARE_FIELDS if prop in run}
    return {"id": run["id"], "createdAt": run["created_at"], "lastSeenAt": run.get("last_seen_at", run["created_at"]),
            "engineVersion": run.get("engine_version"), "genres": list(run.get("genres", [])), "themes": list(run.get("themes", [])),
            "anchors": [{"id": gid, "title": titles.get(gid)} for gid in run.get("anchor_ids", [])],
            "hardware": hardware, "items": games("item_ids", "item_affinities"),
            "pending": games("pending_ids", "pending_affinities"), "excludedCount": int(run.get("excluded_count", 0))}
