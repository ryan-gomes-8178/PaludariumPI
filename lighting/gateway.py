"""One bounded JSON exchange per mutually authenticated TLS connection."""

import asyncio
import ipaddress
import json
import re
import ssl
import time
from pathlib import Path

from . import execute, save, snapshot, fixtures, arcadia, cycle_history

CONFIG = Path.home() / ".config" / "pal-lighting"
REMOTE = "garage"
PORT = 18443
LIMIT = 65536
UNCERTAIN = "Write outcome uncertain. Import again and check the fixture before retrying."


def tls(server):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_verify_locations(cafile=str(CONFIG / "peer.crt"))
    ctx.load_cert_chain(str(CONFIG / "identity.crt"), str(CONFIG / "identity.key"))
    return ctx


def encode(value):
    return json.dumps(value, allow_nan=False).encode() + b"\n"


def request_for_radio(body, allowed):
    if not isinstance(body, dict) or body.get("adapter") != REMOTE:
        raise ValueError("Invalid gateway request")
    action = body.get("action")
    if action == "scan":
        return dict(action=action, adapter="hci0")
    address = body.get("address")
    if not isinstance(address, str) or address not in allowed or action not in ("read", "apply"):
        raise ValueError("Unknown fixture or operation")
    if action == "apply" and allowed[address] != "plant":
        binding = fixtures().get(address, {})
        if allowed[address] != "arcadia" or not arcadia.identity(binding) or body.get("confirm_fixture") != address:
            raise ValueError("Confirm the bound Arcadia fixture")
    request = dict(action=action, address=address, adapter="hci0")
    if action == "apply":
        if not isinstance(body.get("draft"), dict) or not re.fullmatch("[0-9a-f]{64}", str(body.get("revision", ""))):
            raise ValueError("Import settings before saving")
        if allowed[address] == "arcadia":
            request["confirm_uvb"] = body.get("confirm_uvb")
        request.update(draft=body["draft"], revision=body["revision"])
    elif body.get("pin") and allowed[address] == "arcadia":
        request["pin"] = body["pin"]
    return request


class Gateway:
    def __init__(self, config):
        self.peer = str(ipaddress.IPv4Address(config["peer"]))
        self.allowed = config["fixtures"]
        self.lock = asyncio.Lock()
        self.imports = {}

    async def dispatch(self, body):
        request = request_for_radio(body, self.allowed)
        if self.lock.locked():
            return {"message": "Garage Bluetooth busy. Try again when the current request finishes."}
        async with self.lock:
            action = request["action"]
            address = request.get("address")
            if action == "read":
                self.imports.pop(address, None)
            if action == "apply":
                if self.imports.get(address) != request["revision"]:
                    raise ValueError("Read this fixture again. No change sent by the gateway.")
                self.imports.pop(address)
            progress = {"sent": False}
            started = time.monotonic()
            try:
                # Budget for cold discovery, preflight backup, one command, verified
                # readback and bounded teardown, inside the Pi 4 exchange timeout.
                deadline = {"scan": 18, "read": 30, "apply": 40}[action]
                result = await asyncio.wait_for(execute(request, progress, allowed=self.allowed), deadline)
            except Exception as exc:
                if progress["sent"]:
                    return {"message": UNCERTAIN}
                if action == "apply":
                    reason = str(exc) if isinstance(exc, ValueError) else "Bluetooth connection or backup failed."
                    return {"message": f"No settings sent. {reason} Read the fixture again."}
                if isinstance(exc, ValueError):
                    raise
                return {"message": "Garage Bluetooth read failed. Check range and close the phone app."}
            finally:
                # No addresses, credentials, revisions or packet contents in service logs.
                print(
                    f"lighting {action} {self.allowed.get(address, 'scan')} "
                    f"connected={bool(progress.get('connected'))} sent={progress['sent']} "
                    f"verified={bool(progress.get('verified'))} teardown_error={bool(progress.get('disconnect_error'))} "
                    f"elapsed={time.monotonic() - started:.1f}s",
                    flush=True,
                )
            if action == "scan":
                for device in result["devices"]:
                    device["adapter"] = REMOTE
                return result
            record = result["imports"][address]
            self.imports.pop(address, None)
            if "revision" in record and record.get("editable", True):
                self.imports[address] = record["revision"]
            return {
                "record": {k: v for k, v in record.items() if k not in ("backup", "backups", "previous")},
                "message": result["message"],
            }

    async def handle(self, reader, writer):
        try:
            if writer.get_extra_info("peername")[0] != self.peer:
                return
            line = await asyncio.wait_for(reader.readline(), 3)
            if not line.endswith(b"\n") or len(line) > 8192:
                return
            try:
                reply = await self.dispatch(json.loads(line))
            except ValueError as exc:
                reply = {"message": str(exc)}
            writer.write(encode(reply))
            await asyncio.wait_for(writer.drain(), 2)
        except (OSError, asyncio.TimeoutError, ValueError):
            pass
        finally:
            writer.close()


async def serve():
    config = json.loads((CONFIG / "server.json").read_text())
    host = str(ipaddress.IPv4Address(config["bind"]))
    if host == "0.0.0.0":
        raise ValueError("A specific private interface is required")
    gateway = Gateway(config)
    server = await asyncio.start_server(gateway.handle, host, PORT, ssl=tls(True), limit=8192, ssl_handshake_timeout=4)
    async with server:
        await server.serve_forever()


def store_reply(body, reply):
    if "record" not in reply:
        if "devices" in reply and body["action"] == "scan":
            return dict(devices=reply["devices"], message="Garage scan complete")
        return {"message": reply["message"]}
    address = body["address"]
    record = reply["record"]
    if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", address) or record["address"] != address:
        raise ValueError("Unexpected fixture identity")
    if record.get("product") == "0133":
        record = snapshot(address, bytes.fromhex(record["raw"]))
    else:
        record["backup"] = save(address, record)
        record["history"] = cycle_history(address)
    record["adapter"] = REMOTE
    return dict(imports={address: record}, message=reply["message"])


async def exchange(body):
    config = json.loads((CONFIG / "client.json").read_text())
    host = str(ipaddress.IPv4Address(config["host"]))
    reader, writer = await asyncio.open_connection(host, PORT, ssl=tls(False), server_hostname=host, limit=LIMIT)
    try:
        writer.write(encode(body))
        await writer.drain()
        line = await reader.readline()
        if not line.endswith(b"\n"):
            raise ValueError("Incomplete gateway reply")
        return store_reply(body, json.loads(line))
    finally:
        writer.close()


async def remote(body):
    try:
        return await asyncio.wait_for(exchange(body), 44)
    except Exception:
        return {
            "message": (
                UNCERTAIN if body["action"] == "apply" else "Garage gateway unavailable. Check the Pi 5 connection."
            )
        }


if __name__ == "__main__":
    asyncio.run(serve())
