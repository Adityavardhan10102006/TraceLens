"""TraceLens Background Worker Process Entrypoint.

Spec Reference: architecture.md §3 & trd.md §3.4
Runs scheduled alert evaluation cycles against ClickHouse telemetry
and manages bounded retry/backoff on transient failures.
"""

from __future__ import annotations

import asyncio
import signal
import sys

from app.core.config import get_settings
from app.core.database import get_async_sessionmaker
from app.core.logging import get_logger, setup_logging
from app.services.alerting import AlertEvaluator

logger = get_logger("tracelens.worker")


class WorkerService:
    """Manages worker lifecycle, scheduled alert evaluations, and safe shutdown."""

    def __init__(self, eval_tick_seconds: int = 15) -> None:
        self.settings = get_settings()
        self.is_running = False
        self.eval_tick_seconds = eval_tick_seconds
        self._consecutive_failures = 0

    async def run_evaluation_cycle(self) -> int:
        """Execute a single scheduled alert evaluation pass."""
        session_maker = get_async_sessionmaker(self.settings)
        async with session_maker() as session:
            results = await AlertEvaluator.evaluate_due_rules(session)
            return len(results)

    async def start(self) -> None:
        setup_logging(
            log_level=self.settings.log_level,
            log_format=self.settings.log_format,
        )
        self.is_running = True
        logger.info(
            "TraceLens Worker initialized [Env: %s, Redis: %s, Tick: %ss]",
            self.settings.env,
            self.settings.redis_url,
            self.eval_tick_seconds,
        )

        try:
            while self.is_running:
                try:
                    evaluated_count = await self.run_evaluation_cycle()
                    if evaluated_count > 0:
                        logger.info("Completed alert evaluation cycle: %d rule(s) evaluated.", evaluated_count)
                    self._consecutive_failures = 0
                    sleep_seconds = self.eval_tick_seconds
                except Exception as exc:
                    self._consecutive_failures += 1
                    backoff = min(self.eval_tick_seconds * (2 ** min(self._consecutive_failures, 4)), 300)
                    logger.error(
                        "Alert evaluation cycle failed (attempt %d, retrying in %ds): %s",
                        self._consecutive_failures,
                        backoff,
                        exc,
                    )
                    sleep_seconds = backoff

                await asyncio.sleep(sleep_seconds)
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
