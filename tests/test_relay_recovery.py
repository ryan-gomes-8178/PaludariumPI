import unittest
from unittest.mock import Mock

from relay_recovery import RelayRecovery


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.queue = RelayRecovery()
        self.addCleanup(self.queue.close)
        self.config = {"a": ("a",), "b": ("b",)}
        self.load = Mock()
        self.register = Mock()

    def tick(self):
        self.queue.tick(self.config.get, self.load, self.register)
        if self.queue.job:
            self.queue.job[2].exception(timeout=2)

    def test_failed_device_yields_to_next_and_retries_without_writes(self):
        a, b = Mock(), Mock()
        self.load.side_effect = [TimeoutError(), b, a]
        self.queue.pending.extend(["a", "b"])
        for _ in range(5):
            self.tick()
        self.assertEqual([call.args[0] for call in self.register.call_args_list], [b, a])
        self.assertEqual(self.load.call_count, 3)
        a.set_state.assert_not_called()
        b.set_state.assert_not_called()

    def test_removed_or_already_loaded_device_is_discarded(self):
        self.queue.pending.extend(["a", "b"])
        self.tick()
        self.config.clear()
        self.tick()
        self.load.return_value.stop.assert_called_once()
        self.register.assert_not_called()
        self.load.assert_called_once_with("a")

    def test_configuration_change_reloads_current_address(self):
        old, new = Mock(), Mock()
        self.load.side_effect = [old, new]
        self.queue.pending.append("a")
        self.tick()
        self.config["a"] = ("new",)
        self.tick()
        self.tick()
        old.stop.assert_called_once()
        self.register.assert_called_once_with(new)
