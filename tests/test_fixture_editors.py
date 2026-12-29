import copy
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from lighting import arcadia, fluval_controls as flu, gateway
from lighting.adapters import command, decode_cycle
from lighting.classic import old_packet

ADDRESS = "11:22:33:AA:BB:CC"
BINDING = dict(role="Canopy", model="LumenIZE LED 80w", factory_login=True)
UV = dict(role="UVB", model="LumenIZE ProT5 54w", factory_login=True)
POINTS = [["04:49", 0], ["07:00", 49], ["21:00", 29], ["22:00", 0]]


def status():
    return dict(
        mode="Manual",
        rawLevel=0,
        cycle=1,
        custom_cycles_complete=True,
        schedules={str(i): dict(complete=True, points=[]) for i in range(2, 7)},
    )


class ArcadiaTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.before = status()
        self.after = status()
        self.after["schedules"]["2"]["points"] = POINTS
        self.body = dict(
            action="apply",
            verified_product="0050",
            draft=dict(cycle=2, points=POINTS),
            revision=arcadia.revision(self.before),
        )
        self.write = AsyncMock()
        self.session = SimpleNamespace(
            client=SimpleNamespace(write_gatt_char=self.write),
            response=False,
            queue=SimpleNamespace(empty=lambda: True),
            tx=SimpleNamespace(max_write_without_response_size=182),
            login=AsyncMock(),
            arcadia=AsyncMock(side_effect=[self.before, self.after]),
        )
        self.progress = {"sent": False}
        self.save = Mock(return_value="backup")

    async def run_change(self, binding=BINDING):
        return await arcadia.transact(
            self.session, ADDRESS, self.body, self.progress, binding, self.save, lambda: "now"
        )

    async def test_one_frame_and_two_backups(self):
        result = await self.run_change()
        self.assertEqual(self.save.call_count, 2)
        self.write.assert_awaited_once()
        packet = self.write.await_args.args[1]
        self.assertEqual(len(packet), 152)
        self.assertEqual(packet[:10].hex(), "03f10204843100870031")
        self.assertEqual(packet[-4:], bytes([15, 0, 0, 48]))
        self.assertEqual(decode_cycle(bytes([3, 240]) + packet[2:])["points"], POINTS)
        self.assertEqual(result["cycle"], 1)
        self.assertTrue(self.progress["sent"])

    async def test_missing_product_read_has_no_write_capability(self):
        self.body = {"action": "read"}
        result = await self.run_change()
        self.assertNotIn("revision", result)
        self.write.assert_not_called()

    async def test_gateway_uvb_read_not_editable_by_default(self):
        self.body = {"action": "read", "verified_product": "0036"}
        result = await self.run_change(UV)
        self.assertFalse(result["editable"])
        self.write.assert_not_called()

    async def test_wrong_identity_and_uv_lock(self):
        with self.assertRaises(ValueError):
            await self.run_change(UV)
        self.body.update(verified_product="0036", confirm_uvb=ADDRESS)
        with self.assertRaises(ValueError):
            await self.run_change(UV)
        self.body.pop("confirm_uvb")
        with self.assertRaises(ValueError):
            await self.run_change(dict(UV, uvb_verified=True))
        self.write.assert_not_called()
        self.session.login.assert_not_called()

    async def test_stale(self):
        self.body["revision"] = "0" * 64
        with self.assertRaises(ValueError):
            await self.run_change()
        self.write.assert_not_called()

    async def test_incomplete(self):
        self.before["custom_cycles_complete"] = False
        with self.assertRaises(ValueError):
            await self.run_change()
        self.write.assert_not_called()

    async def test_mtu(self):
        self.session.tx.max_write_without_response_size = 20
        with self.assertRaises(ValueError):
            await self.run_change()
        self.write.assert_not_called()

    async def test_backup_failure(self):
        self.save.side_effect = OSError()
        with self.assertRaises(OSError):
            await self.run_change()
        self.write.assert_not_called()

    async def test_mismatch_no_retry(self):
        self.after["cycle"] = 2
        with self.assertRaises(ValueError):
            await self.run_change()
        self.write.assert_awaited_once()
        self.assertTrue(self.progress["sent"])

    def test_manual_and_auto(self):
        packet, _ = arcadia.command(self.before, dict(mode="Manual", rawLevel=29, cycle=1))
        self.assertEqual(packet, bytes.fromhex("02f1001d01") + bytes(10) + bytes([32]))
        packet, _ = arcadia.command(self.after, dict(mode="Auto", rawLevel=100, cycle=2))
        self.assertEqual(packet[2:5], bytes([1, 0, 2]))

    def test_limits(self):
        for d in [
            dict(cycle=1, points=POINTS),
            dict(cycle=2, points=POINTS[::-1]),
            dict(cycle=2, points=POINTS * 13),
            dict(cycle=2, points=[["00:00", True], ["01:00", 0]]),
            dict(mode="Auto", cycle=2, rawLevel=0),
        ]:
            with self.assertRaises(ValueError):
                arcadia.command(self.before, d)

    async def test_gateway_consumes_import(self):
        server = gateway.Gateway(dict(peer="100.64.0.1", fixtures={ADDRESS: "arcadia"}))
        body = dict(self.body, address=ADDRESS, adapter="garage", confirm_fixture=ADDRESS)
        server.imports[ADDRESS] = body["revision"]

        async def lost(request, progress, allowed):
            self.assertNotIn("verified_product", request)
            progress["sent"] = True
            raise EOFError()

        with patch.object(gateway, "fixtures", return_value={ADDRESS: BINDING}), patch.object(
            gateway, "execute", side_effect=lost
        ) as execute:
            self.assertEqual((await server.dispatch(body))["message"], gateway.UNCERTAIN)
            with self.assertRaises(ValueError):
                await server.dispatch(body)
            execute.assert_awaited_once()


class FluvalTests(unittest.TestCase):
    def setUp(self):
        self.state = dict(mode="Manual", channels=[12] * 5, presets=[[0] * 5] * 4, power=True, effect=0)

    def test_manual_controls(self):
        for draft, hexdata in [({"power": False}, "680300"), ({"effect": 11}, "680a0b"), ({"preset": 3}, "680603")]:
            self.assertEqual(flu.packet(self.state, draft), old_packet(bytes.fromhex(hexdata)))
        for draft in [{"power": 0}, {"effect": 0}, {"effect": 12}, {"preset": True}, {"preset": 4}]:
            with self.assertRaises(ValueError):
                flu.packet(self.state, draft)
        self.assertEqual(command(dict(self.state, effect=1), self.state)[:2], bytes([104, 4]))

    def test_readback(self):
        after = copy.deepcopy(self.state)
        after["presets"] = [self.state["channels"]] + self.state["presets"][1:]
        self.assertTrue(flu.verify(dict(settings=self.state), dict(settings=after), dict(preset=0)))
        self.assertFalse(flu.verify(dict(settings=self.state), dict(settings=after), dict(preset=1)))

    def test_timed(self):
        w = dict(start="09:00", end="10:30", enabled=True, effect=8, days=65)
        packet = flu.packet(dict(mode="Auto"), dict(window=w))
        self.assertEqual(packet[2:-1], bytes([193, 9, 0, 10, 30, 8]))
        self.assertEqual(flu.window(bytes([104, 5, 1]) + bytes(18) + packet[2:]), w)
        for bad in [dict(days=0), dict(enabled=1), dict(end="08:00")]:
            with self.assertRaises(ValueError):
                flu.packet(dict(mode="Auto"), dict(window=dict(w, **bad)))
