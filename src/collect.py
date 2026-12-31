#!/usr/bin/env python3
"""Olney, Illinois open dataset collector.

Reads free public sources, writes CSV/Parquet tables and data/latest.json.
Designed to run on GitHub Actions. Missing source values stay blank.
A failed source keeps the previous file and is recorded in data/status.json.
"""
from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import sys
import time
import traceback
import socket
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)

OLNEY_LAT = 38.7306
OLNEY_LON = -88.0853
CT = ZoneInfo("America/Chicago")
UA = "AerostratosphericOlneyData/1.0 (https://www.aerostratospheric.com/olney-data.html; open dataset collector)"

STATUS = {}
socket.setdefaulttimeout(45)


def now_utc():
    return datetime.now(timezone.utc)


def iso(dt):
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def fetch(url, timeout=90, headers=None, binary=False, retries=3):
    h = {"User-Agent": UA, "Accept": "*/*"}
    if headers:
        h.update(headers)
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                return data if binary else data.decode("utf-8", "replace")
        except Exception as e:
            last = e
            time.sleep(1.5 * (i + 1))
    raise last


def fetch_json(url, timeout=90, headers=None):
    return json.loads(fetch(url, timeout=timeout, headers=headers))


def num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        if isinstance(v, float) and math.isnan(v):
            return None
        return v
    s = str(v).strip()
    if s == "" or s.upper() in {"M", "NA", "NULL", "NONE", "-999", "-9999", "-999.0"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def fmt(v, nd=2):
    if v is None or v == "":
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int) and not isinstance(v, bool):
        return str(v)
    x = float(v)
    if math.isnan(x):
        return ""
    s = f"{x:.{nd}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def c_to_f(c):
    return None if c is None else c * 9 / 5 + 32


def f_to_c(f):
    return None if f is None else (f - 32) * 5 / 9


def kmh_to_mph(v):
    return None if v is None else v * 0.621371


def kt_to_mph(v):
    return None if v is None else v * 1.150779


def read_csv(path):
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write_csv(path, rows, fields):
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: "" if r.get(k) is None else r.get(k) for k in fields})
    tmp.replace(path)


def write_json(path, obj):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def merge_rows(old, new, key_fields):
    idx = {}
    order = []
    for r in old + new:
        key = tuple(str(r.get(k, "")) for k in key_fields)
        if key not in idx:
            order.append(key)
        idx[key] = r
    return [idx[k] for k in order]


def record(name, ok, detail, rows=None):
    STATUS[name] = {"ok": ok, "detail": detail, "rows": rows}


def guarded(name, fn):
    try:
        fn()
    except Exception as e:
        record(name, False, f"{type(e).__name__}: {e}")
        traceback.print_exc()


# ---------------------------------------------------------------------------
# Stations
# ---------------------------------------------------------------------------

STATIONS = [
    {"station_id": "KOLY", "name": "Olney-Noble Airport (NWS/ASOS)", "kind": "airport weather observation", "latitude": 38.72133, "longitude": -88.1799, "used_for": "current conditions; hourly and daily airport history"},
    {"station_id": "USC00116446", "name": "OLNEY 2 S, IL US (GHCN-Daily cooperative)", "kind": "cooperative climate station", "latitude": 38.70043, "longitude": -88.08193, "used_for": "daily climate history 1893-2026-07-07; 1991-2020 normals; frost dates; growing degree days"},
    {"station_id": "US1ILRC0006", "name": "OLNEY 1.5 NE, IL US (CoCoRaHS via GHCN-Daily)", "kind": "volunteer precipitation station", "latitude": 38.748566, "longitude": -88.067111, "used_for": "daily precipitation since 2018"},
    {"station_id": "US1ILRC0008", "name": "OLNEY 0.3 ESE, IL US (CoCoRaHS via GHCN-Daily)", "kind": "volunteer precipitation station", "latitude": 38.73016, "longitude": -88.080551, "used_for": "daily precipitation, secondary Olney gauge"},
    {"station_id": "17159", "name": "Richland County, Illinois (U.S. Drought Monitor)", "kind": "county drought statistics", "latitude": "", "longitude": "", "used_for": "weekly drought category area"},
    {"station_id": "POWER-OLNEY", "name": "NASA POWER grid point for Olney, IL", "kind": "satellite and model grid point, not a ground station", "latitude": OLNEY_LAT, "longitude": OLNEY_LON, "used_for": "soil moisture, soil temperature, evapotranspiration, solar radiation"},
    {"station_id": "EPA-UV-OLNEY", "name": "EPA UV index forecast for Olney, IL", "kind": "city forecast point", "latitude": OLNEY_LAT, "longitude": OLNEY_LON, "used_for": "hourly UV index forecast"},
    {"station_id": "ILX-104-10", "name": "NWS forecast grid ILX 104,10", "kind": "forecast grid", "latitude": OLNEY_LAT, "longitude": OLNEY_LON, "used_for": "7-day forecast, frost outlook, spray and field-work screening"},
    {"station_id": "170650002", "name": "KNIGHT_P, Illinois (Illinois EPA)", "kind": "air quality monitor", "latitude": None, "longitude": None, "used_for": "PM2.5"},
    {"station_id": "181630021", "name": "Evansville-Buena Vista, Indiana (IDEM)", "kind": "air quality monitor", "latitude": None, "longitude": None, "used_for": "PM2.5, ozone, PM10"},
    {"station_id": "181670018", "name": "Terre Haute-Lafayette Ave, Indiana (IDEM)", "kind": "air quality monitor", "latitude": None, "longitude": None, "used_for": "PM2.5, ozone"},
    {"station_id": "74560", "name": "KILX Lincoln, Illinois radiosonde", "kind": "upper-air sounding", "latitude": 40.151, "longitude": -89.338, "used_for": "upper-air indices"},
    {"station_id": "03379500", "name": "Little Wabash River below Clay City, IL", "kind": "stream gauge", "latitude": 38.6347, "longitude": -88.2972, "used_for": "gage height and discharge"},
    {"station_id": "03345500", "name": "Embarras River at Ste. Marie, IL", "kind": "stream gauge", "latitude": 38.9367, "longitude": -88.0223, "used_for": "gage height and discharge"},
    {"station_id": "03346000", "name": "North Fork Embarras River near Oblong, IL", "kind": "stream gauge", "latitude": 39.0103, "longitude": -87.9456, "used_for": "gage height and discharge"},
    {"station_id": "03346500", "name": "Embarras River at Lawrenceville, IL", "kind": "stream gauge", "latitude": 38.7238, "longitude": -87.6644, "used_for": "gage height and discharge"},
    {"station_id": "03378000", "name": "Bonpas Creek at Browns, IL", "kind": "stream gauge", "latitude": 38.3864, "longitude": -87.9758, "used_for": "gage height and discharge"},
    {"station_id": "03380000", "name": "Little Wabash River near Golden Gate, IL", "kind": "stream gauge", "latitude": 38.3719, "longitude": -88.2331, "used_for": "gage height"},
    {"station_id": "03377500", "name": "Wabash River at Mt. Carmel, IL", "kind": "stream gauge", "latitude": 38.3983, "longitude": -87.7564, "used_for": "gage height and discharge"},
    {"station_id": "03380500", "name": "Skillet Fork at Wayne City, IL", "kind": "stream gauge", "latitude": 38.3633, "longitude": -88.5878, "used_for": "gage height and discharge"},
]

AQ_IDS = ["170650002", "181630021", "181670018"]


def station_rows():
    rows = []
    for s in STATIONS:
        lat, lon = s["latitude"], s["longitude"]
        dist = ""
        if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
            dist = fmt(haversine_km(OLNEY_LAT, OLNEY_LON, lat, lon), 1)
        rows.append({
            "station_id": s["station_id"],
            "name": s["name"],
            "kind": s["kind"],
            "latitude": fmt(lat, 5) if isinstance(lat, (int, float)) else "",
            "longitude": fmt(lon, 5) if isinstance(lon, (int, float)) else "",
            "distance_km_from_olney": dist,
            "distance_mi_from_olney": fmt(float(dist) * 0.621371, 1) if dist != "" else "",
            "used_for": s["used_for"],
            "reference_point": "Olney, IL 38.7306, -88.0853",
        })
    return rows


def fill_aq_coords():
    url = "https://files.airnowtech.org/airnow/today/aqs_sites.csv"
    # The locations file used by AirNow is pipe-delimited and may be named differently.
    candidates = [
        "https://files.airnowtech.org/airnow/today/monitoring_site_locations.dat",
    ]
    text = None
    for u in candidates:
        try:
            text = fetch(u, timeout=60)
            if "|" in text and "Latitude" not in text[:20]:
                break
            if "|" in text:
                break
        except Exception:
            text = None
    if not text:
        return
    for line in text.splitlines():
        p = line.split("|")
        if len(p) < 12:
            continue
        aqsid = p[0].strip()
        if aqsid not in AQ_IDS:
            continue
        try:
            lat = float(p[8])
            lon = float(p[9])
        except Exception:
            continue
        for s in STATIONS:
            if s["station_id"] == aqsid:
                s["latitude"] = lat
                s["longitude"] = lon


