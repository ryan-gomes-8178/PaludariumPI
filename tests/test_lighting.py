import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
import types

import lighting
from lighting import adapters as a, classic as c, encryption as wire


def state(body):
    return c.old_packet(bytes([104, 5, *body]))


# Adapted from MrMooreUK/fluvalble tests/test_protocol.py (Apache-2.0).
MANUAL = state([0, 3, 0, 100, 0, 200, 0, 44, 1, 144, 1, 244, 1, *range(1, 21)])
AUTO = state([1, 6, 0, 7, 30, 5, 10, 20, 10, 10, 18, 0, 19, 0, 0, 1, 0, 0, 0, 1, 22, 0])
PRO = state([2, 4, *[v for h in [5, 7, 18, 21] for v in [h, 5, 10, 20, 30, 40, 50]]])
ADDRESS = "AA:BB:CC:DD:EE:FF"


class TestDashboard(unittest.TestCase):
    def test_saved_graphs_without_private_fields(self):
        binding = dict(role="Canopy", model="LumenIZE LED 80w", factory_login=True)
        slot = dict(complete=True, points=[["08:00", 40]], packet="private")
        record = dict(
            address=ADDRESS,
            mode="Auto",
            rawLevel=31,
            cycle=2,
            schedules={"2": slot, "3": slot},
            updated="today",
            history=["private"],
            revision="private",
        )
        data = lighting.dashboard_data({ADDRESS: record, "unknown": record}, {ADDRESS: binding})
        self.assertEqual(set(data["saved"]), {"Canopy"})
        self.assertEqual(data["saved"]["Canopy"]["schedules"], {"2": dict(complete=True, points=slot["points"])})
        for value in (ADDRESS, "private", "factory_login", "unknown"):
            self.assertNotIn(value, str(data))

    def test_fluval_display_only(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(lighting, "ROOT", Path(directory)):
            for raw in (MANUAL, AUTO, PRO):
                original = lighting.snapshot(ADDRESS, raw)
                with patch.object(lighting, "history", side_effect=AssertionError):
                    data = lighting.dashboard_data(lighting.saved_settings(include_history=False), {})
                plant = data["saved"]["plant-0"]
                self.assertEqual(set(plant), {"updated", "product", "channels", "settings"})
                self.assertEqual(
                    plant["settings"], {k: v for k, v in original["settings"].items() if k not in ("presets", "effect")}
                )
                self.assertNotIn(ADDRESS, str(data))


class TestProtocol(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(a.identify(ADDRESS, {0x3130: b"330103"}), "plant")
        self.assertIsNone(a.identify(ADDRESS, {0x3130: b"32"}))
        data = {0x5148: bytes.fromhex("0050aabbccddeeff")}
        self.assertEqual(a.identify(ADDRESS, data), "arcadia")
        self.assertIsNone(a.identify("00:00:00:00:00:00", data))

    def test_channel_order_scaling_and_presets(self):
        m = a.decode(MANUAL)
        self.assertEqual(m["channels"], [10, 20, 30, 40, 50])
        self.assertEqual(m["presets"][-1], [16, 17, 18, 19, 20])
        self.assertEqual(a.command(m, m)[2:-1], bytes.fromhex("006400c8012c019001f4"))
        for invalid in (True, -1, 101, 1.2):
            with self.assertRaises(ValueError):
                a.command(m, dict(m, channels=[0, 0, 0, 0, invalid]))

    def test_schedules(self):
        for raw, opcode in [(AUTO, 7), (PRO, 16)]:
            s = a.decode(raw)
            packet = a.command(s, s)
            self.assertEqual(packet[1], opcode)
            self.assertEqual(packet[2:-1], raw[3:-1])
            self.assertTrue(wire.is_valid_fluval_frame(packet))
            self.assertEqual(b"".join(map(wire.decode_message, wire.encode_message_chunks(packet))), packet)
        self.assertEqual(a.decode(AUTO)["sleep"], "22:00")

    def test_reject_corruption_and_bad_times(self):
        with self.assertRaises(ValueError):
            a.decode(PRO[:-1])
        p = a.decode(PRO)
        for points in [p["points"][:3], p["points"] * 3, list(reversed(p["points"]))]:
            with self.assertRaises(ValueError):
                a.command(p, dict(p, points=points))
        for time in ("24:00", "1:00", "12:60", "17:30"):
            with self.assertRaises(ValueError):
                a.command(a.decode(AUTO), dict(a.decode(AUTO), times=[time, "07:30", "18:00", "19:00"]))


class TestTransport(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = patch.object(lighting, "ROOT", Path(directory.name))
        root.start()
        self.addCleanup(root.stop)
        self.session = AsyncMock()
        self.session.kind = "plant"
        self.session.plant.side_effect = [MANUAL, PRO]
        self.body = dict(
            action="apply", revision=lighting.hashlib.sha256(MANUAL).hexdigest(), draft={"mode": "Professional"}
        )
        self.progress = {}

    async def run_command(self):
        with patch("asyncio.sleep", new=AsyncMock()):
            return await lighting.transaction(self.session, ADDRESS, self.body, self.progress)

    async def test_verified_and_backed_up(self):
        after = await self.run_command()
        self.assertEqual(after["settings"]["mode"], "Professional")
        self.session.send.assert_awaited_once_with(c.old_mode_packet(2))
        self.assertEqual(len(list(lighting.ROOT.rglob("*.json"))), 2)

    async def test_stale(self):
        self.body["revision"] = "stale"
        with self.assertRaises(ValueError):
            await self.run_command()
        self.session.send.assert_not_called()

    async def test_backup_failure(self):
        with patch.object(lighting, "save", side_effect=OSError()), self.assertRaises(OSError):
            await self.run_command()
        self.session.send.assert_not_called()

    async def test_failed_write_never_repeated(self):
        self.session.send.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            await self.run_command()
        self.assertTrue(self.progress["sent"])
        self.session.send.assert_awaited_once()

    async def test_readback_mismatch(self):
        self.session.plant.side_effect = [MANUAL, MANUAL]
        with self.assertRaisesRegex(ValueError, "mismatch"):
            await self.run_command()
        self.session.send.assert_awaited_once()

    async def test_uvb_lock(self):
        self.session.kind = "arcadia"
        with self.assertRaises(ValueError):
            await self.run_command()
        self.session.send.assert_not_called()

    async def test_fragmented_read(self):
        s = a.Session(AsyncMock(), "plant")

        async def receive(packet):
            self.assertEqual(packet, c.old_read_params_packet())
            for chunk in wire.encode_message_chunks(PRO):
                s.queue.put_nowait(chunk)

        s.send = receive
        self.assertEqual(await s.plant(), PRO)

    async def test_disconnect_on_failure(self):
        client = AsyncMock()
        client.is_connected = True
        scanner = AsyncMock()
        scanner.discover.return_value = {ADDRESS: (object(), types.SimpleNamespace(manufacturer_data={0x3130: b"33"}))}
        bleak = types.SimpleNamespace(BleakScanner=scanner, BleakClient=lambda *args, **kwargs: client)
        with patch.dict("sys.modules", bleak=bleak), patch.object(lighting, "transaction", side_effect=TimeoutError()):
            with self.assertRaises(TimeoutError):
                await lighting.execute(dict(action="read", address=ADDRESS), {})
        client.disconnect.assert_awaited_once()

    async def test_contention_skips_worker(self):
        import threading

        lock = threading.Lock()
        with patch.object(lighting, "_state", {}), lock, patch.object(lighting.subprocess, "run") as run:
            lighting.worker({"action": "scan"}, lock)
            run.assert_not_called()
            self.assertFalse(lighting._state["busy"])
            self.assertIn("busy", lighting._state["message"])

    async def test_arcadia_query_only_no_clock_or_output(self):
        client = AsyncMock()
        s = a.Session(client, "arcadia")
        s.tx = object()
        s.response = False

        async def reply(tx, packet, response):
            self.assertEqual(len(packet), 16)
            self.assertEqual(packet[1], 15)
            self.assertIn(packet[0], (2, 3))
            if packet[0] == 2:
                s.queue.put_nowait(bytes([2, 240, 1, 45, 3]) + bytes(10) + bytes([32]))
            else:
                s.queue.put_nowait(bytes([3, 240, packet[2], 1, 134, 5, 45]) + bytes(144) + bytes([48]))

        client.write_gatt_char.side_effect = reply
        status = await s.arcadia()
        self.assertEqual(status["cycle"], 3)
        self.assertEqual(status["schedules"]["3"]["points"], [["06:05", 45]])
        self.assertEqual(set(status["schedules"]), set("23456"))
        self.assertTrue(status["custom_cycles_complete"])
        self.assertEqual([call.args[1][2] for call in client.write_gatt_char.await_args_list[1:]], [3, 2, 4, 5, 6])
        self.assertFalse(a.decode_cycle(bytes([3, 240, 3, 2, 134, 5, 45]))["complete"])

    async def test_adapter_and_link_retry(self):
        scanner = AsyncMock()
        scanner.discover.return_value = {ADDRESS: (object(), types.SimpleNamespace(manufacturer_data={0x3130: b"33"}))}
        client = AsyncMock()
        client.is_connected = False
        client.connect.side_effect = [OSError("aborted"), OSError("aborted")]
        bleak = types.SimpleNamespace(BleakScanner=scanner, BleakClient=lambda *args, **kwargs: client)
        with patch.dict("sys.modules", bleak=bleak), patch.object(
            lighting, "adapters_present", return_value=["hci1"]
        ), patch.object(lighting, "transaction") as tx:
            with self.assertRaisesRegex(ValueError, "unavailable"):
                await lighting.execute(dict(action="read", address=ADDRESS, adapter="hci2"), {})
            scanner.discover.assert_not_called()
            with self.assertRaisesRegex(ValueError, "hci1 heard"):
                await lighting.execute(dict(action="read", address=ADDRESS, adapter="hci1"), {})
            self.assertEqual(scanner.discover.call_args.kwargs["adapter"], "hci1")
            self.assertEqual(client.connect.await_count, 2)
            tx.assert_not_called()

    async def test_saved_copy_is_separate_from_live_import(self):
        lighting.snapshot(ADDRESS, PRO)
        lighting.save(ADDRESS, dict(address=ADDRESS, device_info={}))
        saved = lighting.saved_settings()[ADDRESS]
        self.assertTrue(saved["offline"])
        self.assertEqual(saved["settings"], a.decode(PRO))
        self.assertNotIn(ADDRESS, lighting._state["imports"])
        path = next(lighting.ROOT.rglob(saved["backup"]))
        path.write_text(path.read_text().replace(saved["revision"], "bad"))
        self.assertEqual(lighting.saved_settings(), {})

    async def test_arcadia_login_is_explicit(self):
        client = AsyncMock()
        session = a.Session(client, "arcadia")
        session.tx = object()
        session.response = False
        with self.assertRaises(ValueError):
            await session.login("oops")
        client.write_gatt_char.assert_not_called()
        await session.login("0918")
        packet = client.write_gatt_char.call_args.args[1]
        self.assertEqual(packet, bytes([5, 240, 0, 0, 9, 1, 8]) + bytes(8) + bytes([80]))
        session.queue.put_nowait(bytes([5, 240, 0]) + bytes(13))
        with self.assertRaisesRegex(ValueError, "Login refused"):
            await session.arcadia()
        self.assertEqual(client.write_gatt_char.call_count, 2)

    async def test_empty_led_cycle_ignores_flagged_padding(self):
        data = bytes([3, 240, 4, 0]) + bytes([128, 0, 0]) * 48 + bytes([0, 48])
        self.assertEqual(a.decode_cycle(data), dict(raw=data.hex(), complete=True, points=[]))

    async def test_factory_init_is_bound_to_verified_address_and_read_only(self):
        import json

        self.session.kind = "arcadia"
        self.session.arcadia.return_value = {"mode": "Manual"}
        await lighting.transaction(self.session, ADDRESS, {"action": "read"}, {})
        self.session.login.assert_not_called()
        (lighting.ROOT / "fixtures.json").write_text(
            json.dumps({ADDRESS: dict(role="UVB", model="ProT5", factory_login=True)})
        )
        with self.assertRaises(ValueError):
            await self.run_command()
        self.session.login.assert_not_called()
        await lighting.transaction(self.session, ADDRESS, {"action": "read"}, {})
        self.session.login.assert_awaited_once_with("1234")
        self.session.send.assert_not_called()
