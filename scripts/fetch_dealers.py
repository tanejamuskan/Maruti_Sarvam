"""Download Maruti Suzuki's outlet network from the public dealer-locator API.

marutisuzuki.com (Arena, channel NRM) and nexaexperience.com (Nexa, channel EXC) build their
"connect to dealer" pages on two endpoints:
  cities : /dms/v1/api/common/msil/dms/dealer-only-cities          every city with an outlet, with lat/long
  dealers: /dms/v2/api/common/msil/dms/nearest-dealers?latitude=&longitude=&distance=<m>&channel=&dealerType=

This script asks for the outlets around every city in that list and writes the raw records to
OUT_DIR/maruti_dealers_raw.json.gz, plus the city list and a log. The agent's dealers.json is
built from that snapshot by scripts/build_dealers.py.

Usage: python scripts/fetch_dealers.py OUT_DIR
"""

from __future__ import annotations

import asyncio
import gzip
import json
import math
import sys
import time
from pathlib import Path

import httpx

ARENA = "https://www.marutisuzuki.com"
NEXA = "https://www.nexaexperience.com"
CITIES = ARENA + "/dms/v1/api/common/msil/dms/dealer-only-cities"
NEAREST = "/dms/v2/api/common/msil/dms/nearest-dealers"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
RADIUS_M = 40_000
PER_HOST = 3

log_lines: list[str] = []


def log(*parts) -> None:
    line = " ".join(str(p) for p in parts)
    print(line, flush=True)
    log_lines.append(line)


def headers(site: str) -> dict:
    # Akamai on both sites stalls requests that do not send an Accept header.
    return {
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-IN,en;q=0.9",
        "Referer": site + "/",
        "Origin": site,
    }


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def point(c: dict) -> tuple[float, float] | None:
    try:
        lat, lng = float(c.get("latitude")), float(c.get("longitude"))
    except (TypeError, ValueError):
        return None
    if not (5 < lat < 38 and 67 < lng < 98):
        return None
    return lat, lng


def key(r: dict, channel: str, kind: str) -> str:
    ident = next(
        (r.get(k) for k in ("dealerUniqueCd", "uniqueCd", "dealerCd", "mulDealerCd", "dealerCode", "id") if r.get(k)),
        None,
    )
    outlet = next((r.get(k) for k in ("outletCd", "locCd", "forCd", "outletCode") if r.get(k)), None)
    return json.dumps(
        [
            channel,
            kind,
            ident,
            outlet,
            r.get("latitude"),
            r.get("longitude"),
            r.get("dealerDisplayName") or r.get("name"),
        ]
    )


async def get_json(client: httpx.AsyncClient, url: str, site: str, tries: int = 4):
    for attempt in range(tries):
        try:
            resp = await client.get(url, headers=headers(site))
            if resp.status_code in (403, 429, 503):
                log("  status", resp.status_code, "for", url[:140], "->", resp.text[:200].replace("\n", " "))
                await asyncio.sleep(15 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json()
        except (httpx.HTTPError, ValueError) as e:
            log("  error", type(e).__name__, str(e)[:200], "for", url[:140])
            await asyncio.sleep(3 * (attempt + 1))
    return None


def dealers_url(site: str, channel: str, kind: str, p: tuple[float, float], radius: int = RADIUS_M) -> str:
    return (
        f"{site}{NEAREST}?isActive=true&latitude={p[0]}&longitude={p[1]}"
        f"&distance={radius}&channel={channel}&dealerType={kind}"
    )


async def main(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    async with httpx.AsyncClient(timeout=30, follow_redirects=True, http2=False) as client:
        data = await get_json(client, CITIES, ARENA)
        cities = (data or {}).get("data") or []
        log("cities:", len(cities))
        if not cities:
            log("city list unavailable; response:", json.dumps(data)[:500])
            (out / "fetch_log.txt").write_text("\n".join(log_lines) + "\n")
            return 1
        log("city keys:", sorted(cities[0].keys()))
        log("city sample:", json.dumps(cities[:2])[:600])
        with gzip.open(out / "maruti_cities.json.gz", "wt") as f:
            json.dump(cities, f)

        delhi = next((c for c in cities if (c.get("cityDesc") or "").strip().upper() == "DELHI"), None) or cities[0]
        dp = point(delhi)
        log("probe city:", delhi.get("cityDesc"), dp)

        combos: list[tuple[str, str, str]] = []
        for site, channel in ((ARENA, "NRM"), (NEXA, "EXC")):
            for kind in ("S", "W", "T", "WS", "SW"):
                d = await get_json(client, dealers_url(site, channel, kind, dp, 50_000), site)
                rows = (d or {}).get("data") or []
                types = sorted({str(r.get("dealerType")) for r in rows})
                chans = sorted({str(r.get("channel")) for r in rows})
                log(f"probe {channel}/{kind}: {len(rows)} rows, dealerType={types} channel={chans}")
                if rows and kind in ("S", "W"):
                    log(f"  keys {channel}/{kind}:", sorted(rows[0].keys()))
                    log(f"  sample {channel}/{kind}:", json.dumps(rows[0])[:1500])
                if rows and kind in ("S", "W"):
                    combos.append((site, channel, kind))
            wide = await get_json(client, dealers_url(site, channel, "S", dp, 300_000), site)
            log(f"probe {channel}/S at 300 km: {len((wide or {}).get('data') or [])} rows")

        queried: list[tuple[float, float]] = []
        points = []
        for c in cities:
            p = point(c)
            if p is None or any(km(p, q) < 2 for q in queried[-400:]):
                continue
            queried.append(p)
            points.append(p)
        log("query points:", len(points), "combos:", [(c, k) for _, c, k in combos])

        found: dict[str, dict] = {}
        gates = {ARENA: asyncio.Semaphore(PER_HOST), NEXA: asyncio.Semaphore(PER_HOST)}
        done = 0
        full = 0

        async def one(site: str, channel: str, kind: str, p: tuple[float, float]) -> None:
            nonlocal done, full
            async with gates[site]:
                d = await get_json(client, dealers_url(site, channel, kind, p), site)
                await asyncio.sleep(0.15)
            rows = (d or {}).get("data") or []
            if len(rows) >= 100:
                full += 1
            for r in rows:
                r["_query"] = {"channel": channel, "dealerType": kind, "lat": p[0], "lng": p[1]}
                found.setdefault(key(r, channel, kind), r)
            done += 1
            if done % 250 == 0:
                log(f"  {done} queries, {len(found)} unique outlets, {time.monotonic() - started:.0f}s")

        await asyncio.gather(*(one(s, ch, k, p) for s, ch, k in combos for p in points))
        log("queries:", done, "unique outlets:", len(found), "responses with 100+ rows:", full)

    by = {}
    for r in found.values():
        q = r["_query"]
        by[(q["channel"], q["dealerType"])] = by.get((q["channel"], q["dealerType"]), 0) + 1
    log("by channel/type:", {f"{c}/{k}": n for (c, k), n in sorted(by.items())})
    with gzip.open(out / "maruti_dealers_raw.json.gz", "wt") as f:
        json.dump(list(found.values()), f)
    log(f"done in {time.monotonic() - started:.0f}s")
    (out / "fetch_log.txt").write_text("\n".join(log_lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(Path(sys.argv[1] if len(sys.argv) > 1 else "data_raw"))))
