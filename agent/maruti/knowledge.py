from __future__ import annotations

import difflib
import gzip
import hashlib
import json
import math
import os
import re
import sqlite3
import tempfile
import threading
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).parent / "data"

_STOPWORDS = {
    "a",
    "an",
    "the",
    "is",
    "are",
    "am",
    "i",
    "my",
    "me",
    "we",
    "you",
    "your",
    "it",
    "its",
    "of",
    "to",
    "in",
    "on",
    "for",
    "and",
    "or",
    "do",
    "does",
    "did",
    "can",
    "could",
    "should",
    "would",
    "what",
    "how",
    "when",
    "which",
    "who",
    "why",
    "there",
    "this",
    "that",
    "with",
    "be",
    "get",
    "have",
    "has",
    "please",
    "tell",
    "about",
    "much",
    "many",
    "will",
    "if",
    "at",
    "from",
    "any",
    "car",
    "maruti",
    "suzuki",
}


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[\w]+", text.lower())
    return [t for t in tokens if t not in _STOPWORDS and len(t) > 1]


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.4, b: float = 0.75) -> None:
        self.docs = docs
        self.k1 = k1
        self.b = b
        self.avgdl = sum(len(d) for d in docs) / max(len(docs), 1)
        df: Counter[str] = Counter()
        for d in docs:
            df.update(set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tfs = [Counter(d) for d in docs]

    def score(self, query: list[str]) -> list[float]:
        scores = []
        for tf, doc in zip(self.tfs, self.docs, strict=True):
            s = 0.0
            for q in query:
                if q not in tf:
                    continue
                f = tf[q]
                s += self.idf[q] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(doc) / self.avgdl))
            scores.append(s)
        return scores


@dataclass
class SearchHit:
    score: float
    item: dict[str, Any]


class _Index:
    def __init__(self, items: list[dict[str, Any]], fields: list[str], boost_fields: list[str]) -> None:
        self.items = items
        docs = []
        for it in items:
            parts: list[str] = []
            for f in fields:
                v = it.get(f, "")
                parts.append(" ".join(v) if isinstance(v, list) else str(v))
            for f in boost_fields:
                v = it.get(f, "")
                parts.extend([" ".join(v) if isinstance(v, list) else str(v)] * 2)
            docs.append(_tokenize(" ".join(parts)))
        self.bm25 = BM25(docs)

    def search(self, query: str, k: int = 3, min_score: float = 1.0) -> list[SearchHit]:
        scores = self.bm25.score(_tokenize(query))
        ranked = sorted(zip(scores, self.items, strict=True), key=lambda x: x[0], reverse=True)
        return [SearchHit(s, it) for s, it in ranked[:k] if s >= min_score]


def _load(name: str) -> dict[str, Any]:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def faq_index() -> _Index:
    return _Index(_load("faq.json")["faqs"], ["question", "answer", "category"], ["keywords", "question"])


@lru_cache(maxsize=1)
@lru_cache(maxsize=8)
def safety_line(guide_id: str) -> str:
    """A troubleshooting guide's say_first line."""
    return next(g["say_first"] for g in _load("troubleshooting.json")["guides"] if g["id"] == guide_id)


def troubleshooting_index() -> _Index:
    return _Index(_load("troubleshooting.json")["guides"], ["title", "steps"], ["symptoms", "title"])


@lru_cache(maxsize=1)
def catalog() -> list[dict[str, Any]]:
    return _load("catalog.json")["models"]


@lru_cache(maxsize=1)
def _dealers() -> dict[str, Any]:
    return _load("dealers.json")


def search_faq(query: str, k: int = 3) -> list[SearchHit]:
    return faq_index().search(query, k=k)


def search_troubleshooting(query: str, k: int = 2) -> list[SearchHit]:
    return troubleshooting_index().search(query, k=k)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def find_model(name: str) -> dict[str, Any] | None:
    """Fuzzy-match a spoken model name ("brezza", "grand vitara", "wagon r") to the catalog."""
    if not name:
        return None
    target = _norm(name.replace("maruti", "").replace("suzuki", ""))
    by_norm = {_norm(m["name"]): m for m in catalog()}
    if target in by_norm:
        return by_norm[target]
    for key, m in by_norm.items():
        if key and (key in target or target in key) and min(len(key), len(target)) >= 4:
            return m
    close = difflib.get_close_matches(target, list(by_norm), n=1, cutoff=0.72)
    return by_norm[close[0]] if close else None


