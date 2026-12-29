"""Selected classic functions from MrMooreUK/fluvalble ee64671 (Apache-2.0).
Modified to omit other transports, effects and clock commands. See LICENSE.
"""

from __future__ import annotations
from typing import Any, Iterable

OLD_READ_PARAMS = bytes((0x68, 0x05))

OLD_MODE = 0x02

OLD_ALL_ZONE = 0x04

OLD_MIN_PRO_POINTS = 4

OLD_MAX_PRO_POINTS = 10


def old_read_params_packet() -> bytes:
    """Build the old BLE parameter read packet."""
    return old_packet(OLD_READ_PARAMS)


def decode_old_state_packet(packet: bytes | bytearray, *, channel_count: int) -> dict[str, Any] | None:
    """Validate and decode an APK-native classic ``6805`` state response."""
    if channel_count not in (4, 5) or len(packet) < 5:
        return None
    if bytes(packet[:2]) != OLD_READ_PARAMS or _xor_checksum(packet) != 0:
        return None

    body = bytes(packet[2:-1])
    mode = body[0]
    decoded: dict[str, Any] = {"mode": mode, "body": body}

    if mode == 0:
        if len(body) != channel_count * 6 + 3:
            return None
        preset_offset = 3 + channel_count * 2
        channels = [body[offset] | (body[offset + 1] << 8) for offset in range(3, preset_offset, 2)]
        presets = [
            list(body[preset_offset + slot * channel_count : preset_offset + (slot + 1) * channel_count])
            for slot in range(4)
        ]
        if any(value > 1000 for value in channels) or any(value > 100 for preset in presets for value in preset):
            return None
        decoded.update(
            {
                "power": bool(body[1] & 0x01),
                "effect_id": body[2],
                "channels": channels,
                "presets": presets,
            }
        )
        return decoded

    if mode == 1:
        base_length = channel_count * 2 + 9
        return decoded if len(body) in {base_length, base_length + 3, base_length + 6, base_length + 9} else None

    if mode == 2 and len(body) >= 2:
        base_length = 2 + body[1] * (channel_count + 2)
        return decoded if len(body) in {base_length, base_length + 6} else None

    return None


def decode_old_auto_schedule(body: bytes, *, channel_count: int) -> dict[str, Any] | None:
    """Decode the body of a classic mode-1 ``6805`` response."""
    base_length = channel_count * 2 + 9
    if (
        channel_count not in (4, 5)
        or len(body) not in {base_length, base_length + 3, base_length + 6, base_length + 9}
        or body[0] != 1
    ):
        return None
    offset = 1
    sunrise_start = _checked_minute(body[offset], body[offset + 1])
    sunrise_end = _checked_minute(body[offset + 2], body[offset + 3])
    if sunrise_start is None or sunrise_end is None:
        return None
    offset += 4
    day_levels = list(body[offset : offset + channel_count])
    offset += channel_count
    sunset_start = _checked_minute(body[offset], body[offset + 1])
    sunset_end = _checked_minute(body[offset + 2], body[offset + 3])
    if sunset_start is None or sunset_end is None or any(level > 100 for level in day_levels):
        return None
    offset += 4
    night_levels = list(body[offset : offset + channel_count])
    if any(level > 100 for level in night_levels):
        return None
    offset += channel_count
    sleep = None
    remainder = len(body) - offset
    if remainder in (3, 9) and body[offset]:
        sleep_minute = _checked_minute(body[offset + 1], body[offset + 2])
        if sleep_minute is None:
            return None
        sleep = {"hour": sleep_minute // 60, "minute": sleep_minute % 60}
    sunrise_ramp = (sunrise_end - sunrise_start) % 1440
    sunset_ramp = (sunset_end - sunset_start) % 1440
    if sunrise_ramp > 240 or sunset_ramp > 240:
        return None
    result = {
        "sunrise": _ramp_dict(sunrise_start, sunrise_ramp),
        "sunset": _ramp_dict(sunset_end, sunset_ramp),
        "sleep": sleep,
        "day_levels": day_levels,
        "night_levels": night_levels,
    }
    if remainder in (3, 9) and sleep is None:
        # The lamp has a shutoff block that is off. A write must keep the block,
        # so report it (with its stored time); no key means no block at all.
        stored = _checked_minute(body[offset + 1], body[offset + 2])
        result["sleep_off"] = None if stored is None else {"hour": stored // 60, "minute": stored % 60}
    return result


def decode_old_pro_schedule(body: bytes, *, channel_count: int) -> list[dict[str, Any]] | None:
    """Decode the body of a classic mode-2 ``6805`` response."""
    if channel_count not in (4, 5) or len(body) < 2 or body[0] != 2:
        return None
    count = body[1]
    stride = channel_count + 2
    schedule_length = 2 + count * stride
    if not OLD_MIN_PRO_POINTS <= count <= OLD_MAX_PRO_POINTS or len(body) not in {
        schedule_length,
        schedule_length + 6,
    }:
        return None
    points: list[dict[str, Any]] = []
    for index in range(count):
        offset = 2 + index * stride
        minute = _checked_minute(body[offset], body[offset + 1])
        levels = body[offset + 2 : offset + stride]
        if minute is None or any(level > 100 for level in levels):
            return None
        point: dict[str, Any] = {"minute": minute}
        point.update({f"channel_{channel}": level for channel, level in enumerate(levels, start=1)})
        points.append(point)
    return points


def old_mode_packet(mode: int) -> bytes:
    """Build the old BLE mode packet."""
    return old_packet(bytes((0x68, OLD_MODE, mode & 0xFF)))


def old_all_zone_packet(values: Iterable[int]) -> bytes:
    """Build the APK-native classic ``6804`` all-channel packet."""
    packet = bytearray((0x68, OLD_ALL_ZONE))
    for value in values:
        scaled = _clamp_percent(value) * 10
        # Despite its name, the APK's integerToHexLittle() only zero-pads the
        # hexadecimal word; hexStringToBytes() then emits the high byte first.
        packet.extend((scaled >> 8, scaled & 0xFF))
    return old_packet(packet)


def old_packet(packet: bytes | bytearray) -> bytes:
    """Append the XOR checksum used by the old light protocol."""
    checksum = 0
    for item in packet:
        checksum ^= item
    return bytes(packet) + bytes((checksum,))


def _xor_checksum(packet: Iterable[int]) -> int:
    """Return the classic protocol XOR across a complete packet."""
    checksum = 0
    for item in packet:
        checksum ^= item
    return checksum


def _clamp_percent(value: int) -> int:
    return max(0, min(100, int(value)))


def _checked_minute(hour: int, minute: int) -> int | None:
    if hour > 23 or minute > 59:
        return None
    return hour * 60 + minute


def _ramp_dict(minute: int, ramp: int) -> dict[str, int]:
    return {"hour": minute // 60, "minute": minute % 60, "ramp": ramp}