# ---------------------------------------------------------------------------
# Current conditions, KOLY
# ---------------------------------------------------------------------------

def nws_headers():
    return {"User-Agent": UA, "Accept": "application/geo+json"}


def collect_current():
    data = fetch_json("https://api.weather.gov/stations/KOLY/observations?limit=24", headers=nws_headers())
    chosen = None
    latest_any = None
    for feat in data.get("features", []):
        p = feat["properties"]
        if latest_any is None:
            latest_any = p
        if p.get("temperature", {}).get("value") is not None:
            chosen = p
            break
    if chosen is None:
        raise RuntimeError("no KOLY observation with a temperature")
    def q(obj, conv=None):
        if not obj:
            return None
        v = obj.get("value")
        if v is None:
            return None
        return conv(v) if conv else v
    temp_c = q(chosen.get("temperature"))
    dew_c = q(chosen.get("dewpoint"))
    wind_kmh = q(chosen.get("windSpeed"))
    gust_kmh = q(chosen.get("windGust"))
    vis_m = q(chosen.get("visibility"))
    pres_pa = q(chosen.get("barometricPressure"))
    row = {
        "station_id": "KOLY",
        "station_name": "Olney-Noble Airport",
        "observed_utc": chosen.get("timestamp"),
        "text": chosen.get("textDescription") or "",
        "temperature_c": fmt(temp_c, 1),
        "temperature_f": fmt(c_to_f(temp_c), 1),
        "dewpoint_c": fmt(dew_c, 1),
        "dewpoint_f": fmt(c_to_f(dew_c), 1),
        "relative_humidity_pct": fmt(q(chosen.get("relativeHumidity")), 1),
        "wind_direction_deg": fmt(q(chosen.get("windDirection")), 0),
        "wind_mph": fmt(kmh_to_mph(wind_kmh), 1),
        "wind_gust_mph": fmt(kmh_to_mph(gust_kmh), 1),
        "visibility_mi": fmt(None if vis_m is None else vis_m / 1609.344, 1),
        "pressure_inhg": fmt(None if pres_pa is None else pres_pa / 3386.389, 2),
        "precip_last_hour_in": fmt(None if q(chosen.get("precipitationLastHour")) is None else q(chosen.get("precipitationLastHour")) / 25.4, 2),
        "newer_report_without_temperature_utc": "",
    }
    if latest_any and latest_any is not chosen and latest_any.get("temperature", {}).get("value") is None:
        row["newer_report_without_temperature_utc"] = latest_any.get("timestamp") or ""
    write_json(DATA / "current_observation.json", row)
    record("current_observation", True, row["observed_utc"], 1)
    return row


# ---------------------------------------------------------------------------
# Hourly airport history
# ---------------------------------------------------------------------------

HOURLY_FIELDS = [
    "station_id", "station_name", "valid_utc", "temperature_f", "dewpoint_f", "relative_humidity_pct",
    "wind_direction_deg", "wind_mph", "wind_gust_mph", "precip_1h_in", "altimeter_inhg", "visibility_mi",
    "sky_cover", "weather_codes",
]


def parse_iem_hourly(text):
    rows = []
    reader = csv.DictReader(io.StringIO(text))
    for r in reader:
        valid = (r.get("valid") or "").strip()
        if not valid:
            continue
        def f(k, nd=2):
            v = num(r.get(k))
            return fmt(v, nd)
        sknt = num(r.get("sknt"))
        gust = num(r.get("gust"))
        rows.append({
            "station_id": "KOLY",
            "station_name": "Olney-Noble Airport",
            "valid_utc": valid.replace(" ", "T") + ":00Z" if len(valid) == 16 else valid,
            "temperature_f": f("tmpf", 1),
            "dewpoint_f": f("dwpf", 1),
            "relative_humidity_pct": f("relh", 1),
            "wind_direction_deg": f("drct", 0),
            "wind_mph": fmt(kt_to_mph(sknt), 1),
            "wind_gust_mph": fmt(kt_to_mph(gust), 1),
            "precip_1h_in": f("p01i", 2),
            "altimeter_inhg": f("alti", 2),
            "visibility_mi": f("vsby", 1),
            "sky_cover": (r.get("skyc1") or "").strip(),
            "weather_codes": (r.get("wxcodes") or "").strip(),
        })
    return rows


def iem_hourly_url(start, end):
    return (
        "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=OLY"
        "&data=tmpf&data=dwpf&data=relh&data=drct&data=sknt&data=gust&data=p01i&data=alti&data=vsby&data=skyc1&data=wxcodes"
        f"&year1={start.year}&month1={start.month}&day1={start.day}"
        f"&year2={end.year}&month2={end.month}&day2={end.day}"
        "&tz=UTC&format=onlycomma&latlon=no&missing=empty&trace=0.0001&direct=no&report_type=3&report_type=4"
    )


def parquet_to_rows(path):
    import pyarrow.parquet as pq
    table = pq.read_table(path)
    rows = []
    for r in table.to_pylist():
        out = {}
        for k in HOURLY_FIELDS:
            v = r.get(k)
            if v is None:
                out[k] = ""
            elif k == "valid_utc" and not isinstance(v, str):
                out[k] = v.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            elif isinstance(v, float):
                out[k] = fmt(v, 2)
            else:
                out[k] = str(v)
        rows.append(out)
    return rows


def collect_hourly():
    path = DATA / "observations_hourly.csv"
    archive = DATA / "observations_hourly.parquet"
    recent_path = DATA / "observations_hourly_recent.csv"
    if path.exists():
        old = read_csv(path)
    elif archive.exists() and recent_path.exists():
        old = parquet_to_rows(archive)
        old = merge_rows(old, read_csv(recent_path), ["station_id", "valid_utc"])
    elif archive.exists():
        old = parquet_to_rows(archive)
    else:
        old = []
    end = now_utc().date() + timedelta(days=1)
    if old:
        start = now_utc().date() - timedelta(days=10)
        text = fetch(iem_hourly_url(start, end), timeout=180)
        new = parse_iem_hourly(text)
        rows = merge_rows(old, new, ["station_id", "valid_utc"])
    else:
        rows = []
        year = 2001
        while year <= end.year:
            start = datetime(year, 1, 1).date()
            stop = datetime(year + 1, 1, 1).date()
            if stop > end:
                stop = end
            text = fetch(iem_hourly_url(start, stop), timeout=180)
            rows.extend(parse_iem_hourly(text))
            year += 1
            time.sleep(0.4)
        rows = merge_rows([], rows, ["station_id", "valid_utc"])
    rows.sort(key=lambda r: r["valid_utc"])
    write_csv(path, rows, HOURLY_FIELDS)
    record("observations_hourly", True, f"{rows[0]['valid_utc']} to {rows[-1]['valid_utc']}" if rows else "empty", len(rows))


# ---------------------------------------------------------------------------
# GHCN daily
# ---------------------------------------------------------------------------

def ghcn_quality_ok(attr):
    if attr is None:
        return True
    parts = str(attr).split(",")
    if len(parts) >= 2 and parts[1].strip():
        return False
    return True


def tenths_c_to_f(v):
    n = num(v)
    if n is None:
        return None
    return c_to_f(n / 10.0)


def collect_ghcn():
    text = fetch("https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/USC00116446.csv", timeout=180)
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for r in reader:
        def val(col, conv):
            if not ghcn_quality_ok(r.get(col + "_ATTRIBUTES")):
                return None
            return conv(r.get(col))
        tmax = val("TMAX", tenths_c_to_f)
        tmin = val("TMIN", tenths_c_to_f)
        prcp_mm10 = val("PRCP", num)
        snow = val("SNOW", num)
        snwd = val("SNWD", num)
        tavg = None
        if tmax is not None and tmin is not None:
            tavg = (tmax + tmin) / 2
        rows.append({
            "station_id": "USC00116446",
            "station_name": "OLNEY 2 S, IL US",
            "date": r["DATE"],
            "tmax_f": fmt(tmax, 1),
            "tmin_f": fmt(tmin, 1),
            "tavg_f": fmt(tavg, 1),
            "prcp_in": fmt(None if prcp_mm10 is None else prcp_mm10 / 254.0, 2),
            "snow_in": fmt(None if snow is None else snow / 25.4, 1),
            "snow_depth_in": fmt(None if snwd is None else snwd / 25.4, 1),
        })
    fields = ["station_id", "station_name", "date", "tmax_f", "tmin_f", "tavg_f", "prcp_in", "snow_in", "snow_depth_in"]
    write_csv(DATA / "climate_daily_olney_2s.csv", rows, fields)
    record("climate_daily_olney_2s", True, f"{rows[0]['date']} to {rows[-1]['date']}", len(rows))
    return rows


