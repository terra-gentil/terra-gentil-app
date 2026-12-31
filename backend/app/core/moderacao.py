"""Moderador por site: edita e apaga tópicos e respostas SÓ do site dele.

Diferente do admin (ADMIN_USER_IDS), que vale nos dois sites e abre as rotas /admin/*.
Variável MODERADORES no Railway: "pj:<uuid>,pj:<uuid>" (vazia = ninguém).
"""
from app.core.config import settings


def _pares() -> set[tuple[str, str]]:
    pares = set()
    for item in settings.MODERADORES.split(","):
        site, sep, user_id = item.strip().partition(":")
        if sep and site.strip() and user_id.strip():
            pares.add((site.strip(), user_id.strip().lower()))
    return pares


def sites_que_modera(user_id: str | None) -> list[str]:
    return sorted(s for s, u in _pares() if user_id and u == user_id.lower())


def pode_moderar(user_id: str | None, site: str) -> bool:
    return settings.is_admin(user_id) or site in sites_que_modera(user_id)
