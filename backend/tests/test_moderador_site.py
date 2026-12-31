"""Moderador por site: mexe só no fórum dele e nunca vira admin."""
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.moderacao import pode_moderar, sites_que_modera
from tests.test_forum_edicao import ALVO, DONO, OUTRO, _conn, _h, _patch

TG = "https://terra-gentil.pages.dev"


def _conn_delete():
    conn = _conn()
    conn.fetchrow.side_effect = None
    conn.fetchrow.return_value = {"user_id": DONO, "bloqueado": False}
    return conn


def test_modera_o_proprio_site(community_client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "MODERADORES", f"pj:{OUTRO}")
    with _patch(_conn()):
        r = community_client.patch(f"/forum/posts/{ALVO}", headers=_h(OUTRO), json={"body": "Corrigido"})
    assert r.status_code == 200
    for alvo in ("topics", "posts"):
        with _patch(_conn_delete()):
            assert community_client.delete(f"/forum/{alvo}/{ALVO}", headers=_h(OUTRO)).status_code == 204


def test_nao_modera_o_outro_site(community_client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "MODERADORES", f"pj:{OUTRO}")
    h = {**_h(OUTRO), "origin": TG}
    with _patch(_conn()):
        assert community_client.patch(f"/forum/posts/{ALVO}", headers=h, json={"body": "Invasão"}).status_code == 403
    for alvo in ("topics", "posts"):
        with _patch(_conn_delete()):
            assert community_client.delete(f"/forum/{alvo}/{ALVO}", headers=h).status_code == 403


def test_moderador_nao_e_admin(monkeypatch):
    monkeypatch.setattr(settings, "MODERADORES", f" pj:{OUTRO.upper()} , torto, pj: ,:x")
    assert sites_que_modera(OUTRO) == ["pj"] and sites_que_modera(DONO) == [] and sites_que_modera(None) == []
    assert not settings.is_admin(OUTRO)
    assert pode_moderar(OUTRO, "pj") and not pode_moderar(OUTRO, "terra-gentil")


def test_vazio_ninguem_modera(monkeypatch):
    monkeypatch.setattr(settings, "MODERADORES", "")
    assert not pode_moderar(OUTRO, "pj")