def mileage_figure(model: dict[str, Any], fuel: str | None = None) -> float | None:
    """The top mileage the catalogue gives: km per kg for CNG, else km per litre; None for an electric car."""
    unit = "kg" if "cng" in _norm(fuel or "") else "litre"
    m = re.search(rf"(\d+(?:\.\d+)?) km per {unit}", model["mileage"])
    return float(m.group(1)) if m else None


def recommend_models(
    budget_lakh: float | None = None,
    fuel: str | None = None,
    seats: int | None = None,
    limit: int = 3,
    min_mileage: float | None = None,
) -> list[dict[str, Any]]:
    """Models that fit a buyer's needs, best fit first.

    A model fits the budget when most of its price range is within it. Cars with far more seats than needed are left
    out, and the roomiest car that still fits the budget is ranked first.
    """
    fuel_key = _norm(fuel or "")
    picks = []
    for m in catalog():
        lo, hi = m["price_lakh"]
        if budget_lakh and (lo + hi) / 2 > budget_lakh:
            continue
        if fuel_key and not any(fuel_key in _norm(f) or _norm(f) in fuel_key for f in m["fuels"]):
            continue
        if seats and not (seats <= m["seats"] <= seats + 1):
            continue
        if min_mileage and (mileage_figure(m, fuel) or 0) < min_mileage:
            continue
        picks.append(m)
    picks.sort(key=lambda m: (m["price_lakh"][0], m["price_lakh"][1]), reverse=True)
    return picks[:limit]


# Outlets and places. dealers.json holds every Arena and Nexa showroom and workshop from Maruti Suzuki's dealer
# locator; places.json.gz says where each PIN code and post-office locality is. Both are built by
# scripts/build_dealers.py.

NCR = "Delhi NCR"
WHOLE_COUNTRY = {"india", "bharat", "hindustan", "all india", "anywhere in india", "भारत"}
_DIRECTIONS = re.compile(r"\s+(east|west|north|south|e|w)$")
_LANDMARK_WORDS = re.compile(r"\s+(railway station|metro station|station|bus stand|bus stop|metro|junction)$")
# Short forms callers use for well-known areas.
_AREA_ALIASES = {
    "t nagar": "thyagaraya nagar",
    "cp": "connaught place",
    "omr": "old mahabalipuram road",
    "ecr": "east coast road",
    "bkc": "bandra kurla complex",
}
# Abbreviations callers use inside area names.
# Roads too long to stand for one place.
_TOO_LONG = re.compile(r"(?:outer |inner )?ring road|orr")
_EXPANSIONS = {"mg": "mahatma gandhi", "sg": "sarkhej gandhinagar", "cg": "chimanlal girdharlal"}
# Words that end many locality names and are also the names of small towns ("T Nagar", "Model Town").
_PLACE_SUFFIXES = {"nagar", "road", "colony", "town", "city", "layout", "extension", "puram", "pur", "gaon", "bagh"}
# Union territories whose metro areas spill into neighbouring states, both ways (Gurugram callers mean Delhi's
# airport).
_NEIGHBOURS = {
    "Delhi": {"Haryana", "Uttar Pradesh"},
    "Chandigarh": {"Punjab", "Haryana"},
    "Puducherry": {"Tamil Nadu"},
    "Haryana": {"Delhi", "Chandigarh"},
    "Uttar Pradesh": {"Delhi"},
    "Punjab": {"Chandigarh"},
    "Tamil Nadu": {"Puducherry"},
}


