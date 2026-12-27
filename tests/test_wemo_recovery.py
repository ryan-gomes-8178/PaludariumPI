from argparse import Namespace
from hashlib import md5
import sqlite3
from unittest.mock import Mock

import pytest

from contrib import wemo_recovery as recovery


class Plug:
    host = "192.0.2.5"
    mac = "001122AABBCC"
    name = "Test"
    model_name = "Socket"
    firmware_version = "test"


@pytest.fixture
def plug(monkeypatch):
    device = Plug()
    device.basicevent = Mock()
    device.basicevent.GetBinaryState.return_value = {"BinaryState": "0"}
    device.setup = Mock()
    monkeypatch.setattr(recovery.pywemo, "Switch", Plug)
    monkeypatch.setattr(recovery.pywemo, "discover_devices", lambda: [device])
    monkeypatch.setattr(recovery.pywemo, "setup_url_for_address", lambda ip: "url")
    monkeypatch.setattr(recovery.pywemo, "device_from_description", lambda url: device)
    return device


def options(**changes):
    return Namespace(
        **dict(
            dict(ip=Plug.host, mac="001122aabbcc", setup=None, configure=None),
            **changes
        )
    )


def test_discover(plug, capsys):
    recovery.run(options(ip=None))
    assert "Relay state 0" in capsys.readouterr().out


def test_wrong_mac(plug):
    with pytest.raises(ValueError):
        recovery.run(options(mac="112233445566", setup="test"))
    plug.setup.assert_not_called()


def test_provision(plug, monkeypatch, capsys):
    monkeypatch.setattr(recovery.getpass, "getpass", lambda prompt: "dummy")
    recovery.run(options(setup="test"))
    plug.setup.assert_called_once_with(ssid="test", password="dummy")
    assert "dummy" not in capsys.readouterr().out


@pytest.mark.parametrize("case", ["ok", "wrong_id", "conflict", "no_state"])
def test_mapping(plug, tmp_path, case):
    path = tmp_path / "app.db"
    relay = md5(b"wemo001122aabbcc").hexdigest() if case != "wrong_id" else "other"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE Relay(id PRIMARY KEY, hardware, name, address)")
        db.execute("INSERT INTO Relay VALUES (?, 'wemo', 'Test', 'old')", (relay,))
        if case == "conflict":
            db.execute(
                "INSERT INTO Relay VALUES ('second','wemo','Other',?)", (plug.host,)
            )
    if case == "no_state":
        plug.basicevent.GetBinaryState.return_value = {}
    if case == "ok":
        recovery.run(options(configure=path))
        with sqlite3.connect(next(tmp_path.glob("*.bak"))) as backup:
            assert backup.execute("SELECT address FROM Relay").fetchone() == ("old",)
    else:
        with pytest.raises((ValueError, KeyError)):
            recovery.run(options(configure=path))
    assert db.execute("SELECT * FROM Relay WHERE id=?", (relay,)).fetchone() == (
        relay,
        "wemo",
        "Test",
        plug.host if case == "ok" else "old",
    )
    db.close()
