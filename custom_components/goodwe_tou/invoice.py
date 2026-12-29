"""Monthly invoice calculation from P1 quarter-hour CSV (Tibber-style)."""
from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path
from typing import Any

CSV_NAMES = {
    "nl": "verbruiksgegevens.csv",
    "en": "consumption_data.csv",
}
FALLBACK_NAMES = ("verbruiksgegevens.csv", "consumption_data.csv")


def csv_name(language: str, when: dt.datetime | None = None) -> str:
    base = CSV_NAMES.get(language, CSV_NAMES["nl"]).removesuffix(".csv")
    if when is None:
        return f"{base}.csv"
    return f"{base}_{when.strftime('%Y-%m')}.csv"


def _supplier_dir(www_dir: Path, supplier: str | None) -> Path:
    name = "".join(c for c in (supplier or "").strip() if c.isalnum() or c in ("-","_"," ")).strip() or "supplier"
    return www_dir / name


CSV_FIELDS = [
    "tijd","consumptie[kWh]","production[kWh]","Prod Tarif 1[kWh]","Prod Tarif 2 [kWh]",
    "Cons Tarif 1 [kWh]","Cons Tarif 2[kWh]","gasverbruik [m3]","temp[deg]","graad dag[deg]",
    "kwh-kwartierprijs (entso)","kwh prijs Tibber",
]
CSV_FIELD_HELP = {
    "tijd": "Timestamp of the quarter-hour slot (local time, YYYY.MM.DD-HH:MM:SS).",
    "consumptie[kWh]": "Grid import in this quarter-hour (kWh).",
    "production[kWh]": "Grid export/production in this quarter-hour (kWh).",
    "Prod Tarif 1[kWh]": "Cumulative P1 export meter tariff 1 (kWh).",
    "Prod Tarif 2 [kWh]": "Cumulative P1 export meter tariff 2 (kWh).",
    "Cons Tarif 1 [kWh]": "Cumulative P1 import meter tariff 1 (kWh).",
    "Cons Tarif 2[kWh]": "Cumulative P1 import meter tariff 2 (kWh).",
    "gasverbruik [m3]": "Gas usage (m3), if available.",
    "temp[deg]": "Outside temperature (deg C), if available.",
    "graad dag[deg]": "Degree day value, if available.",
    "kwh-kwartierprijs (entso)": "Quarter-hour market price (EUR/kWh, ENTSO-e).",
    "kwh prijs Tibber": "All-in Tibber price for this quarter-hour (EUR/kWh, incl. VAT/fees as supplied).",
}

def _csv_header_block() -> str:
    lines = [
        "# GoodWe TOU energy CSV export (monthly).",
        "# One row per quarter-hour. New file per month: verbruiksgegevens_YYYY-MM.csv in /config/goodwe_tou/.",
        "# Fields:",
    ]
    for k in CSV_FIELDS:
        lines.append(f"# - {k}: {CSV_FIELD_HELP.get(k,'')}")
    lines.append("# Columns (semicolon-separated):")
    return "\n".join(lines) + "\n"


def append_csv_row(www_dir: Path, language: str, row: dict[str, Any], when: dt.datetime, supplier: str | None = None) -> Path:
    base_dir = _supplier_dir(www_dir, supplier) if supplier else www_dir
    path = base_dir / csv_name(language, when)
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    with path.open("a", encoding="utf-8", newline="") as fh:
        if not exists:
            fh.write(_csv_header_block())
            writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS, delimiter=";")
            writer.writeheader()
        else:
            writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS, delimiter=";")
        writer.writerow({k: row.get(k, "") for k in CSV_FIELDS})
    return path


def energy_csv_path(csv_dir: Path, when: dt.datetime) -> Path:
    """Monthly integration-owned consumption CSV path."""
    return Path(csv_dir) / f"verbruiksgegevens_{when:%Y-%m}.csv"


