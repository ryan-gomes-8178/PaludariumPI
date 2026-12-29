"""Local protocol adapters. No time sync, power, effects, identification or UVB commands."""

import asyncio
import re
from . import classic, encryption

CHANNELS = ["Pink", "Blue", "Cold White", "Pure White", "Warm White"]
MODES = ["Manual", "Auto", "Professional"]


def identify(address, data):
    if data.get(0x3130, b"").startswith(b"33"):
        return "plant"
    arc = data.get(0x5148, b"")
    if len(arc) >= 8 and arc[2:8].hex(":").upper() == address.upper():
        return "arcadia"


def clock(h, m):
    return f"{h:02}:{m:02}"


def minute(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise ValueError("Invalid HH:MM")
    return int(value[:2]) * 60 + int(value[3:])


def levels(values):
    if not isinstance(values, list) or len(values) != 5 or any(type(v) is not int or not 0 <= v <= 100 for v in values):
        raise ValueError("Expected five whole percentages")
    return bytes(values)


def decode(raw):
    state = classic.decode_old_state_packet(raw, channel_count=5)
    if not state:
        raise ValueError("Incomplete classic response")
    body = state["body"]
    mode = MODES[state["mode"]]
    if mode == "Manual":
        return dict(
            mode=mode,
            channels=[v // 10 if v % 10 == 0 else v / 10 for v in state["channels"]],
            power=state["power"],
            effect=state["effect_id"],
            presets=state["presets"],
        )
    if mode == "Auto":
        auto = classic.decode_old_auto_schedule(body, channel_count=5)
        if auto:
            result = dict(
                mode=mode,
                times=[clock(*body[i : i + 2]) for i in (1, 3, 10, 12)],
                day=auto["day_levels"],
                night=auto["night_levels"],
            )
            if len(body) in (22, 28):
                result.update(sleep=clock(*body[20:22]), enabled=bool(body[19]))
            return result
    else:
        points = classic.decode_old_pro_schedule(body, channel_count=5)
        if points:
            return dict(
                mode=mode,
                points=[[clock(*divmod(p["minute"], 60))] + [p[f"channel_{i}"] for i in range(1, 6)] for p in points],
            )
    raise ValueError("Unsupported native schedule")


def command(current, draft):
    if not isinstance(draft, dict) or draft.get("mode") not in MODES:
        raise ValueError("Select a supported mode")
    mode = draft["mode"]
    if mode == current["mode"] and draft.keys() != current.keys():
        raise ValueError("Import a matching configuration")
    if mode != current["mode"]:
        if set(draft) != {"mode"}:
            raise ValueError("Import the new bank before editing")
        return classic.old_mode_packet(MODES.index(mode))
    if mode == "Manual":
        if (
            not current["power"]
            or current["effect"]
            or any(draft.get(k) != current[k] for k in ("power", "effect", "presets"))
        ):
            raise ValueError("Check power, preserve presets and disable effects in Fluval Connect")
        return classic.old_all_zone_packet(levels(draft["channels"]))
    if mode == "Professional":
        points = draft["points"]
        if not isinstance(points, list) or not 4 <= len(points) <= 10:
            raise ValueError("Use 4–10 timepoints")
        payload = bytearray([104, 16, len(points)])
        previous = -1
        for point in points:
            if not isinstance(point, list) or len(point) != 6:
                raise ValueError("Each point needs a time and five levels")
            t = minute(point[0])
            if t <= previous:
                raise ValueError("Times must increase")
            previous = t
            payload.extend(divmod(t, 60))
            payload.extend(levels(point[1:]))
    else:
        a, b, c, d = map(minute, draft["times"])
        if not (a <= b <= c <= d and b - a <= 240 and d - c <= 240 and a < d):
            raise ValueError("Check ramp order and duration (maximum four hours)")
        payload = bytearray(
            [
                104,
                7,
                *divmod(a, 60),
                *divmod(b, 60),
                *levels(draft["day"]),
                *divmod(c, 60),
                *divmod(d, 60),
                *levels(draft["night"]),
            ]
        )
        if ("sleep" in current) != ("sleep" in draft):
            raise ValueError("Sleep support changed")
        if "sleep" in current:
            t = minute(draft["sleep"])
            if type(draft["enabled"]) is not bool or (draft["enabled"] and a < t < d):
                raise ValueError("Check sleep time")
            payload.extend([int(draft["enabled"]), *divmod(t, 60)])
    return classic.old_packet(payload)


def decode_cycle(data):
    """Preserve the raw wire scale until the exact driver is confirmed."""
    result = {"raw": data.hex(), "complete": False}
    if len(data) < 4 or data[:2] != bytes([3, 240]) or data[3] > 48:
        return result
    points = []
    for offset in range(4, min(len(data) - 2, 148), 3):
        # Empty slots on LED 80W can have the enabled bit in padding.
        if len(points) == data[3]:
            break
        hour, m, raw = data[offset : offset + 3]
        if not hour & 128:
            continue
        if (hour & 127) > 23 or m > 59 or raw > 100:
            return result
        points.append([clock(hour & 127, m), raw])
    if len(points) == data[3]:
        result.update(points=points, complete=True)
    return result


class Session:
    def __init__(self, client, kind):
        self.client = client
        self.kind = kind
        self.queue = asyncio.Queue(64)

    async def subscribe(self):
        tx, rx = ("1001", "1002") if self.kind == "plant" else ("fff2", "fff1")

        def characteristic(short):
            return self.client.services.get_characteristic(f"0000{short}-0000-1000-8000-00805f9b34fb")

        self.tx, notify = characteristic(tx), characteristic(rx)
        if (
            not self.tx
            or not notify
            or self.tx.service_uuid != notify.service_uuid
            or (self.kind == "arcadia" and not self.tx.service_uuid.startswith("0000fff0"))
        ):
            raise ValueError("Unexpected GATT service")
        self.response = "write-without-response" not in self.tx.properties
        if self.response and "write" not in self.tx.properties:
            raise ValueError("Unsupported transport")

        def receive(_, data):
            if not self.queue.full() and (self.kind == "plant" or data[:1] in (b"\x02", b"\x03", b"\x05")):
                self.queue.put_nowait(bytes(data))

        await self.client.start_notify(notify, receive)

    async def send(self, packet):
        for frame in encryption.encode_message_chunks(packet):
            await self.client.write_gatt_char(self.tx, frame, response=self.response)
            await asyncio.sleep(0.005)

    async def plant(self):
        while not self.queue.empty():
            self.queue.get_nowait()
        await self.send(classic.old_read_params_packet())
        buf = b""
        while len(buf) < 256:
            part = encryption.decode_message(await self.queue.get())
            if part.startswith(b"\x68\x05"):
                buf = part
            elif buf:
                buf += part
            if classic.decode_old_state_packet(buf, channel_count=5):
                return buf
        raise ValueError("Invalid response")

    async def login(self, pin):
        """One explicit LumenIZE login. Do not echo credentials or answer clock requests."""
        if self.kind != "arcadia" or not isinstance(pin, str) or not re.fullmatch("[0-9]{4}", pin):
            raise ValueError("Enter the four digits used in LumenIZE.")
        packet = bytes([5, 240, 0, *map(int, pin)]) + bytes(8) + bytes([80])
        await self.client.write_gatt_char(self.tx, packet, response=self.response)
        await asyncio.sleep(0.25)

    async def arcadia(self):
        # bini74/lumenize and AmyKincaid/ha-arcadia-lumenize. Ignore clock requests.
        async def query(family, index=0):
            packet = bytes([family, 15, index]) + bytes(12) + bytes([family << 4])
            await self.client.write_gatt_char(self.tx, packet, response=self.response)
            while True:
                data = await self.queue.get()
                if data[:1] == bytes([5]) and (len(data) < 3 or data[2] != 1):
                    raise ValueError("Login refused. Verify the PIN in LumenIZE.")
                if len(data) >= 3 and data[:2] == bytes([family, 240]) and (family == 2 or data[2] == index):
                    return data

        try:
            status = await asyncio.wait_for(query(2), 2)
        except asyncio.TimeoutError:
            raise ValueError("Connected but no status reply. Check the LumenIZE PIN and close the phone app.") from None
        if len(status) != 16 or status[2] > 1 or status[3] > 100 or status[4] > 6:
            raise ValueError("Unknown Arcadia response")
        result = dict(
            mode="Auto" if status[2] else "Manual",
            rawLevel=status[3],
            cycle=status[4],
            status=status.hex(),
            schedules={},
        )
        # Built-in Light Cycles 1 and 2 do not respond to schedule queries.
        # Read the active custom slot first and never activate a cycle to read it.
        for index in sorted(range(2, 7), key=lambda i: i != status[4]):
            try:
                data = await asyncio.wait_for(query(3, index), 1)
            except asyncio.TimeoutError:
                continue
            result["schedules"][str(index)] = decode_cycle(data)
        result["custom_cycles_complete"] = len(result["schedules"]) == 5 and all(
            cycle["complete"] for cycle in result["schedules"].values()
        )
        return result
