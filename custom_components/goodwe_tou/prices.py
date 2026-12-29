"""Read Tibber day-ahead prices from the ``tibber.get_prices`` service.

Tibber's own price entity only exposes the *current* price plus a few statistics;
the full hourly/quarter-hourly list comes from the ``tibber.get_prices`` service,
which answers with a per-home list of ``{start_time, price}`` records for today
and tomorrow. This module turns that response into the ``{time, price}`` shape the
rest of the integration already understands, so the price sensor and the planner
can share one format.

Everything here is pure (no Home Assistant imports) so it is easy to test.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

#: The integration that owns the price service.
TIBBER_DOMAIN = "tibber"
#: The service that returns the full price list for today and tomorrow.
TIBBER_SERVICE = "get_prices"


def tibber_prices(
    response: object, home: str = ""
) -> tuple[list[dict[str, Any]], str | None]:
    """Normalise a ``tibber.get_prices`` response into ``{time, price}`` records.

    The response looks like ``{"prices": {"<home>": [{"start_time": ...,
    "price": ...}, ...]}}``. ``home`` picks one home by its nickname; when it is
    empty (or not present) the first home is used, which is what a single-home
    account needs. Returns ``(records, home_name)``; records are sorted by time
    and unusable entries are skipped rather than raising, because the payload
    comes straight from another integration.
    """
    if not isinstance(response, Mapping):
        return [], None
    homes = response.get("prices", response)
    if not isinstance(homes, Mapping) or not homes:
        return [], None
    if home and home in homes:
        name = home
    else:
        name = next(iter(homes))
    raw = homes.get(name)
    if isinstance(raw, (str, bytes)) or not isinstance(raw, Sequence):
        return [], None

    records: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        moment = item.get("start_time", item.get("time", item.get("start")))
        price = item.get("price", item.get("value"))
        if moment is None or price is None:
            continue
        if isinstance(moment, dt.datetime):
            moment = moment.isoformat()
        if not isinstance(moment, str):
            continue
        try:
            dt.datetime.fromisoformat(moment)
        except ValueError:
            continue
        try:
            price = float(price)
        except (TypeError, ValueError):
            continue
        records.append({"time": moment, "price": price})
    records.sort(key=lambda record: record["time"])
    return records, name


def _decimal(value: object) -> float | None:
    """Parse a Jeroen.nl numeric string (comma decimal separator) or number."""
    if value is None:
        return None
    text = str(value).strip().replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def jeroen_prices(
    rows: object, *, vat_percent: float = 21.0
) -> list[dict[str, Any]]:
    """Normalise Jeroen.nl dynamic-price rows into ``{time, price}`` records.

    Jeroen returns quarter-hour rows with a market price excluding taxes, the
    energy tax, the supplier purchase fee and the VAT amount. The integration
    applies the configured supplier fee itself, so the supplied price is the
    all-in amount excluding the supplier fee: market + energy tax, with VAT.
    The VAT rate is inferred from the API's own amounts when possible.
    """
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
        return []
    result: list[dict[str, Any]] = []
    for item in rows:
        if not isinstance(item, Mapping):
            continue
        raw_time = item.get("datum_utc", item.get("datum_nl"))
        if not isinstance(raw_time, str):
            continue
        try:
            naive = dt.datetime.strptime(raw_time.strip()[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        if item.get("datum_utc") is not None:
            moment = naive.replace(tzinfo=dt.UTC).astimezone()
        else:
            moment = naive.astimezone()
        excl = _decimal(item.get("prijs_excl_belastingen"))
        if excl is None:
            continue
        tax = _decimal(item.get("energiebelasting")) or 0.0
        fee = _decimal(item.get("inkoopvergoeding")) or 0.0
        vat_amount = _decimal(item.get("btw"))
        vat_rate = max(0.0, float(vat_percent)) / 100.0
        base_with_fee = excl + tax + fee
        if vat_amount is not None and base_with_fee > 0:
            vat_rate = max(0.0, vat_amount / base_with_fee)
        price = round((excl + tax) * (1.0 + vat_rate), 6)
        result.append({"time": moment.isoformat(), "price": price})
    result.sort(key=lambda record: dt.datetime.fromisoformat(record["time"]))
    return result


def jeroen_tariff(rows: object) -> tuple[float, float]:
    """Return ``(energy tax per kWh, VAT rate)`` from a Jeroen API response."""
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
        return 0.0, 0.21
    for item in rows:
        if not isinstance(item, Mapping):
            continue
        excl = _decimal(item.get("prijs_excl_belastingen"))
        if excl is None:
            continue
        tax = _decimal(item.get("energiebelasting")) or 0.0
        fee = _decimal(item.get("inkoopvergoeding")) or 0.0
        vat_amount = _decimal(item.get("btw"))
        base = excl + tax + fee
        vat_rate = (
            max(0.0, vat_amount / base)
            if vat_amount is not None and base > 0
            else 0.21
        )
        return max(0.0, tax), vat_rate
    return 0.0, 0.21


def jeroen_forecast_market_prices(
    html: str, *, now: dt.datetime | None = None
) -> list[dict[str, Any]]:
    """Extract raw market prices from Jeroen.nl's public forecast page.

    The page embeds its chart as JSON: ``Prijs staat vast`` for today/tomorrow
    and ``Verwachting`` for the following six days, in euro-cents per kWh
    excluding taxes and supplier fees. Returns ``{time, price}`` records where
    ``price`` is the raw market price in EUR/kWh.
    """
    if not isinstance(html, str) or not html:
        return []
    chart: Mapping[str, Any] | None = None
    for script in re.findall(r"<script[^>]*>(.*?)</script>", html, re.S | re.I):
        text = script.strip()
        if not text.startswith("{") or "Verwachte stroomprijs" not in text:
            continue
        try:
            value = json.loads(text)
        except (TypeError, ValueError):
            continue
        if isinstance(value, Mapping) and value.get("titel") == "Verwachte stroomprijs":
            chart = value
            break
    if chart is None:
        return []

    labels = chart.get("labels")
    series = chart.get("reeksen")
    if not isinstance(labels, (list, tuple)) or not isinstance(series, (list, tuple)):
        return []
    by_name: dict[str, Sequence[Any]] = {}
    for item in series:
        if isinstance(item, Mapping) and isinstance(item.get("naam"), str):
            values = item.get("w")
            if isinstance(values, (list, tuple)):
                by_name[item["naam"]] = values
    fixed = by_name.get("Prijs staat vast") or by_name.get("Vast") or []
    forecast = by_name.get("Verwachting") or []

    local_now = now or dt.datetime.now(dt.UTC).astimezone()
    if local_now.tzinfo is None:
        local_now = local_now.astimezone()
    today = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    first_label = str(labels[0]).strip().lower() if labels else ""
    if first_label.startswith("gister"):
        base_day = today - dt.timedelta(days=1)
    elif first_label.startswith("morgen"):
        base_day = today + dt.timedelta(days=1)
    else:
        base_day = today

    result: list[dict[str, Any]] = []
    count = max(len(labels), len(fixed), len(forecast))
    for index in range(count):
        value = fixed[index] if index < len(fixed) else None
        if value is None and index < len(forecast):
            value = forecast[index]
        if value is None:
            continue
        try:
            raw = float(value) / 100.0
        except (TypeError, ValueError):
            continue
        moment = base_day + dt.timedelta(minutes=15 * index)
        result.append({"time": moment.isoformat(), "price": raw})
    return result


def jeroen_forecast_prices(
    html: str,
    *,
    energiebelasting: float = 0.0,
    vat_rate: float = 0.21,
    now: dt.datetime | None = None,
) -> list[dict[str, Any]]:
    """Extract Jeroen.nl's 6-day forecast as all-in prices excluding supplier fee."""
    records = jeroen_forecast_market_prices(html, now=now)
    return apply_jeroen_tariff(records, energiebelasting, vat_rate)