def collect_cocorahs():
    fields = ["station_id", "station_name", "date", "prcp_in", "snow_in", "snow_depth_in"]
    all_rows = []
    notes = []
    for sid, name in (
        ("US1ILRC0006", "OLNEY 1.5 NE, IL US"),
        ("US1ILRC0008", "OLNEY 0.3 ESE, IL US"),
    ):
        text = fetch(f"https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/{sid}.csv", timeout=120)
        reader = csv.DictReader(io.StringIO(text))
        n = 0
        last = ""
        for r in reader:
            def val(col, div, nd):
                if not ghcn_quality_ok(r.get(col + "_ATTRIBUTES")):
                    return ""
                v = num(r.get(col))
                return fmt(None if v is None else v / div, nd)
            all_rows.append({
                "station_id": sid,
                "station_name": name,
                "date": r["DATE"],
                "prcp_in": val("PRCP", 254.0, 2),
                "snow_in": val("SNOW", 25.4, 1),
                "snow_depth_in": val("SNWD", 25.4, 1),
            })
            n += 1
            last = r["DATE"]
        notes.append(f"{sid} {n} rows through {last}")
    all_rows.sort(key=lambda r: (r["station_id"], r["date"]))
    write_csv(DATA / "precipitation_cocorahs.csv", all_rows, fields)
    record("precipitation_cocorahs", True, "; ".join(notes), len(all_rows))


NORMAL_FIELDS = [
    "station_id", "station_name", "month", "day",
    "tavg_normal_f", "tmax_normal_f", "tmin_normal_f",
    "gdd_base50_normal_f", "gdd_base50_86_normal_f",
    "prcp_normal_in", "ytd_prcp_normal_in", "mtd_prcp_normal_in",
    "snow_ytd_normal_in",
]


def collect_normals():
    text = fetch("https://www.ncei.noaa.gov/data/normals-daily/1991-2020/access/USC00116446.csv", timeout=120)
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for r in reader:
        def f(k, nd=2):
            return fmt(num(r.get(k)), nd)
        rows.append({
            "station_id": "USC00116446",
            "station_name": "OLNEY 2 S, IL US",
            "month": r["month"].strip(),
            "day": r["day"].strip(),
            "tavg_normal_f": f("DLY-TAVG-NORMAL", 1),
            "tmax_normal_f": f("DLY-TMAX-NORMAL", 1),
            "tmin_normal_f": f("DLY-TMIN-NORMAL", 1),
            "gdd_base50_normal_f": f("DLY-GRDD-BASE50", 1),
            "gdd_base50_86_normal_f": f("DLY-GRDD-TB5086", 1),
            "prcp_normal_in": f("DLY-PRCP-50PCTL", 2),
            "ytd_prcp_normal_in": f("YTD-PRCP-NORMAL", 2),
            "mtd_prcp_normal_in": fmt(num(r.get("MTD-PRCP-NORMAL")), 2),
            "snow_ytd_normal_in": f("YTD-SNOW-NORMAL", 1),
        })
    # MTD/YTD normals in this file are hundredths of inches. Check magnitude.
    # Daily precip percentile is hundredths of inches as well.
    write_csv(DATA / "climate_normals_daily.csv", rows, NORMAL_FIELDS)
    record("climate_normals_daily", True, "1991-2020 daily normals", len(rows))
    return rows


# ---------------------------------------------------------------------------
# Airport daily summaries
# ---------------------------------------------------------------------------

DAILY_AIRPORT_FIELDS = [
    "station_id", "station_name", "date", "tmax_f", "tmin_f", "precip_in", "max_gust_mph", "min_rh_pct", "max_rh_pct", "avg_wind_mph",
]


def collect_airport_daily():
    path = DATA / "airport_daily.csv"
    old = read_csv(path)
    this_year = now_utc().year
    years = range(2001, this_year + 1) if not old else range(this_year - 1, this_year + 1)
    new = []
    for year in years:
        d = fetch_json(f"https://mesonet.agron.iastate.edu/api/1/daily.json?station=OLY&network=IL_ASOS&year={year}", timeout=90)
        for r in d.get("data", []):
            if r.get("max_tmpf") is None and r.get("min_tmpf") is None:
                continue
            gust = num(r.get("max_gust"))
            avg = num(r.get("avg_sknt"))
            new.append({
                "station_id": "KOLY",
                "station_name": "Olney-Noble Airport",
                "date": r["date"],
                "tmax_f": fmt(num(r.get("max_tmpf")), 1),
                "tmin_f": fmt(num(r.get("min_tmpf")), 1),
                "precip_in": fmt(num(r.get("precip")), 2),
                "max_gust_mph": fmt(kt_to_mph(gust), 1),
                "min_rh_pct": fmt(num(r.get("min_rh")), 1),
                "max_rh_pct": fmt(num(r.get("max_rh")), 1),
                "avg_wind_mph": fmt(kt_to_mph(avg), 1),
            })
        time.sleep(0.2)
    rows = merge_rows(old, new, ["station_id", "date"]) if old else merge_rows([], new, ["station_id", "date"])
    rows.sort(key=lambda r: r["date"])
    write_csv(path, rows, DAILY_AIRPORT_FIELDS)
    record("airport_daily", True, f"{rows[0]['date']} to {rows[-1]['date']}" if rows else "empty", len(rows))
    return rows


# ---------------------------------------------------------------------------
# NASA POWER soil, ET
# ---------------------------------------------------------------------------

POWER_FIELDS = [
    "point_id", "date", "t2m_c", "t2m_f", "precip_mm", "precip_in",
    "root_zone_soil_wetness", "surface_soil_wetness", "profile_soil_wetness",
    "soil_temp_layer1_c", "soil_temp_layer1_f", "earth_skin_temp_c",
    "evapotranspiration_mj_m2", "evapotranspiration_mm", "evaporation_land_mm",
    "solar_radiation_mj_m2", "wind_2m_m_s", "relative_humidity_pct",
]


def collect_power():
    path = DATA / "soil_et_daily.csv"
    old = read_csv(path)
    end = now_utc().date()
    start = datetime(1981, 1, 1).date() if not old else end - timedelta(days=40)
    params = "T2M,PRECTOTCORR,GWETROOT,GWETTOP,GWETPROF,TSOIL1,TS,EVPTRNS,EVLAND,ALLSKY_SFC_SW_DWN,WS2M,RH2M"
    url = (
        "https://power.larc.nasa.gov/api/temporal/daily/point?"
        f"parameters={params}&community=AG&longitude={OLNEY_LON}&latitude={OLNEY_LAT}"
        f"&start={start.strftime('%Y%m%d')}&end={end.strftime('%Y%m%d')}&format=JSON"
    )
    d = fetch_json(url, timeout=180)
    p = d["properties"]["parameter"]
    dates = sorted(p["T2M"].keys())
    new = []
    for day in dates:
        def g(k):
            v = num(p.get(k, {}).get(day))
            if v is not None and v <= -900:
                return None
            return v
        t2m = g("T2M")
        pr = g("PRECTOTCORR")
        soil = g("TSOIL1")
        et = g("EVPTRNS")
        # EVPTRNS is MJ/m^2/day. Latent heat of vaporization is about 2.45 MJ/kg, so mm/day = MJ/m^2/day / 2.45.
        et_mm = None if et is None else et / 2.45
        if all(v is None for v in (t2m, pr, g("GWETROOT"), soil, et)):
            continue
        iso_day = f"{day[0:4]}-{day[4:6]}-{day[6:8]}"
        new.append({
            "point_id": "POWER-OLNEY",
            "date": iso_day,
            "t2m_c": fmt(t2m, 2),
            "t2m_f": fmt(c_to_f(t2m), 1),
            "precip_mm": fmt(pr, 2),
            "precip_in": fmt(None if pr is None else pr / 25.4, 2),
            "root_zone_soil_wetness": fmt(g("GWETROOT"), 3),
            "surface_soil_wetness": fmt(g("GWETTOP"), 3),
            "profile_soil_wetness": fmt(g("GWETPROF"), 3),
            "soil_temp_layer1_c": fmt(soil, 2),
            "soil_temp_layer1_f": fmt(c_to_f(soil), 1),
            "earth_skin_temp_c": fmt(g("TS"), 2),
            "evapotranspiration_mj_m2": fmt(et, 2),
            "evapotranspiration_mm": fmt(et_mm, 2),
            "evaporation_land_mm": fmt(g("EVLAND"), 2),
            "solar_radiation_mj_m2": fmt(g("ALLSKY_SFC_SW_DWN"), 2),
            "wind_2m_m_s": fmt(g("WS2M"), 2),
            "relative_humidity_pct": fmt(g("RH2M"), 1),
        })
    rows = merge_rows(old, new, ["point_id", "date"]) if old else new
    rows.sort(key=lambda r: r["date"])
    write_csv(path, rows, POWER_FIELDS)
    record("soil_et_daily", True, f"{rows[0]['date']} to {rows[-1]['date']}" if rows else "empty", len(rows))
    return rows


