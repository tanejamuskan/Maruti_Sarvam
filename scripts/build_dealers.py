"""Build the outlet and place files that Riya searches.

    python scripts/build_dealers.py RAW_DIR PINCODE_CSV [GEONAMES_PLACES] [PIN_BOUNDARIES]

RAW_DIR holds the snapshots from scripts/fetch_dealers.py (maruti_dealers_raw.json.gz, maruti_cities.json.gz)
and scripts/fetch_workshops.py (maruti_workshops_raw.json.gz, maruti_sales_grid_check.json.gz). Sales outlets
(dealer type S) become showrooms, workshops (2S) become workshops, and outlets with both (3S) become one of each. PINCODE_CSV is India Post's All India Pincode
Directory with coordinates, from data.gov.in (Government Open Data License - India). GEONAMES_PLACES is the
populated places, roads and landmarks from GeoNames' India dump (CC BY 4.0), as fetched by
.github/workflows/fetch-geo.yml; it adds city neighbourhoods that are not post-office names (Powai, Kharadi).
PIN_BOUNDARIES is India Post's All India Pincode Boundary GeoJSON from data.gov.in (Government Open Data License -
India): it places each PIN code, and moves outlets whose coordinates fall well outside their own PIN code.

Writes agent/maruti/data/dealers.json (every showroom and workshop, the locator's cities, state names) and
agent/maruti/data/places.json.gz (where each PIN code and post-office locality is, to place a caller).
"""

from __future__ import annotations

import csv
import gzip
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "agent" / "maruti" / "data"
FETCHED = "22 December 2026"

# Old names still used in the locator's city list, and the name each city goes by now.
RENAMED = {
    "NAVIMUMBAI": "Navi Mumbai",
    "NORTHLAKHIMPUR": "North Lakhimpur",
    "BANGALORE": "Bengaluru",
    "BELGAUM": "Belagavi",
    "MYSORE": "Mysuru",
    "TRIVANDRUM": "Thiruvananthapuram",
    "PONDICHERRY": "Puducherry",
    "GURGAON": "Gurugram",
    "CUDDAPAH": "Kadapa",
    "GULBARGA": "Kalaburagi",
    "SHIMOGA": "Shivamogga",
    "TUMKUR": "Tumakuru",
    "HUBLI": "Hubballi",
    "MANGALORE": "Mangaluru",
    "BELLARY": "Ballari",
    "BIJAPUR": "Vijayapura",
    "CALICUT": "Kozhikode",
    "COCHIN": "Kochi",
    "BARODA": "Vadodara",
    "ALLAHABAD": "Prayagraj",
    "SAHIBZADAAJITSINGHNAGAR": "Mohali",
}

# Names callers use for a city that are not its current name.
SPOKEN_ALIASES = {
    "bangalore": "Bengaluru",
    "bengalooru": "Bengaluru",
    "bombay": "Mumbai",
    "madras": "Chennai",
    "calcutta": "Kolkata",
    "gurgaon": "Gurugram",
    "sas nagar": "Mohali",
    "vasco": "Vasco Da Gama",
    "sahibzada ajit singh nagar": "Mohali",
    "poona": "Pune",
    "baroda": "Vadodara",
    "cochin": "Kochi",
    "ernakulam": "Kochi",
    "calicut": "Kozhikode",
    "trivandrum": "Thiruvananthapuram",
    "mysore": "Mysuru",
    "mangalore": "Mangaluru",
    "hubli": "Hubballi",
    "belgaum": "Belagavi",
    "gulbarga": "Kalaburagi",
    "shimoga": "Shivamogga",
    "tumkur": "Tumakuru",
    "bellary": "Ballari",
    "bijapur": "Vijayapura",
    "allahabad": "Prayagraj",
    "benares": "Varanasi",
    "banaras": "Varanasi",
    "vizag": "Visakhapatnam",
    "pondicherry": "Puducherry",
    "pondy": "Puducherry",
    "trichy": "Tiruchirappalli",
    "dilli": "Delhi",
    "दिल्ली": "Delhi",
    "नई दिल्ली": "New Delhi",
    "गुड़गांव": "Gurugram",
    "गुरुग्राम": "Gurugram",
    "नोएडा": "Noida",
    "मुंबई": "Mumbai",
    "पुणे": "Pune",
    "बेंगलुरु": "Bengaluru",
    "बैंगलोर": "Bengaluru",
    "चेन्नई": "Chennai",
    "हैदराबाद": "Hyderabad",
    "कोलकाता": "Kolkata",
    "अहमदाबाद": "Ahmedabad",
    "जयपुर": "Jaipur",
    "लखनऊ": "Lucknow",
    "पटना": "Patna",
    "भोपाल": "Bhopal",
    "इंदौर": "Indore",
    "चंडीगढ़": "Chandigarh",
    "गाजियाबाद": "Ghaziabad",
    "फरीदाबाद": "Faridabad",
    "नागपुर": "Nagpur",
    "सूरत": "Surat",
    "कानपुर": "Kanpur",
    "वाराणसी": "Varanasi",
    "आगरा": "Agra",
}

STATE_NAMES = {
    "ODISHA": "Odisha",
    "PONDICHERRY": "Puducherry",
    "ANDAMAN AND NICOBAR": "Andaman and Nicobar Islands",
    "ANDAMAN AND NICOBAR ISLANDS": "Andaman and Nicobar Islands",
    "DADRA AND NAGAR HAVELI": "Dadra and Nagar Haveli and Daman and Diu",
    "THE DADRA AND NAGAR HAVELI AND DAMAN AND DIU": "Dadra and Nagar Haveli and Daman and Diu",
    "DAMAN AND DIU": "Dadra and Nagar Haveli and Daman and Diu",
    "JAMMU AND KASHMIR": "Jammu and Kashmir",
}

STATE_ALIASES = {
    "mh": "Maharashtra",
    "maharastra": "Maharashtra",
    "महाराष्ट्र": "Maharashtra",
    "karnatak": "Karnataka",
    "कर्नाटक": "Karnataka",
    "tn": "Tamil Nadu",
    "tamilnadu": "Tamil Nadu",
    "तमिलनाडु": "Tamil Nadu",
    "तमिल नाडु": "Tamil Nadu",
    "तेलंगाना": "Telangana",
    "wb": "West Bengal",
    "bengal": "West Bengal",
    "पश्चिम बंगाल": "West Bengal",
    "बंगाल": "West Bengal",
    "गुजरात": "Gujarat",
    "राजस्थान": "Rajasthan",
    "up": "Uttar Pradesh",
    "uttarpradesh": "Uttar Pradesh",
    "उत्तर प्रदेश": "Uttar Pradesh",
    "हरियाणा": "Haryana",
    "mp": "Madhya Pradesh",
    "मध्य प्रदेश": "Madhya Pradesh",
    "hp": "Himachal Pradesh",
    "हिमाचल प्रदेश": "Himachal Pradesh",
    "बिहार": "Bihar",
    "पंजाब": "Punjab",
    "केरल": "Kerala",
    "ओडिशा": "Odisha",
    "orissa": "Odisha",
    "असम": "Assam",
    "उत्तराखंड": "Uttarakhand",
    "uttaranchal": "Uttarakhand",
    "झारखंड": "Jharkhand",
    "छत्तीसगढ़": "Chhattisgarh",
    "chattisgarh": "Chhattisgarh",
    "jammu kashmir": "Jammu and Kashmir",
    "j&k": "Jammu and Kashmir",
    "kashmir": "Jammu and Kashmir",
    "andhra": "Andhra Pradesh",
    "आंध्र प्रदेश": "Andhra Pradesh",
    "गोवा": "Goa",
}

