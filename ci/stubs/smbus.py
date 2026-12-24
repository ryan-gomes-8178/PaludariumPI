"""CI/off-Pi stub for the Pi-only `smbus` package (inert)."""


class SMBus:
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, n):
        def _(*a, **k):
            return None

        return _