def append_energy_csv_row(csv_dir: Path, row: dict[str, Any], when: dt.datetime) -> Path:
    """Append one quarter-hour row to the monthly CSV in the TOU directory.

    The timestamp is used as the idempotency key, so a restart or overlapping
    poll cannot create duplicate rows for the same slot.
    """
    base = Path(csv_dir)
    base.mkdir(parents=True, exist_ok=True)
    path = energy_csv_path(base, when)
    stamp = str(row.get("tijd") or when.strftime("%Y.%m.%d-%H:%M:%S"))
    existing: set[str] = set()
    has_header = path.exists() and path.stat().st_size > 0
    if has_header:
        try:
            with path.open(encoding="utf-8-sig", newline="") as fh:
                filtered = (line for line in fh if not line.startswith("#"))
                reader = csv.DictReader(filtered, delimiter=";")
                for old in reader:
                    t = str(old.get("tijd") or "").strip()
                    if t:
                        existing.add(t)
        except Exception:
            existing = set()
    if stamp in existing:
        return path
    with path.open("a", encoding="utf-8", newline="") as fh:
        if not has_header:
            fh.write(_csv_header_block())
            writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS, delimiter=";")
            writer.writeheader()
        else:
            writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS, delimiter=";")
        writer.writerow({key: row.get(key, "") for key in CSV_FIELDS})
    return path

