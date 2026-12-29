"""Classic 0133 ancillary controls. One native operation per confirmed import."""

from .adapters import clock, minute, levels
from .classic import old_packet


def window(raw):
    body = raw[2:-1]
    if body[0] == 0:
        return None
    base = 19 if body[0] == 1 else 2 + 7 * body[1]
    if len(body) - base not in (6, 9) or not any(body[-6:]):
        return None
    mask, h, m, end_h, end_m, effect = body[-6:]
    return dict(days=mask & 127, enabled=bool(mask & 128), start=clock(h, m), end=clock(end_h, end_m), effect=effect)


def effect_id(v):
    if type(v) is not int or not 1 <= v <= 11:
        raise ValueError("Choose a weather or moon effect")
    return v


def packet(current, draft):
    if len(draft) != 1:
        raise ValueError("Save one operation at a time")
    key, value = next(iter(draft.items()))
    if key == "window" and current["mode"] in ("Auto", "Professional"):
        if value is None:
            return old_packet(bytes([104, 17]) + bytes(6))
        if not isinstance(value, dict) or set(value) != {"days", "enabled", "effect", "start", "end"}:
            raise ValueError("Invalid effect window")
        days = value["days"]
        start, end = minute(value["start"]), minute(value["end"])
        if type(days) is not int or not 1 <= days <= 127 or type(value["enabled"]) is not bool or start >= end:
            raise ValueError("Choose weekdays and an increasing time range")
        return old_packet(
            bytes(
                [
                    104,
                    17,
                    days + 128 * value["enabled"],
                    *divmod(start, 60),
                    *divmod(end, 60),
                    effect_id(value["effect"]),
                ]
            )
        )
    if current["mode"] != "Manual":
        raise ValueError("Read the manual bank first")
    if key == "power" and type(value) is bool and value != current["power"]:
        return old_packet(bytes([104, 3, value]))
    if current["power"]:
        if key == "effect":
            return old_packet(bytes([104, 10, effect_id(value)]))
        if key == "preset" and type(value) is int and 0 <= value < 4 and not current["effect"]:
            levels(current["channels"])
            return old_packet(bytes([104, 6, value]))
    raise ValueError("Check power and manual settings")


def verify(before, after, draft):
    state = before["settings"]
    actual = after["settings"]
    if "window" in draft:
        return actual == state and after["window"] == draft["window"]
    if "preset" in draft:
        presets = list(state["presets"])
        presets[draft["preset"]] = state["channels"]
        return actual == dict(state, presets=presets)
    if "mode" not in draft:
        return (
            actual["mode"] == "Manual"
            and actual["presets"] == state["presets"]
            and all(actual.get(k) == v for k, v in draft.items())
        )
    return all(actual.get(k) == v for k, v in draft.items()) and (
        state["mode"] != actual["mode"] or before["window"] == after["window"]
    )
