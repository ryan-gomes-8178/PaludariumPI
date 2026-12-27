"""Exercise the real Bottle routes without starting the Pi hardware or database."""

import json
import sys
from datetime import timedelta
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch
from wsgiref.util import setup_testing_defaults

from bottle import Bottle

from terrariumAuthAPI import terrariumAuthAPI


def test_dashboard_session():
    with patch.dict(
        sys.modules,
        {
            "terrariumDatabase": SimpleNamespace(Setting=None),
            "terrariumUtils": SimpleNamespace(terrariumUtils=None),
        },
    ):
        from terrariumAuth import terrariumAuth

    auth = terrariumAuth(None)
    api = terrariumAuthAPI(SimpleNamespace(engine=SimpleNamespace(auth=auth)))
    app = Bottle()
    api.routes(app)
    ip = "192.0.2.1"

    def call(path, method="POST", cookie="", payload=None):
        body = json.dumps(payload).encode()
        env = {}
        setup_testing_defaults(env)
        env.update(
            PATH_INFO="/api/" + path,
            REQUEST_METHOD=method,
            HTTP_COOKIE=cookie,
            REMOTE_ADDR=ip,
            CONTENT_TYPE="application/json",
            CONTENT_LENGTH=str(len(body)),
        )
        env["wsgi.input"] = BytesIO(body)
        env["wsgi.url_scheme"] = "https"
        headers = {}
        result = b"".join(app(env, lambda status, items, *args: headers.update(items)))
        return json.loads(result), headers.get("Set-Cookie", "")

    preauth = auth.create_preauth_context("owner", ip)
    assert not call("auth/verify", cookie="session_token=" + preauth)[0]["authenticated"]
    with patch.object(auth, "verify_totp_token", return_value=True):
        result, header = call(
            "login/2fa",
            payload={
                "username": "owner",
                "totp_code": "123456",
                "preauth_token": preauth,
            },
        )
    assert result["success"]
    cookie = header.split(";")[0]
    token = cookie.split("=", 1)[1]
    session = auth.sessions[token]
    assert session["two_fa_verified"]
    session["last_activity"] -= timedelta(minutes=25)
    before = session["last_activity"]
    assert auth.verify_session(token, "192.0.2.2", touch=True) is None
    assert call("auth/verify", "GET", cookie)[0]["authenticated"]
    assert session["last_activity"] == before
    result, renewed = call("auth/verify", cookie=cookie)
    assert result["username"] == "owner"
    assert session["last_activity"] > before
    for flag in (cookie, "HttpOnly", "Secure", "SameSite=Strict", "Max-Age=3600"):
        assert flag.lower() in header.lower() and flag.lower() in renewed.lower()
    session["last_activity"] -= timedelta(hours=1)
    assert not call("auth/verify", cookie=cookie)[0]["authenticated"]
    assert token not in auth.sessions

    token = auth.create_session("owner", ip)
    assert call("logout", cookie="session_token=" + token)[0]["success"]
    assert auth.verify_session(token, ip) is None
