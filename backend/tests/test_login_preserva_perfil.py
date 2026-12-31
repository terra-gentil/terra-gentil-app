"""Regressão: entrar de novo com o Google regravava nome e foto por cima do que a pessoa escolheu no perfil."""
import asyncio
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

from app.services.auth_service import upsert_user


def test_login_nao_sobrescreve_nome_nem_foto():
    conn = AsyncMock()

    @asynccontextmanager
    async def fake():
        yield conn

    with patch("app.services.auth_service.get_conn", fake):
        asyncio.run(upsert_user({"sub": "1", "name": "Nome Do Google", "picture": "https://g/f.jpg"}))
    sql = " ".join(conn.execute.call_args.args[0].split())
    assert "SET display_name = EXCLUDED.display_name" not in sql
    assert "ELSE forum_users.display_name END" in sql
    assert "COALESCE(forum_users.avatar_url, EXCLUDED.avatar_url)" in sql
