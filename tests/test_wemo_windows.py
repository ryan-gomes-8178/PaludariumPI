from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from contrib import wemo_windows as win


@pytest.fixture
def args(monkeypatch, tmp_path):
    opts = SimpleNamespace(
        home="Home",
        interface="Wi-Fi",
        target="Test",
        mac="001122334455",
        reset_ip=None,
        check=False,
    )
    monkeypatch.setattr(win, "current", lambda _: "Home")
    monkeypatch.setattr(win, "wlan", Mock(return_value="All User Profile : Home"))
    monkeypatch.setattr(win.getpass, "getpass", lambda _: "test-only")
    monkeypatch.setattr(win.subprocess, "Popen", Mock())
    monkeypatch.setattr(win.subprocess, "DETACHED_PROCESS", 8, raising=False)
    monkeypatch.setattr(win.subprocess, "CREATE_NEW_PROCESS_GROUP", 512, raising=False)
    monkeypatch.setattr(win.tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(win.time, "sleep", lambda _: None)
    return opts


@pytest.mark.parametrize("fail", [False, True])
def test_restores_home(args, monkeypatch, fail):
    restore = Mock()
    monkeypatch.setattr(win, "restore", restore)
    monkeypatch.setattr(win, "provision", Mock(side_effect=TimeoutError if fail else None))
    if fail:
        with pytest.raises(TimeoutError):
            win.run(args)
    else:
        win.run(args)
    assert restore.call_args.args[:2] == ("Wi-Fi", "Home")
    assert "test-only" not in str(win.subprocess.Popen.call_args)


def test_multiple_plugs(args, monkeypatch):
    monkeypatch.setattr(win, "networks", lambda _: ["WeMo.Mini.111", "WeMo.Mini.222"])
    with pytest.raises(RuntimeError):
        win.find_ap(args.interface)


@pytest.mark.parametrize("wrong", [True, False])
def test_setup_identity_and_cleanup(args, monkeypatch, wrong):
    device = Mock(mac="112233445566" if wrong else args.mac)
    device.get_service.return_value.GetApList.return_value = {"ApList": "Test|1|33|WPA2PSK/AES,"}
    monkeypatch.setattr(win, "connect", lambda _: device)
    monkeypatch.setattr(win, "networks", lambda _: ["WeMo.Mini.111"])
    monkeypatch.setattr(win, "current", lambda _: "WeMo.Mini.111")
    if wrong:
        with pytest.raises(win.WrongPlug):
            win.provision(args, "test-only")
        device.setup.assert_not_called()
    else:
        win.provision(args, "test-only")
        device.setup.assert_called_once_with(ssid="Test", password="test-only")
    assert win.wlan.call_args.args[:2] == ("delete", "profile")
    assert "test-only" not in str(win.wlan.call_args_list)


def test_cancel_reset(args, monkeypatch):
    args.reset_ip = "192.0.2.1"
    device = Mock(mac=args.mac)
    device.get_state.return_value = 1
    monkeypatch.setattr(win, "connect", lambda _: device)
    monkeypatch.setattr(win, "networks", lambda _: [])
    monkeypatch.setattr("builtins.input", lambda _: "")
    win.run(args)
    device.reset.assert_not_called()
    win.subprocess.Popen.assert_not_called()


@pytest.mark.parametrize("name,allowed", [("wemo-reconnect-Ab9_z", True), ("other-Ab9_z", False)])
def test_watchdog_marker(args, tmp_path, monkeypatch, name, allowed):
    marker = tmp_path / name
    marker.touch()
    restore = Mock()
    monkeypatch.setattr(win, "restore", restore)
    monkeypatch.setattr(win.sys, "argv", ["tool", "--restore", str(marker), args.interface, args.home])
    win.main()
    if allowed:
        restore.assert_called_once_with(args.interface, args.home, marker)
    else:
        restore.assert_not_called()
