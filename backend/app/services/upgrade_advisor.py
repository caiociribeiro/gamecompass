"""Melhor troca de uma peça: quantos jogos que combinam com a pessoa passam a rodar.

Módulo separado do motor rules_v1: não muda afinidade, grupos nem vereditos. Ele só repete a
validação de requisitos do próprio motor (assess_hardware) com uma peça trocada por vez e conta
quantos jogos de `excluded` passariam a ser atendidos. Não considera preço nem compatibilidade
física (soquete, fonte, placa-mãe); por isso aponta o modelo de menor desempenho que basta,
nunca "o mais barato".
"""


from .recommendation_engine import assess_hardware, positive, replacement_options

PARTS = (("GPU", "gpuId", "Placa de vídeo"), ("CPU", "cpuId", "Processador"))


def runs(game, profile, hardware):
    """Mesma combinação de mínimo e recomendado que describe_match usa para `compatible`."""
    minimum = assess_hardware(game, profile, hardware, "minimum")["compatibility"]
    recommended = assess_hardware(game, profile, hardware, "recommended")["compatibility"]
    return (recommended if minimum == "needs_review" else minimum) == "compatible"


def lowest_level(game, levels, with_level):
    """Menor nível (lista crescente) com que o jogo roda, ou None. Nota maior nunca piora o resultado."""
    if not levels or not with_level(game, levels[-1]):
        return None
    low, high = 0, len(levels) - 1
    while low < high:
        middle = (low + high) // 2
        if with_level(game, levels[middle]):
            high = middle
        else:
            low = middle + 1
    return levels[low]


def only_failure(match, label):
    """Troca de uma peça só libera o jogo se a única reprovação no mínimo for dessa peça."""
    failed = {check["label"] for check in match["assessments"]["minimum"]["checks"] if check["ok"] is False}
    return failed == {label}


def part_levels(parts, current):
    """Uma peça representante por nota acima da atual, na mesma versão do índice."""
    by_score = {}
    for part in parts:
        score = part.get("performance_score")
        if (positive(score) and part.get("score_version") == current.get("score_version")
                and score > current["performance_score"]):
            by_score.setdefault(score, part)
    return [by_score[score] for score in sorted(by_score)]


def ram_levels(games, profile):
    values = set()
    for game in games:
        platform = game["platforms"].get(profile["os"], {})
        for level in ("minimum", "recommended"):
            ram = ((platform.get(level) or {}).get("requirements") or {}).get("ram_gb")
            if positive(ram) and ram > profile["ramGb"]:
                values.add(ram)
    return sorted(values)


def option(kind, label, needs, games_by_id, models):
    """Agrupa os jogos pelo nível que cada um exige e monta os degraus da troca."""
    steps = []
    for level in sorted(set(needs.values())):
        unlocked = [games_by_id[appid] for appid, need in needs.items() if need <= level]
        steps.append({"level": level, "count": len(unlocked), "models": models(level),
                      "games": [{"id": game["id"], "title": game["title"]} for game in unlocked]})
    # Do menor ao maior: o primeiro degrau é a troca mais modesta que já libera algo; o último libera tudo o que essa peça sozinha libera.
    chosen = [steps[0]] if len(steps) == 1 else [steps[0], steps[-1]]
    return {"kind": kind, "label": label, "count": chosen[-1]["count"], "steps": chosen}


def upgrade_options(user, excluded, hardware):
    """Opções de troca de uma peça só para os jogos de `excluded` (combinam, mas não rodam)."""
    profile = user.get("hardware")
    if not profile or not excluded:
        return []
    games_by_id = {match["game"]["id"]: match["game"] for match in excluded}
    result = []
    for kind, field, label in PARTS:
        games = [match["game"] for match in excluded if only_failure(match, label)]
        if not games:
            continue
        current = next((p for p in hardware[kind] if p["id"] == profile.get(field)), None)
        if not current or not positive(current.get("performance_score")):
            continue
        levels = part_levels(hardware[kind], current)

        def with_part(game, part, field=field):
            return runs(game, {**profile, field: part["id"]}, hardware)

        needs = {}
        for game in games:
            part = lowest_level(game, levels, with_part)
            if part:
                needs[game["id"]] = part["performance_score"]
        if needs:
            def models(level, kind=kind, current=current):
                return [{"name": part["name"], "partId": part["id"]}
                        for part in replacement_options(hardware[kind], current, level, current["score_version"])]
            result.append(option(kind, label, needs, games_by_id, models))
    games = [match["game"] for match in excluded if only_failure(match, "Memória RAM")]
    levels = ram_levels(games, profile)
    needs = {}
    for game in games:
        ram = lowest_level(game, levels, lambda game, value: runs(game, {**profile, "ramGb": value}, hardware))
        if ram:
            needs[game["id"]] = ram
    if needs:
        result.append(option("RAM", "Memória RAM", needs, games_by_id,
                             lambda level: [{"name": f"{level} GB de RAM no total", "partId": None}]))
    order = {kind: index for index, (kind, *_) in enumerate((*PARTS, ("RAM",)))}
    return sorted(result, key=lambda item: (-item["count"], order[item["kind"]]))
