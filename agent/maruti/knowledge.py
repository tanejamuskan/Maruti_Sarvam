from __future__ import annotations

import difflib
import json
import math
import re
from collections import Counter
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


def supported_cities() -> list[str]:
    return sorted({o["city"] for o in _dealers()["outlets"]})


def city_for_pincode(text: str) -> str | None:
    digits = re.sub(r"\D", "", text or "")
    if len(digits) != 6:
        return None
    return _dealers()["pincode_prefixes"].get(digits[:3])


def normalize_city(city: str) -> str | None:
    if not city:
        return None
    if pin_city := city_for_pincode(city):
        return pin_city
    c = city.strip().lower()
    aliases = {k.lower(): v for k, v in _dealers()["city_aliases"].items()}
    if c in aliases:
        return aliases[c]
    cities = {x.lower(): x for x in supported_cities()}
    if c in cities:
        return cities[c]
    close = difflib.get_close_matches(c, list(cities) + list(aliases), n=1, cutoff=0.75)
    if not close:
        return None
    return cities.get(close[0]) or aliases.get(close[0])


def regions() -> dict[str, list[str]]:
    return _dealers()["regions"]


def normalize_region(name: str) -> str | None:
    if not name:
        return None
    c = name.strip().lower()
    for prefix in ("state of ", "the "):
        c = c.removeprefix(prefix)
    for suffix in (" state", " area", " region"):
        c = c.removesuffix(suffix)
    known = {r.lower(): r for r in regions()}
    aliases = {k.lower(): v for k, v in _dealers()["region_aliases"].items()}
    if c in known:
        return known[c]
    if c in aliases:
        return aliases[c]
    close = difflib.get_close_matches(c, list(known) + list(aliases), n=1, cutoff=0.8)
    if not close:
        return None
    return known.get(close[0]) or aliases.get(close[0])


def resolve_location(text: str) -> tuple[str | None, list[str]]:
    """Map a city, state or region to (region name or None, covered cities)."""
    city = normalize_city(text)
    if city:
        return None, [city]
    region = normalize_region(text)
    if region:
        return region, list(regions()[region])
    return None, []


_GENERIC_PLACE_WORDS = {"maruti", "suzuki", "arena", "nexa", "service", "road", "main", "new", "west", "east", "near"}


@lru_cache(maxsize=1)
def _place_noise() -> frozenset[str]:
    """Words that say nothing about where in a city an outlet is: city, state and brand names. An alias that is also
    an outlet's area (Thane) still counts as a place."""
    outlet_words = {w for o in _dealers()["outlets"] for w in re.findall(r"\w+", o["address"].lower())}
    names = set(supported_cities()) | set(regions())
    aliases = {w for a in _dealers()["city_aliases"] for w in re.findall(r"\w+", a.lower())} - outlet_words
    return frozenset(_GENERIC_PLACE_WORDS | aliases | {w for n in names for w in re.findall(r"\w+", n.lower())})


def proximity_score(outlet: dict[str, Any], near: str | None) -> float:
    """1.0 when the caller's area or PIN code is the outlet's own, 0.8 for a fuzzy area match, else 0."""
    if not near or not near.strip():
        return 0.0
    digits = re.sub(r"\D", "", near)
    if len(digits) == 6:
        return 1.0 if outlet.get("pincode") == digits else 0.0
    noise = _place_noise()
    words = [w for w in re.findall(r"\w+", near.lower()) if len(w) > 2 and w not in noise]
    tokens = [t for t in re.findall(r"\w+", f"{outlet['name']} {outlet['address']}".lower()) if t not in noise]
    best = 0.0
    for w in words:
        if w in tokens:
            best = 1.0
        elif difflib.get_close_matches(w, tokens, n=1, cutoff=0.8):
            best = max(best, 0.8)
    return best


def rank_by_proximity(outlets: list[dict[str, Any]], near: str | None) -> list[dict[str, Any]]:
    """Closest first: by PIN code distance for a PIN code, else by how well the area name matches the address."""
    if not near or not near.strip():
        return outlets
    digits = re.sub(r"\D", "", near)
    if len(digits) == 6:
        return sorted(outlets, key=lambda o: abs(int(o.get("pincode", "0")) - int(digits)))
    return sorted(outlets, key=lambda o: proximity_score(o, near), reverse=True)


def recommend_models(
    budget_lakh: float | None = None,
    fuel: str | None = None,
    seats: int | None = None,
    limit: int = 3,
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
        picks.append(m)
    picks.sort(key=lambda m: (m["price_lakh"][0], m["price_lakh"][1]), reverse=True)
    return picks[:limit]


def outlet_hours(outlet_type: str) -> str:
    return _dealers()["hours"][outlet_type]


def find_outlets(city: str, outlet_type: str, channel: str | None = None) -> list[dict[str, Any]]:
    norm_city = normalize_city(city)
    if not norm_city:
        return []
    outlets = [o for o in _dealers()["outlets"] if o["city"] == norm_city and o["type"] == outlet_type]
    if channel:
        outlets = [o for o in outlets if o["channel"].lower() == channel.lower()]
    return outlets


def get_outlet(outlet_id: str) -> dict[str, Any] | None:
    oid = outlet_id.strip().upper()
    return next((o for o in _dealers()["outlets"] if o["id"] == oid), None)


def stt_keyterms() -> list[str]:
    """Brand vocabulary to bias speech recognition toward (Sarvam accepts ~50 short terms)."""
    terms = ["Maruti Suzuki", "Nexa", "Arena", "True Value", "CNG"]
    terms += [m["name"] for m in catalog()]
    return terms[:50]