NCR = ["Delhi", "New Delhi", "Gurugram", "Noida", "Greater Noida", "Ghaziabad", "Faridabad"]
REGION_ALIASES = {"ncr": "Delhi NCR", "delhi ncr": "Delhi NCR", "delhi-ncr": "Delhi NCR", "एनसीआर": "Delhi NCR"}

SMALL_WORDS = {"of", "and", "the", "near", "opp", "to", "in", "at", "on", "by", "for"}
CORPORATE = re.compile(
    r"(?i)[\s,.&-]*\b(?:pvt|private|ltd|limited|llp|company|co|inc|corporation|corp|india|p)\b\.?[\s,.]*$"
)


def smart_title(s: str) -> str:
    """Title-case text that arrives in all capitals, keeping acronyms (MG, NH, KVR) in capitals."""
    s = re.sub(r"\s+", " ", (s or "").replace("_", " ")).strip(" ,.-")
    if not s or not (s.isupper() or s.islower()):
        return s
    words = []
    for i, w in enumerate(s.split(" ")):
        bare = re.sub(r"[^A-Za-z]", "", w)
        if bare and len(bare) <= 3 and not re.search(r"[AEIOUaeiou]", bare):
            words.append(w.upper())
        elif i and w.lower() in SMALL_WORDS:
            words.append(w.lower())
        else:
            words.append("-".join(p[:1].upper() + p[1:].lower() for p in w.split("-")))
    return " ".join(words)


def state_name(raw: str) -> str:
    key = re.sub(r"\s+", " ", (raw or "").strip().upper())
    return STATE_NAMES.get(key) or smart_title(key).replace(" And ", " and ")


def city_name(raw: str) -> str:
    key = re.sub(r"\s+", " ", (raw or "").strip().upper())
    return RENAMED.get(key) or smart_title(key)


ACRONYMS = {
    w.title(): w
    for w in "ABT MSA MIDC GIDC VIP ITI NIT VKI OMR ECR FCI BRTS CCIL TCI IGI IDC IMT DND IIM MIE II IV".split()
}
RESPELT = {
    "Kormangla": "Koramangala",
    "Marbleacrh": "Marble Arch",
    "Bhroad": "BH Road",
    "Cthroadthirumullaivoyal": "CTH Road Thirumullaivoyal",
    "Pimpari": "Pimpri",
    "Extn": "Extension",
    "Indl": "Industrial",
    "Nr": "Near",
    "Rd": "Road",
    "Est": "Estate",
    "Tahwade": "Tathawade",
}
# Misspellings in the locator's addresses that a caller would hear read out.
MISSPELT = {"Ville Parle": "Vile Parle", "Marcble Arch": "Marble Arch", "Tathwade": "Tathawade"}
# Outlets the locator puts at another branch's spot or near the city centre, where too few post offices have
# coordinates to correct them: the spot of their own locality.
PLACED = {
    # Tathawade, Pune 411033: Maruti's spot for the Chowgule workshop there, not 9 km away near the centre.
    "W-1915-19-0001": (18.62368, 73.74477),
    # Kelambakkam on OMR, 603103 (GeoNames), and Thirumullaivoyal on CTH Road, not the Cresco Kilpauk showroom's
    # spot that all three carry.
    "S-SJV2-SJV-0001": (12.78725, 80.22161),
    "W-SJV2-SJV-0001": (12.78725, 80.22161),
    "S-CDW3-CDW-000A": (13.13135, 80.13209),
}


def joined_initials(s: str) -> str:
    """R.G.Baruah Road -> RG Baruah Road, G.S.Road -> GS Road, N.H.17 -> NH 17, as speech reads them."""
    return re.sub(
        r"\b((?:[A-Z]\.\s?)+[A-Z]?)\.?\s*(?=[A-Z][a-z]|\d)", lambda m: re.sub(r"[.\s]", "", m.group(1)) + " ", s
    )


def dotted_initials(s: str) -> str:
    """Initials that title-casing lowered: SB Motor for S.b.motor, GT Road for G.t.road, VIP Road for V.i.p. Road."""
    return re.sub(
        r"(?<![A-Za-z.])((?:[A-Za-z]\.)+[A-Za-z](?:\.|\b))([A-Za-z]{2,})?",
        lambda m: m.group(1).replace(".", "").upper() + (f" {m.group(2).title()}" if m.group(2) else ""),
        s,
    )


def spoken(s: str) -> str:
    """Names as they are read aloud: RG Baruah Road for R.G.Baruah Road, Sector 18 for Sec18, Phase 3 for Phase3."""
    s = dotted_initials(joined_initials(re.sub(r"\s*\([^)]*\)", "", s)))
    s = re.sub(r"(?i)\s+dist(?:t|rict)?\.\s*[a-z]+$", "", s)
    s = re.sub(r"(?i)\bsec(?:tor)?[\s.-]*(\d{1,3})\b", r"Sector \1", s)
    s = re.sub(r"(?i)\bph(?:ase)?[\s.-]*(\d{1,2})\b", r"Phase \1", s)
    return re.sub(r"\b[A-Z][a-z]+\b", lambda m: ACRONYMS.get(m.group(), RESPELT.get(m.group(), m.group())), s)


def dealer_name(r: dict) -> str:
    raw = re.sub(r"\(.*?\)", " ", r.get("name") or r.get("dealerDisplayName") or "")
    raw = re.sub(r"\(.*$", "", raw).replace(")", " ")
    raw = re.sub(r"(?i)^\s*(?:m/s\.?|messrs\.?)\s*", "", raw)
    prev = None
    while prev != raw:
        prev = raw
        raw = CORPORATE.sub("", raw.strip())
    return spoken(smart_title(raw))


def area_from_outlet_name(h: str | None) -> str:
    parts = re.split(r"(?i)\b(?:arena|nexa)\b", h or "")
    if len(parts) < 2:
        return ""
    tail = re.sub(r"(?i)^\s*(?:\S+\s+){0,2}?outlet\b", "", parts[-1])
    tail = re.sub(r"(?i)^\s*(?:rural|extended|studio|service)\b", "", tail)
    tail = smart_title(re.sub(r"(?i)^\s*of\s+", "", tail).strip(" -,."))
    return tail[:1].upper() + tail[1:]


def area_from_location(loc: str | None) -> str:
    s = re.sub(r"\([^)]*\)", " ", (loc or "").upper()).strip()
    prev = None
    while prev != s:
        prev = s
        s = re.sub(
            r"[\s\-–]+(?:\d?S|SAL|SALES|T|R|RO|E|STUDIO|OUTLET|SHOWROOM|WS|W|SOW|BOW|WORKSHOP|SRV|SER|SERVICES?|AW|MW|"
            r"MSS?SP|FWP|BODYSHOP|TEMP)$",
            "",
            s,
        ).strip()
    s = re.sub(r"\bSTUDIO\b", " ", s)
    s = re.sub(r"^(?:ON|NEAR|OPP\.?)\s+", "", s.strip())
    s = re.sub(r"\s*-\s*", "-", s)
    return smart_title(s.strip(" -,."))


def address_places(r: dict, city: str, lines: tuple[str, ...] = ("addr3", "addr2", "addr1")) -> list[str]:
    """Address parts that name a place rather than a plot, road number or the city itself, last line first."""
    places = []
    for k in lines:
        line = (r.get(k) or "").strip(" ,.")
        for part in reversed([p.strip() for p in line.split(",") if p.strip()]):
            if re.search(r"\d", part) or part.upper() in (city.upper(), "INDIA") or len(part) < 4:
                continue
            if re.search(r"(?i)\b(dist|district|tal|taluka|tehsil|po|ps|state|pradesh)\b", part):
                continue
            places.append(smart_title(part))
    return places