def _num(value: object) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace(" ", "").replace(",", ".")
    if not text or text.lower() in {"unknown", "unavailable", "none", "null"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _parse_dt(value: object) -> dt.datetime | None:
    text = str(value or "").strip()
    for fmt in ("%Y.%m.%d-%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return dt.datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None




def find_csvs(www_dir: Path, language: str = "nl", supplier: str | None = None) -> list[Path]:
    base = CSV_NAMES.get(language, CSV_NAMES["nl"]).removesuffix(".csv")
    dirs = []
    if supplier:
        dirs.append(_supplier_dir(www_dir, supplier))
    dirs.append(www_dir)
    for d in dirs:
        monthly = sorted(d.glob(f"{base}_????-??.csv"))
        if monthly:
            return [p for p in monthly if p.is_file()]
    for d in dirs:
        names = [CSV_NAMES.get(language, CSV_NAMES["nl"]), *FALLBACK_NAMES]
        seen: set[str] = set()
        out: list[Path] = []
        for name in names:
            if name in seen:
                continue
            seen.add(name)
            p = d / name
            if p.is_file():
                out.append(p)
        if out:
            return out
    # fallback: any monthly file in supplier dir or www
    for d in dirs:
        any_monthly = sorted(d.glob("verbruiksgegevens_????-??.csv")) + sorted(
            d.glob("consumption_data_????-??.csv")
        )
        if any_monthly:
            return [p for p in any_monthly if p.is_file()]
    return []


def load_all_rows(www_dir: Path, language: str = "nl", supplier: str | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    paths = find_csvs(www_dir, language, supplier)
    rows: list[dict[str, Any]] = []
    for p in paths:
        rows.extend(load_rows(p))
    rows.sort(key=lambda r: r["dt"])
    return rows, [p.name for p in paths]


def load_rows(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        # skip metadata comment lines starting with '#'
        filtered = (line for line in fh if not line.startswith('#'))
        reader = csv.DictReader(filtered, delimiter=";")
        rows: list[dict[str, Any]] = []
        for row in reader:
            def get(name: str) -> object:
                for k, v in row.items():
                    if k.strip() == name:
                        return v
                return None
            when = _parse_dt(get("tijd"))
            if when is None:
                continue
            rows.append({
                "dt": when,
                "ct1": _num(get("Cons Tarif 1 [kWh]")),
                "ct2": _num(get("Cons Tarif 2[kWh]")),
                "pt1": _num(get("Prod Tarif 1[kWh]")),
                "pt2": _num(get("Prod Tarif 2 [kWh]")),
                "price": _num(get("kwh prijs Tibber")),
            })
    rows.sort(key=lambda r: r["dt"])
    for row in rows:
        row["imp"] = 0.0
        row["exp"] = 0.0
    for i in range(1, len(rows)):
        prev, cur = rows[i - 1], rows[i]
        imp = exp = 0.0
        for key in ("ct1", "ct2"):
            if cur[key] is not None and prev[key] is not None:
                delta = cur[key] - prev[key]
                if -0.001 <= delta < 100:
                    imp += max(0.0, delta)
        for key in ("pt1", "pt2"):
            if cur[key] is not None and prev[key] is not None:
                delta = cur[key] - prev[key]
                if -0.001 <= delta < 100:
                    exp += max(0.0, delta)
        prev["imp"] = imp
        prev["exp"] = exp  # delta belongs to starting slot
    return rows


def available_months(rows: list[dict[str, Any]]) -> list[str]:
    return sorted({r["dt"].strftime("%Y-%m") for r in rows}, reverse=True)


PLAN_CSV_FIELDS = ["tijd","import_eur_kwh","export_eur_kwh","planned_mode","window","reason"]

def _plan_csv_header() -> str:
    lines = [
        "# GoodWe TOU planning history (monthly).",
        "# One row per quarter-hour slot. New file per month: planning_YYYY-MM.csv in /config/www/<Supplier>/.",
        "# Fields:",
        "# - tijd: slot start (local ISO).",
        "# - import_eur_kwh: import price used for slot (EUR/kWh).",
        "# - export_eur_kwh: export price used for slot (EUR/kWh).",
        "# - planned_mode: planned mode (charge/discharge/eco/pause/normal/off).",
        "# - window: window index/label if applicable.",
        "# - reason: planning reason/summary for that slot/window.",
        "# Columns (semicolon-separated):",
    ]
    return "\n".join(lines) + "\n"

def append_plan_history(www_dir: Path, supplier: str | None, rows: list[dict[str, Any]], when: dt.datetime) -> Path:
    base_dir = _supplier_dir(www_dir, supplier) if supplier else www_dir
    path = base_dir / f"planning_{when.strftime('%Y-%m')}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    # load existing keys to avoid duplicates (by tijd)
    existing = set()
    if path.exists():
        try:
            with path.open(encoding='utf-8-sig', newline='') as fh:
                filtered = (line for line in fh if not line.startswith('#'))
                reader = csv.DictReader(filtered, delimiter=';')
                for r in reader:
                    t = str(r.get('tijd','')).strip()
                    if t: existing.add(t)
        except Exception:
            existing = set()
    write_header = not path.exists()
    with path.open('a', encoding='utf-8', newline='') as fh:
        if write_header:
            fh.write(_plan_csv_header())
            writer = csv.DictWriter(fh, fieldnames=PLAN_CSV_FIELDS, delimiter=';')
            writer.writeheader()
        else:
            writer = csv.DictWriter(fh, fieldnames=PLAN_CSV_FIELDS, delimiter=';')
        for row in rows:
            t = str(row.get('tijd','')).strip()
            if not t or t in existing:
                continue
            writer.writerow({k: row.get(k, '') for k in PLAN_CSV_FIELDS})
            existing.add(t)
    return path

def load_plan_history(www_dir: Path, supplier: str | None, month: str) -> list[dict[str, Any]]:
    base_dir = _supplier_dir(www_dir, supplier) if supplier else www_dir
    path = base_dir / f"planning_{month}.csv"
    if not path.exists():
        # legacy/fallback
        path2 = www_dir / f"planning_{month}.csv"
        if path2.exists(): path = path2
        else: return []
    with path.open(encoding='utf-8-sig', newline='') as fh:
        filtered = (line for line in fh if not line.startswith('#'))
        reader = csv.DictReader(filtered, delimiter=';')
        out = []
        for r in reader:
            out.append({k: (v.strip() if isinstance(v,str) else v) for k,v in r.items()})
        return out

STATUS_CSV_FIELDS = ["tijd","status","work_mode","soc_pct","battery_power_w","grid_power_w","pv_power_w","load_power_w","active_window","window_power_pct","raw_mode"]

def _status_csv_header() -> str:
    lines = [
        "# GoodWe TOU inverter status log (monthly, every 15 minutes).",
        "# One row per 15-minute slot. New file per month: status_YYYY-MM.csv in /config/www/<Supplier>/.",
        "# Fields:",
        "# - tijd: local timestamp (ISO).",
        "# - status: derived status (charge/discharge/eco/pause/idle).",
        "# - work_mode: inverter work mode register/text.",
        "# - soc_pct: battery state of charge (%).",
        "# - battery_power_w: battery power (W, +discharge/-charge depending on sensor convention).",
        "# - grid_power_w: grid power (W).",
        "# - pv_power_w: PV power (W).",
        "# - load_power_w: house/load power (W).",
        "# - active_window: active TOU window number/name.",
        "# - window_power_pct: configured window power (%).",
        "# - raw_mode: raw mode from window/plan.",
        "# Columns (semicolon-separated):",
    ]
    return "\n".join(lines) + "\n"

def append_status_row(www_dir: Path, supplier: str | None, row: dict[str, Any], when: dt.datetime) -> Path:
    base_dir = _supplier_dir(www_dir, supplier) if supplier else www_dir
    path = base_dir / f"status_{when.strftime('%Y-%m')}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    # dedupe by 15-min slot
    slot = when.replace(minute=(when.minute // 15) * 15, second=0, microsecond=0).isoformat(timespec='minutes')
    row = dict(row)
    row['tijd'] = slot
    existing = set()
    if path.exists():
        try:
            with path.open(encoding='utf-8-sig', newline='') as fh:
                filtered = (line for line in fh if not line.startswith('#'))
                reader = csv.DictReader(filtered, delimiter=';')
                for r in reader:
                    t = str(r.get('tijd','')).strip()
                    if t: existing.add(t)
        except Exception:
            existing = set()
    if slot in existing:
        return path
    write_header = not path.exists()
    with path.open('a', encoding='utf-8', newline='') as fh:
        if write_header:
            fh.write(_status_csv_header())
            writer = csv.DictWriter(fh, fieldnames=STATUS_CSV_FIELDS, delimiter=';')
            writer.writeheader()
        else:
            writer = csv.DictWriter(fh, fieldnames=STATUS_CSV_FIELDS, delimiter=';')
        writer.writerow({k: row.get(k, '') for k in STATUS_CSV_FIELDS})
    return path

def compute_cost_series(
    rows: list[dict[str, Any]],
    start: dt.date,
    end: dt.date,
    *,
    vat_percent: float = 21.0,
    inkoop_per_kwh: float = 0.0205,
    sell_fee_per_kwh: float = 0.0205,
    energy_tax_per_kwh: float = 0.0916,
    systembeheer_per_day: float = 1.0772,
    vaste_levering_per_month: float = 4.95,
    vermindering_eb_per_day: float = -1.4242,
) -> dict[str, Any]:
    # Use same per-row price basis as invoice: price is all-in EUR/kWh (incl VAT+fees in source), so derive energy component per slot.
    vat = 1 + vat_percent / 100
    sel = [r for r in rows if start <= r["dt"].date() <= end]
    by_day: dict[str, dict[str, float]] = {}
    for r in sel:
        day = r["dt"].date().isoformat()
        d = by_day.setdefault(day, {"import_kwh":0.0,"export_kwh":0.0,"import_cost":0.0,"export_value":0.0,"net":0.0})
        imp = float(r.get("imp") or 0.0)
        exp = float(r.get("exp") or 0.0)
        price = float(r.get("price") or 0.0)
        # same component split as invoice (per slot, not monthly-averaged rounded)
        energy_excl = (price / vat) - inkoop_per_kwh - energy_tax_per_kwh
        import_cost = imp * (energy_excl + inkoop_per_kwh + energy_tax_per_kwh)  # excl btw
        export_value = exp * (energy_excl + inkoop_per_kwh + energy_tax_per_kwh) - exp * sell_fee_per_kwh
        d["import_kwh"] += imp
        d["export_kwh"] += exp
        d["import_cost"] += import_cost
        d["export_value"] += export_value
        d["net"] += import_cost - export_value
    days = sorted(by_day.keys())
    # fixed costs spread per day in range (like invoice: daily fixed + monthly delivery)
    total_days = max(1, (end - start).days + 1)
    fixed_per_day = systembeheer_per_day + vermindering_eb_per_day + (vaste_levering_per_month / 30.0)
    cum = 0.0; cum_imp=0.0; cum_exp=0.0
    series = []
    for day in days:
        d = by_day[day]
        day_total = d["net"] + fixed_per_day
        cum += day_total
        cum_imp += d["import_cost"] + fixed_per_day
        cum_exp += -(d["export_value"])
        series.append({
            "day": day,
            "import_kwh": round(d["import_kwh"],3),
            "export_kwh": round(d["export_kwh"],3),
            "import_cost": round(d["import_cost"],4),
            "export_value": round(d["export_value"],4),
            "fixed": round(fixed_per_day,4),
            "net": round(day_total,4),
            "cumActual": round(cum,4),
            "cumActualImport": round(cum_imp,4),
            "cumActualExport": round(cum_exp,4),
        })
    return {"start": start.isoformat(), "end": end.isoformat(), "series": series, "days": len(days), "total_incl_btw": round(cum * vat, 2), "subtotal_excl_btw": round(cum,2)}

def list_plan_history_months(www_dir: Path, supplier: str | None) -> list[str]:
    base_dir = _supplier_dir(www_dir, supplier) if supplier else www_dir
    months = []
    for p in sorted(base_dir.glob('planning_????-??.csv')):
        months.append(p.stem.replace('planning_',''))
    if not months:
        for p in sorted(www_dir.glob('planning_????-??.csv')):
            months.append(p.stem.replace('planning_',''))
    return sorted(set(months), reverse=True)


def compute_invoice(
    rows: list[dict[str, Any]],
    month: str,
    *,
    vat_percent: float = 21.0,
    inkoop_per_kwh: float = 0.0205,
    sell_fee_per_kwh: float = 0.0205,
    energy_tax_per_kwh: float = 0.0916,
    systembeheer_per_day: float = 1.0772,
    vaste_levering_per_month: float = 4.95,
    vermindering_eb_per_day: float = -1.4242,
) -> dict[str, Any]:
    mrows = [r for r in rows if r["dt"].strftime("%Y-%m") == month]
    if not mrows:
        return {"month": month, "error": "no_data"}
    imp = sum(r["imp"] for r in mrows)
    exp = sum(r["exp"] for r in mrows)
    imp_cost = sum(r["imp"] * (r["price"] or 0.0) for r in mrows)
    exp_val = sum(r["exp"] * (r["price"] or 0.0) for r in mrows)
    avg_imp_allin = imp_cost / imp if imp else 0.0
    avg_exp_allin = exp_val / exp if exp else 0.0
    vat = 1 + vat_percent / 100
    # Round to 0.01 ct (4 decimals EUR) like Tibber invoice display
    energy_imp = round((avg_imp_allin / vat) - inkoop_per_kwh - energy_tax_per_kwh, 4)
    energy_exp = round((avg_exp_allin / vat) - inkoop_per_kwh - energy_tax_per_kwh, 4)
    var_excl = imp * energy_imp + imp * inkoop_per_kwh + imp * energy_tax_per_kwh
    ter_excl = -(exp * energy_exp) - (exp * inkoop_per_kwh) + (exp * sell_fee_per_kwh) - (exp * energy_tax_per_kwh)
    days = len({r["dt"].date().isoformat() for r in mrows})
    fixed_excl = days * systembeheer_per_day + vaste_levering_per_month + days * vermindering_eb_per_day
    subtotal_excl = var_excl + ter_excl + fixed_excl
    btw_amount = subtotal_excl * (vat_percent / 100)
    total_incl = subtotal_excl + btw_amount
    return {
        "month": month,
        "days": days,
        "import_kwh": round(imp, 3),
        "export_kwh": round(exp, 3),
        "avg_import_all_in_eur_kwh": round(avg_imp_allin, 6),
        "avg_export_all_in_eur_kwh": round(avg_exp_allin, 6),
        "energy_import_excl_eur_kwh": round(energy_imp, 6),
        "energy_export_excl_eur_kwh": round(energy_exp, 6),
        "variable_excl_btw": round(var_excl, 2),
        "export_excl_btw": round(ter_excl, 2),
        "fixed_excl_btw": round(fixed_excl, 2),
        "subtotal_excl_btw": round(subtotal_excl, 2),
        "btw": round(btw_amount, 2),
        "total_incl_btw": round(total_incl, 2),
        "rates": {
            "inkoop_per_kwh": inkoop_per_kwh,
            "sell_fee_per_kwh": sell_fee_per_kwh,
            "energy_tax_per_kwh": energy_tax_per_kwh,
            "vat_percent": vat_percent,
            "systembeheer_per_day": systembeheer_per_day,
            "vaste_levering_per_month": vaste_levering_per_month,
            "vermindering_eb_per_day": vermindering_eb_per_day,
        },
    }
