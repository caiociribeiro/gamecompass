"""Jogos que ficaram abaixo do corte de afinidade, com a explicação de cada parte da nota.

Módulo separado do motor rules_v1: não muda afinidade, corte nem grupos. Usa as mesmas funções
de affinity.py para decompor a nota nas cinco dimensões e mostrar o que faltou.
"""

from .affinity import anchor_aggregate, facet_similarity, key, ordered_sum, preference_coverage, shared, title_key
from .reaction_learning import learned_affinity
from .recommendation_engine import MIN_AFFINITY, anchors_of, liked_extras, profile_ready


def affinity_breakdown(user, game, anchors):
    """As dimensões que entraram na nota, na mesma ordem e com os mesmos pesos de content_affinity.

    `points` é a contribuição de cada uma depois da normalização pelos pesos presentes. A soma fica
    a no máximo meio ponto da afinidade do motor, que arredonda o total uma vez só; a nota exibida é
    sempre a do motor.
    """
    classified = game["themes_status"] == "classified"
    genre_anchors = [a for a in anchors if a["genres"]]
    theme_anchors = [a for a in anchors if a["themes_status"] == "classified" and a["themes"]]
    same_studio = next((a for a in anchors if a["id"] != game["id"] and key(a["developer"]) == key(game["developer"])), None) \
        if game["developer"].strip() else None
    parts = []
    if game["genres"] and user["genres"]:
        found = shared(game["genres"], user["genres"])
        parts.append(("genres", "Gêneros escolhidos", 0.4, preference_coverage(game["genres"], user["genres"]),
                      f"{len(found)} de {len(user['genres'])}: {', '.join(found)}" if found
                      else f"nenhum dos seus gêneros ({', '.join(user['genres'])})"))
    if game["genres"] and genre_anchors:
        value = anchor_aggregate([facet_similarity(game["genres"], a["genres"]) for a in genre_anchors])
        parts.append(("anchor_genres", "Gêneros das âncoras", 0.25, value, f"{round(value * 100)}% de semelhança"))
    if game["developer"].strip() and any(a["developer"].strip() for a in anchors):
        parts.append(("studio", "Estúdio", 0.05, 1 if same_studio else 0,
                      f"mesmo estúdio de {same_studio['title']}" if same_studio else "nenhuma âncora do mesmo estúdio"))
    if classified and game["themes"] and user["themes"]:
        found = shared(game["themes"], user["themes"])
        parts.append(("themes", "Temáticas escolhidas", 0.15, preference_coverage(game["themes"], user["themes"]),
                      f"{len(found)} de {len(user['themes'])}: {', '.join(found)}" if found
                      else f"nenhuma das suas temáticas ({', '.join(user['themes'])})"))
    if classified and game["themes"] and theme_anchors:
        value = anchor_aggregate([facet_similarity(game["themes"], a["themes"]) for a in theme_anchors])
        parts.append(("anchor_themes", "Temáticas das âncoras", 0.15, value, f"{round(value * 100)}% de semelhança"))
    total = ordered_sum(weight for *_, weight, _, _ in parts)
    return [{"id": ident, "label": label, "weight": round(weight * 100), "value": value,
             "points": 100 * value * weight / total if total else 0, "detail": detail}
            for ident, label, weight, value, detail in parts]


def summary(game):
    return {field: game.get(field) for field in ("id", "title", "image_url", "developer", "year", "genres", "themes", "price_text")}


def below_cut(user, games, hardware, *, limit=12):
    """Os jogos candidatos que combinam menos do que o corte, do mais próximo ao mais distante.

    Só com o perfil completo, como build_recommendations; sem isso não há sugestões nem corte.
    """
    if not profile_ready(user, games, hardware):
        return {"total": 0, "minimum_affinity": MIN_AFFINITY, "items": []}
    anchors = anchors_of(user, games)
    anchor_ids = {a["id"] for a in anchors}
    hidden = set(user.get("dislikedIds") or [])
    below = []
    for game in games:
        if game["id"] in anchor_ids or game["id"] in hidden:
            continue
        affinity_anchors = anchors + liked_extras(user, games, anchors, game)
        result = learned_affinity(user, game, affinity_anchors)
        if result["affinity"] < MIN_AFFINITY:
            below.append((game, affinity_anchors, result))
    below.sort(key=lambda item: (-item[2]["affinity"], title_key(item[0]["title"]), item[0]["id"]))
    return {"total": len(below), "minimum_affinity": MIN_AFFINITY, "items": [
        {"game": summary(game), "affinity": result["affinity"], "missing": MIN_AFFINITY - result["affinity"],
         "reasons": result["reasons"], "breakdown": affinity_breakdown(user, game, affinity_anchors)}
        for game, affinity_anchors, result in below[:limit]]}

