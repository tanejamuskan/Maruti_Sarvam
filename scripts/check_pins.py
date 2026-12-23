"""Ask the dealer locator for outlets around every PIN code in a list, to cross-check the city-based snapshot.

Usage: python scripts/check_pins.py PINS_JSON OUT_JSON_GZ
PINS_JSON holds [{"pin": "560034", "lat": 12.93, "lng": 77.62}, ...].
"""

from __future__ import annotations

import asyncio
import gzip
import json
import sys
import time
from pathlib import Path

import httpx

from fetch_dealers import ARENA, NEXA, dealers_url, get_json, log

RADIUS_M = 10_000
PER_HOST = 2


async def main(pins_path: Path, out_path: Path) -> int:
    pins = json.loads(pins_path.read_text())
    started = time.monotonic()
    found: dict[str, dict] = {}
    gates = {ARENA: asyncio.Semaphore(PER_HOST), NEXA: asyncio.Semaphore(PER_HOST)}
    failed = 0

    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:

        async def one(site: str, channel: str, p: dict) -> None:
            nonlocal failed
            async with gates[site]:
                d = await get_json(client, dealers_url(site, channel, "S", (p["lat"], p["lng"]), RADIUS_M), site)
                await asyncio.sleep(0.3)
            if d is None:
                failed += 1
                return
            for r in d.get("data") or []:
                rec = found.setdefault(r["dealerUniqueCd"], {**r, "_found_from_pins": []})
                rec["_found_from_pins"].append(p["pin"])

        await asyncio.gather(*(one(s, ch, p) for s, ch in ((ARENA, "NRM"), (NEXA, "EXC")) for p in pins))

    log(
        f"pins: {len(pins)}, queries: {2 * len(pins)}, failed: {failed}, unique outlets: {len(found)}, "
        f"{time.monotonic() - started:.0f}s"
    )
    with gzip.open(out_path, "wt") as f:
        json.dump(list(found.values()), f)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(Path(sys.argv[1]), Path(sys.argv[2]))))