def sound_key(name: str) -> str:
    """A spelling-tolerant key for a place name: Vagholi and Wagholi, Mundhva and Mundhwa, Lohgaon and Lohegaon."""
    s = re.sub(r"(.)\1+", r"\1", re.sub(r"[^a-z]", "", name.lower()).replace("v", "w").replace("h", ""))
    key = s[:1] + re.sub(r"[aeiouy]", "", s[1:])
    return key if len(key) >= 3 else ""


# Words in post office names that say nothing about where an address is.
_GENERIC_WORDS = set(
    "road rd market bazar bazaar station colony nagar industrial estate area city town camp cantonment civil lines "
    "police head office gpo main university college hospital court collectorate secretariat bus stand railway new old "
    "east west north south central upper lower extension phase sector block village post the and of".split()
)


def address_keys(o: dict) -> list[str]:
    """Sound keys of every run of one to three words in the outlet's address, except runs of only generic words or
    the outlet's city and state. The outlet's name is left out: the locator's label often names another branch."""
    keys: dict[str, None] = {}
    for part in re.split(r"[,()/|]", o["address"]):
        words = re.findall(r"[a-z]+", part.lower())
        for n in (1, 2, 3):
            for i in range(len(words) - n + 1):
                run = words[i : i + n]
                if all(w in _GENERIC_WORDS for w in run):
                    continue
                key = sound_key(" ".join(run))
                if key and key not in (sound_key(o["city"]), sound_key(o["state"])):
                    keys[key] = None
    return list(keys)


def area_from_address(r: dict, city: str) -> str:
    return next(iter(address_places(r, city, ("addr3", "addr2"))), "")


def spoken_hour(hhmm: str) -> str | None:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?", (hhmm or "").strip())
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    suffix = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12}:{mi:02d} {suffix}" if mi else f"{h12} {suffix}"


def hours(r: dict) -> str | None:
    a, b = spoken_hour(r.get("businessHoursFrom") or ""), spoken_hour(r.get("businessHoursTo") or "")
    return f"{a} to {b}" if a and b else None


def phone(r: dict) -> str | None:
    for k in ("contactPhone", "phone", "dealerPhoneNumber2", "dealerPhoneNumber3", "altPhoneNumber"):
        v = str(r.get(k) or "").strip()
        if not v or v.lower() == "none":
            continue
        first = re.split(r"[/,;]|\bor\b", v)[0].strip()
        digits = re.sub(r"\D", "", first)
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        if len(digits) == 11 and digits.startswith("0") and digits[1] in "6789":
            digits = digits[1:]
        if len(digits) == 10 and digits[0] in "6789":
            return f"{digits[:5]} {digits[5:]}"
        if 10 <= len(digits) <= 12 and digits.startswith("0"):
            return first
    return None


def raw_address(r: dict) -> str:
    alt = r.get("altDealerAddress") or {}
    lines = [alt.get(f"addressLine{i}") for i in (1, 2, 3)]
    if not any(lines):
        lines = [smart_title(r.get(f"addr{i}") or "") for i in (1, 2, 3)]
    return ", ".join(line.strip(" ,") for line in lines if line and line.strip(" ,") and line.strip() != "None")


def address(r: dict, city: str, pin: str, raw_city: str) -> str:
    text = raw_address(r)
    text = re.sub(r"\s+", " ", re.sub(r"\s*,[\s,]*", ", ", text)).strip(" ,")
    names = {city.lower(), raw_city.lower()} | {k for k, v in SPOKEN_ALIASES.items() if v == city}
    if not any(n and n in text.lower() for n in names):
        text = f"{text}, {city}" if text else city
    if pin and pin not in text:
        text = f"{text} {pin}"
    for wrong, right in MISSPELT.items():
        text = re.sub(rf"(?i)\b{re.escape(wrong)}\b", right, text)
    return text


def coords(r: dict) -> tuple[float, float] | None:
    try:
        lat, lng = float(r.get("latitude")), float(r.get("longitude"))
    except (TypeError, ValueError):
        return None
    return (round(lat, 5), round(lng, 5)) if 6 < lat < 37.5 and 68 < lng < 97.6 else None


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


# PIN code boundaries: India Post's All India Pincode Boundary (data.gov.in). Each PIN code maps to its polygons,
# each an outer ring and holes, as (lng, lat) pairs.
Polygons = list[list[list[tuple[float, float]]]]


def load_boundaries(path: Path | None) -> dict[str, Polygons]:
    if not path or not path.exists():
        return {}
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        features = json.load(f)["features"]
    out: dict[str, Polygons] = defaultdict(list)
    for feature in features:
        g, pin = (feature["geometry"], re.sub(r"\D", "", str(feature["properties"].get("Pincode") or "")))
        if g and len(pin) == 6:
            rings = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
            out[pin].extend([[tuple(p[:2]) for p in ring] for ring in poly] for poly in rings)
    return dict(out)


def _in_ring(p: tuple[float, float], ring: list[tuple[float, float]]) -> bool:
    lat, lng = p
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1], strict=True):
        if (y1 > lat) != (y2 > lat) and lng < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def in_boundary(p: tuple[float, float], polys: Polygons) -> bool:
    return any(_in_ring(p, poly[0]) and not any(_in_ring(p, hole) for hole in poly[1:]) for poly in polys)


def km_outside(p: tuple[float, float], polys: Polygons) -> float:
    """How far a point is outside a PIN code's boundary (to its nearest corner), 0 inside it."""
    if in_boundary(p, polys):
        return 0.0
    return min(km(p, (y, x)) for poly in polys for x, y in poly[0])


def boundary_centre(polys: Polygons) -> tuple[float, float] | None:
    """The centroid of a PIN code's largest polygon, when it falls inside the boundary."""
    best = (0.0, None)
    for poly in polys:
        ring, a = poly[0], 0.0
        cx = cy = 0.0
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1], strict=True):
            c = x1 * y2 - x2 * y1
            a, cx, cy = a + c, cx + (x1 + x2) * c, cy + (y1 + y2) * c
        if a and abs(a) > best[0]:
            best = (abs(a), (cy / (3 * a), cx / (3 * a)))
    p = best[1]
    return (round(p[0], 6), round(p[1], 6)) if p and in_boundary(p, polys) else None


def median_point(points: list[tuple[float, float]]) -> tuple[float, float]:
    return (round(statistics.median(p[0] for p in points), 5), round(statistics.median(p[1] for p in points), 5))


# Location codes of spare-parts shops, accessory counters, warehouses and pre-delivery yards, which the locator
# lists among workshops.
NOT_A_WORKSHOP = re.compile(r"-\s*(?:SPR|SPARES?|ACC(?:ESSORIES)?|A?WH|WARE ?HOUSE|STORES?|PDI)\b")


