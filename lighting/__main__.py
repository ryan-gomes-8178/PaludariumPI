"""Isolate asyncio and BlueZ from the application's gevent monkey patches."""

import asyncio
import json
import sys

from . import execute


def main():
    body = json.load(sys.stdin)
    if body.get("adapter") == "garage":
        from .gateway import remote

        print(json.dumps(asyncio.run(remote(body))))
        return
    progress = {"sent": False}
    try:
        result = asyncio.run(asyncio.wait_for(execute(body, progress), 10))
    except Exception as exc:
        message = (
            str(exc) if isinstance(exc, ValueError) else "BLE operation failed or timed out. Check range and phone app."
        )
        if progress.get("connected") and not isinstance(exc, ValueError):
            message = "Bluetooth connected, but settings could not be read. Check the manufacturer app."
        if progress["sent"]:
            message = "Write outcome uncertain. Import again and check the fixture before retrying."
        result = dict(message=message)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
