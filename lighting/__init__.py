"""Explicit, serialized BLE operations outside the web and sensor loops."""

import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

from . import arcadia, fluval_controls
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


def fixtures():
    """Pi-local bindings confirmed against the manufacturer's device manager."""
    try:
        configured = json.loads((ROOT / "fixtures.json").read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(configured, dict):
        return {}
    return {
        address: dict(
            role=item["role"],
            model=item["model"],
            uvb_verified=item.get("uvb_verified") is True,
            factory_login=item.get("factory_login") is True,
        )
        for address, item in configured.items()
        if re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", address)
        and isinstance(item, dict)
        and item.get("role") in ("Canopy", "UVB")
        and isinstance(item.get("model"), str)
    }


def records(directory):
    for path in sorted(directory.glob("*.json"), reverse=True):
        try:
            record = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(record, dict):
            yield path, record


def cycle_history(address):
    """Previous distinct cycles for this fixture only, including the original."""
    backups = []
    for path, item in records(ROOT / address.replace(":", "")):
        if item.get("address") != address or not item.get("custom_cycles_complete"):
            continue
        try:
            slots = arcadia.settings(item)["slots"]
        except (TypeError, KeyError, AttributeError):
            continue
        if not backups or slots != backups[-1]["slots"]:
            backups.append(dict(name=path.name, slots=slots))
    return backups[:9] + backups[-1:] if len(backups) > 10 else backups


def saved_settings(include_history=True):
    """Expose offline snapshots separately from successful live imports."""
    result = {}
    for directory in ROOT.glob("*"):
        if not re.fullmatch("[0-9a-fA-F]{12}", directory.name):
            continue
        for path, item in records(directory):
            address = item.get("address")
            if not isinstance(address, str) or address.replace(":", "") != directory.name:
                continue
            if not item.get("updated"):
                continue
            if item.get("product") == "0133" and "settings" in item:
                try:
                    raw = bytes.fromhex(item["raw"])
                    if hashlib.sha256(raw).hexdigest() != item["revision"] or decode(raw) != item["settings"]:
                        continue
                except (KeyError, TypeError, ValueError):
                    continue
                if include_history:
                    item.update(history(address, item["settings"]["mode"]))
            elif not all(k in item for k in ("status", "mode", "rawLevel", "cycle", "schedules")):
                continue
            if include_history and "schedules" in item:
                item["history"] = cycle_history(address)
            result[address] = dict(item, backup=path.name, offline=True)
            break
    return result


def dashboard():
    """Only saved display data. Never start a radio job or expose device identifiers."""
    from bottle import response

    response.set_header("Cache-Control", "no-store")
    return dashboard_data(saved_settings(include_history=False), fixtures())


def dashboard_data(records, bindings):
    saved = {}
    roles = {f["role"]: dict(role=f["role"], model=f["model"]) for f in bindings.values()}
    for address, item in records.items():
        if item.get("product") == "0133" and "settings" in item:
            fields = ("mode", "channels", "power", "times", "day", "night", "enabled", "sleep", "points")
            settings = {k: item["settings"][k] for k in fields if k in item["settings"]}
            saved[f"plant-{len(saved)}"] = dict(
                product="0133", updated=item["updated"], channels=CHANNELS, settings=settings
            )
        elif address in bindings and "schedules" in item:
            cycle = item["cycle"]
            slot = item["schedules"].get(str(cycle), {})
            saved[bindings[address]["role"]] = dict(
                updated=item["updated"],
                mode=item["mode"],
                cycle=cycle,
                rawLevel=item["rawLevel"],
                schedules={str(cycle): dict(complete=True, points=slot["points"])} if slot.get("complete") else {},
            )
    return dict(saved=saved, fixtures=roles, devices=[], imports={})


def history(address, mode):
    backups = []
    previous = None
    for path, item in records(ROOT / address.replace(":", "")):
        if not isinstance(item.get("settings"), dict) or "mode" not in item["settings"]:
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
        record["window"] = fluval_controls.window(raw)
    finally:
        record["backup"] = save(address, record)
    record.update(history(address, record["settings"]["mode"]))
    return record


async def transaction(session, address, body, progress):
    await session.subscribe()
    if session.kind == "arcadia":
        return await arcadia.transact(session, address, body, progress, fixtures().get(address, {}), save, stamp)
    before = snapshot(address, await session.plant())
    if body["action"] == "read":
        return before
    if body.get("revision") != before["revision"]:
        raise ValueError("Settings changed. Import again before saving.")
    draft = body["draft"]
    packet = (
        command(before["settings"], draft) if "mode" in draft else fluval_controls.packet(before["settings"], draft)
    )
    if before["settings"] == draft:
        raise ValueError("No changes")
    await asyncio.sleep(0.35)
    progress["sent"] = True
    await session.send(packet)
    await asyncio.sleep(0.85)
    after = snapshot(address, await session.plant())
    if not fluval_controls.verify(before, after, draft):
        raise ValueError("Readback mismatch")
    return after


def adapters_present():
    return sorted(p.name for p in Path("/sys/class/bluetooth").glob("hci*") if re.fullmatch(r"hci[0-9]+", p.name))


async def connect(client, adapter, timeout=3):
    try:
        await asyncio.wait_for(client.connect(), timeout)
    except Exception as exc:
        if client.is_connected:
            raise
        raise ValueError(
            f"{adapter} heard the light but could not establish a Bluetooth link. "
            "Close the phone app, check range or select another adapter."
        ) from exc


async def execute(body, progress, *, allowed=None):
    from bleak import BleakScanner, BleakClient

    adapter = body.get("adapter", "hci0")
    if "adapter" in body and adapter not in adapters_present():
        raise ValueError("Selected Bluetooth adapter is unavailable. Refresh and scan again.")
    found = {}
    for delay in (0, 0.6):
        await asyncio.sleep(delay)
        devices = await BleakScanner.discover(timeout=2.5, return_adv=True, adapter=adapter)
        for address, (dev, adv) in devices.items():
            kind = identify(address, adv.manufacturer_data)
            if kind and (allowed is None or allowed.get(address) == kind):
                found[address] = (dev, kind, adv)
        if body.get("address") in found or body["action"] == "scan":
            break
    if body["action"] == "scan":
        return dict(
            devices=[
                dict(
                    address=a,
                    rssi=adv.rssi,
                    adapter=adapter,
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
    dev, kind, advertisement = found[address]
    body = dict(body)
    body.pop("verified_product", None)
    if kind == "arcadia" and allowed is not None:
        body["verified_product"] = advertisement.manufacturer_data.get(0x5148, b"")[:2].hex()
    if body["action"] == "apply" and kind != "plant" and allowed is None:
        raise ValueError("Arcadia writes locked")
    # Retry only a failed connection, never the transaction or a partial write.
    for attempt in range(2):
        # Cold BlueZ discovery took over ten seconds on the garage ProT5.
        # Keep the retry short within the gateway's overall deadline.
        slow_discovery = allowed is not None and not attempt
        timeout = 12 if slow_discovery else 3
        client = BleakClient(dev, timeout=timeout, adapter=adapter)
        try:
            try:
                await connect(client, adapter, timeout)
            except ValueError:
                if attempt or client.is_connected:
                    raise
                await asyncio.sleep(0.5)
                continue
            progress["connected"] = True
            record = await transaction(Session(client, kind), address, body, progress)
            # Both transaction paths return from apply only after a matching readback.
            progress["verified"] = body["action"] == "apply"
            record["adapter"] = adapter
            return dict(
                imports={address: record}, message="Readback verified" if progress["sent"] else "Settings backed up"
            )
        finally:
            if client.is_connected:
                # BlueZ on the garage host can take several seconds to confirm link teardown.
                try:
                    await asyncio.wait_for(client.disconnect(), 6 if allowed is not None else 2)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    # BlueZ can drop its bus during teardown. Never replace the original
                    # transaction error or discard a verified garage result. Cancellation
                    # of the overall operation still propagates.
                    if allowed is None:
                        raise
                    progress["disconnect_error"] = True


def worker(body, radio):
    remote = body.get("adapter") == "garage"
    try:
        if not remote and not radio.acquire(blocking=False):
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
                    timeout=50 if remote else 14,
                    check=True,
                )
                result = json.loads(reply.stdout)
            finally:
                if not remote:
                    radio.release()
    except Exception:
        result = dict(message="Lighting worker unavailable. Check the device before retrying any changes.")
    with _lock:
        if remote and body["action"] in ("read", "apply") and body["address"] not in result.get("imports", {}):
            # The gateway consumes the live revision before a transaction. Keep
            # saved settings available but never advertise a failed import as live.
            _state.get("imports", {}).pop(body["address"], None)
        if "imports" in result:
            result["imports"] = {**_state["imports"], **result["imports"]}
        _state.update(result, busy=False)


def endpoint():
    from bottle import request, response
    from hardware.sensor.switchbot_ble import collector

    response.set_header("Cache-Control", "no-store")
    with _lock:
        from .gateway import CONFIG, REMOTE

        _state["adapters"] = adapters_present()
        if (CONFIG / "client.json").is_file():
            _state["adapters"].insert(0, REMOTE)
        _state["fixtures"] = fixtures()
        if request.method == "GET" and not _state["busy"]:
            _state["saved"] = saved_settings()
        if request.method == "POST":
            if request.get_header("X-Requested-With") != "XMLHttpRequest" or not 0 < request.content_length <= 8192:
                response.status = 400
                return {"message": "Invalid lighting request"}
            body = request.json
            if not isinstance(body, dict) or body.get("action") not in ("scan", "read", "apply"):
                response.status = 400
                return {"message": "Unsupported action"}
            adapter = body.setdefault("adapter", "hci0")
            if adapter not in _state["adapters"]:
                return dict(_state, message="Bluetooth adapter unavailable. Refresh and scan again.")
            if body["action"] != "scan" and not any(
                d["address"] == body.get("address") and d["adapter"] == adapter for d in _state["devices"]
            ):
                return dict(_state, message="Scan first")
            if body["action"] == "apply":
                imported = _state["imports"].get(body["address"], {})
                if (
                    imported.get("adapter", "hci0") != adapter
                    or not imported.get("revision")
                    or imported["revision"] != body.get("revision")
                ):
                    return dict(_state, message="Import this fixture before applying changes.")
            if _state["busy"] or (adapter != REMOTE and collector.radio_lock.locked()):
                return dict(_state, message="Bluetooth busy. Retry after the current scan.")
            _state.update(busy=True, message="Communicating…")
            threading.Thread(target=worker, args=(body, collector.radio_lock), daemon=True).start()
        return dict(_state)