# ---------------------------------------------------------------------------
# Drought
# ---------------------------------------------------------------------------

DROUGHT_FIELDS = ["fips", "county", "state", "map_date", "valid_start", "valid_end", "none_pct", "d0_pct", "d1_pct", "d2_pct", "d3_pct", "d4_pct"]


def collect_drought():
    end = now_utc().date()
    url = (
        "https://usdmdataservices.unl.edu/api/CountyStatistics/GetDroughtSeverityStatisticsByAreaPercent"
        f"?aoi=17159&startdate=1/1/2000&enddate={end.month}/{end.day}/{end.year}&statisticsType=1"
    )
    d = fetch_json(url, timeout=90, headers={"Accept": "application/json"})
    rows = []
    for r in d:
        rows.append({
            "fips": r.get("fips"),
            "county": r.get("county"),
            "state": r.get("state"),
            "map_date": str(r.get("mapDate", ""))[:10],
            "valid_start": str(r.get("validStart", ""))[:10],
            "valid_end": str(r.get("validEnd", ""))[:10],
            "none_pct": fmt(num(r.get("none")), 2),
            "d0_pct": fmt(num(r.get("d0")), 2),
            "d1_pct": fmt(num(r.get("d1")), 2),
            "d2_pct": fmt(num(r.get("d2")), 2),
            "d3_pct": fmt(num(r.get("d3")), 2),
            "d4_pct": fmt(num(r.get("d4")), 2),
        })
    rows.sort(key=lambda r: r["map_date"])
    write_csv(DATA / "drought_weekly_richland.csv", rows, DROUGHT_FIELDS)
    record("drought_weekly_richland", True, f"{rows[0]['map_date']} to {rows[-1]['map_date']}" if rows else "empty", len(rows))
    return rows


# ---------------------------------------------------------------------------
# Air quality
# ---------------------------------------------------------------------------

AQ_FIELDS = ["site_id", "site_name", "agency", "observed_local", "utc_offset_hours", "parameter", "unit", "value"]


def parse_airnow(text):
    rows = []
    for line in text.splitlines():
        p = line.rstrip("\r").split("|")
        if len(p) < 9:
            continue
        sid = p[2].strip()
        if sid not in AQ_IDS:
            continue
        val = num(p[7])
        if val is None or val < 0:
            continue
        rows.append({
            "site_id": sid,
            "site_name": p[3].strip(),
            "agency": p[8].strip(),
            "observed_local": f"{p[0].strip()} {p[1].strip()}",
            "utc_offset_hours": p[4].strip(),
            "parameter": p[5].strip(),
            "unit": p[6].strip(),
            "value": fmt(val, 1),
        })
    return rows


def collect_air_quality():
    path = DATA / "air_quality_hourly.csv"
    old = read_csv(path)
    hours_back = 24 * 14 if not old else 36
    found = []
    ok_files = 0
    t = now_utc().replace(minute=0, second=0, microsecond=0)
    for i in range(hours_back):
        stamp = t - timedelta(hours=i)
        url = f"https://files.airnowtech.org/airnow/{stamp:%Y}/{stamp:%Y%m%d}/HourlyData_{stamp:%Y%m%d%H}.dat"
        try:
            text = fetch(url, timeout=60, retries=1)
        except Exception:
            continue
        if "|" not in text[:200] and "Illinois" not in text and len(text) < 1000:
            continue
        ok_files += 1
        found.extend(parse_airnow(text))
    rows = merge_rows(old, found, ["site_id", "observed_local", "parameter"]) if old else merge_rows([], found, ["site_id", "observed_local", "parameter"])
    rows.sort(key=lambda r: (r["observed_local"], r["site_id"], r["parameter"]))
    # observed_local is MM/DD/YY HH:MM, sort properly
    def key(r):
        try:
            dt = datetime.strptime(r["observed_local"], "%m/%d/%y %H:%M")
        except ValueError:
            dt = datetime.min
        return (dt, r["site_id"], r["parameter"])
    rows.sort(key=key)
    write_csv(path, rows, AQ_FIELDS)
    record("air_quality_hourly", True, f"{ok_files} hourly files read, {len(rows)} rows", len(rows))
    return rows


# ---------------------------------------------------------------------------
# UV
# ---------------------------------------------------------------------------

UV_FIELDS = ["city", "state", "forecast_local", "uv_index", "collected_utc"]


def collect_uv():
    path = DATA / "uv_hourly_forecast.csv"
    old = read_csv(path)
    d = fetch_json("https://data.epa.gov/efservice/getEnvirofactsUVHOURLY/CITY/Olney/STATE/IL/JSON", timeout=60)
    stamp = iso(now_utc())
    new = []
    for r in d:
        new.append({
            "city": r.get("CITY"),
            "state": r.get("STATE"),
            "forecast_local": r.get("DATE_TIME"),
            "uv_index": fmt(num(r.get("UV_VALUE")), 0),
            "collected_utc": stamp,
        })
    # keep first collection of each forecast hour
    seen = {(r["forecast_local"]) for r in old}
    rows = list(old)
    for r in new:
        if r["forecast_local"] not in seen:
            rows.append(r)
            seen.add(r["forecast_local"])
    write_csv(path, rows, UV_FIELDS)
    write_json(DATA / "uv_latest.json", {"city": "Olney", "state": "IL", "collected_utc": stamp, "hours": new})
    record("uv_hourly_forecast", True, f"{len(new)} hours in latest forecast", len(rows))
    return new


# ---------------------------------------------------------------------------
# Rivers
# ---------------------------------------------------------------------------

RIVER_IDS = ["03379500", "03345500", "03346000", "03346500", "03378000", "03380000", "03377500", "03380500"]
RIVER_LATEST_FIELDS = ["site_id", "site_name", "parameter", "parameter_name", "value", "unit", "observed_time", "distance_km_from_olney"]
RIVER_DAILY_FIELDS = ["site_id", "site_name", "date", "discharge_cfs", "gage_height_ft"]


def collect_rivers():
    sites = ",".join(RIVER_IDS)
    d = fetch_json(f"https://waterservices.usgs.gov/nwis/iv/?format=json&sites={sites}&parameterCd=00060,00065&siteStatus=all", timeout=90)
    dist = {s["station_id"]: s for s in STATIONS}
    latest = []
    for t in d["value"]["timeSeries"]:
        src = t["sourceInfo"]
        sid = src["siteCode"][0]["value"]
        vals = t["values"][0]["value"]
        if not vals:
            continue
        last = vals[-1]
        code = t["variable"]["variableCode"][0]["value"]
        unit = t["variable"].get("unit", {}).get("unitCode", "")
        st = dist.get(sid, {})
        dkm = ""
        if isinstance(st.get("latitude"), (int, float)):
            dkm = fmt(haversine_km(OLNEY_LAT, OLNEY_LON, st["latitude"], st["longitude"]), 1)
        latest.append({
            "site_id": sid,
            "site_name": src["siteName"],
            "parameter": code,
            "parameter_name": "discharge_cfs" if code == "00060" else "gage_height_ft" if code == "00065" else t["variable"]["variableName"],
            "value": last.get("value"),
            "unit": unit,
            "observed_time": last.get("dateTime"),
            "distance_km_from_olney": dkm,
        })
    write_csv(DATA / "rivers_latest.csv", latest, RIVER_LATEST_FIELDS)

    path = DATA / "rivers_daily.csv"
    old = read_csv(path)
    end = now_utc().date()
    start = datetime(2000, 1, 1).date() if not old else end - timedelta(days=45)
    dv = fetch_json(
        f"https://waterservices.usgs.gov/nwis/dv/?format=json&sites={sites}&parameterCd=00060,00065&startDT={start.isoformat()}&endDT={end.isoformat()}",
        timeout=180,
    )
    bucket = {}
    for t in dv["value"]["timeSeries"]:
        src = t["sourceInfo"]
        sid = src["siteCode"][0]["value"]
        code = t["variable"]["variableCode"][0]["value"]
        for v in t["values"][0]["value"]:
            day = v["dateTime"][:10]
            key = (sid, day)
            rec = bucket.setdefault(key, {"site_id": sid, "site_name": src["siteName"], "date": day, "discharge_cfs": "", "gage_height_ft": ""})
            val = v.get("value")
            if val in (None, "", "-999999"):
                continue
            if code == "00060":
                rec["discharge_cfs"] = val
            elif code == "00065":
                rec["gage_height_ft"] = val
    new = list(bucket.values())
    rows = merge_rows(old, new, ["site_id", "date"]) if old else new
    rows.sort(key=lambda r: (r["site_id"], r["date"]))
    write_csv(path, rows, RIVER_DAILY_FIELDS)
    record("rivers", True, f"{len(latest)} latest readings, {len(rows)} daily rows", len(rows))
    return latest


# ---------------------------------------------------------------------------
# Alerts and SPC
# ---------------------------------------------------------------------------

