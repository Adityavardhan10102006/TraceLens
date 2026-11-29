"""TraceLens Background Worker Process Entrypoint.

Spec Reference: architecture.md §3 & trd.md §3.4
"""

from __future__ import annotations

import asyncio
import signal
import sys

from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging

logger = get_logger("tracelens.worker")


class WorkerService:
    """Manages worker lifecycle, scheduled tasks, and safe shutdown."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.is_running = False

    async def start(self) -> None:
        setup_logging(
            log_level=self.settings.log_level,
            log_format=self.settings.log_format,
        )
        self.is_running = True
        logger.info(
            "TraceLens Worker initialized [Env: %s, Redis: %s]",
            self.settings.env,
            self.settings.redis_url,
        )

        try:
            while self.is_running:
                # Main worker event loop (scheduled alert evaluations, AI job queue in later phases)
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            logger.info("Worker execution loop cancelled.")
        finally:
            await self.shutdown()

    async def shutdown(self) -> None:
        self.is_running = False
        logger.info("TraceLens Worker shutting down cleanly.")


def handle_stop_signals(worker: WorkerService, loop: asyncio.AbstractEventLoop) -> None:
    def _stop() -> None:
        logger.info("Received termination signal.")
        worker.is_running = False

    if sys.platform != "win32":
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, _stop)


async def main() -> None:
    worker = WorkerService()
    loop = asyncio.get_running_loop()
    handle_stop_signals(worker, loop)
    await worker.start()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Worker process interrupted by keyboard. Exiting.")
