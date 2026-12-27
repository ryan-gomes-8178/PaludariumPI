"""Single-adapter WeMo provisioning on English-language Windows."""

import argparse
import getpass
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import warnings
from pathlib import Path

if __package__:
    from .wemo_recovery import connect, mac
else:
    from wemo_recovery import connect, mac


def wlan(*args):
    return subprocess.run(
        ["netsh", "wlan", *args],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=12,
        check=True,
    ).stdout


def current(interface):
    for block in re.split(r"(?m)^\s*Name\s*:\s*", wlan("show", "interfaces"))[1:]:
        if block.splitlines()[0].strip() == interface:
            result = re.search(r"(?m)^\s*SSID\s*:\s*(.+)$", block)
            return result[1].strip() if result else None
    return None


def networks(interface):
    output = wlan("show", "networks", "interface=" + interface)
    return re.findall(r"(?m)^\s*SSID \d+\s*:\s*(.+?)\s*$", output)


def find_ap(interface):
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        names = [
            n
            for n in networks(interface)
            if re.fullmatch(r"WeMo[.\-][A-Za-z0-9_.-]{1,27}", n, re.I)
        ]
        if len(names) > 1:
            raise RuntimeError("Multiple WeMo networks")
        if names:
            return names[0]
        time.sleep(4)
    raise TimeoutError("No setup network")


def join(interface, name):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        if current(interface) == name:
            return
        wlan("connect", "name=" + name, "interface=" + interface)
        time.sleep(5)
    raise TimeoutError("Connection timeout")


def restore(interface, home, marker):
    for _ in range(3):
        try:
            join(interface, home)
            if current(interface) == home:
                marker.unlink(missing_ok=True)
                return
        except (OSError, subprocess.SubprocessError, TimeoutError):
            time.sleep(3)
    raise RuntimeError("Reconnect failed")


class WrongPlug(ValueError):
    pass


def identify(ip, expected):
    d = connect(ip)
    if not d.mac or mac(d.mac) != expected:
        raise WrongPlug("Unexpected plug")
    return d


def provision(args, password):
    interface = args.interface
    ap = find_ap(interface)
    print("Joining", ap, flush=True)
    # Use a unique manual profile so a saved user profile is never replaced.
    with tempfile.TemporaryDirectory() as folder:
        profile = Path(folder) / "setup.xml"
        name = "eden-" + os.urandom(6).hex()
        profile.write_text(
            f"""<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
<name>{name}</name><SSIDConfig><SSID><name>{ap}</name></SSID></SSIDConfig>
<connectionType>ESS</connectionType><connectionMode>manual</connectionMode>
<MSM><security><authEncryption><authentication>open</authentication>
<encryption>none</encryption><useOneX>false</useOneX></authEncryption></security></MSM>
</WLANProfile>""",
            encoding="utf-8",
        )
        try:
            wlan(
                "add",
                "profile",
                "filename=" + str(profile),
                "interface=" + interface,
                "user=current",
            )
            wlan("connect", "name=" + name, "ssid=" + ap, "interface=" + interface)
            for _ in range(15):
                time.sleep(2)
                if current(interface) == ap:
                    break
            else:
                raise TimeoutError("Setup AP unavailable")
            time.sleep(5)
            for attempt in range(3):
                try:
                    device = identify("10.22.22.1", args.mac)
                    break
                except WrongPlug:
                    raise
                except ValueError:
                    if attempt == 2:
                        raise
                    time.sleep(3)
            for _ in range(4):
                entries = (
                    device.get_service("WiFiSetup").GetApList()["ApList"].splitlines()
                )
                if any(
                    x.strip().rstrip(",").startswith(args.target + "|")
                    and x.strip().rstrip(",").endswith("|WPA2PSK/AES")
                    for x in entries
                ):
                    break
            else:
                raise ValueError("Target WPA2 network unavailable")
            if current(interface) != ap:
                raise RuntimeError("Lost setup network")
            print("Verified plug. Sending network settings.", flush=True)
            device.setup(ssid=args.target, password=password)
            print("Setup returned. Verify the IoT lease and relay state separately.")
        finally:
            wlan("delete", "profile", "name=" + name, "interface=" + interface)


def run(args):
    if current(args.interface) != args.home:
        raise RuntimeError("Start on the return network")
    profiles = wlan("show", "profiles", "interface=" + args.interface)
    if not any(
        line.partition(":")[2].strip() == args.home for line in profiles.splitlines()
    ):
        raise RuntimeError("Return profile unavailable")
    if args.check:
        print("Connected to", args.home, "on", args.interface)
        print(
            "Visible WeMo networks:",
            [n for n in networks(args.interface) if n.lower().startswith("wemo")],
        )
        if args.reset_ip:
            d = identify(args.reset_ip, args.mac)
            print(
                "Identity matched:",
                d.model_name,
                d.firmware_version,
                "state",
                d.get_state(True),
            )
        return
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        password = getpass.getpass("Password for " + args.target + ": ")
    if not 8 <= len(password) <= 63:
        raise ValueError("Invalid password length")
    if args.reset_ip:
        if any(re.match(r"(?i)wemo[.-]", n) for n in networks(args.interface)):
            raise RuntimeError("Setup AP already visible")
        d = identify(args.reset_ip, args.mac)
        if d.get_state(True) != 1 or not hasattr(d.basicevent, "ReSetup"):
            raise RuntimeError("Expected an ON plug with Wi-Fi reset support")
        print("Wi-Fi-only reset:", d.name, d.mac, d.firmware_version)
        if (
            input("Type RESET WIFI to proceed or press Enter to cancel: ")
            != "RESET WIFI"
        ):
            return
    fd, path = tempfile.mkstemp(prefix="wemo-reconnect-")
    os.close(fd)
    marker = Path(path)
    subprocess.Popen(
        [sys.executable, __file__, "--restore", path, args.interface, args.home],
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        if args.reset_ip:
            try:
                d.reset(data=False, wifi=True)
            except Exception:
                print("Reset response uncertain. Checking for setup network.")
        print("Waiting for one WeMo setup network. Leave this window open.", flush=True)
        provision(args, password)
    finally:
        print("Reconnecting to", args.home, flush=True)
        restore(args.interface, args.home, marker)
        print("Verified connection to", args.home)


def main():
    logging.disable(logging.CRITICAL)
    if sys.argv[1:2] == ["--restore"]:
        path, interface, home = sys.argv[2:]
        marker = Path(path)
        if marker.parent != Path(tempfile.gettempdir()) or not re.fullmatch(
            r"wemo-reconnect-[a-z0-9_]+", marker.name
        ):
            return
        for _ in range(240):
            if not marker.exists():
                return
            time.sleep(1)
        if marker.exists():
            restore(interface, home, marker)
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interface", default="Wi-Fi")
    parser.add_argument("--home", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--mac", required=True, type=mac)
    parser.add_argument(
        "--reset-ip", help="Optional Wi-Fi-only reset of an identified, powered-on plug"
    )
    parser.add_argument("--check", action="store_true", help="Read-only preflight")
    args = parser.parse_args()
    try:
        run(args)
    except Exception as exc:
        parser.exit(
            1,
            f"{type(exc).__name__}: could not complete. Check Wi-Fi, identity and DHCP before retrying.\n",
        )


if __name__ == "__main__":
    main()