def apply_jeroen_tariff(
    records: Sequence[Mapping[str, Any]],
    energiebelasting: float,
    vat_rate: float,
) -> list[dict[str, Any]]:
    """Add energy tax and VAT to raw market-price records."""
    tax = max(0.0, float(energiebelasting))
    vat = max(0.0, float(vat_rate))
    out: list[dict[str, Any]] = []
    for record in records:
        if not isinstance(record, Mapping) or not isinstance(record.get("time"), str):
            continue
        try:
            raw = float(record.get("price"))
        except (TypeError, ValueError):
            continue
        out.append(
            {
                "time": record["time"],
                "price": round((raw + tax) * (1.0 + vat), 6),
            }
        )
    return out


def infer_jeroen_tariff(
    market_records: Sequence[Mapping[str, Any]],
    known_records: Sequence[Mapping[str, Any]],
) -> tuple[float, float] | None:
    """Infer Jeroen's energy tax and VAT from overlapping market/all-in slots.

    The public forecast exposes raw market prices while the API exposes the
    all-in price excluding supplier fee. With at least two overlapping slots the
    linear relation ``all_in = (market + tax) * (1 + vat)`` can be solved,
    which keeps the 6-day forecast on the same tax basis as the API prices.
    """
    known: dict[str, float] = {}
    for record in known_records:
        if not isinstance(record, Mapping):
            continue
        moment = record.get("time")
        try:
            known[str(moment)] = float(record.get("price"))
        except (TypeError, ValueError):
            continue
    pairs: list[tuple[float, float]] = []
    for record in market_records:
        if not isinstance(record, Mapping):
            continue
        moment = record.get("time")
        if moment not in known:
            continue
        try:
            market = float(record.get("price"))
        except (TypeError, ValueError):
            continue
        pairs.append((market, known[moment]))
    if len(pairs) < 2:
        return None
    mean_x = sum(x for x, _ in pairs) / len(pairs)
    mean_y = sum(y for _, y in pairs) / len(pairs)
    variance = sum((x - mean_x) ** 2 for x, _ in pairs)
    if variance <= 1e-12:
        return None
    slope = sum((x - mean_x) * (y - mean_y) for x, y in pairs) / variance
    intercept = mean_y - slope * mean_x
    vat = slope - 1.0
    if slope <= 0 or vat < -0.05 or vat > 0.6:
        return None
    tax = intercept / slope if slope > 1e-9 else 0.0
    if tax < -0.05 or tax > 1.0:
        return None
    return max(0.0, tax), max(0.0, vat)


def current_price(
    records: Sequence[Mapping[str, Any]], now: dt.datetime
) -> float | None:
    """The price of the slot covering ``now`` (the latest slot that has started).

    Falls back to the first slot when ``now`` is before every record, so a sensor
    always shows something useful. Returns ``None`` when there is nothing to show.
    """
    if not records:
        return None
    chosen: Any = None
    for record in records:
        moment = record.get("time")
        if not isinstance(moment, str):
            continue
        try:
            moment = dt.datetime.fromisoformat(moment)
        except ValueError:
            continue
        try:
            started = moment <= now
        except TypeError:  # naive vs aware; treat unparsable comparisons as no-match
            started = False
        if started:
            chosen = record.get("price")
        else:
            break
    if chosen is None:
        chosen = records[0].get("price")
    try:
        return float(chosen)
    except (TypeError, ValueError):
        return None
