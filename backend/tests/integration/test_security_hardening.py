import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import AsyncClient

from app.core.cookies import CSRF_COOKIE_NAME, CSRF_HEADER_NAME, REFRESH_COOKIE_NAME
from app.core.database import set_rls_org_context


@pytest.mark.asyncio
async def test_rls_helper_executes_parameterized_set_config_on_postgres():
    org_id = uuid.uuid4()

    pg_db = MagicMock()
    pg_db.get_bind.return_value = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    pg_db.execute = AsyncMock()
    await set_rls_org_context(pg_db, org_id)
    pg_db.execute.assert_awaited_once()
    call_args = pg_db.execute.call_args
    assert "set_config('app.current_org_id'" in str(call_args.args[0])
    assert call_args.args[1] == {"org_id": str(org_id)}

    sqlite_db = MagicMock()
    sqlite_db.get_bind.return_value = SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))
    sqlite_db.execute = AsyncMock()
    await set_rls_org_context(sqlite_db, org_id)
    sqlite_db.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_httponly_refresh_cookie_csrf_enforcement_and_logout(client: AsyncClient):
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "cookie_csrf@example.com",
            "password": "StrongPassword123!",
            "full_name": "Cookie User",
            "terms_consent": True,
        },
    )
    assert reg.status_code == 201
    set_cookie_headers = reg.headers.get_list("set-cookie")
    assert any(
        REFRESH_COOKIE_NAME in h and "HttpOnly" in h for h in set_cookie_headers
    )
    csrf_val = client.cookies.get(CSRF_COOKIE_NAME)
    assert csrf_val

    # 1. Cookie refresh without CSRF header -> 403 Forbidden
    no_csrf = await client.post("/api/v1/auth/refresh", json={})
    assert no_csrf.status_code == 403

    # 2. Cookie refresh with mismatched CSRF header -> 403 Forbidden
    bad_csrf = await client.post(
        "/api/v1/auth/refresh",
        json={},
        headers={CSRF_HEADER_NAME: "wrong-csrf-value"},
    )
    assert bad_csrf.status_code == 403

    # 3. Cookie refresh with matching CSRF header -> 200 OK & rotates cookies
    ok_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={},
        headers={CSRF_HEADER_NAME: csrf_val},
    )
    assert ok_refresh.status_code == 200
    new_csrf = client.cookies.get(CSRF_COOKIE_NAME)
    assert new_csrf

    # 4. Logout clears cookies with matching CSRF header
    logout_res = await client.post(
        "/api/v1/auth/logout",
        json={},
        headers={CSRF_HEADER_NAME: new_csrf},
    )
    assert logout_res.status_code == 200
    logout_cookies = logout_res.headers.get_list("set-cookie")
    assert any(REFRESH_COOKIE_NAME in h and 'Max-Age=0' in h for h in logout_cookies)
