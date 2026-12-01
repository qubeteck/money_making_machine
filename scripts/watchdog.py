"""External heartbeat check for a long-running Money Machine deployment.

The in-process scheduler cannot alert you when the whole process is down.
Run this script from cron or a systemd timer; it fails loudly when the API is
unreachable, the scheduler is stopped, or the last scan is older than the
configured threshold.

Example:
    python scripts/watchdog.py --url http://127.0.0.1:8000/health --max-age 1800
"""

from __future__ import annotations

import argparse
import json
import sys
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import urlopen


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the bot health endpoint.")
    parser.add_argument(
        "--url",
        default="http://127.0.0.1:8000/health",
        help="Health endpoint URL (default: http://127.0.0.1:8000/health)",
    )
    parser.add_argument(
        "--max-age",
        type=int,
        default=1800,
        help="Maximum allowed scan age in seconds (default: 1800)",
    )
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args()

    if urlparse(args.url).scheme not in {"http", "https"}:
        print(f"UNHEALTHY: unsupported URL scheme in {args.url!r}")
        return 1

    try:
        with urlopen(args.url, timeout=args.timeout) as response:  # noqa: S310
            payload = json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, ValueError, OSError) as exc:
        print(f"UNHEALTHY: cannot read {args.url}: {exc}")
        return 1

    if not payload.get("ok") or not payload.get("database"):
        print(f"UNHEALTHY: database check failed: {payload}")
        return 1
    if not payload.get("scheduler"):
        print("UNHEALTHY: scheduler is not running")
        return 1

    age = payload.get("scan_age_seconds")
    if age is None:
        print("UNHEALTHY: the bot has never completed a scan")
        return 1
    if age > args.max_age:
        print(
            f"UNHEALTHY: last scan was {age}s ago "
            f"(threshold {args.max_age}s); check the service and scheduler"
        )
        return 1

    print(
        f"OK: scheduler running, last scan {age}s ago "
        f"(threshold {args.max_age}s), last_scan_at={payload.get('last_scan_at')}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
