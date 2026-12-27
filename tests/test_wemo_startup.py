from unittest.mock import Mock

import pytest

import hardware.relay as relay
from hardware.relay.wemo_relay import terrariumRelayWeMo


@pytest.mark.parametrize("driver, seconds", [(relay.terrariumRelay, 10), (terrariumRelayWeMo, 75)])
def test_only_wemo_gets_more_time_to_load(monkeypatch, driver, seconds):
    plug = object.__new__(driver)
    plug._load_hardware = Mock()
    plug._device = {"address": "192.0.2.1"}
    plug._terrariumRelay__relay_cache = Mock()
    plug._terrariumRelay__relay_cache.get_data.return_value = None
    load = Mock(return_value=Mock(mac="001122334455"))
    monkeypatch.setattr(relay, "func_timeout", load)

    plug.load_hardware()

    load.assert_called_once_with(seconds, plug._load_hardware)
    assert plug._UPDATE_TIME_OUT == 10
