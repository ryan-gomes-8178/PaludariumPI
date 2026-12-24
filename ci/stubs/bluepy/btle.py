"""CI/off-Pi stub for `bluepy.btle` (inert — no real BLE stack in CI)."""


class Scanner:
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, n):
        def _(*a, **k):
            return None

        return _


class BLEDevice:
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, n):
        def _(*a, **k):
            return None

        return _
