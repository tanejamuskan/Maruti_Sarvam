"""Print the API endpoints that marutisuzuki.com and nexaexperience.com declare in /placeholders.json,
then probe the ones that look like workshop or service-centre locators."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

from fetch_dealers import ARENA, NEXA, headers

out = Path(sys.argv[1] if len(sys.argv) > 1 else "data_raw")
out.mkdir(parents=True, exist_ok=True)
lines: list[str] = []


def log(*parts) -> None:
    line = " ".join(str(p) for p in parts)
    print(line, flush=True)
    lines.append(line)


with httpx.Client(timeout=30, follow_redirects=True) as c:
    found: dict[str, str] = {}
    for site in (ARENA, NEXA):
        for path in ("/placeholders.json", "/content/arena-eds/placeholders.json"):
            try:
                r = c.get(site + path, headers=headers(site))
            except httpx.HTTPError as e:
                log(site + path, "error", e)
                continue
            log(site + path, r.status_code, len(r.content))
            if r.status_code != 200:
                continue
            (out / f"placeholders_{site.split('.')[1]}.json").write_text(r.text)
            try:
                data = r.json()
            except ValueError:
                continue
            rows = data.get("data") or data.get(":names") and [] or []
            if isinstance(data, dict) and not rows:
                for v in data.values():
                    if isinstance(v, dict) and isinstance(v.get("data"), list):
                        rows += v["data"]
            for row in rows:
                k, v = str(row.get("Key") or row.get("key") or ""), str(row.get("Text") or row.get("text") or row.get("Value") or "")
                if any(w in (k + v).lower() for w in ("api", "dealer", "workshop", "service", "locator", "dms", "city")):
                    found[f"{site}|{k}"] = v
    for k, v in sorted(found.items()):
        log("PLACEHOLDER", k, "=", v[:300])

    probes = [
        "/dms/v1/api/common/msil/dms/workshop-only-cities",
        "/dms/v2/api/common/msil/dms/nearest-workshops?isActive=true&latitude=12.9716&longitude=77.5946&distance=20000",
        "/dms/v2/api/common/msil/dms/nearest-workshop?isActive=true&latitude=12.9716&longitude=77.5946&distance=20000",
        "/dms/v2/api/common/msil/dms/nearest-dealers?isActive=true&latitude=12.9716&longitude=77.5946&distance=20000&channel=NRM&dealerType=W",
        "/dms/v2/api/common/msil/dms/nearest-dealers?isActive=true&latitude=12.9716&longitude=77.5946&distance=20000&channel=SRV&dealerType=W",
        "/dms/v2/api/common/msil/dms/nearest-dealers?isActive=true&latitude=12.9716&longitude=77.5946&distance=20000&dealerType=W",
        "/dms/v2/api/common/msil/dms/nearest-dealers?isActive=true&latitude=12.9716&longitude=77.5946&distance=20000&channel=NRM&dealerType=2S",
        "/dms/v2/api/common/msil/dms/nearest-dealers?isActive=true&latitude=12.9716&longitude=77.5946&distance=20000&channel=NRM&dealerType=3S",
    ]
    for v in found.values():
        if v.startswith("/") and any(w in v.lower() for w in ("workshop", "service", "wrkshp", "srv")):
            probes.append(v)
    for p in probes:
        try:
            r = c.get(ARENA + p, headers=headers(ARENA))
            body = r.text
            n = None
            try:
                j = r.json()
                n = len(j.get("data") or []) if isinstance(j, dict) else None
            except ValueError:
                pass
            log("PROBE", p, r.status_code, "rows=", n, body[:400].replace("\n", " "))
        except httpx.HTTPError as e:
            log("PROBE", p, "error", e)

(out / "discover_log.txt").write_text("\n".join(lines) + "\n")
