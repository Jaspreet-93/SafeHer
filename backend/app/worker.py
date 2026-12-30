"""
Standalone maintenance worker CLI (no Redis required; compatible with cron / systemd / K8s CronJob).

Usage:
  python -m app.worker --once
  python -m app.worker --interval 30
"""

import argparse
import asyncio
import json

from app.core.database import AsyncSessionLocal, engine
from app.core.logging import logger
from app.services.maintenance_service import MaintenanceService


async def _run_once(retention_days: int) -> dict:
    async with AsyncSessionLocal() as db:
        return await MaintenanceService.run_cycle(db, retention_days=retention_days)


async def _main(once: bool, interval: int, retention_days: int) -> None:
    try:
        while True:
            report = await _run_once(retention_days=retention_days)
            logger.info(f"[WORKER CYCLE] {json.dumps(report, default=str)}")
            if once:
                break
            await asyncio.sleep(max(10, interval))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SafeHer background maintenance worker")
    parser.add_argument("--once", action="store_true", help="Run a single cycle and exit")
    parser.add_argument("--interval", type=int, default=30, help="Loop interval in seconds")
    parser.add_argument("--retention-days", type=int, default=30, help="Deactivation grace days")
    args = parser.parse_args()
    asyncio.run(_main(args.once, args.interval, args.retention_days))