def build_places_db(path: Path | None = None) -> Path:
    """Copy places.json.gz into a read-only SQLite file. Every agent process then shares it through the OS page
    cache instead of holding its own copy of 240,000 localities. Rebuilt when places.json.gz changes."""
    source = DATA_DIR / "places.json.gz"
    # The version changes whenever _key() does, since the file stores keys made by it.
    signature = f"2-{hashlib.sha1(source.read_bytes()).hexdigest()}"
    path = path or DATA_DIR / "places.db"
    if path.exists():
        try:
            with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
                if db.execute("SELECT v FROM meta WHERE k = 'source'").fetchone() == (signature,):
                    return path
        except sqlite3.Error:
            pass
    if not os.access(path.parent, os.W_OK):
        path = Path(tempfile.gettempdir()) / "maruti-places.db"
        if path.exists():
            return build_places_db(path)
    with gzip.open(source, "rt", encoding="utf-8") as f:
        data = json.load(f)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.unlink(missing_ok=True)
    with closing(sqlite3.connect(tmp)) as db:
        db.executescript(
            """
            CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT);
            CREATE TABLE pins (pin TEXT PRIMARY KEY, lat REAL, lng REAL, district TEXT, state TEXT) WITHOUT ROWID;
            CREATE TABLE localities (key TEXT, name TEXT, lat REAL, lng REAL, district TEXT, state TEXT);
            """
        )
        db.executemany("INSERT INTO pins VALUES (?, ?, ?, ?, ?)", ((pin, *v) for pin, v in data["pins"].items()))
        db.executemany(
            "INSERT INTO localities VALUES (?, ?, ?, ?, ?, ?)",
            (
                (_key(name), name, lat, lng, district, state)
                for name, lat, lng, _pin, district, state in data["localities"]
            ),
        )
        db.execute("CREATE INDEX localities_key ON localities (key)")
        db.execute("INSERT INTO meta VALUES ('source', ?)", (signature,))
        db.commit()
    os.replace(tmp, path)
    return path


_thread = threading.local()
_build_lock = threading.Lock()


@lru_cache(maxsize=1)
def _places_db_path() -> Path:
    with _build_lock:
        return build_places_db()


def _places_db() -> sqlite3.Connection:
    """A read-only connection for this thread: tool calls run in parallel threads, and one SQLite connection
    can't serve two of them at once."""
    db = getattr(_thread, "db", None)
    if db is None:
        db = _thread.db = sqlite3.connect(f"file:{_places_db_path()}?mode=ro", uri=True)
    return db


def _localities(key: str) -> list[tuple[str, float, float, str, str]]:
    """(name, lat, lng, district, state) of every locality with this name key."""
    return (
        _places_db().execute("SELECT name, lat, lng, district, state FROM localities WHERE key = ?", (key,)).fetchall()
    )


def _localities_containing(key: str) -> list[tuple[str, float, float, str, str]]:
    """Localities whose name contains this one as whole words ("Gurgaon South City 1" for "south city")."""
    pattern = re.sub(r"[^a-z0-9 ]", "", key)
    query = "SELECT key, name, lat, lng, district, state FROM localities WHERE key LIKE ?"
    word = re.compile(rf"\b{re.escape(pattern)}\b")
    return [r[1:] for r in _places_db().execute(query, (f"%{pattern}%",)) if word.search(r[0])]


def _is_locality(key: str) -> bool:
    return _places_db().execute("SELECT 1 FROM localities WHERE key = ? LIMIT 1", (key,)).fetchone() is not None


@lru_cache(maxsize=256)
def _locality_keys(prefix: str) -> list[str]:
    end = prefix[:-1] + chr(ord(prefix[-1]) + 1)
    query = "SELECT DISTINCT key FROM localities WHERE key >= ? AND key < ?"
    return [k for (k,) in _places_db().execute(query, (prefix, end))]


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


_ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5"}


