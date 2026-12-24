"""CI/off-Pi stub for the Pi-only `gpiozero` package.

The TerrariumPI hardware modules import gpiozero at module load time. On a real
Raspberry Pi the real package is installed; in CI (and any non-Pi host) it is not,
so this inert stub lets the pure-Python tests import off-Pi. Active only when this
directory is first on PYTHONPATH (see .github/workflows/pipeline.yml ci/test).
"""


class MCP3008:
    def __init__(self, *a, **k):
        pass

    def read(self, *a, **k):
        return 0


class LED:
    def __init__(self, *a, **k):
        pass


class Button:
    def __init__(self, *a, **k):
        pass


class Servo:
    def __init__(self, *a, **k):
        pass
