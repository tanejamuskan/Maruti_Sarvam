"""Download Maruti Suzuki workshops from the public dealer-locator API.

The locator's nearest-dealers endpoint takes a dealerType: S is a sales outlet, 2S a workshop (service and
spares) and 3S an outlet with all three. This asks for 2S and 3S, for Arena and Nexa, around a grid of the
locator's own cities (every city within SPACING_KM of a query point, each query reaching RADIUS_M), and also
re-asks for S on the same grid so the sales snapshot can be checked against it.

Usage: python scripts/fetch_workshops.py OUT_DIR
"""

from __future__ import annotations

import asyncio
import gzip
import json
import sys
import time
from collections import Counter
from pathlib import Path

import httpx

from fetch_dealers import ARENA, CITIES, NEXA, dealers_url, get_json, km, log, log_lines, point

SPACING_KM = 100
RADIUS_M = 160_000
PER_HOST = 3


async def main(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    async with httpx.AsyncClient(timeout=90, follow_redirects=True) as client:
        cities = ((await get_json(client, CITIES, ARENA)) or {}).get("data") or []
        log("cities:", len(cities))
        if not cities:
            (out / "workshops_log.txt").write_text("\n".join(log_lines) + "\n")
            return 1
        delhi = (28.6139, 77.209)
        for site, channel in ((ARENA, "NRM"), (NEXA, "EXC")):
            for kind in ("S", "1S", "2S", "3S", "4S", "B", "BS", "TV", "W2", "S2"):
                d = await get_json(client, dealers_url(site, channel, kind, delhi, 30_000), site)
                rows = (d or {}).get("data") or []
                log(
                    f"probe {channel}/{kind} Delhi 30 km: {len(rows)} rows, types={sorted({str(r.get('type')) for r in rows})}"
                )
                if rows and kind == "2S":
                    log(f"  sample {channel}/2S:", json.dumps(rows[0])[:1500])

        points: list[tuple[float, float]] = []
        for p in sorted(filter(None, (point(c) for c in cities))):
            if all(km(p, q) > SPACING_KM for q in points):
                points.append(p)
        combos = [(s, ch, k) for s, ch in ((ARENA, "NRM"), (NEXA, "EXC")) for k in ("2S", "3S", "S")]
        log("query points:", len(points), "combos:", [(ch, k) for _, ch, k in combos])

        found: dict[str, dict] = {}
        sizes: Counter = Counter()
        gates = {ARENA: asyncio.Semaphore(PER_HOST), NEXA: asyncio.Semaphore(PER_HOST)}
        done = failed = 0

        async def one(site: str, channel: str, kind: str, p: tuple[float, float]) -> None:
            nonlocal done, failed
            async with gates[site]:
                d = await get_json(client, dealers_url(site, channel, kind, p, RADIUS_M), site)
                await asyncio.sleep(0.15)
            if d is None:
                failed += 1
            rows = (d or {}).get("data") or []
            sizes[len(rows)] += 1
            for r in rows:
                r["_query"] = {"channel": channel, "dealerType": kind}
                ident = r.get("dealerUniqueCd") or json.dumps([r.get("name"), r.get("latitude"), r.get("longitude")])
                found.setdefault(f"{channel}|{kind}|{ident}", r)
            done += 1
            if done % 200 == 0:
                log(f"  {done} queries, {len(found)} unique, {time.monotonic() - started:.0f}s")

        await asyncio.gather(*(one(s, ch, k, p) for s, ch, k in combos for p in points))
        log("queries:", done, "failed:", failed, "unique:", len(found), "largest responses:", sorted(sizes)[-5:])

    by = Counter(f"{r['_query']['channel']}/{r['_query']['dealerType']}/type={r.get('type')}" for r in found.values())
    log("by channel/query/type:", dict(sorted(by.items())))
    with gzip.open(out / "maruti_workshops_raw.json.gz", "wt") as f:
        json.dump([r for r in found.values() if r["_query"]["dealerType"] != "S"], f)
    with gzip.open(out / "maruti_sales_grid_check.json.gz", "wt") as f:
        json.dump([r for r in found.values() if r["_query"]["dealerType"] == "S"], f)
    log(f"done in {time.monotonic() - started:.0f}s")
    (out / "workshops_log.txt").write_text("\n".join(log_lines) + "\n")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(Path(sys.argv[1] if len(sys.argv) > 1 else "data_raw"))))