def collect_alerts():
    d = fetch_json(f"https://api.weather.gov/alerts/active?point={OLNEY_LAT},{OLNEY_LON}", headers=nws_headers(), timeout=60)
    alerts = []
    for f in d.get("features", []):
        p = f["properties"]
        alerts.append({
            "event": p.get("event"),
            "headline": p.get("headline"),
            "severity": p.get("severity"),
            "urgency": p.get("urgency"),
            "certainty": p.get("certainty"),
            "onset": p.get("onset"),
            "ends": p.get("ends") or p.get("expires"),
            "area": p.get("areaDesc"),
            "sender": p.get("senderName"),
            "description": p.get("description"),
            "instruction": p.get("instruction"),
        })
    payload = {"point": {"latitude": OLNEY_LAT, "longitude": OLNEY_LON}, "retrieved_utc": iso(now_utc()), "count": len(alerts), "alerts": alerts}
    write_json(DATA / "alerts_active.json", payload)
    # append history of distinct alert headlines seen
    hist_path = DATA / "alerts_history.csv"
    old = read_csv(hist_path)
    new = []
    for a in alerts:
        new.append({
            "retrieved_utc": payload["retrieved_utc"],
            "event": a["event"] or "",
            "headline": a["headline"] or "",
            "severity": a["severity"] or "",
            "onset": a["onset"] or "",
            "ends": a["ends"] or "",
            "area": a["area"] or "",
        })
    fields = ["retrieved_utc", "event", "headline", "severity", "onset", "ends", "area"]
    if new:
        rows = old + new
        # drop exact duplicate event+onset+headline
        rows = merge_rows([], rows, ["event", "headline", "onset"])
        write_csv(hist_path, rows, fields)
    elif not hist_path.exists():
        write_csv(hist_path, [], fields)
    record("alerts", True, f"{len(alerts)} active alerts", len(alerts))
    return payload


def collect_spc():
    text = fetch("https://www.spc.noaa.gov/climo/reports/today.csv", timeout=60)
    # sections separated by headers
    rows = []
    kind = None
    for line in text.splitlines():
        if line.startswith("Time,F_Scale"):
            kind = "tornado"
            continue
        if line.startswith("Time,Speed"):
            kind = "wind"
            continue
        if line.startswith("Time,Size"):
            kind = "hail"
            continue
        if not kind or not line.strip():
            continue
        parts = next(csv.reader([line]))
        if len(parts) < 7:
            continue
        try:
            lat = float(parts[5]); lon = float(parts[6])
        except ValueError:
            continue
        dist = haversine_km(OLNEY_LAT, OLNEY_LON, lat, lon)
        if dist > 120:
            continue
        rows.append({
            "report_date_utc": now_utc().strftime("%Y-%m-%d"),
            "kind": kind,
            "time_utc": parts[0],
            "magnitude": parts[1],
            "location": parts[2],
            "county": parts[3],
            "state": parts[4],
            "latitude": parts[5],
            "longitude": parts[6],
            "distance_km_from_olney": fmt(dist, 1),
            "comments": parts[7] if len(parts) > 7 else "",
        })
    fields = ["report_date_utc", "kind", "time_utc", "magnitude", "location", "county", "state", "latitude", "longitude", "distance_km_from_olney", "comments"]
    path = DATA / "storm_reports_near_olney.csv"
    old = read_csv(path)
    merged = merge_rows(old, rows, ["report_date_utc", "kind", "time_utc", "location", "state"]) if old else rows
    write_csv(path, merged, fields)
    write_json(DATA / "storm_reports_today.json", {"retrieved_utc": iso(now_utc()), "radius_km": 120, "reports": rows})
    record("storm_reports", True, f"{len(rows)} reports within 120 km today", len(rows))
    return rows


# ---------------------------------------------------------------------------
# Upper air
# ---------------------------------------------------------------------------

class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = []
        self.cur = None
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag in ("td", "th"):
            self.cur = ""
        if tag == "tr":
            self.cells = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cur is not None:
            self.cells.append(" ".join(self.cur.split()))
            self.cur = None
        if tag == "tr" and self.cells:
            self.rows.append(self.cells)

    def handle_data(self, data):
        if self.cur is not None:
            self.cur += data


UPPER_FIELDS = [
    "station_id", "station_name", "sounding_utc",
    "showalter_index", "lifted_index", "sweat_index", "k_index", "total_totals",
    "mucape_j_kg", "mucin_j_kg", "precipitable_water_mm", "lcl_height_m",
]


def parse_sounding(html, stamp):
    parser = TableParser()
    parser.feed(html)
    vals = {}
    for row in parser.rows:
        if len(row) >= 3 and row[0] in {"SHOW", "LFVT", "SWET", "KINX", "TOTL", "MUCAPE", "MUCIN", "PWAT", "LCLZ", "SLAT", "SLON"}:
            vals[row[0]] = num(row[2])
    if "PWAT" not in vals and "SHOW" not in vals:
        return None
    return {
        "station_id": "74560",
        "station_name": "KILX Lincoln, IL",
        "sounding_utc": stamp,
        "showalter_index": fmt(vals.get("SHOW"), 1),
        "lifted_index": fmt(vals.get("LFVT"), 1),
        "sweat_index": fmt(vals.get("SWET"), 1),
        "k_index": fmt(vals.get("KINX"), 1),
        "total_totals": fmt(vals.get("TOTL"), 1),
        "mucape_j_kg": fmt(vals.get("MUCAPE"), 1),
        "mucin_j_kg": fmt(vals.get("MUCIN"), 1),
        "precipitable_water_mm": fmt(vals.get("PWAT"), 1),
        "lcl_height_m": fmt(vals.get("LCLZ"), 0),
    }


def sounding_url(dt):
    q = dt.strftime("%Y-%m-%d%%20%H:00:00")
    return f"https://weather.uwyo.edu/wsgi/sounding?datetime={q}&id=74560&src=BUFR&type=TEXT:LIST"


def collect_upper_air():
    path = DATA / "upper_air_soundings.csv"
    old = read_csv(path)
    have = {r["sounding_utc"] for r in old}
    now = now_utc()
    # candidate synoptic times
    times = []
    days_back = 7 if not old else 2
    start = (now - timedelta(days=days_back)).replace(hour=0, minute=0, second=0, microsecond=0)
    t = start
    while t <= now:
        if t.hour in (0, 12):
            times.append(t)
        t += timedelta(hours=12)
    new = []
    for dt in times:
        stamp = dt.strftime("%Y-%m-%dT%H:%MZ")
        if stamp in have and old:
            continue
        try:
            html = fetch(sounding_url(dt), timeout=25, retries=1)
        except Exception:
            continue
        rec = parse_sounding(html, stamp)
        if rec:
            new.append(rec)
        time.sleep(0.3)
    rows = merge_rows(old, new, ["station_id", "sounding_utc"]) if old else new
    rows.sort(key=lambda r: r["sounding_utc"])
    write_csv(path, rows, UPPER_FIELDS)
    record("upper_air_soundings", True, f"{len(rows)} soundings, latest {rows[-1]['sounding_utc'] if rows else 'none'}", len(rows))
    return rows


# ---------------------------------------------------------------------------
# Forecast, frost outlook, spray screening
# ---------------------------------------------------------------------------

def parse_valid(valid):
    start, dur = valid.split("/")
    st = datetime.fromisoformat(start)
    return st


def collect_forecast():
    fc = fetch_json("https://api.weather.gov/gridpoints/ILX/104,10/forecast", headers=nws_headers(), timeout=60)
    periods = []
    for p in fc["properties"]["periods"]:
        periods.append({
            "name": p.get("name"),
            "start": p.get("startTime"),
            "end": p.get("endTime"),
            "is_daytime": p.get("isDaytime"),
            "temperature_f": p.get("temperature"),
            "wind_speed": p.get("windSpeed"),
            "wind_direction": p.get("windDirection"),
            "precip_probability_pct": (p.get("probabilityOfPrecipitation") or {}).get("value"),
            "short_forecast": p.get("shortForecast"),
            "detailed_forecast": p.get("detailedForecast"),
        })
    write_json(DATA / "forecast_periods.json", {"updated": fc["properties"].get("updateTime") or fc["properties"].get("updated"), "grid": "ILX/104,10", "periods": periods})

    hourly = fetch_json("https://api.weather.gov/gridpoints/ILX/104,10/forecast/hourly", headers=nws_headers(), timeout=60)
    hours = []
    for p in hourly["properties"]["periods"]:
        wind = p.get("windSpeed") or ""
        m = re.findall(r"\d+", wind)
        wind_mph = None
        if m:
            wind_mph = sum(int(x) for x in m) / len(m)
        hours.append({
            "start": p.get("startTime"),
            "temperature_f": p.get("temperature"),
            "wind_mph": None if wind_mph is None else round(wind_mph, 1),
            "wind_speed_text": wind,
            "wind_direction": p.get("windDirection"),
            "relative_humidity_pct": (p.get("relativeHumidity") or {}).get("value"),
            "dewpoint_f": None if (p.get("dewpoint") or {}).get("value") is None else round(c_to_f(p["dewpoint"]["value"]), 1),
            "precip_probability_pct": (p.get("probabilityOfPrecipitation") or {}).get("value"),
            "short_forecast": p.get("shortForecast"),
        })
    write_json(DATA / "forecast_hourly.json", {"grid": "ILX/104,10", "hours": hours})
    record("forecast", True, f"{len(periods)} periods, {len(hours)} hourly", len(periods))
    return periods, hours