def _key(text: str) -> str:
    s = (text or "").lower().replace("&", " and ")
    s = re.sub(r"[.,;:!?()\[\]{}'\"/\\|_-]+", " ", s)
    s = re.sub(r"(?<=[a-z])(?=\d)", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    # "Sec62", "Sec 62" and "Sector 62" are the same place, as are "Phase II" and "Phase 2".
    s = re.sub(r"\bsec\b", "sector", s)
    s = re.sub(r"\b(phase|sector|block|stage|city|part) (iii|ii|iv|i|v)\b", lambda m: f"{m[1]} {_ROMAN[m[2]]}", s)
    # "s g highway" and "sg highway", "m g road" and "mg road" are the same place.
    return re.sub(r"\b([a-z]) (?=[a-z]\b)", r"\1", s)


def is_whole_country(text: str) -> bool:
    return _key(text) in WHOLE_COUNTRY


@dataclass(frozen=True)
class Place:
    """A point to measure outlet distances from, and how to say it back to the caller."""

    name: str
    lat: float
    lng: float
    kind: str  # "pin", "area" or "city"
    city: str = ""
    state: str = ""
    approximate: bool = False

    @property
    def point(self) -> tuple[float, float]:
        return (self.lat, self.lng)


@dataclass
class Located:
    place: Place | None = None
    state: str | None = None
    options: list[Place] | None = None
    unplaced: str | None = None
    also: Place | None = None


def outlets() -> list[dict[str, Any]]:
    return _dealers()["outlets"]


def warm_up() -> None:
    """Load the outlet indexes and open the places file, so the first location a caller gives is answered at once."""
    _outlets_by_id()
    _city_index()
    _state_index()
    _is_locality("koramangala")


@lru_cache(maxsize=1)
def _outlets_by_id() -> dict[str, dict[str, Any]]:
    return {o["id"]: o for o in outlets()}


def get_outlet(outlet_id: str) -> dict[str, Any] | None:
    return _outlets_by_id().get((outlet_id or "").strip().upper())


def outlet_hours(outlet: dict[str, Any] | str) -> str:
    """A showroom's own opening hours from the locator, else the network's usual hours for the outlet type. The
    locator gives most workshops a placeholder, so workshops always get the usual hours."""
    if isinstance(outlet, str):
        return _dealers()["hours"][outlet]
    if outlet["type"] == "showroom" and outlet.get("hours"):
        return f"{outlet['hours']}, all 7 days"
    return _dealers()["hours"][outlet["type"]]


def states() -> list[str]:
    return _dealers()["states"]


@lru_cache(maxsize=1)
def _city_index() -> dict[str, list[dict[str, Any]]]:
    index: dict[str, list[dict[str, Any]]] = {}
    for c in _dealers()["cities"]:
        index.setdefault(_key(c["name"]), []).append(c)
    for alias, name in _dealers()["city_aliases"].items():
        index.setdefault(_key(alias), []).extend(c for c in _dealers()["cities"] if c["name"] == name)
    # The locator writes many towns as one word ("Tarntaran"); callers say them as two.
    for key, entries in list(index.items()):
        index.setdefault(key.replace(" ", ""), entries)
    for entries in index.values():
        entries.sort(key=lambda c: -c["showrooms"])
    return index


@lru_cache(maxsize=1)
def _state_index() -> dict[str, str]:
    index = {_key(s): s for s in states()}
    index.update({_key(a): s for a, s in _dealers()["state_aliases"].items()})
    index.update({_key(a): r for a, r in _dealers()["region_aliases"].items()})
    index[_key(NCR)] = NCR
    return index


def city_place(c: dict[str, Any]) -> Place:
    return Place(c["name"], c["lat"], c["lng"], "city", c["name"], c["state"], approximate=True)


def pin_place(pin: str) -> Place | None:
    """Where a PIN code is. An unknown code falls back to a neighbouring one, then to its sorting district."""
    db = _places_db()
    query = "SELECT lat, lng, district, state FROM pins WHERE pin = ?"
    if row := db.execute(query, (pin,)).fetchone():
        return Place(f"PIN code {pin}", *row[:2], "pin", *row[2:])
    for step in (1, -1, 2, -2, 3, -3):
        near = f"{int(pin) + step:06d}"
        if near[:3] == pin[:3] and (row := db.execute(query, (near,)).fetchone()):
            return Place(f"PIN code {pin}", *row[:2], "pin", *row[2:], approximate=True)
    same = db.execute(
        "SELECT lat, lng, district, state FROM pins WHERE pin BETWEEN ? AND ?", (f"{pin[:3]}000", f"{pin[:3]}999")
    ).fetchall()
    if not same:
        return None
    lat = sorted(v[0] for v in same)[len(same) // 2]
    lng = sorted(v[1] for v in same)[len(same) // 2]
    district = Counter(v[2] for v in same).most_common(1)[0][0]
    return Place(f"PIN code {pin}", lat, lng, "pin", district, same[0][3], approximate=True)


def _pin_in(text: str) -> str | None:
    digits = re.sub(r"(?<=\d)[\s-]+(?=\d)", "", text or "")
    m = re.search(r"(?<!\d)([1-8]\d{5})(?!\d)", digits)
    return m.group(1) if m else None


def _match_city(text: str) -> list[dict[str, Any]]:
    key = _key(text)
    for prefix in ("city of ", "the "):
        key = key.removeprefix(prefix)
    key = key.removesuffix(" city")
    if not key:
        return []
    index = _city_index()
    if key in index or key.replace(" ", "") in index:
        return index.get(key) or index[key.replace(" ", "")]
    # A neighbourhood's exact name ("Kharadi") beats a town that merely looks like it ("Khardi").
    if len(key) >= 5 and not _is_locality(key):
        close = difflib.get_close_matches(key, list(index), n=1, cutoff=0.88 if len(key) >= 7 else 0.92)
        if close:
            return index[close[0]]
    return []


def _match_state(text: str) -> str | None:
    key = _key(text)
    for prefix in ("state of ", "the "):
        key = key.removeprefix(prefix)
    for suffix in (" state", " region", " area"):
        key = key.removesuffix(suffix)
    index = _state_index()
    if key in index:
        return index[key]
    if len(key) >= 5:
        close = difflib.get_close_matches(key, list(index), n=1, cutoff=0.86)
        if close:
            return index[close[0]]
    return None


def _match_area(text: str, city: dict[str, Any] | None, state: str | None) -> list[Place]:
    """Localities with this name: within 40 km of the city (nearest first) when one is given, and one per town."""
    key = _LANDMARK_WORDS.sub("", re.sub(r"^(?:(?:near|opp|opposite|behind|beside|in|at|the)\s+)+", "", _key(text)))
    key = _AREA_ALIASES.get(key, key)
    if len(key) < 2 or _TOO_LONG.fullmatch(key):
        return []
    around = (city["lat"], city["lng"]) if city else None
    states_ok = ({city["state"]} | _NEIGHBOURS.get(city["state"], set())) if city else ({state} if state else None)

    def keep(rows: list[tuple[Any, ...]]) -> list[tuple[Any, ...]]:
        rows = [r for r in rows if states_ok is None or r[4] in states_ok]
        if around:
            rows = sorted((r for r in rows if km((r[1], r[2]), around) <= 40), key=lambda r: km((r[1], r[2]), around))
        return rows

    keys = [key, _DIRECTIONS.sub("", key), " ".join(_EXPANSIONS.get(w, w) for w in key.split())]
    if city:
        # Many localities carry their city's name: "Gurgaon Sector 17", "Sector 18 Chandigarh".
        names = {_key(city["name"])} | {_key(a) for a, n in _dealers()["city_aliases"].items() if n == city["name"]}
        keys += [k for n in names if n not in key for k in (f"{n} {key}", f"{key} {n}")]
    rows = keep([r for k in dict.fromkeys(keys) for r in _localities(k)])
    # A sector number belongs to its own locality: Noida's Sector 15 is not Rohini Sector 15.
    if not rows and (city or state) and len(key) >= 5 and not re.search(r"\d", key):
        # "Airport" means Kempegowda International Airport rather than Old Airport Road.
        rows = sorted(keep(_localities_containing(key)), key=lambda r: not _key(r[0]).endswith(key))
    # Numbers must match exactly: Sector 70 is not Sector 7.
    if not rows and len(key) >= 5 and not re.search(r"\d", key):
        close = difflib.get_close_matches(key, _locality_keys(key[:2]), n=5, cutoff=0.84 if len(key) >= 7 else 0.9)
        rows = keep([r for name in close for r in _localities(name)])
    if not rows and (rest := re.sub(r"\bsector \d+\b", "", key).strip()) != key and len(rest) >= 4:
        # Dwarka Sector 10 is somewhere in Dwarka.
        return _match_area(rest, city, state)
    places: list[Place] = []
    for name, lat, lng, district, st in rows:
        if any(km((lat, lng), p.point) < 15 for p in places):
            continue
        town = city["name"] if city else _nearest_city((lat, lng), st) or district
        places.append(Place(f"{_area_name(name, town)}, {town}", lat, lng, "area", town, st))
    return places


_NUMBERED = {"sec": "Sector", "pha": "Phase", "blo": "Block"}


def _area_name(name: str, town: str) -> str:
    """How to say a locality beside its town: "Sec62 Noida" is "Sector 62", "Gurgaon Sector 29" is "Sector 29"."""
    said = re.sub(
        r"\b(sec(?:tor)?|phase|block)[\s.-]*(\d+)",
        lambda m: f"{_NUMBERED[m.group(1)[:3].lower()]} {m.group(2)}",
        name,
        flags=re.I,
    )
    for n in sorted({town} | {a for a, c in _dealers()["city_aliases"].items() if c == town}, key=len, reverse=True):
        trimmed = re.sub(rf"^{re.escape(n)}\s+|\s+{re.escape(n)}$", "", said, flags=re.I)
        if trimmed != said and re.match(r"(?:Sector|Phase|Block)\b", trimmed, re.I):
            return trimmed
    return said


def _nearest_city(p: tuple[float, float], state: str) -> str | None:
    """The town a caller would name for a locality: the one with the most outlets of its own within 25 km
    (Whitefield is in Bengaluru, not in the village next to it)."""
    own = _outlets_per_city()
    near = [
        (own[(c["name"], state)], -d, c["name"])
        for c in _dealers()["cities"]
        if c["state"] == state and own[(c["name"], state)] and (d := km(p, (c["lat"], c["lng"]))) <= 25
    ]
    return max(near)[2] if near else None


@lru_cache(maxsize=1)
def _outlets_per_city() -> Counter:
    return Counter((o["city"], o["state"]) for o in _dealers()["outlets"])


def _showrooms_near(p: tuple[float, float], radius_km: float = 15) -> int:
    return sum(1 for o in outlets() if o["type"] == "showroom" and km((o["lat"], o["lng"]), p) <= radius_km)


def _parts(text: str) -> list[str]:
    return [p.strip() for p in re.split(r",|/|;|\s+-\s+|\bin\b|\bnear\b", text or "", flags=re.I) if p.strip()]


def locate(location: str, near: str | None = None) -> Located:
    """Read where a caller is (city, state, area, landmark or PIN code, in any combination) as a point."""
    for text in (near, location):
        if pin := _pin_in(text or ""):
            if p := pin_place(pin):
                return Located(place=p)

    cities: list[dict[str, Any]] = []
    near_cities: list[dict[str, Any]] = []
    state: str | None = None
    near_areas: list[str] = []
    areas: list[str] = []
    for text, is_near in ((location, False), (near, True)):
        for part in _parts(text or ""):
            if found := _match_city(part):
                (near_cities if is_near else cities).extend(found[:1] if is_near else found)
                continue
            if st := _match_state(part):
                state = state or st
                continue
            words = part.split()
            if _is_locality(_key(part)):
                words = words[:1]
            for i in range(1, len(words)):
                head, tail = " ".join(words[:i]), " ".join(words[i:])
                if _key(tail) in _PLACE_SUFFIXES:
                    continue
                if found := _match_city(tail):
                    cities.extend(found)
                elif st := _match_state(tail):
                    state = state or st
                else:
                    continue
                (near_areas if is_near else areas).append(head)
                break
            else:
                (near_areas if is_near else areas).append(part)

    if state and state != NCR:
        cities = [c for c in cities if c["state"] == state] or cities
    if state == NCR and not cities and (near_areas or areas):
        cities = [c for c in _dealers()["cities"] if c["name"] == "Delhi"]
    city = cities[0] if cities else None
    region_state = state if state and state != NCR else None

    # A town given as the caller's area: the same town under another name (Bombay for Mumbai) adds nothing, a
    # neighbouring one (Thane for Mumbai) is where to measure from, and a distant one (works in Gurgaon, lives in
    # Noida) is a second place to offer.
    for other in near_cities:
        if city is None:
            cities, city = [other], other
        elif other["name"] != city["name"] and not near_areas:
            apart = km((other["lat"], other["lng"]), (city["lat"], city["lng"]))
            return Located(place=city_place(other), also=city_place(city) if apart > 25 else None)

    unplaced = None
    for area in near_areas + areas:
        if city and _key(area) == _key(city["name"]):
            continue
        hits = _match_area(area, city, region_state)
        if not hits:
            other = _match_city(area)
            if other and (city is None or km((other[0]["lat"], other[0]["lng"]), (city["lat"], city["lng"])) <= 60):
                return Located(place=city_place(other[0]))
            unplaced = unplaced or area
            continue
        if city or len(hits) == 1:
            return Located(place=hits[0])
        # The Andheri people mean is the one with showrooms around it, not a village of the same name.
        busy = sorted(hits, key=lambda p: -_showrooms_near(p.point, 6))
        if _showrooms_near(busy[0].point, 6) >= 3 * max(1, _showrooms_near(busy[1].point, 6)):
            return Located(place=busy[0])
        return Located(options=busy[:4])

    if city:
        rivals = [c for c in cities[1:] if c["name"] != city["name"] and 3 * c["showrooms"] >= city["showrooms"]]
        if rivals and not state:
            return Located(options=[city_place(c) for c in [city, *rivals][:4]], unplaced=unplaced)
        return Located(place=city_place(city), unplaced=unplaced)
    if state:
        return Located(state=state, unplaced=unplaced)
    return Located(unplaced=unplaced or (location or "").strip())


@lru_cache(maxsize=1)
def _showrooms_by_city() -> Counter:
    return Counter((o["city"], o["state"]) for o in outlets() if o["type"] == "showroom")


def towns_with(state: str, outlet_type: str, channel: str | None = None) -> int:
    """How many towns in a state or region have an outlet of this type (and channel, for showrooms)."""
    region = _dealers()["regions"].get(state)
    return len(
        {
            o["city"]
            for o in outlets()
            if o["type"] == outlet_type
            and (channel is None or outlet_type == "workshop" or o["channel"] == channel)
            and (o["city"] in region if region else o["state"] == state)
        }
    )


def top_cities(state: str, limit: int = 6) -> list[str]:
    """A state's main towns for outlets (most showrooms of their own, suburbs of a listed city left out), or the
    cities of a region such as Delhi NCR."""
    if state in _dealers()["regions"]:
        names = list(_dealers()["regions"][state])
        # "New Delhi" is Delhi to a caller.
        return [n for n in names if not any(o != n and re.search(rf"\b{re.escape(o)}\b", n) for o in names)]
    own = _showrooms_by_city()
    ranked = sorted(
        (c for c in _dealers()["cities"] if c["state"] == state and own[(c["name"], c["state"])]),
        key=lambda c: (-own[(c["name"], c["state"])], -c["showrooms"]),
    )
    picked: list[dict[str, Any]] = []
    for c in ranked:
        if all(km((c["lat"], c["lng"]), (p["lat"], p["lng"])) >= 25 for p in picked):
            picked.append(c)
        if len(picked) == limit:
            break
    return [c["name"] for c in picked]


def nearest_outlets(
    p: Place, outlet_type: str, channel: str | None = None, limit: int = 3
) -> list[tuple[dict[str, Any], float]]:
    found = [
        (o, km((o["lat"], o["lng"]), p.point))
        for o in outlets()
        if o["type"] == outlet_type and (channel is None or o["channel"] == channel)
    ]
    # An outlet placed at its town's centre (its own spot unknown) ranks behind one measured nearly as close.
    found.sort(key=lambda x: x[1] + (3 if x[0].get("approximate") else 0))
    return found[:limit]


def coverage() -> dict[str, int]:
    counts = Counter(o["type"] for o in outlets())
    return {"showrooms": counts["showroom"], "workshops": counts["workshop"], "cities": len(_dealers()["cities"])}


def stt_keyterms() -> list[str]:
    """Brand vocabulary to bias speech recognition toward (Sarvam accepts ~50 short terms)."""
    terms = ["Maruti Suzuki", "Nexa", "Arena", "True Value", "CNG"]
    terms += [m["name"] for m in catalog()]
    return terms[:50]