def outlet(r: dict, kind: str) -> dict | None:
    if kind == "workshop" and NOT_A_WORKSHOP.search((r.get("location") or "").upper()):
        return None
    p = coords(r)
    if not p or r.get("isActive") is False or str(r.get("isNonFunctional") or "").upper() in ("Y", "TRUE"):
        return None
    channel = "Nexa" if (r.get("channel") or r["_query"]["channel"]) == "EXC" else "Arena"
    city = city_name(r.get("cityDesc") or "")
    pin = re.sub(r"\D", "", str(r.get("pin") or (r.get("altDealerAddress") or {}).get("pinCode") or ""))[:6]
    dealer = dealer_name(r)
    areas = [
        area_from_location(area_from_outlet_name(r.get("hyperLocalOutletName"))),
        area_from_location(r.get("location")),
        *address_places(r, city),
    ]
    # "Tal-Mulshi" names the taluka and "Express Highway" a road through many places; prefer a locality.
    plain = [a for a in areas if a and not ADMIN_PREFIX.match(a) and not GENERIC_AREA.match(a)]
    area = spoken(
        next((a for a in areas[:2] if a in plain), "")
        or next((a for a in areas[:2] if a and not ADMIN_PREFIX.match(a)), "")
        or (plain[0] if plain else "")
        or ADMIN_PREFIX.sub("", next((a for a in areas if a), "")).strip()
        or city
    )
    if kind == "showroom":
        name = f"{channel} {dealer}, {area}"
    else:
        name = f"Nexa Service {dealer}, {area}" if channel == "Nexa" else f"{dealer} workshop, {area}"
    ident = r.get("dealerUniqueCd") or "-".join(str(r.get(k) or "") for k in ("mapCd", "consgCd", "forCd") if r.get(k))
    return {
        "id": f"{'S' if kind == 'showroom' else 'W'}-{ident}".upper(),
        "type": kind,
        "channel": channel,
        "name": name,
        "area": area,
        "address": joined_initials(address(r, city, pin, r.get("cityDesc") or "")),
        "city": city,
        "state": state_name(r.get("stateDesc") or ""),
        "pincode": pin,
        "phone": phone(r),
        "hours": hours(r),
        "lat": p[0],
        "lng": p[1],
        "_areas": [a for a in dict.fromkeys(areas) if a and a != area],
        "_location_area": areas[1],
        "_town_in_address": re.sub(r"[^a-z]", "", city.lower()) in re.sub(r"[^a-z]", "", raw_address(r).lower()),
    }


ADMIN_PREFIX = re.compile(r"(?i)^(?:tal(?:uka)?|teh(?:sil)?|dist(?:t|rict)?)\b[\s.:-]*")
GENERIC_AREA = re.compile(
    r"(?i)^(?:village|industrial (?:estate|area)|main road|bye? ?pass(?: road)?|(?:national |express )?highway)$"
)


def place_key(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower())


def road_elsewhere(o: dict) -> bool:
    """Whether the outlet is named after a road its own address never mentions (an Erandwane workshop named Pune
    Satara Road)."""
    if not re.search(r"(?i)\b(?:road|rd|highway|marg)\b", o["area"]):
        return False
    words = [w for w in re.findall(r"[a-z]+", o["area"].lower()) if w not in _GENERIC_WORDS | {"rd", "highway", "marg"}]
    keys = set(address_keys(o))
    named = [sound_key(w) for w in words if sound_key(w) and sound_key(w) != sound_key(o["city"])]
    return bool(named) and not any(k in keys for k in named)


def fix_areas(outlets: list[dict], reference: dict[str, list[tuple[float, float, str]]]) -> int:
    """The locator's outlet names sometimes carry another branch's area (a Frazer Town workshop named JP Nagar).
    When post offices or GeoNames put the named area far from the outlet, or don't know it and the outlet's own
    address doesn't name it either (an Erandwane workshop named Pune Satara Road), but an area from its own address
    or location code is right there, name the outlet after that one instead."""

    def distance(o: dict, area: str) -> float | None:
        pts = [(a, b) for a, b, st in reference.get(place_key(area), []) if st == o["state"]]
        return min((km((o["lat"], o["lng"]), q) for q in pts), default=None)

    fixed = 0
    for o in outlets:
        d = distance(o, o["area"])
        if d is not None and d <= 8:
            continue
        if d is None and not road_elsewhere(o):
            continue
        candidates = [
            a for a in o["_areas"] if not GENERIC_AREA.match(a) and (d or sound_key(a) != sound_key(o["city"]))
        ]
        near = [a for a in candidates if (n := distance(o, a)) is not None and n <= 3]
        # Unknown to post offices and GeoNames (Erandwane is Yerandwane there), but the location code and the
        # address agree on it.
        agreed = [
            a
            for a in candidates
            if d is None
            and a == o["_location_area"]
            and place_key(a) in place_key(o["address"])
            and distance(o, a) is None
            and not LANDMARK.search(a)
        ]
        other = next(iter(near + agreed), None)
        if other and o["name"].endswith(o["area"]):
            o["name"] = o["name"][: -len(o["area"])] + other
            o["area"] = other
            fixed += 1
    return fixed


LANDMARK = re.compile(
    r"(?i)\d|\b(?:petrol|pump|chowk|naka|college|polytechnic|hospital|medical|association|school|temple|hotel|bank|"
    r"nh|road|rd|highway|bypass)\b"
)


def office_name(raw: str) -> str:
    s = re.sub(r"(?i)\s+(?:b\.?\s*o|s\.?\s*o|h\.?\s*o|g\.?\s*p\.?\s*o|m\.?\s*d\.?\s*g)\.?\b.*$", "", raw or "")
    return smart_title(s.strip(" .-"))


# GeoNames feature codes kept everywhere: neighbourhoods, towns that are seats of government, stations, airports,
# malls, roads and business districts. Ordinary populated places (PPL) are kept only in and around cities.
GEONAMES_CODES = {
    "PPLX",
    "PPLL",
    "PPLA",
    "PPLA2",
    "PPLA3",
    "PPLA4",
    "PPLC",
    "PPLF",
    "PPLS",
    "RSTN",
    "AIRP",
    "MALL",
    "INDS",
    "CTRB",
    "RD",
    "RDJCT",
    "ST",
}


def geonames_places(path: Path, pins: dict, busy_cities: list[tuple[float, float]]) -> list[list]:
    def grid(points):
        cells = defaultdict(list)
        for item in points:
            cells[(int(item[0] * 2), int(item[1] * 2))].append(item)
        return cells

    def nearest(cells, p, limit_km):
        best, best_d = None, limit_km
        cx, cy = int(p[0] * 2), int(p[1] * 2)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for item in cells.get((cx + dx, cy + dy), []):
                    d = km(p, (item[0], item[1]))
                    if d < best_d:
                        best, best_d = item, d
        return best

    pin_cells = grid([(v[0], v[1], v[2], v[3], pin) for pin, v in pins.items()])
    busy_cells = grid(busy_cities)
    rows = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            _id, name, ascii_name, lat, lng, _cls, code, _admin1, _pop = line.rstrip("\n").split("\t")
            p = (float(lat), float(lng))
            if code not in GEONAMES_CODES and not (code == "PPL" and nearest(busy_cells, p, 25)):
                continue
            pin = nearest(pin_cells, p, 40)
            if not pin:
                continue
            label = re.sub(r"(?i)\s+(?:railway station|station|village|junction)$", "", ascii_name or name).strip()
            if len(label) >= 3:
                rows.append([label, round(p[0], 4), round(p[1], 4), pin[4], pin[2], pin[3]])
    return rows


# Landmarks and business districts callers name that no source lists, placed by hand (approximate centres).
EXTRA_PLACES = [
    ("Majestic", 12.9767, 77.5713),
    ("Kempegowda Bus Station", 12.9767, 77.5713),
    ("Cubbon Park", 12.9763, 77.5929),
    ("ITPL", 12.9866, 77.7366),
    ("International Tech Park", 12.9866, 77.7366),
    ("Manyata Tech Park", 13.0450, 77.6200),
    ("Cyber City", 28.4950, 77.0890),
    ("Cyber Hub", 28.4955, 77.0886),
    ("DLF Phase 1", 28.4730, 77.0980),
    ("DLF Phase 2", 28.4890, 77.0880),
    ("DLF Phase 3", 28.4930, 77.0950),
    ("DLF Phase 4", 28.4660, 77.0830),
    ("DLF Phase 5", 28.4450, 77.0990),
    ("Gurgaon Sector 29", 28.4683, 77.0650),
    ("Noida Sector 18", 28.5700, 77.3260),
    ("Sector 17 Chandigarh", 30.7410, 76.7820),
    ("Noida Extension", 28.5900, 77.4320),
    ("Financial District", 17.4150, 78.3430),
    ("Satellite", 23.0280, 72.5180),
    ("Maninagar", 22.9960, 72.6030),
    # "The airport" means the main airport, not an old airfield nearer the centre.
    ("Bengaluru Airport", 13.1986, 77.7066),
    ("Delhi Airport", 28.5562, 77.1000),
    ("Hyderabad Airport", 17.2403, 78.4294),
    ("Mumbai Airport", 19.0896, 72.8656),
    ("Kolkata Airport", 22.6547, 88.4467),
    ("Pune Airport", 18.5821, 73.9197),
    ("Ahmedabad Airport", 23.0734, 72.6266),
    ("Kochi Airport", 10.1520, 76.4019),
    ("Jaipur Airport", 26.8242, 75.8122),
    ("Lucknow Airport", 26.7606, 80.8893),
    ("Chandigarh Airport", 30.6735, 76.7885),
]


