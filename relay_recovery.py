"""Retry failed network relay startup without blocking enclosure updates."""

import logging
from collections import deque
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger(__name__)


class RelayRecovery:
    def __init__(self):
        self.pending = deque()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.job = None

    def tick(self, lookup, load, register):
        if self.job is not None:
            key, config, future = self.job
            if not future.done():
                return
            self.job = None
            current = lookup(key)
            try:
                device = future.result()
            except Exception as error:
                logger.warning("Relay %s still unavailable (%s)", key, type(error).__name__)
                if current is not None:
                    self.pending.append(key)
                return

            if current == config:
                register(device)
                logger.info("Recovered network relay %s", key)
            else:
                device.stop()
                if current is not None:
                    self.pending.append(key)

        while self.pending:
            key = self.pending.popleft()
            config = lookup(key)
            if config is not None:
                self.job = key, config, self.pool.submit(load, *config)
                break

    def close(self):
        self.pool.shutdown()
        if self.job is not None:
            future = self.job[2]
            if future.exception() is None:
                future.result().stop()
