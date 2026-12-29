"""LumenIZE native units, never convert between driver types. See deploy/lighting-gateway.md."""

import asyncio
import hashlib
import json

from .adapters import minute

MODELS = {("Canopy", "LumenIZE LED 80w"): "0050", ("UVB", "LumenIZE ProT5 54w"): "0036"}


def identity(binding):
    return MODELS.get((binding.get("role"), binding.get("model")))


def settings(record):
    return dict(
        mode=record["mode"],
        cycle=record["cycle"],
        rawLevel=record["rawLevel"],
        slots={i: slot["points"] for i, slot in record["schedules"].items()},
    )


def revision(record):
    values = settings(record)
    # Auto output changes with time and is never a requested override.
    if values["mode"] == "Auto":
        values.pop("rawLevel")
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def level(value):
    if type(value) is not int or not 0 <= value <= 100:
        raise ValueError("Use whole device levels from 0 to 100")
    return value


def command(record, draft):
    if not isinstance(draft, dict) or type(draft.get("cycle")) is not int:
        raise ValueError("Choose a cycle")
    index = draft["cycle"]
    expected = settings(record)
    if set(draft) == {"cycle", "points"} and 2 <= index <= 6:
        points = draft["points"]
        if not isinstance(points, list) or not 2 <= len(points) <= 48:
            raise ValueError("Use 2–48 time slots")
        frame = bytearray(152)
        frame[:4] = bytes([3, 241, index, len(points)])
        previous = -1
        for i, point in enumerate(points):
            if not isinstance(point, list) or len(point) != 2:
                raise ValueError("Expected a time and level")
            t = minute(point[0])
            if t <= previous:
                raise ValueError("Slot times must increase")
            previous = t
            frame[4 + 3 * i : 7 + 3 * i] = bytes([128 | (t // 60), t % 60, level(point[1])])
        frame[148:] = bytes([15, 0, 0, 48])
        expected["slots"][str(index)] = points
    elif set(draft) == {"cycle", "mode", "rawLevel"} and 0 <= index <= 6 and draft["mode"] in ("Manual", "Auto"):
        auto = draft["mode"] == "Auto"
        if auto and index >= 2 and len(expected["slots"][str(index)]) < 2:
            raise ValueError("Program this custom cycle before activating it")
        if not auto and index != record["cycle"]:
            raise ValueError("Manual control must preserve the selected cycle")
        value = record["rawLevel"] if auto else level(draft["rawLevel"])
        frame = bytes([2, 241, int(auto), value, index]) + bytes(10) + bytes([32])
        expected.update(mode=draft["mode"], cycle=index, rawLevel=value)
    else:
        raise ValueError("Unsupported cycle change")
    if expected == settings(record):
        raise ValueError("No changes")
    return bytes(frame), expected


async def transact(session, address, body, progress, binding, save, stamp):
    apply = body["action"] == "apply"
    product = identity(binding)
    if apply:
        if not product or body.get("verified_product") != product or not binding.get("factory_login"):
            raise ValueError("Confirm the exact garage fixture and login first")
        if product == "0036" and not (binding.get("uvb_verified") is True and body.get("confirm_uvb") == address):
            raise ValueError("UVB device writes locked")
    if body.get("pin") and not apply:
        await session.login(body["pin"])
    elif binding.get("factory_login"):
        await session.login("1234")

    async def read():
        result = dict(address=address, updated=stamp(), **await session.arcadia())
        if result.get("custom_cycles_complete") and product and body.get("verified_product") == product:
            result["revision"] = revision(result)
            result["product"] = product
            result["editable"] = bool(
                binding.get("factory_login")
                and not body.get("pin")
                and (product == "0050" or binding.get("uvb_verified") is True)
            )
        result["backup"] = save(address, result)
        return result

    before = await read()
    if not apply:
        return before
    if not before.get("editable") or before["revision"] != body.get("revision"):
        raise ValueError("Incomplete or changed settings. Read all cycles again.")
    frame, expected = command(before, body["draft"])
    if len(frame) > 20 and not session.response and session.tx.max_write_without_response_size < len(frame):
        raise ValueError("Bluetooth packet size too small for a complete cycle. No change sent.")
    progress["sent"] = True
    await session.client.write_gatt_char(session.tx, frame, response=session.response)
    await asyncio.sleep(0.4)
    while not session.queue.empty():
        session.queue.get_nowait()
    after = await read()
    if not after.get("editable"):
        raise ValueError("Incomplete readback")
    if expected["mode"] == "Auto":
        expected["rawLevel"] = after["rawLevel"]
    if settings(after) != expected:
        raise ValueError("Readback mismatch")
    return after
