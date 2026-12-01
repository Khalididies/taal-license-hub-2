"""Pricing exactly as written in the client's brief (Screen 2 and Screen 6).

Tiers are chosen by seat count. The client's own sample contracts (an SME with 50 seats and a
Municipal with 100) do not fit these ranges, and the client's later answer describes tiers
differently (small up to 50, medium up to 100, enterprise). Change TIERS here when that is settled.
"""
from datetime import date

PRICE_PER_SEAT_MONTH = 10.0

TIERS = [
    {"key": "franchise", "code": "FRN", "name": "Franchise / Small Business", "min_seats": 1, "max_seats": 5, "setup_fee": 1000.0},
    {"key": "sme", "code": "SME", "name": "SME / Regional Hub", "min_seats": 6, "max_seats": 15, "setup_fee": 1500.0},
    {"key": "municipal", "code": "MUN", "name": "Municipal / Agency", "min_seats": 16, "max_seats": 50, "setup_fee": 10000.0},
    {"key": "enterprise", "code": "ENT", "name": "Enterprise / Corporate", "min_seats": 51, "max_seats": None, "setup_fee": 30000.0},
]

# Prices for these add-ons are not set by the client yet, so they are listed but not charged.
ADDONS = [
    {"key": "whatsapp_sos", "name": "WhatsApp Emergency SOS integration", "price_set": False},
    {"key": "localization", "name": "Multi-lingual clinical localization", "price_set": False},
    {"key": "account_manager", "name": "Dedicated account management", "price_set": False},
]

TERM_DISCOUNTS = {1: 0.0, 2: 0.05, 3: 0.10}


def tier_for(seats: int) -> dict:
    if seats < 1:
        raise ValueError("Seats must be at least 1.")
    for tier in TIERS:
        if seats >= tier["min_seats"] and (tier["max_seats"] is None or seats <= tier["max_seats"]):
            return tier
    return TIERS[-1]


def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # Feb 29
        return d.replace(year=d.year + years, day=28)


def quote(seats: int, term_years: int = 1, addons: list[str] | None = None,
          include_setup: bool = True, vat_rate: float = 0.0) -> dict:
    if term_years not in TERM_DISCOUNTS:
        raise ValueError("Term must be 1, 2 or 3 years.")
    addons = addons or []
    known = {a["key"] for a in ADDONS}
    unknown = [a for a in addons if a not in known]
    if unknown:
        raise ValueError(f"Unknown add-ons: {', '.join(unknown)}")

    tier = tier_for(seats)
    saas_per_year = round(seats * PRICE_PER_SEAT_MONTH * 12, 2)
    setup = tier["setup_fee"] if include_setup else 0.0
    discount = TERM_DISCOUNTS[term_years]
    saas_term = round(saas_per_year * term_years * (1 - discount), 2)
    subtotal = round(saas_term + setup, 2)
    vat = round(subtotal * vat_rate, 2)
    return {
        "tier": tier["key"],
        "tier_name": tier["name"],
        "seats": seats,
        "term_years": term_years,
        "price_per_seat_month": PRICE_PER_SEAT_MONTH,
        "setup_fee": setup,
        "year1_investment": round(saas_per_year + setup, 2),  # SaaS + setup, before any term discount
        "recurring_year2_plus": saas_per_year,
        "term_discount_pct": int(discount * 100),
        "saas_term_total": saas_term,
        "subtotal": subtotal,
        "vat_rate": vat_rate,
        "vat": vat,
        "total_due": round(subtotal + vat, 2),
        "currency": "USD",
        "addons": [
            {"key": a["key"], "name": a["name"], "price_set": a["price_set"]}
            for a in ADDONS if a["key"] in addons
        ],
        "addons_note": "Add-on prices are not set yet and are not included in the total." if addons else None,
    }
