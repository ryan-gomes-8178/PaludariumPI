"""Explicit, serialized BLE operations outside the web and sensor loops."""

import asyncio
import hashlib
import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

from .adapters import CHANNELS, Session, command, decode, identify

ROOT = Path("data/lighting")
_lock = threading.Lock()
_state = {"busy": False, "devices": [], "message": "", "imports": {}}


def stamp():
    return datetime.now(timezone.utc).isoformat()


def save(address, record):
    directory = ROOT / address.replace(":", "")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / (stamp().replace(":", "-") + ".json")
    with path.open("x") as file:
        json.dump(record, file)
        file.flush()
        os.fsync(file.fileno())
    return path.name


def history(address, mode):
    backups = []
    previous = None
    for path in sorted((ROOT / address.replace(":", "")).glob("*.json"), reverse=True):
        item = json.loads(path.read_text())
        if "settings" not in item:
            continue
        settings = item["settings"]
        if settings["mode"] != "Manual" and not previous:
            previous = settings["mode"]
        if settings["mode"] == mode:
            backups.append(dict(name=path.name, settings=settings))
    return dict(backups=backups[:9] + backups[-1:] if len(backups) > 10 else backups, previous=previous)


def snapshot(address, raw):
    record = dict(
        address=address,
        product="0133",
        raw=raw.hex(),
        updated=stamp(),
        revision=hashlib.sha256(raw).hexdigest(),
        channels=CHANNELS,
    )
    try:
        record["settings"] = decode(raw)
    finally:
        record["backup"] = save(address, record)
    record.update(history(address, record["settings"]["mode"]))
    return record


async def transaction(session, address, body, progress):
    await session.subscribe()
    if session.kind == "arcadia":
        if body["action"] != "read":
            raise ValueError("Arcadia writes locked")
        record = dict(address=address, updated=stamp(), **await session.arcadia())
        record["backup"] = save(address, record)
        return record
    before = snapshot(address, await session.plant())
    if body["action"] == "read":
        return before
    if body.get("revision") != before["revision"]:
        raise ValueError("Settings changed. Import again before saving.")
    draft = body["draft"]
    packet = command(before["settings"], draft)
    if before["settings"] == draft:
        raise ValueError("No changes")
    await asyncio.sleep(0.35)
    progress["sent"] = True
    await session.send(packet)
    await asyncio.sleep(0.85)
    after = snapshot(address, await session.plant())
    if any(after["settings"].get(k) != v for k, v in draft.items()):
        raise ValueError("Readback mismatch")
    return after


async def execute(body, progress):
    from bleak import BleakScanner, BleakClient

    found = {}
    for delay in (0, 0.6):
        await asyncio.sleep(delay)
        devices = await BleakScanner.discover(timeout=3, return_adv=True)
        for address, (dev, adv) in devices.items():
            kind = identify(address, adv.manufacturer_data)
            if kind:
                found[address] = (dev, kind, adv)
        if body.get("address") in found or body["action"] == "scan":
            break
    if body["action"] == "scan":
        return dict(
            devices=[
                dict(
                    address=a,
                    kind=k,
                    name=adv.local_name or "",
                    seen=stamp(),
                    product="0133" if k == "plant" else adv.manufacturer_data[0x5148][:2].hex(),
                )
                for a, (_, k, adv) in found.items()
            ],
            message="Scan complete",
        )
    address = body["address"]
    if address not in found:
        raise ValueError("Fixture not advertising. Close the phone app and retry.")
    dev, kind, _ = found[address]
    if body["action"] == "apply" and kind != "plant":
        raise ValueError("Arcadia writes locked")
    client = BleakClient(dev, timeout=4)
    try:
        await client.connect()
        record = await transaction(Session(client, kind), address, body, progress)
        return dict(
            imports={address: record}, message="Readback verified" if progress["sent"] else "Settings backed up"
        )
    finally:
        if client.is_connected:
            await asyncio.wait_for(client.disconnect(), 2)


def worker(body, radio):
    try:
        if not radio.acquire(blocking=False):
            result = dict(message="Bluetooth busy. Retry after the sensor scan.")
        else:
            try:
                version = hashlib.sha256(Path(__file__).with_name("requirements.txt").read_bytes()).hexdigest()
                python = Path("venv") / ("lighting-" + version) / "bin/python"
                reply = subprocess.run(
                    [str(python) if python.exists() else sys.executable, "-m", "lighting"],
                    input=json.dumps(body),
                    capture_output=True,
                    text=True,
                    timeout=14,
                    check=True,
                )
                result = json.loads(reply.stdout)
            finally:
                radio.release()
    except Exception:
        result = dict(message="Lighting worker unavailable. Check the device before retrying any changes.")
    with _lock:
        if "imports" in result:
            result["imports"] = {**_state["imports"], **result["imports"]}
        _state.update(result, busy=False)


def endpoint():
    from bottle import request, response
    from hardware.sensor.switchbot_ble import collector

    response.set_header("Cache-Control", "no-store")
    with _lock:
        if request.method == "POST":
            if request.get_header("X-Requested-With") != "XMLHttpRequest" or not 0 < request.content_length <= 8192:
                response.status = 400
                return {"message": "Invalid lighting request"}
            body = request.json
            if not isinstance(body, dict) or body.get("action") not in ("scan", "read", "apply"):
                response.status = 400
                return {"message": "Unsupported action"}
            if body["action"] != "scan" and not any(d["address"] == body.get("address") for d in _state["devices"]):
                return dict(_state, message="Scan first")
            if body["action"] == "apply":
                imported = _state["imports"].get(body["address"], {})
                if not imported.get("revision") or imported["revision"] != body.get("revision"):
                    return dict(_state, message="Import this fixture before applying changes.")
            if _state["busy"] or collector.radio_lock.locked():
                return dict(_state, message="Bluetooth busy. Retry after the current scan.")
            _state.update(busy=True, message="Communicating…")
            threading.Thread(target=worker, args=(body, collector.radio_lock), daemon=True).start()
        return dict(_state)