def build_places(
    csv_path: Path,
    outlets: list[dict],
    geonames: Path | None,
    busy_cities: list[tuple[float, float]],
    towns: dict[tuple[str, str], tuple[float, float]],
    boundaries: dict[str, Polygons] | None = None,
    city_spots: set[tuple[float, float]] | None = None,
) -> tuple[dict, list, dict]:
    boundaries, city_spots = boundaries or {}, city_spots or set()
    offices = []
    with open(csv_path, encoding="utf-8", errors="replace") as f:
        for r in csv.DictReader(f):
            try:
                lat, lng = float(r["latitude"]), float(r["longitude"])
            except (TypeError, ValueError):
                lat = lng = None
            if lat is not None and not (6 < lat < 37.5 and 68 < lng < 97.6):
                lat, lng = (lng, lat) if 6 < lng < 37.5 and 68 < lat < 97.6 else (None, None)
            pin = re.sub(r"\D", "", r["pincode"])
            if len(pin) != 6:
                continue
            offices.append(
                {
                    "name": office_name(r["officename"]),
                    "type": r["officetype"],
                    "pin": pin,
                    "district": smart_title(r["district"]),
                    "state": state_name(r["statename"]),
                    "p": (lat, lng) if lat is not None else None,
                }
            )

    # The directory reuses some placeholder coordinates across unrelated PIN codes.
    pins_at = defaultdict(set)
    for o in offices:
        if o["p"]:
            pins_at[(round(o["p"][0], 3), round(o["p"][1], 3))].add(o["pin"])
    for o in offices:
        if o["p"] and len(pins_at[(round(o["p"][0], 3), round(o["p"][1], 3))]) >= 3:
            o["p"] = None

    by_pin = defaultdict(list)
    for o in offices:
        by_pin[o["pin"]].append(o)
    pin_point: dict[str, tuple[float, float]] = {}
    for pin, group in by_pin.items():
        pts = [o["p"] for o in group if o["p"]]
        if not pts:
            continue
        mid = median_point(pts)
        near = [p for p in pts if km(p, mid) <= 25]
        if near:
            pin_point[pin] = median_point(near)

    # A PIN code far from the others that share its first three digits (one sorting district) is misplaced.
    by_prefix = defaultdict(list)
    for pin, p in pin_point.items():
        by_prefix[pin[:3]].append((pin, p))
    for items in by_prefix.values():
        mid = median_point([p for _, p in items])
        spread = sorted(km(p, mid) for _, p in items)[len(items) // 2]
        for pin, p in items:
            if km(p, mid) > max(60, 4 * spread):
                del pin_point[pin]

    district_point = {}
    by_district = defaultdict(list)
    for pin, group in by_pin.items():
        if pin in pin_point:
            by_district[(group[0]["district"], group[0]["state"])].append(pin_point[pin])
    for d, pts in by_district.items():
        district_point[d] = median_point(pts)
    for pin, group in by_pin.items():
        d = (group[0]["district"], group[0]["state"])
        if pin in pin_point and d in district_point and km(pin_point[pin], district_point[d]) > 200:
            del pin_point[pin]

    # Some outlets carry another branch's coordinates (an Adoni showroom at a Hyderabad spot). Where the outlet's
    # area is a post office of its PIN code and two or more of that PIN's offices agree on a spot far from the
    # outlet, the outlet moves there, unless GeoNames puts a place of that name nearer the outlet's own spot.
    named = defaultdict(list)
    if geonames and geonames.exists():
        with gzip.open(geonames, "rt", encoding="utf-8") as f:
            for line in f:
                _id, name, ascii_name, lat, lng, *_ = line.rstrip("\n").split("\t")
                named[place_key(ascii_name or name)].append((float(lat), float(lng)))
    moved = 0
    for o in outlets:
        pin, key = o["pincode"], place_key(o["area"])
        if not pin or pin not in pin_point or o.get("approximate"):
            continue
        at, here = pin_point[pin], (o["lat"], o["lng"])
        offices_here = [x for x in by_pin[pin] if x["p"] and km(x["p"], at) <= 5]
        if (
            km(here, at) > 15
            and len(offices_here) >= 2
            and key in {place_key(x["name"]) for x in offices_here}
            and min((km(q, at) for q in named[key]), default=0) < min((km(q, here) for q in named[key]), default=1)
        ):
            o["lat"], o["lng"], o["approximate"] = round(at[0], 6), round(at[1], 6), True
            moved += 1
    print(f"outlets moved to the post office of their own area and PIN code: {moved}")

    # Outlets with different PIN codes at one exact spot are copies of one branch's coordinates (Dombivli and
    # Bhiwandi workshops at a Thane spot). One whose PIN code two or more post offices place elsewhere in its own
    # town moves there, marked approximate.
    spots = defaultdict(list)
    for o in outlets:
        spots[(round(o["lat"], 4), round(o["lng"], 4))].append(o)
    shared = 0
    for group in spots.values():
        if len({o["pincode"] for o in group}) < 2:
            continue
        for o in group:
            at, town = pin_point.get(o["pincode"]), towns.get((o["city"], o["state"]))
            if not at or not town or o.get("approximate") or km((o["lat"], o["lng"]), at) <= 5 or km(at, town) > 25:
                continue
            if len([x for x in by_pin[o["pincode"]] if x["p"] and km(x["p"], at) <= 5]) >= 2:
                o["lat"], o["lng"], o["approximate"] = round(at[0], 6), round(at[1], 6), True
                shared += 1
    print(f"outlets sharing another PIN code's spot moved to their own: {shared}")

    # Some outlets carry another branch's spot or just their city's map point (a Wakad workshop at Shivajinagar, a
    # Moshi workshop at the centre of Pune), 5 to 20 km off: too near for the checks above, and a caller close to
    # the wrong spot is told the outlet is a kilometre away. An outlet more than 2 km outside its own PIN code's
    # India Post boundary moves into it when its address agrees with that PIN code, naming one of its post offices
    # (spelt loosely: Vagholi, Wagholi), or when it sits on its city's map point. It goes to that post office or a
    # GeoNames place of that name inside the boundary, or else the boundary's centre.
    office_keys = defaultdict(set)
    office_spots = defaultdict(list)
    for x in offices:
        office_keys[x["pin"]].add(sound_key(x["name"]))
        if x["p"]:
            office_spots[(x["pin"], sound_key(x["name"]))].append(x["p"])
    geo_spots = defaultdict(list)
    for key, pts in named.items():
        geo_spots[sound_key(key)].extend(pts)

    # India Post's PIN code boundaries place a PIN code better than the middle of its post offices, whose
    # coordinates are often a district's or another office's. The checks above keep the offices' middle, which
    # their thresholds were set against.
    bounded = 0
    for pin, polys in boundaries.items():
        centre = boundary_centre(polys) if pin in by_pin else None
        if centre:
            pin_point[pin] = centre
            bounded += 1
    print(f"PIN codes placed by their India Post boundary: {bounded}")

    def spot_inside(pin: str, key: str, polys: Polygons) -> tuple[float, float] | None:
        pts = [q for q in office_spots.get((pin, key), []) + geo_spots.get(key, []) if in_boundary(q, polys)]
        return median_point(pts) if pts else None

    inside = 0
    for o in outlets:
        here, pin = (o["lat"], o["lng"]), o["pincode"]
        polys = boundaries.get(pin)
        if not polys or o.get("approximate") or km_outside(here, polys) <= 2:
            continue
        agreed = [k for k in address_keys(o) if k in office_keys[pin]]
        if not agreed and (round(here[0], 3), round(here[1], 3)) not in city_spots:
            continue
        at = next((s for s in (spot_inside(pin, k, polys) for k in agreed) if s), None) or pin_point.get(pin)
        town = towns.get((o["city"], o["state"]))
        if at and km(at, here) > 30 and town and km(here, town) <= 30:
            continue  # already in its own town: the PIN code is more likely mistyped than the outlet 30 km off
        if at:
            o["lat"], o["lng"], o["approximate"] = round(at[0], 6), round(at[1], 6), True
            inside += 1
    print(f"outlets moved inside their own PIN code's boundary: {inside}")

    # Maruti's own coordinates for outlets are more precise than the directory's; trust them where they disagree.
    outlet_pts = defaultdict(list)
    for o in outlets:
        if o["pincode"] and not o.get("approximate"):
            outlet_pts[o["pincode"]].append((o["lat"], o["lng"]))
    fixed = 0
    for pin, pts in outlet_pts.items():
        mid = median_point(pts)
        if pin in boundaries and boundary_centre(boundaries[pin]):
            continue
        if pin not in pin_point or km(pin_point[pin], mid) > 15:
            pin_point[pin] = mid
            fixed += 1

    pins = {}
    for pin, p in sorted(pin_point.items()):
        group = by_pin.get(pin)
        district, state = (group[0]["district"], group[0]["state"]) if group else ("", "")
        if not group:
            o = next(o for o in outlets if o["pincode"] == pin)
            district, state = o["city"], o["state"]
        pins[pin] = [p[0], p[1], district, state]

    localities = []
    seen = defaultdict(list)
    for o in sorted(offices, key=lambda o: {"HO": 0, "PO": 1}.get(o["type"], 2)):
        p = o["p"] if o["p"] and o["pin"] in pin_point and km(o["p"], pin_point[o["pin"]]) <= 25 else None
        p = p or pin_point.get(o["pin"])
        key = o["name"].lower()
        if not p or not key or any(km(p, q) < 3 for q in seen[key]):
            continue
        seen[key].append(p)
        localities.append([o["name"], round(p[0], 4), round(p[1], 4), o["pin"], o["district"], o["state"]])
    geo_rows = list(geonames_places(geonames, pins, busy_cities)) if geonames and geonames.exists() else []
    reference = defaultdict(list)
    for name, lat, lng, _pin, _district, state in localities + geo_rows:
        reference[place_key(name)].append((lat, lng, state))
    print(f"outlets renamed after the area at their own address: {fix_areas(outlets, reference)}")

    # Neighbourhoods callers name are often not post-office names (Baner, Madhapur); outlet names and addresses
    # supply many of them, placed at the median of the outlets that mention them.
    mentions = defaultdict(list)
    for o in outlets:
        parts = [o["area"]] + [p.strip() for p in re.split(r"[,;]", o["address"])]
        for part in parts:
            part = re.sub(r"(?i)^(?:near|opp\.?|opposite|behind|beside|next to|adjacent to|off)\s+", "", part).strip(
                " .-"
            )
            words = part.split()
            numbered = re.fullmatch(r"(?i)([a-z]+\s+)?(?:sec(?:tor)?|phase|block)[\s.-]*\d{1,3}(\s+[a-z]+)?", part)
            if not 1 <= len(words) <= 3 or (re.search(r"\d|[#/@&]", part) and not numbered) or len(part) < 4:
                continue
            if re.search(
                r"(?i)\b(floor|plot|survey|khasra|khata|shop|building|complex|tower|mall|plaza|petrol|pump|bunk|"
                r"hotel|hospital|bank|school|college|temple|church|masjid|dist|district|tehsil|taluka|post|po|ps|"
                r"state|pradesh|india|maruti|suzuki|nexa|arena|motors|cars|automobiles)\b",
                part,
            ):
                continue
            key = smart_title(part)
            if key.lower() in (o["city"].lower(), o["state"].lower()):
                continue
            if numbered and not numbered.group(1) and not numbered.group(2):
                # Every city has a Sector 15; keep the city in the name.
                key = f"{o['city']} {key}"
            mentions[(key, o["city"], o["state"])].append((o["lat"], o["lng"], o["pincode"]))
    added = 0
    for (name, city, state), pts in mentions.items():
        p = median_point([(a, b) for a, b, _ in pts])
        if any(km(p, (q[0], q[1])) > 25 for q in pts):
            continue
        if any(km(p, q) < 3 for q in seen[name.lower()]):
            continue
        seen[name.lower()].append(p)
        pin = Counter(c for _, _, c in pts).most_common(1)[0][0]
        localities.append([name, round(p[0], 4), round(p[1], 4), pin, city, state])
        added += 1
    print(f"localities from outlet names and addresses: {added}")
    if geo_rows:
        added = 0
        for row in geo_rows:
            p = (row[1], row[2])
            if any(km(p, q) < 3 for q in seen[row[0].lower()]):
                continue
            seen[row[0].lower()].append(p)
            localities.append(row)
            added += 1
        print(f"localities from GeoNames: {added}")
    for name, lat, lng in EXTRA_PLACES:
        pin = min(pins, key=lambda c: km((lat, lng), (pins[c][0], pins[c][1])))
        localities.append([name, lat, lng, pin, pins[pin][2], pins[pin][3]])
    districts = {f"{d}|{s}": [p[0], p[1]] for (d, s), p in sorted(district_point.items())}
    print(
        f"places: {len(pins)} PIN codes ({fixed} placed by outlets), {len(localities)} localities, "
        f"{len(districts)} districts"
    )
    return pins, localities, districts


def post_office_points(
    csv_path: Path,
) -> tuple[dict[str, list[tuple[str, tuple[float, float]]]], dict[str, tuple[float, float]]]:
    """Post-office names (letters only) and where they are, and where each PIN code is (the middle of its post
    offices), from the India Post directory."""
    points = defaultdict(list)
    by_pin = defaultdict(list)
    with open(csv_path, encoding="utf-8", errors="replace") as f:
        for r in csv.DictReader(f):
            try:
                lat, lng = float(r["latitude"]), float(r["longitude"])
            except (TypeError, ValueError):
                continue
            if not (6 < lat < 37.5 and 68 < lng < 97.6):
                lat, lng = lng, lat
            if 6 < lat < 37.5 and 68 < lng < 97.6:
                key = re.sub(r"[^a-z]", "", office_name(r["officename"]).lower())
                points[key].append((state_name(r["statename"]), (lat, lng)))
                by_pin[re.sub(r"\D", "", r["pincode"])].append((lat, lng))
    # The directory reuses some placeholder coordinates across unrelated PIN codes.
    pins_at = defaultdict(set)
    for pin, pts in by_pin.items():
        for p in pts:
            pins_at[(round(p[0], 3), round(p[1], 3))].add(pin)
    pin_points = {}
    for pin, pts in by_pin.items():
        pts = [p for p in pts if len(pins_at[(round(p[0], 3), round(p[1], 3))]) < 3]
        if pts:
            mid = median_point(pts)
            near = [p for p in pts if km(p, mid) <= 25]
            if near:
                pin_points[pin] = median_point(near)
    return points, pin_points


def spaced_city_names(cities: list[dict], localities: list[list]) -> dict[tuple[str, str], str]:
    """The locator writes many town names as one word ("Firozpurjhirka", "Hanumanjunction"); post offices and
    GeoNames spell them with spaces. Use that spelling for a place of the same letters within 25 km."""
    joined = {(re.sub(r"[^a-z]", "", c["name"].lower()), c["state"]): c for c in cities if " " not in c["name"]}
    found: dict[tuple[str, str], Counter] = defaultdict(Counter)
    one_word: set[tuple[str, str]] = set()
    for name, lat, lng, _pin, _district, state in localities:
        if re.search(r"[^A-Za-z .-]", name):
            continue
        c = joined.get((re.sub(r"[^a-z]", "", name.lower()), state))
        if not c or km((lat, lng), (c["lat"], c["lng"])) > 25:
            continue
        if re.fullmatch(r"[A-Z][a-z]*(?:[ .-]+[A-Z][a-z]*)+", name.strip()):
            found[(c["name"], state)][name.strip()] += 1
        elif not re.search(r"[ .-]", name.strip()):
            one_word.add((c["name"], state))
    # Only where nobody nearby writes it as one word: Gandhinagar stays, Firozpurjhirka becomes Firozpur Jhirka.
    return {key: names.most_common(1)[0][0] for key, names in found.items() if key not in one_word}


def main(raw: Path, pincode_csv: Path, geonames: Path | None = None, boundaries: Path | None = None) -> None:
    def snapshot(name: str) -> list[dict]:
        path = raw / name
        return json.load(gzip.open(path, "rt")) if path.exists() else []

    master = snapshot("maruti_cities.json.gz")
    sales = snapshot("maruti_dealers_raw.json.gz") + snapshot("maruti_sales_grid_check.json.gz")
    workshops = snapshot("maruti_workshops_raw.json.gz")

    outlets: dict[str, dict] = {}
    for r in sales + [r for r in workshops if (r.get("type") or r.get("dealerType")) == "3S"]:
        o = outlet(r, "showroom")
        if o:
            outlets.setdefault(o["id"], o)
    for r in workshops:
        o = outlet(r, "workshop")
        if o:
            outlets.setdefault(o["id"], o)
    for ident, spot in PLACED.items():
        if ident in outlets:
            outlets[ident]["lat"], outlets[ident]["lng"] = spot
    rows = sorted(outlets.values(), key=lambda o: (o["state"], o["city"], o["type"], o["channel"], o["name"]))
    # The locator lists a few outlets twice under different codes; keep one of each.
    kept: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for o in rows:
        twins = kept[(o["name"].lower(), o["type"])]
        if not any(
            km((o["lat"], o["lng"]), (t["lat"], t["lng"])) < 0.3
            or (t["pincode"] == o["pincode"] and t["name"] != o["name"])
            for t in twins
        ):
            twins.append(o)
    rows = [o for group in kept.values() for o in group]

    # The locator's city list often gives a town another town's coordinates (Raipur in Chhattisgarh sits at Raipur
    # in West Bengal), and a few outlets carry a town name that isn't theirs. So a city's centre is the middle of
    # its own outlets, and post-office names (India Post) decide which town names are real where they are used.
    offices, pin_at = post_office_points(pincode_csv)

    def named_near(name: str, state: str, p: tuple[float, float], limit_km: float) -> bool:
        names = (
            {name} | {k for k, v in SPOKEN_ALIASES.items() if v == name} | {k for k, v in RENAMED.items() if v == name}
        )
        return any(
            st == state and km(p, q) <= limit_km
            for n in names
            for st, q in offices.get(re.sub(r"[^a-z]", "", n.lower()), [])
        )

    def centres(rows: list[dict]) -> dict[tuple[str, str], tuple[float, float]]:
        groups = defaultdict(list)
        for o in rows:
            groups[(o["city"], o["state"])].append((o["lat"], o["lng"]))
        out = {}
        for key, pts in groups.items():
            mid = median_point(pts)
            out[key] = median_point([p for p in pts if km(p, mid) <= 50] or pts)
        return out

    listed = {(city_name(c.get("cityDesc") or ""), state_name(c.get("stateDesc") or "")) for c in master}
    listed_names = Counter(name for name, _ in listed)
    centre = centres(rows)
    sizes = Counter((o["city"], o["state"]) for o in rows)
    named = {(o["city"], o["state"]) for o in rows if o["_town_in_address"]}
    # A town the locator lists only in another state, and that the outlet's address doesn't name, isn't the
    # outlet's town (a Thane workshop filed under Mohali).
    stray = {k for k in centre if k not in listed and listed_names[k[0]] and sizes[k] <= 3 and k not in named}
    moved = 0
    for o in rows:
        key = (o["city"], o["state"])
        if key not in stray:
            continue
        nearest = min(
            ((km(centre[k], (o["lat"], o["lng"])), k) for k in centre if k[1] == key[1] and k not in stray),
            default=None,
        )
        if nearest and nearest[0] <= 30:
            o["city"] = nearest[1][0]
            moved += 1
    print(f"outlets moved from another state's town name to the nearest city: {moved}")

    def master_point(c: dict) -> tuple[str, str, tuple[float, float] | None]:
        name, state = city_name(c.get("cityDesc") or ""), state_name(c.get("stateDesc") or "")
        p = coords(c)
        if not (p and named_near(name, state, p, 30)):
            same = [q for st, q in offices.get(re.sub(r"[^a-z]", "", name.lower()), []) if st == state]
            p = median_point(same) if same and all(km(q, median_point(same)) <= 30 for q in same) else None
        return name, state, p

    towns = {(name, state): p for name, state, p in map(master_point, master) if name and p}
    # An outlet far from the rest of its town: if its PIN code is in the town, the locator's coordinates are wrong
    # and the PIN code's are used; if its PIN code is where the coordinates say, the town name is wrong and the
    # outlet goes to the nearest town (a Madanapalle showroom filed under Chittoor).
    centre = centres(rows)
    placed = renamed = 0
    for o in rows:
        here, town = (o["lat"], o["lng"]), centre[(o["city"], o["state"])]
        pin = pin_at.get(o["pincode"])
        if km(here, town) <= 40 or not pin:
            continue
        if km(here, pin) > 30 and (
            km(pin, town) <= 40
            # A town with few outlets has no reliable middle; its post offices say where it is.
            or (named_near(o["city"], o["state"], pin, 30) and not named_near(o["city"], o["state"], here, 30))
        ):
            o["lat"], o["lng"] = round(pin[0], 6), round(pin[1], 6)
            placed += 1
        elif km(here, pin) <= 30:
            nearest = min(
                (
                    (km(p, here), k)
                    for k, p in {**towns, **centre}.items()
                    if k[1] == o["state"] and k != (o["city"], o["state"])
                ),
                default=None,
            )
            if nearest and nearest[0] <= 25:
                o["city"] = nearest[1][0]
                renamed += 1
    sizes = Counter((o["city"], o["state"]) for o in rows)
    centre = centres(rows)
    guessed = 0
    for o in rows:
        key = (o["city"], o["state"])
        if sizes[key] >= 5 and km((o["lat"], o["lng"]), centre[key]) > 40 and not pin_at.get(o["pincode"]):
            # Better the middle of its town than hundreds of kilometres away.
            o["lat"], o["lng"], o["approximate"] = round(centre[key][0], 6), round(centre[key][1], 6), True
            guessed += 1
    print(
        f"outlets placed at their PIN code: {placed}; at the middle of their town: {guessed}; "
        f"filed under the nearest town: {renamed}"
    )
    # A dealer's branches of one kind within 50 m of each other but named after different areas are copies of one
    # branch's coordinates (a Mahim showroom at the Thane showroom's spot). One whose area the post offices and
    # GeoNames both place 10 to 40 km away, and that its address names, moves there; one whose area is otherwise
    # far off is marked approximate. Roads and towns of their own say too little about the spot to count.
    cells = defaultdict(list)
    for o in rows:
        cells[(int(o["lat"] * 1000), int(o["lng"] * 1000))].append(o)
    town_names = {k[0].lower() for k in centre}
    copies = []
    for o in rows:
        cx, cy = int(o["lat"] * 1000), int(o["lng"] * 1000)
        if any(
            t is not o
            and t["type"] == o["type"]
            and t["name"].split(",")[0] == o["name"].split(",")[0]
            and t["area"] != o["area"]
            and km((t["lat"], t["lng"]), (o["lat"], o["lng"])) < 0.05
            for dx in (-1, 0, 1)
            for dy in (-1, 0, 1)
            for t in cells.get((cx + dx, cy + dy), [])
        ):
            copies.append(o)
    named = defaultdict(list)
    if geonames and geonames.exists():
        with gzip.open(geonames, "rt", encoding="utf-8") as f:
            for line in f:
                _id, name, ascii_name, lat, lng, *_ = line.rstrip("\n").split("\t")
                named[re.sub(r"[^a-z]", "", (ascii_name or name).lower())].append((float(lat), float(lng)))
    road = re.compile(r"(?i)\b(?:road|rd|marg|highway|bypass|nh|sh)\b")
    respotted = flagged = 0
    for o in copies:
        key, here = re.sub(r"[^a-z]", "", o["area"].lower()), (o["lat"], o["lng"])
        pts = [q for st, q in offices.get(key, []) if st == o["state"]]
        if o.get("approximate") or road.search(o["area"]) or not pts or any(km(g, here) <= 10 for g in named[key]):
            continue
        q = min(pts, key=lambda q: km(q, here))
        town = o["area"].lower() in town_names
        if km(q, here) <= (25 if town else 10):
            continue
        if (
            not town
            and km(q, here) <= 40
            and key in re.sub(r"[^a-z]", "", o["address"].lower())
            and any(km(g, q) <= 3 for g in named[key])
        ):
            o["lat"], o["lng"] = round(q[0], 6), round(q[1], 6)
            respotted += 1
            o["approximate"] = True
        else:
            # Left for the PIN code checks to place; approximate if they can't.
            o["_copy"] = True
            flagged += 1
    print(f"branches at a sister branch's spot: {respotted} moved to their own area, {flagged} misplaced")
    rows.sort(key=lambda o: (o["state"], o["city"], o["type"], o["channel"], o["name"]))

    cities: dict[tuple[str, str], dict] = {
        key: {"name": key[0], "state": key[1], "lat": p[0], "lng": p[1]} for key, p in centres(rows).items()
    }
    unplaced = 0
    for c in master:
        name, state, p = master_point(c)
        if not name or (name, state) in cities:
            continue
        if p:
            cities[(name, state)] = {"name": name, "state": state, "lat": p[0], "lng": p[1]}
        else:
            unplaced += 1
    print(f"listed towns without outlets that couldn't be placed: {unplaced}")
    city_list = sorted((c for c in cities.values() if c["lat"] is not None), key=lambda c: (c["state"], c["name"]))
    for c in city_list:
        c["showrooms"] = sum(
            1 for o in rows if o["type"] == "showroom" and km((o["lat"], o["lng"]), (c["lat"], c["lng"])) <= 15
        )

    known = {c["name"] for c in city_list}
    aliases = {k: v for k, v in SPOKEN_ALIASES.items() if v in known and k not in {n.lower() for n in known}}
    states = sorted({c["state"] for c in city_list})

    busy = [(c["lat"], c["lng"]) for c in city_list if c["showrooms"] >= 5]
    city_spots = {(round(p[0], 3), round(p[1], 3)) for p in filter(None, map(coords, master))}
    pins, localities, districts = build_places(
        pincode_csv, rows, geonames, busy, {**centres(rows), **towns}, load_boundaries(boundaries), city_spots
    )
    spaced = spaced_city_names(city_list, localities)
    for c in city_list:
        c["name"] = spaced.get((c["name"], c["state"]), c["name"])
    for o in rows:
        o["city"] = spaced.get((o["city"], o["state"]), o["city"])
    for row in localities:
        row[4] = spaced.get((row[4], row[5]), row[4])
    respelled = {old: new for (old, _), new in spaced.items()}
    known = {c["name"] for c in city_list}
    aliases = {k: respelled.get(v, v) for k, v in aliases.items()}
    aliases.update({k: v for k, v in SPOKEN_ALIASES.items() if v in known and k not in {n.lower() for n in known}})
    aliases.update({old.lower(): new for old, new in respelled.items()})
    print(f"city names spaced out: {len(spaced)}")
    for o in rows:
        if o.pop("_copy", False) and not o.get("approximate"):
            o["approximate"] = True
        del o["_areas"], o["_location_area"], o["_town_in_address"]
    names = Counter((o["name"], o["type"]) for o in rows)
    for o in rows:
        if names[(o["name"], o["type"])] > 1:
            streets = [
                p.strip()
                for p in o["address"].split(",")
                if p.strip()
                and not re.search(r"\d", p)
                and 2 <= len(p.split()) <= 4
                and p.strip().lower() not in (o["area"].lower(), o["city"].lower())
            ]
            o["name"] = f"{o['name']}, {streets[0]}" if streets else f"{o['name']} ({o['pincode']})"

    counts = Counter((o["type"], o["channel"]) for o in rows)
    dealers = {
        "_source": (
            f"Maruti Suzuki's public dealer locator (marutisuzuki.com for Arena, nexaexperience.com for Nexa), "
            f"fetched {FETCHED} by scripts/fetch_dealers.py and scripts/fetch_workshops.py, built by "
            "scripts/build_dealers.py. Outlets: "
            + ", ".join(f"{n} {ch} {t}s" for (t, ch), n in sorted(counts.items()))
            + "."
        ),
        "hours": {"showroom": "10 AM to 9 PM, all 7 days", "workshop": "9 AM to 6 PM, Monday to Saturday"},
        "outlets": rows,
        "cities": city_list,
        "city_aliases": aliases,
        "states": states,
        "state_aliases": STATE_ALIASES,
        "regions": {"Delhi NCR": [c for c in NCR if c in known]},
        "region_aliases": REGION_ALIASES,
    }
    (DATA / "dealers.json").write_text(json.dumps(dealers, ensure_ascii=False, separators=(",", ":")) + "\n")
    places = {
        "_source": "India Post All India Pincode Directory (data.gov.in, Government Open Data License - India), "
        "with outlet coordinates from Maruti Suzuki's dealer locator where the two disagree.",
        "pins": pins,
        "districts": districts,
        "localities": localities,
    }
    with gzip.open(DATA / "places.json.gz", "wt", encoding="utf-8") as f:
        json.dump(places, f, ensure_ascii=False, separators=(",", ":"))
    print(dealers["_source"])
    print(f"cities: {len(city_list)}, aliases: {len(aliases)}, states: {len(states)}")


if __name__ == "__main__":
    main(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        Path(sys.argv[3]) if len(sys.argv) > 3 else None,
        Path(sys.argv[4]) if len(sys.argv) > 4 else None,
    )