def spray_screen(hours):
    """Transparent screening of forecast hours. Not a spray recommendation."""
    out = []
    for h in hours[:72]:
        wind = h.get("wind_mph")
        rh = h.get("relative_humidity_pct")
        pop = h.get("precip_probability_pct")
        reasons = []
        ok = True
        if wind is None:
            ok = False
            reasons.append("wind missing")
        else:
            if wind < 3:
                ok = False
                reasons.append("wind under 3 mph")
            elif wind > 10:
                ok = False
                reasons.append("wind over 10 mph")
        if pop is None:
            pass
        elif pop >= 30:
            ok = False
            reasons.append("precipitation chance 30% or higher")
        if rh is not None and rh < 40:
            ok = False
            reasons.append("relative humidity under 40%")
        label = "within screening range" if ok else "outside screening range"
        out.append({
            "start": h["start"],
            "temperature_f": h.get("temperature_f"),
            "wind_mph": wind,
            "relative_humidity_pct": rh,
            "precip_probability_pct": pop,
            "screening": label,
            "notes": "; ".join(reasons),
        })
    fields = ["start", "temperature_f", "wind_mph", "relative_humidity_pct", "precip_probability_pct", "screening", "notes"]
    write_csv(DATA / "spray_fieldwork_screening.csv", out, fields)
    return out


def frost_outlook(periods):
    nights = []
    for p in periods:
        if p.get("is_daytime"):
            continue
        t = p.get("temperature_f")
        risk = "none"
        if t is not None and t <= 28:
            risk = "hard freeze possible"
        elif t is not None and t <= 32:
            risk = "frost or freeze possible"
        elif t is not None and t <= 36:
            risk = "near frost"
        nights.append({
            "name": p.get("name"),
            "start": p.get("start"),
            "low_f": t,
            "risk": risk,
            "short_forecast": p.get("short_forecast"),
        })
    write_json(DATA / "frost_outlook.json", {
        "note": "Nighttime lows from the NWS forecast for grid ILX 104,10. Thresholds: 36 F near frost, 32 F frost or freeze, 28 F hard freeze.",
        "nights": nights,
    })
    return nights


# ---------------------------------------------------------------------------
# Sun and moon (calculated)
# ---------------------------------------------------------------------------

def sun_times(date, lat, lon, tz):
    # NOAA solar calculator equations. Returns local datetimes.
    n = date.timetuple().tm_yday
    gamma = 2 * math.pi / 365 * (n - 1)
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma) - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma))
    decl = 0.006918 - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma) - 0.006758 * math.cos(2 * gamma) + 0.000907 * math.sin(2 * gamma) - 0.002697 * math.cos(3 * gamma) + 0.00148 * math.sin(3 * gamma)
    latr = math.radians(lat)
    def hour_angle(zenith):
        cos_ha = (math.cos(math.radians(zenith)) / (math.cos(latr) * math.cos(decl))) - math.tan(latr) * math.tan(decl)
        if cos_ha > 1 or cos_ha < -1:
            return None
        return math.degrees(math.acos(cos_ha))
    ha = hour_angle(90.833)
    if ha is None:
        return None, None, None
    # solar noon UTC minutes
    noon_min = 720 - 4 * lon - eqtime
    rise_min = noon_min - ha * 4
    set_min = noon_min + ha * 4
    def to_local(minutes):
        utc_dt = datetime(date.year, date.month, date.day, tzinfo=timezone.utc) + timedelta(minutes=minutes)
        return utc_dt.astimezone(tz)
    rise = to_local(rise_min)
    sett = to_local(set_min)
    noon = to_local(noon_min)
    return rise, sett, noon


def moon_phase(dt):
    # Approximate phase from synodic month, reference new moon 2000-01-06 18:14 UTC.
    ref = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)
    synodic = 29.530588853
    days = (dt - ref).total_seconds() / 86400
    age = days % synodic
    frac = age / synodic
    illum = (1 - math.cos(2 * math.pi * frac)) / 2
    names = [
        (0.033, "New moon"),
        (0.216, "Waxing crescent"),
        (0.283, "First quarter"),
        (0.466, "Waxing gibbous"),
        (0.533, "Full moon"),
        (0.716, "Waning gibbous"),
        (0.783, "Last quarter"),
        (0.966, "Waning crescent"),
        (1.01, "New moon"),
    ]
    name = "New moon"
    for edge, label in names:
        if frac < edge:
            name = label
            break
    return {"phase": name, "age_days": round(age, 2), "illumination_pct": round(illum * 100, 1)}


def collect_sun_moon():
    today = datetime.now(CT).date()
    rows = []
    for i in range(0, 16):
        day = today + timedelta(days=i)
        rise, sett, noon = sun_times(day, OLNEY_LAT, OLNEY_LON, CT)
        phase = moon_phase(datetime(day.year, day.month, day.day, 18, 0, tzinfo=timezone.utc))
        daylight = None
        if rise and sett:
            daylight = (sett - rise).total_seconds() / 3600
        rows.append({
            "date": day.isoformat(),
            "sunrise_local": rise.strftime("%H:%M") if rise else "",
            "sunset_local": sett.strftime("%H:%M") if sett else "",
            "solar_noon_local": noon.strftime("%H:%M") if noon else "",
            "daylight_hours": fmt(daylight, 2),
            "moon_phase": phase["phase"],
            "moon_age_days": fmt(phase["age_days"], 2),
            "moon_illumination_pct": fmt(phase["illumination_pct"], 1),
            "timezone": "America/Chicago",
            "method": "calculated NOAA solar equations; moon phase approximate",
        })
    fields = ["date", "sunrise_local", "sunset_local", "solar_noon_local", "daylight_hours", "moon_phase", "moon_age_days", "moon_illumination_pct", "timezone", "method"]
    write_csv(DATA / "sun_moon.csv", rows, fields)
    record("sun_moon", True, f"{rows[0]['date']} to {rows[-1]['date']}", len(rows))
    return rows


# ---------------------------------------------------------------------------
# Growing degree days and frost dates
# ---------------------------------------------------------------------------

def gdd_corn(tmax, tmin):
    if tmax is None or tmin is None:
        return None
    hi = min(tmax, 86.0)
    lo = max(tmin, 50.0)
    return max(0.0, (hi + lo) / 2.0 - 50.0)


def gdd_base(tmax, tmin, base):
    if tmax is None or tmin is None:
        return None
    return max(0.0, (tmax + tmin) / 2.0 - base)


def collect_gdd(ghcn_rows, airport_rows):
    fields = ["date", "source_station", "tmax_f", "tmin_f", "gdd_corn_50_86", "gdd_base50", "gdd_base40", "cumulative_gdd_corn_calendar_year"]
    rows = []
    # Prefer Olney 2S when both temps exist; otherwise airport daily.
    by_date = {}
    for r in ghcn_rows:
        tmax, tmin = num(r["tmax_f"]), num(r["tmin_f"])
        if tmax is None or tmin is None:
            continue
        by_date[r["date"]] = ("USC00116446 OLNEY 2 S", tmax, tmin)
    for r in airport_rows:
        if r["date"] in by_date:
            continue
        tmax, tmin = num(r["tmax_f"]), num(r["tmin_f"])
        if tmax is None or tmin is None:
            continue
        by_date[r["date"]] = ("KOLY Olney-Noble Airport", tmax, tmin)
    cum = 0.0
    year = None
    for day in sorted(by_date):
        src, tmax, tmin = by_date[day]
        y = day[:4]
        if y != year:
            year = y
            cum = 0.0
        g = gdd_corn(tmax, tmin)
        cum += g
        rows.append({
            "date": day,
            "source_station": src,
            "tmax_f": fmt(tmax, 1),
            "tmin_f": fmt(tmin, 1),
            "gdd_corn_50_86": fmt(g, 1),
            "gdd_base50": fmt(gdd_base(tmax, tmin, 50), 1),
            "gdd_base40": fmt(gdd_base(tmax, tmin, 40), 1),
            "cumulative_gdd_corn_calendar_year": fmt(cum, 1),
        })
    write_csv(DATA / "growing_degree_days.csv", rows, fields)
    record("growing_degree_days", True, f"{rows[0]['date']} to {rows[-1]['date']}" if rows else "empty", len(rows))
    return rows


def doy(date_s):
    d = datetime.strptime(date_s, "%Y-%m-%d")
    return d.timetuple().tm_yday


