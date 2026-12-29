import asyncio
import json
import threading
import types
import unittest
from unittest.mock import AsyncMock, patch

import lighting
from lighting import gateway

PLANT = "11:22:33:44:55:66"
ARC = "11:22:33:44:55:77"
REV = "a" * 64


class TestGateway(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.server = gateway.Gateway({"peer": "100.64.0.1", "fixtures": {PLANT: "plant", ARC: "arcadia"}})
        self.read = {"adapter": "garage", "action": "read", "address": PLANT}
        self.apply = dict(self.read, action="apply", revision=REV, draft={"mode": "Auto"})

    async def test_reject_unlisted_or_wrong_operation(self):
        with patch.object(gateway, "execute") as execute:
            for args in [
                dict(self.read, address="00:00:00:00:00:00"),
                dict(self.read, action="clock"),
                dict(self.read, adapter="hci0"),
                dict(self.apply, address=ARC),
                self.apply,
            ]:
                with self.assertRaises(ValueError):
                    await self.server.dispatch(args)
            execute.assert_not_called()

    async def test_arcadia_disconnect_eof_preserves_read_outcome(self):
        client = types.SimpleNamespace(is_connected=True, disconnect=AsyncMock(side_effect=EOFError))
        devices = {ARC: (object(), types.SimpleNamespace(manufacturer_data={}))}
        scanner = types.SimpleNamespace(discover=AsyncMock(return_value=devices))
        bleak = types.SimpleNamespace(BleakScanner=scanner, BleakClient=lambda *a, **kw: client)
        body = dict(action="read", address=ARC)
        with patch.dict("sys.modules", bleak=bleak), patch.object(
            lighting, "identify", return_value="arcadia"
        ), patch.object(lighting, "connect", new_callable=AsyncMock) as connect, patch.object(
            lighting, "transaction", new_callable=AsyncMock
        ) as transaction:
            transaction.return_value = {"address": ARC}
            result = await lighting.execute(body, dict(sent=False), allowed=self.server.allowed)
            self.assertEqual(result["imports"][ARC]["address"], ARC)
            connect.assert_awaited_once_with(client, "hci0", 12)
            transaction.assert_awaited_once()
            transaction.side_effect = ValueError("incomplete read")
            with self.assertRaisesRegex(ValueError, "incomplete read"):
                await lighting.execute(body, dict(sent=False), allowed=self.server.allowed)
            with self.assertRaises(EOFError):
                await lighting.execute(body, dict(sent=False))
            self.assertEqual(client.disconnect.await_count, 3)
            connect.assert_awaited_with(client, "hci0", 3)

    async def test_fluval_discovery_budget_and_disconnect(self):
        client = types.SimpleNamespace(is_connected=True, disconnect=AsyncMock(side_effect=EOFError))
        devices = {PLANT: (object(), types.SimpleNamespace(manufacturer_data={}))}
        scanner = types.SimpleNamespace(discover=AsyncMock(return_value=devices))
        bleak = types.SimpleNamespace(BleakScanner=scanner, BleakClient=lambda *a, **kw: client)
        body = dict(action="read", address=PLANT)
        with patch.dict("sys.modules", bleak=bleak), patch.object(
            lighting, "identify", return_value="plant"
        ), patch.object(lighting, "connect", new_callable=AsyncMock) as connect, patch.object(
            lighting, "transaction", new_callable=AsyncMock
        ) as transaction:
            transaction.return_value = {"address": PLANT}
            result = await lighting.execute(body, dict(sent=False), allowed=self.server.allowed)
            self.assertEqual(result["imports"][PLANT]["address"], PLANT)
            connect.assert_awaited_once_with(client, "hci0", 12)
            transaction.assert_awaited_once()
            for error in (EOFError(), asyncio.TimeoutError(), OSError()):
                client.disconnect.side_effect = error
                progress = dict(sent=True)
                result = await lighting.execute(dict(body, action="apply"), progress, allowed=self.server.allowed)
                self.assertEqual(result["message"], "Readback verified")
                self.assertTrue(progress["disconnect_error"])
                self.assertTrue(progress["verified"])
                connect.assert_awaited_with(client, "hci0", 12)
            self.assertEqual(transaction.await_count, 4)
            transaction.side_effect = ValueError("Readback mismatch")
            with self.assertRaisesRegex(ValueError, "Readback mismatch"):
                await lighting.execute(dict(body, action="apply"), dict(sent=True), allowed=self.server.allowed)
            self.assertEqual(transaction.await_count, 5)

    async def test_canopy_verified_apply_survives_teardown(self):
        client = types.SimpleNamespace(is_connected=True, disconnect=AsyncMock(side_effect=EOFError))
        devices = {ARC: (object(), types.SimpleNamespace(manufacturer_data={0x5148: bytes.fromhex("0050")}))}
        scanner = types.SimpleNamespace(discover=AsyncMock(return_value=devices))
        bleak = types.SimpleNamespace(BleakScanner=scanner, BleakClient=lambda *a, **kw: client)
        body = dict(action="apply", address=ARC)
        with patch.dict("sys.modules", bleak=bleak), patch.object(
            lighting, "identify", return_value="arcadia"
        ), patch.object(lighting, "connect", new_callable=AsyncMock) as connect, patch.object(
            lighting, "transaction", new_callable=AsyncMock, return_value=dict(address=ARC, mode="Manual", rawLevel=0)
        ) as transaction:
            result = await lighting.execute(body, dict(sent=True), allowed=self.server.allowed)
            connect.assert_awaited_once_with(client, "hci0", 12)
            transaction.assert_awaited_once()
            self.assertEqual(result["imports"][ARC]["rawLevel"], 0)
            self.assertEqual(result["message"], "Readback verified")

    async def test_preflight_failure_requires_new_read(self):
        self.server.imports[PLANT] = REV
        with patch.object(gateway, "execute", side_effect=asyncio.TimeoutError()) as execute:
            reply = await self.server.dispatch(self.apply)
            self.assertIn("No settings sent", reply["message"])
            with self.assertRaises(ValueError):
                await self.server.dispatch(self.apply)
            execute.assert_awaited_once()

    async def test_failure_removes_only_affected_live_import(self):
        state = dict(imports={PLANT: {}, ARC: {}}, saved={PLANT: {"offline": True}})
        proc = types.SimpleNamespace(stdout=json.dumps({"message": gateway.UNCERTAIN}))
        with patch.object(lighting, "_state", state), patch.object(lighting.subprocess, "run", return_value=proc):
            lighting.worker(self.apply, threading.Lock())
        self.assertEqual(state["imports"], {ARC: {}})
        self.assertTrue(state["saved"][PLANT]["offline"])

    async def test_scan_is_garage_only(self):
        with patch.object(
            gateway, "execute", return_value={"devices": [{"adapter": "hci0", "address": PLANT}]}
        ) as execute:
            reply = await self.server.dispatch(dict(adapter="garage", action="scan"))
            self.assertEqual(reply["devices"][0]["adapter"], "garage")
            self.assertEqual(execute.call_args.kwargs["allowed"], self.server.allowed)

    async def test_ambiguous_write_consumes_import_once(self):
        async def run(body, progress, allowed):
            if body["action"] == "read":
                return dict(imports={PLANT: dict(address=PLANT, revision=REV, backups=[1])}, message="read")
            progress["sent"] = True
            raise asyncio.TimeoutError()

        with patch.object(gateway, "execute", side_effect=run) as execute:
            reply = await self.server.dispatch(self.read)
            self.assertNotIn("backups", reply["record"])
            reply = await self.server.dispatch(self.apply)
            self.assertEqual(reply["message"], gateway.UNCERTAIN)
            with self.assertRaises(ValueError):
                await self.server.dispatch(self.apply)
            self.assertEqual(execute.await_count, 2)

    async def test_unavailable_gateway_does_not_retry(self):
        with patch.object(gateway, "exchange", side_effect=OSError()) as call:
            result = await gateway.remote(self.apply)
            self.assertEqual(result["message"], gateway.UNCERTAIN)
            call.assert_awaited_once()

    async def test_wrong_source_never_reads_request(self):
        writer = types.SimpleNamespace(get_extra_info=lambda _: ("100.64.0.5", 4321), close=lambda: None)
        reader = AsyncMock()
        await self.server.handle(reader, writer)
        reader.readline.assert_not_called()

    async def test_reject_mismatched_response(self):
        with self.assertRaises(ValueError):
            gateway.store_reply(self.read, {"record": {"address": ARC}})

    async def test_remote_bypasses_sensor_lock(self):
        lock = threading.Lock()
        state = {"busy": True}
        proc = types.SimpleNamespace(stdout=json.dumps({"message": "done"}))
        with lock, patch.object(lighting, "_state", state), patch.object(
            lighting.subprocess, "run", return_value=proc
        ) as call:
            lighting.worker(self.read, lock)
            self.assertTrue(lock.locked())
            call.assert_called_once()
            self.assertEqual(state, {"message": "done", "busy": False})

    async def test_concurrent_request_does_not_start_scan(self):
        async with self.server.lock:
            with patch.object(gateway, "execute") as execute:
                result = await self.server.dispatch(self.read)
                self.assertIn("busy", result["message"])
                execute.assert_not_called()
