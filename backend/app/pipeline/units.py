"""Unit parsing and standardization. Original values and units are always kept alongside."""
import re
from dataclasses import dataclass

MASS_KG = {"G": 0.001, "KG": 1.0, "MT": 1000.0, "TON": 1000.0, "TONNE": 1000.0, "LB": 0.45359237, "LBS": 0.45359237}
VOLUME_L = {"ML": 0.001, "L": 1.0, "LITRE": 1.0, "LITER": 1.0, "GALLON": 3.785411784}
COUNT_UNITS = {"UNIT": "unit", "HEAD": "head", "DOZEN": "dozen", "BUNCH": "bunch", "PIECE": "unit", "LOAF": "loaf"}

_RX = re.compile(r"^\s*(?P<qty>\d+(?:\.\d+)?)?\s*(?P<unit>[A-Za-z]+)\s*$")


@dataclass(frozen=True)
class ParsedUnit:
    quantity: float
    base: str  # kg | L | head | unit | ...
    dimension: str  # mass | volume | count | time | rate | unknown
    factor_to_base: float


def parse_unit(raw: str | None) -> ParsedUnit | None:
    if not raw:
        return None
    s = raw.strip().upper()
    if s == "DAY":
        return ParsedUnit(1, "day", "time", 1.0)
    if s in {"USD/LCU", "LCU/USD"}:
        return ParsedUnit(1, s, "rate", 1.0)
    m = _RX.match(s)
    if not m:
        return None
    qty = float(m.group("qty") or 1)
    u = m.group("unit")
    if u in MASS_KG:
        return ParsedUnit(qty, "kg", "mass", MASS_KG[u])
    if u in VOLUME_L:
        return ParsedUnit(qty, "L", "volume", VOLUME_L[u])
    if u in COUNT_UNITS:
        return ParsedUnit(qty, COUNT_UNITS[u], "count", 1.0)
    return None


def standardize_price(price: float, raw_unit: str, currency: str) -> tuple[float | None, str | None, str]:
    """Return (value per base unit, standard unit label, transformation note)."""
    pu = parse_unit(raw_unit)
    if pu is None:
        return None, None, f"unit '{raw_unit}' not recognized; value kept as original only"
    if pu.dimension in {"mass", "volume", "count"}:
        divisor = pu.quantity * pu.factor_to_base
        if divisor <= 0:
            return None, None, "non-positive unit quantity"
        note = (f"{price} {currency} per {raw_unit} / {divisor:g} = per {pu.base}" if divisor != 1
                else f"identity ({raw_unit} == 1 {pu.base})")
        return price / divisor, f"{currency}/{pu.base}", note
    if pu.dimension == "time":
        return price, f"{currency}/day", "identity (per day)"
    return price, raw_unit, "identity (rate as reported)"