def collect_frost(ghcn_rows):
    # Spring: last date Jan 1-Jul 31 with tmin <= threshold.
    # Fall: first date Aug 1-Dec 31 with tmin <= threshold.
    by_year = {}
    for r in ghcn_rows:
        tmin = num(r["tmin_f"])
        if tmin is None:
            continue
        by_year.setdefault(r["date"][:4], []).append((r["date"], tmin))
    rows = []
    for year in sorted(by_year):
        items = by_year[year]
        rec = {"year": year, "station_id": "USC00116446", "station_name": "OLNEY 2 S, IL US"}
        for thr, label in ((32, "frost_32f"), (28, "freeze_28f")):
            spring = [d for d, t in items if d[5:] <= "07-31" and t <= thr]
            fall = [d for d, t in items if d[5:] >= "08-01" and t <= thr]
            rec[f"last_spring_{label}"] = spring[-1] if spring else ""
            rec[f"first_fall_{label}"] = fall[0] if fall else ""
            if spring and fall:
                rec[f"growing_season_days_{label}"] = str((datetime.strptime(fall[0], "%Y-%m-%d") - datetime.strptime(spring[-1], "%Y-%m-%d")).days)
            else:
                rec[f"growing_season_days_{label}"] = ""
        rows.append(rec)
    fields = [
        "year", "station_id", "station_name",
        "last_spring_frost_32f", "first_fall_frost_32f", "growing_season_days_frost_32f",
        "last_spring_freeze_28f", "first_fall_freeze_28f", "growing_season_days_freeze_28f",
    ]
    write_csv(DATA / "frost_dates.csv", rows, fields)

    def median_md(values):
        vals = sorted(v[5:] for v in values if v)
        if not vals:
            return ""
        return vals[len(vals) // 2]

    recent = [r for r in rows if r["year"] >= "1991" and r["year"] <= "2020"]
    summary = {
        "station_id": "USC00116446",
        "station_name": "OLNEY 2 S, IL US",
        "period": "1991-2020",
        "method": "Last spring date and first fall date with daily minimum temperature at or below the threshold, from GHCN-Daily. Median month-day across 1991-2020.",
        "median_last_spring_frost_32f": median_md([r["last_spring_frost_32f"] for r in recent]),
        "median_first_fall_frost_32f": median_md([r["first_fall_frost_32f"] for r in recent]),
        "median_last_spring_freeze_28f": median_md([r["last_spring_freeze_28f"] for r in recent]),
        "median_first_fall_freeze_28f": median_md([r["first_fall_freeze_28f"] for r in recent]),
        "years_used": len(recent),
    }
    write_json(DATA / "frost_summary.json", summary)
    record("frost_dates", True, f"{len(rows)} years", len(rows))
    return summary


# ---------------------------------------------------------------------------
# USDA county crop estimates
# ---------------------------------------------------------------------------

CROP_FIELDS = ["crop", "year", "county", "area_planted_acres", "area_harvested_acres", "yield_per_acre", "yield_unit", "production", "production_unit", "source_url", "released"]


def pdf_text(url):
    raw = fetch(url, timeout=90, binary=True)
    import subprocess, tempfile
    with tempfile.NamedTemporaryFile(suffix=".pdf") as fh:
        fh.write(raw)
        fh.flush()
        out = subprocess.check_output(["pdftotext", "-layout", fh.name, "-"], timeout=60)
    return out.decode("utf-8", "replace")


def parse_richland_crop(text):
    for line in text.splitlines():
        if re.match(r"\s*Richland\s*\.", line):
            nums = re.findall(r"[\d,]+(?:\.\d+)?", line.split("Richland", 1)[1])
            nums = [n.replace(",", "") for n in nums]
            if len(nums) >= 4:
                return nums[:4]
    return None


def collect_crops():
    index_url = "https://www.nass.usda.gov/statistics-by-state/illinois/publications/county-estimates"
    html = fetch(index_url, timeout=60)
    links = re.findall(r'href="([^"]+County_Estimates[^"]+\.pdf)"', html, re.I)
    links += re.findall(r'href="([^"]+Production-by-County\.pdf)"', html, re.I)
    abs_links = []
    for href in links:
        if href.startswith("/"):
            href = "https://www.nass.usda.gov" + href
        abs_links.append(href)
    wanted = []
    for href in sorted(set(abs_links)):
        low = href.lower()
        if "yield-map" in low or "map" in low:
            continue
        crop = None
        if "corn" in low:
            crop = "Corn"
        elif "soybean" in low:
            crop = "Soybeans"
        elif "wheat" in low:
            crop = "Winter wheat"
        if crop:
            wanted.append((crop, href))
    rows = []
    for crop, href in wanted:
        try:
            text = pdf_text(href)
        except Exception as e:
            print("crop pdf failed", href, e)
            continue
        nums = parse_richland_crop(text)
        if not nums:
            continue
        year = None
        m = re.search(r"Illinois:\s*(\d{4})", text)
        if not m:
            m = re.search(r"(20\d{2})", text)
        if m:
            year = m.group(1)
        rel = ""
        rm = re.search(r"Released\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})", text)
        if rm:
            rel = rm.group(1)
        rows.append({
            "crop": crop,
            "year": year or "",
            "county": "Richland County, IL",
            "area_planted_acres": nums[0],
            "area_harvested_acres": nums[1],
            "yield_per_acre": nums[2],
            "yield_unit": "bushels",
            "production": nums[3],
            "production_unit": "bushels",
            "source_url": href,
            "released": rel,
        })
    rows.sort(key=lambda r: (r["crop"], r["year"]))
    if not rows:
        raise RuntimeError("no Richland County crop rows parsed")
    write_csv(DATA / "usda_crop_estimates_richland.csv", rows, CROP_FIELDS)
    record("usda_crops", True, f"{len(rows)} county estimates", len(rows))
    return rows


# ---------------------------------------------------------------------------
# Rainfall totals for agriculture
# ---------------------------------------------------------------------------

def collect_rain_totals():
    coco = read_csv(DATA / "precipitation_cocorahs.csv")
    ghcn = read_csv(DATA / "climate_daily_olney_2s.csv")
    today = datetime.now(CT).date()
    def sum_window(rows, station, days, field="prcp_in"):
        start = today - timedelta(days=days)
        total = 0.0
        n = 0
        last = ""
        for r in rows:
            if r.get("station_id") != station:
                continue
            if r["date"] > today.isoformat():
                continue
            if r["date"] < start.isoformat():
                continue
            v = num(r.get(field))
            if v is None:
                continue
            total += v
            n += 1
            last = max(last, r["date"])
        return {"total_in": round(total, 2), "days_with_data": n, "last_date": last}
    def ytd(rows, station, year):
        total = 0.0
        n = 0
        last = ""
        for r in rows:
            if r.get("station_id") != station:
                continue
            if not r["date"].startswith(str(year)):
                continue
            v = num(r.get("prcp_in"))
            if v is None:
                continue
            total += v
            n += 1
            last = max(last, r["date"])
        return {"total_in": round(total, 2), "days_with_data": n, "last_date": last}
    payload = {
        "note": "Totals sum reported daily precipitation only. Missing days are not filled in.",
        "cocorahs_olney_1_5_ne": {
            "station_id": "US1ILRC0006",
            "last_7_days": sum_window(coco, "US1ILRC0006", 7),
            "last_30_days": sum_window(coco, "US1ILRC0006", 30),
            "year_to_date": ytd(coco, "US1ILRC0006", today.year),
        },
        "olney_2s": {
            "station_id": "USC00116446",
            "note": "GHCN-Daily record for this station currently ends 2026-07-07.",
            "year_to_date": ytd(ghcn, "USC00116446", today.year),
        },
    }
    write_json(DATA / "rainfall_totals.json", payload)
    record("rainfall_totals", True, "computed from stored precipitation", 1)
    return payload


# ---------------------------------------------------------------------------
# latest.json for the web page
# ---------------------------------------------------------------------------

def last_row(path):
    rows = read_csv(DATA / path)
    return rows[-1] if rows else None


def build_latest(current, forecast_periods, hours, alerts, sun_rows, frost_summary, rain, crops, aq_rows, uv_hours, rivers, upper, drought_rows, soil_rows, screening, frost_nights, storms):
    def tail(path, n):
        rows = read_csv(DATA / path)
        return rows[-n:]
    soil_last = None
    for r in reversed(soil_rows or []):
        if r.get("root_zone_soil_wetness") or r.get("soil_temp_layer1_f"):
            soil_last = r
            break
    drought_last = drought_rows[-1] if drought_rows else None
    upper_last = upper[-1] if upper else None
    gdd = read_csv(DATA / "growing_degree_days.csv")
    gdd_year = [r for r in gdd if r["date"].startswith(str(datetime.now(CT).year))]
    stations = read_csv(DATA / "stations.csv")
    latest = {
        "dataset": "Olney, Illinois open dataset",
        "publisher": "Aerostratospheric",
        "page": "https://www.aerostratospheric.com/olney-data.html",
        "github": "https://github.com/Midwest-Stratospheric/olney-il-data",
        "huggingface": "https://huggingface.co/datasets/aerostratospheric/olney-il-data",
        "generated_utc": iso(now_utc()),
        "reference_point": {"name": "Olney, Illinois", "latitude": OLNEY_LAT, "longitude": OLNEY_LON, "timezone": "America/Chicago"},
        "aerostratospheric_station_note": "Aerostratospheric does not operate a public observing station in Olney. The fixed ground weather station is Aerostratospheric Fixed Weather Station KILCASEY47 in Casey, Illinois, about 64 km from Olney, and it is not used as an Olney observation in this dataset. The Olney corporate office address is already published on midwestsds.com and is not an observing site.",
        "current": current,
        "forecast_periods": forecast_periods,
        "forecast_hourly": hours[:48] if hours else [],
        "alerts": alerts,
        "sun_moon": sun_rows[:8] if sun_rows else [],
        "frost_summary": frost_summary,
        "frost_outlook": frost_nights,
        "rainfall": rain,
        "crops": crops,
        "air_quality_recent": (aq_rows or [])[-40:],
        "uv_forecast": uv_hours,
        "rivers_latest": rivers,
        "upper_air_latest": upper_last,
        "drought_latest": drought_last,
        "drought_recent": (drought_rows or [])[-104:],
        "soil_latest": soil_last,
        "soil_recent": (soil_rows or [])[-120:],
        "spray_screening": screening,
        "storm_reports_today": storms,
        "gdd_this_year": gdd_year[-10:],
        "gdd_latest": gdd[-1] if gdd else None,
        "stations": stations,
        "status": STATUS,
        "downloads": {
            "latest_json": "data/latest.json",
            "hourly_recent": "data/observations_hourly_recent.csv",
            "hourly_full_parquet": "data/observations_hourly.parquet",
            "climate_daily": "data/climate_daily_olney_2s.csv",
            "airport_daily": "data/airport_daily.csv",
            "cocorahs": "data/precipitation_cocorahs.csv",
            "normals": "data/climate_normals_daily.csv",
            "soil": "data/soil_et_daily.csv",
            "drought": "data/drought_weekly_richland.csv",
            "air_quality": "data/air_quality_hourly.csv",
            "uv": "data/uv_hourly_forecast.csv",
            "rivers_daily": "data/rivers_daily.csv",
            "gdd": "data/growing_degree_days.csv",
            "frost": "data/frost_dates.csv",
            "upper_air": "data/upper_air_soundings.csv",
            "crops": "data/usda_crop_estimates_richland.csv",
            "stations": "data/stations.csv",
        },
    }
    write_json(DATA / "latest.json", latest)
    write_json(DATA / "status.json", {"generated_utc": latest["generated_utc"], "sources": STATUS})


def write_hourly_recent():
    path = DATA / "observations_hourly.csv"
    if not path.exists():
        return
    rows = read_csv(path)
    if not rows:
        return
    cutoff = (now_utc() - timedelta(days=60)).strftime("%Y-%m-%dT%H:%M:%SZ")
    recent = [r for r in rows if r["valid_utc"] >= cutoff]
    write_csv(DATA / "observations_hourly_recent.csv", recent, HOURLY_FIELDS)
    archive = DATA / "observations_hourly.parquet"
    marker = DATA / "observations_hourly_archive.json"
    today = now_utc().date().isoformat()
    previous = {}
    if marker.exists():
        previous = json.loads(marker.read_text())
    # The full archive changes once a day to limit repository growth.
    # Every incremental run combines it with the hourly recent file.
    if not archive.exists() or previous.get("updated_date") != today:
        try:
            import pyarrow.csv as pacsv
            import pyarrow.parquet as pq
            table = pacsv.read_csv(path)
            pq.write_table(table, archive, compression="zstd")
            write_json(marker, {"updated_date": today, "rows": len(rows), "first": rows[0]["valid_utc"], "last": rows[-1]["valid_utc"]})
        except ImportError:
            print("pyarrow not installed; keeping full hourly CSV")
            return
    path.unlink()


def write_parquet():
    try:
        import pyarrow.csv as pacsv
        import pyarrow.parquet as pq
    except ImportError:
        print("pyarrow not installed; skipping parquet")
        return
    for csv_path in sorted(DATA.glob("*.csv")):
        try:
            table = pacsv.read_csv(csv_path)
            pq.write_table(table, csv_path.with_suffix(".parquet"))
        except Exception as e:
            print("parquet failed", csv_path.name, e)


def main():
    fill_aq_coords()
    write_csv(DATA / "stations.csv", station_rows(), [
        "station_id", "name", "kind", "latitude", "longitude", "distance_km_from_olney", "distance_mi_from_olney", "used_for", "reference_point",
    ])

    current = None
    def _cur():
        nonlocal current
        current = collect_current()
    guarded("current_observation", _cur)
    if current is None and (DATA / "current_observation.json").exists():
        current = json.loads((DATA / "current_observation.json").read_text())

    guarded("observations_hourly", collect_hourly)
    ghcn = []
    def _ghcn():
        nonlocal ghcn
        ghcn = collect_ghcn()
    guarded("climate_daily_olney_2s", _ghcn)
    if not ghcn:
        ghcn = read_csv(DATA / "climate_daily_olney_2s.csv")
    guarded("precipitation_cocorahs", collect_cocorahs)
    guarded("climate_normals_daily", collect_normals)
    airport = []
    def _air():
        nonlocal airport
        airport = collect_airport_daily()
    guarded("airport_daily", _air)
    if not airport:
        airport = read_csv(DATA / "airport_daily.csv")

    soil = []
    def _soil():
        nonlocal soil
        soil = collect_power()
    guarded("soil_et_daily", _soil)
    if not soil:
        soil = read_csv(DATA / "soil_et_daily.csv")

    drought = []
    def _dr():
        nonlocal drought
        drought = collect_drought()
    guarded("drought_weekly_richland", _dr)
    if not drought:
        drought = read_csv(DATA / "drought_weekly_richland.csv")

    aq = []
    def _aq():
        nonlocal aq
        aq = collect_air_quality()
    guarded("air_quality_hourly", _aq)
    if not aq:
        aq = read_csv(DATA / "air_quality_hourly.csv")

    uv = []
    def _uv():
        nonlocal uv
        uv = collect_uv()
    guarded("uv_hourly_forecast", _uv)

    rivers = []
    def _rv():
        nonlocal rivers
        rivers = collect_rivers()
    guarded("rivers", _rv)

    alerts = {"count": 0, "alerts": []}
    def _al():
        nonlocal alerts
        alerts = collect_alerts()
    guarded("alerts", _al)

    storms = []
    def _sp():
        nonlocal storms
        storms = collect_spc()
    guarded("storm_reports", _sp)

    upper = []
    def _up():
        nonlocal upper
        upper = collect_upper_air()
    guarded("upper_air_soundings", _up)
    if not upper:
        upper = read_csv(DATA / "upper_air_soundings.csv")

    periods, hours = [], []
    def _fc():
        nonlocal periods, hours
        periods, hours = collect_forecast()
    guarded("forecast", _fc)
    screening = spray_screen(hours) if hours else []
    frost_nights = frost_outlook(periods) if periods else []

    sun_rows = []
    def _sun():
        nonlocal sun_rows
        sun_rows = collect_sun_moon()
    guarded("sun_moon", _sun)

    guarded("growing_degree_days", lambda: collect_gdd(ghcn, airport))
    frost_summary = {}
    def _fr():
        nonlocal frost_summary
        frost_summary = collect_frost(ghcn)
    guarded("frost_dates", _fr)

    crops = []
    def _cr():
        nonlocal crops
        crops = collect_crops()
    guarded("usda_crops", _cr)
    if not crops:
        crops = read_csv(DATA / "usda_crop_estimates_richland.csv")

    rain = {}
    def _rain():
        nonlocal rain
        rain = collect_rain_totals()
    guarded("rainfall_totals", _rain)

    # refresh station distances after AQ coordinates
    write_csv(DATA / "stations.csv", station_rows(), [
        "station_id", "name", "kind", "latitude", "longitude", "distance_km_from_olney", "distance_mi_from_olney", "used_for", "reference_point",
    ])

    build_latest(current, periods, hours, alerts, sun_rows, frost_summary, rain, crops, aq, uv, rivers, upper, drought, soil, screening, frost_nights, storms)
    write_hourly_recent()
    write_parquet()
    failed = [k for k, v in STATUS.items() if not v.get("ok")]
    print(json.dumps(STATUS, indent=2))
    if failed:
        print("FAILED SOURCES:", ", ".join(failed))
    # Fail the run only if core current observation and climate history both failed.
    if not (DATA / "latest.json").exists():
        sys.exit(1)


if __name__ == "__main__":
    main()
