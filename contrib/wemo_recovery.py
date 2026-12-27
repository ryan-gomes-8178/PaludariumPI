"""Read, provision or readdress one WeMo plug. See wemo_recovery.md."""

import os
import argparse
import getpass
import logging
import re
import sqlite3
import warnings
from contextlib import closing
from hashlib import md5
from ipaddress import IPv4Address
from pathlib import Path
from tempfile import mkstemp


import pywemo


def mac(value):
    value = value.lower().replace(":", "").replace("-", "")
    if not re.fullmatch("[0-9a-f]{12}", value):
        raise ValueError("Invalid MAC")
    return value


def connect(ip):
    url = pywemo.setup_url_for_address(ip)
    device = pywemo.device_from_description(url) if url else None
    if not device or device.host != ip:
        raise ValueError("No matching endpoint")
    return device


def configure(path, device):
    # Match the existing relay driver's ID calculation exactly.
    relay_id = md5(f"wemo{device.mac.lower()}".encode()).hexdigest()
    with closing(
        sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=rw", uri=True)
    ) as db:
        fd, backup = mkstemp(dir=path.parent, prefix="wemo-", suffix=".db.bak")
        os.close(fd)
        with closing(sqlite3.connect(backup)) as copy:
            db.backup(copy)
        print("Database backup", backup)
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT name,address FROM Relay WHERE id=? AND hardware='wemo'",
                (relay_id,),
            ).fetchone()
            if (
                not row
                or db.execute(
                    "SELECT 1 FROM Relay WHERE address=? AND id<>?",
                    (device.host, relay_id),
                ).fetchone()
            ):
                raise ValueError("Missing mapping or conflicting address")
            db.execute("UPDATE Relay SET address=? WHERE id=?", (device.host, relay_id))
        print(row[0], row[1], "->", device.host)


def run(args):
    devices = [connect(args.ip)] if args.ip else pywemo.discover_devices()
    found = False
    for device in devices:
        if type(device) not in (pywemo.Switch, pywemo.Insight, pywemo.OutdoorPlug):
            continue
        if args.mac and mac(device.mac) != args.mac:
            continue
        found = True
        print(
            device.name,
            device.host,
            device.mac,
            device.model_name,
            device.firmware_version,
        )
        if args.setup:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                password = getpass.getpass("Target Wi-Fi password: ")
            if not password:
                raise ValueError("Empty password")
            device.setup(ssid=args.setup, password=password)
            print(
                "Setup submitted. Check router association and verify again by reserved IP and MAC."
            )
            return
        state = int(device.basicevent.GetBinaryState()["BinaryState"].split("|")[0])
        if state not in (0, 1, 8) or (args.ip and device.host != args.ip):
            raise ValueError("Unverified state or endpoint")
        print("Relay state", state)
        if args.configure:
            configure(args.configure, device)
    if not found:
        raise ValueError("No matching plug")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ip", type=lambda value: str(IPv4Address(value)))
    parser.add_argument("--mac", type=mac)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--setup", metavar="SSID")
    action.add_argument("--configure", type=Path, metavar="DATABASE")
    args = parser.parse_args()
    if args.setup is not None or args.configure:
        if not args.ip or not args.mac or args.setup == "":
            parser.error("Changes require --ip, --mac and a nonempty target")
    logging.disable(logging.CRITICAL)
    try:
        run(args)
    except Exception as exc:
        # Setup exceptions can contain sensitive request data.
        parser.exit(
            1,
            f"{type(exc).__name__}: check plug identity, connectivity and database mapping.\n",
        )


if __name__ == "__main__":
    main()
