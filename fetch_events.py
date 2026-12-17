#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Recolector de eventos naturales destructivos para Peru (ultimas 24 horas).

Fuentes:
  - Oficiales: IGP (CENSIS), USGS, GDACS, NASA EONET, y NASA FIRMS (opcional).
  - Noticias (por verificar): Google News RSS y RPP RSS, geolocalizadas por
    coincidencia de regiones/ciudades principales del Peru.

Salida:
  - data/eventos_peru_24h.geojson
  - data/resumen.json
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import requests

# Bounding box aproximado de Peru (incluye franja costera/marina cercana)
PERU_BBOX = (-82.0, -18.6, -68.4, 0.2)  # (min_lon, min_lat, max_lon, max_lat)
TZ_PERU = timezone(timedelta(hours=-5))
HEADERS = {"User-Agent": "MapaEventosPeru/1.0 (+https://localhost)"}
TIMEOUT = 15

# Regiones y ciudades clave de Peru para ubicar noticias de forma aproximada
# (orden: primero lugares mas especificos, luego departamentos)
PERU_PLACES: list[tuple[str, float, float]] = [
    ("chaclacayo", -76.768, -11.976),
    ("chosica", -76.700, -11.943),
    ("lurigancho", -76.700, -11.943),
    ("san juan de lurigancho", -76.999, -11.985),
    ("villa maria del triunfo", -76.943, -12.163),
    ("cieneguilla", -76.815, -12.116),
    ("punta hermosa", -76.824, -12.333),
    ("santa eulalia", -76.663, -11.901),
    ("matucana", -76.386, -11.844),
    ("huarochiri", -76.233, -12.138),
    ("canete", -76.387, -13.076),
    ("huaral", -77.207, -11.495),
    ("huacho", -77.606, -11.106),
    ("barranca", -77.761, -10.751),
    ("yauyos", -75.916, -12.459),
    ("machu picchu", -72.545, -13.163),
    ("quillabamba", -72.693, -12.866),
    ("sicuani", -71.226, -14.269),
    ("urubamba", -72.116, -13.304),
    ("la convencion", -72.900, -12.700),
    ("chinchero", -72.049, -13.390),
    ("nasca", -74.939, -14.835),
    ("nazca", -74.939, -14.835),
    ("pisco", -76.203, -13.710),
    ("chincha", -76.132, -13.410),
    ("palpa", -75.185, -14.534),
    ("camana", -72.711, -16.623),
    ("mollendo", -72.015, -17.023),
    ("islay", -72.015, -17.023),
    ("caylloma", -71.770, -15.639),
    ("chivay", -71.601, -15.638),
    ("caraveli", -73.366, -15.772),
    ("castilla", -72.470, -16.070),
    ("condesuyos", -72.651, -15.839),
    ("juliaca", -70.133, -15.499),
    ("sandia", -69.423, -14.349),
    ("carabaya", -70.425, -14.068),
    ("ilave", -69.635, -16.085),
    ("sullana", -80.685, -4.904),
    ("talara", -81.272, -4.577),
    ("paita", -81.114, -5.089),
    ("sechura", -80.822, -5.557),
    ("morropon", -79.969, -5.182),
    ("chulucanas", -80.163, -5.093),
    ("huancabamba", -79.450, -5.239),
    ("ayabaca", -79.715, -4.640),
    ("chiclayo", -79.840, -6.771),
    ("ferrenafe", -79.789, -6.639),
    ("chimbote", -78.578, -9.075),
    ("huaraz", -77.529, -9.528),
    ("casma", -78.310, -9.474),
    ("huarmey", -78.152, -10.068),
    ("caraz", -77.810, -9.047),
    ("yungay", -77.745, -9.139),
    ("tarapoto", -76.365, -6.487),
    ("moyobamba", -76.971, -6.034),
    ("juanjui", -76.727, -7.178),
    ("tocache", -76.512, -8.188),
    ("rioja", -77.167, -6.057),
    ("iquitos", -73.252, -3.749),
    ("yurimaguas", -76.103, -5.902),
    ("nauta", -73.576, -4.506),
    ("pucallpa", -74.553, -8.379),
    ("aguatia", -75.510, -9.038),
    ("aguatya", -75.510, -9.038),
    ("aguaytia", -75.510, -9.038),
    ("atalaya", -73.760, -10.733),
    ("puerto maldonado", -69.189, -12.593),
    ("huancayo", -75.205, -12.065),
    ("satipo", -74.638, -11.253),
    ("chanchamayo", -75.330, -11.055),
    ("la merced", -75.330, -11.055),
    ("pichanaki", -74.872, -10.927),
    ("tarma", -75.689, -11.419),
    ("la oroya", -75.899, -11.519),
    ("jauja", -75.499, -11.775),
    ("oxapampa", -75.402, -10.577),
    ("pozuzo", -75.552, -10.070),
    ("villa rica", -75.269, -10.739),
    ("tingo maria", -75.997, -9.295),
    ("leoncio prado", -75.997, -9.295),
    ("jaen", -78.808, -5.708),
    ("san ignacio", -79.005, -5.146),
    ("chota", -78.649, -6.562),
    ("cutervo", -78.818, -6.379),
    ("celendin", -78.148, -6.866),
    ("bambamarca", -78.518, -6.680),
    ("trujillo", -79.029, -8.112),
    ("pacasmayo", -79.571, -7.401),
    ("chepen", -79.429, -7.227),
    ("viru", -78.752, -8.417),
    ("pataz", -77.614, -7.737),
    ("huamachuco", -78.049, -7.812),
    ("otuzco", -78.564, -7.904),
    ("chachapoyas", -77.869, -6.231),
    ("bagua grande", -78.440, -5.756),
    ("bagua", -78.531, -5.637),
    ("utcubamba", -78.440, -5.756),
    ("abancay", -72.881, -13.634),
    ("andahuaylas", -73.387, -13.656),
    ("huamanga", -74.223, -13.158),
    ("puquio", -74.124, -14.694),
    ("huanta", -74.248, -12.939),
    ("ilo", -71.337, -17.639),
    ("sanchez cerro", -70.970, -16.650),
    ("ubinas", -70.903, -16.355),
    ("sabancaya", -71.857, -15.787),
    ("misti", -71.409, -16.294),
    ("zarumilla", -80.273, -3.503),
    ("callao", -77.118, -12.056),
    # 24 departamentos
    ("amazonas", -77.869, -6.231),
    ("ancash", -77.529, -9.528),
    ("apurimac", -72.881, -13.634),
    ("arequipa", -71.537, -16.409),
    ("ayacucho", -74.223, -13.158),
    ("cajamarca", -78.513, -7.161),
    ("cusco", -71.967, -13.532),
    ("cuzco", -71.967, -13.532),
    ("huancavelica", -74.976, -12.786),
    ("huanuco", -76.242, -9.930),
    ("ica", -75.728, -14.068),
    ("junin", -75.205, -12.065),
    ("la libertad", -79.029, -8.112),
    ("lambayeque", -79.840, -6.771),
    ("lima", -77.043, -12.046),
    ("loreto", -73.252, -3.749),
    ("madre de dios", -69.189, -12.593),
    ("moquegua", -70.935, -17.198),
    ("pasco", -76.256, -10.683),
    ("piura", -80.632, -5.194),
    ("puno", -70.021, -15.840),
    ("san martin", -76.971, -6.034),
    ("tacna", -70.246, -18.006),
    ("tumbes", -80.451, -3.567),
    ("ucayali", -74.553, -8.379),
]

CATEGORY_KEYWORDS: list[tuple[str, list[str]]] = [
    ("huaico_deslizamiento", ["huaico", "huayco", "deslizamiento", "aluvion", "derrumbe", "alud", "quebrada", "desprendimiento"]),
    ("inundacion", ["inundacion", "inundaciones", "desborde", "crecida", "anegamiento", "lluvias intensas", "desbordamiento"]),
    ("sismo", ["sismo", "terremoto", "temblor", "movimiento telurico", "replica", "tsunami", "maremoto"]),
    ("incendio", ["incendio forestal", "incendios forestales", "quema de pastizales", "fuego forestal", "incendio en"]),
    ("volcan", ["volcan", "erupcion", "ceniza", "ubinas", "sabancaya", "misti", "lahar"]),
    ("tormenta", ["tormenta", "granizada", "nevada", "helada", "vendaval", "vientos fuertes", "oleaje anomalo", "rayo"]),
]


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text.lower()).strip()


def in_peru_bbox(lon: float, lat: float) -> bool:
    min_lon, min_lat, max_lon, max_lat = PERU_BBOX
    return min_lon <= lon <= max_lon and min_lat <= lat <= max_lat


def make_id(prefix: str, raw: str) -> str:
    digest = hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()[:12]
    return f"{prefix}_{digest}"


def to_feature(
    *,
    event_id: str,
    capa: str,
    categoria: str,
    titulo: str,
    descripcion: str,
    fuente: str,
    confiabilidad: str,
    severidad: str,
    dt_utc: datetime,
    lon: float,
    lat: float,
    url: str = "",
    ubicacion_aproximada: bool = False,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    dt_utc = dt_utc.astimezone(timezone.utc)
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [round(float(lon), 5), round(float(lat), 5)]},
        "properties": {
            "id": event_id,
            "capa": capa,
            "categoria": categoria,
            "titulo": titulo.strip(),
            "descripcion": descripcion.strip(),
            "fuente": fuente,
            "confiabilidad": confiabilidad,
            "severidad": severidad,
            "fecha_utc": dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "fecha_peru": dt_utc.astimezone(TZ_PERU).strftime("%Y-%m-%d %H:%M:%S"),
            "url": url,
            "ubicacion_aproximada": ubicacion_aproximada,
            "metadata": metadata or {},
        },
    }


def fetch_igp(cutoff: datetime) -> list[dict[str, Any]]:
    year = datetime.now(timezone.utc).year
    years = sorted({year, cutoff.year})
    features: list[dict[str, Any]] = []
    for y in years:
        url = f"https://ultimosismo.igp.gob.pe/api/ultimo-sismo/ajaxb/{y}"
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        for item in resp.json():
            if str(item.get("publicado", "1")) != "1":
                continue
            f_str = str(item.get("fecha_utc") or "")[:10]
            h_str = str(item.get("hora_utc") or "")[11:19]
            if not f_str or not h_str:
                continue
            dt_utc = datetime.strptime(f"{f_str}T{h_str}", "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
            if dt_utc < cutoff:
                continue
            lat = float(item["latitud"])
            lon = float(item["longitud"])
            if not in_peru_bbox(lon, lat):
                continue
            mag = item.get("magnitud", "")
            prof = item.get("profundidad", "")
            ref = item.get("referencia") or "Peru"
            intensidad = (item.get("intensidad") or "").strip()
            codigo = item.get("codigo") or f"{dt_utc.isoformat()}_{lat}_{lon}"
            mag_val = float(mag) if str(mag).replace(".", "", 1).isdigit() else 0.0
            sev = "alta" if mag_val >= 6.0 else ("media" if mag_val >= 4.5 else "baja")
            desc = f"Magnitud {mag} | Profundidad {prof} km | {ref}"
            if intensidad:
                desc += f" | Intensidad: {intensidad}"
            features.append(
                to_feature(
                    event_id=f"igp_{codigo}",
                    capa="oficial",
                    categoria="sismo",
                    titulo=f"Sismo M{mag} - {ref}",
                    descripcion=desc,
                    fuente="IGP (CENSIS)",
                    confiabilidad="alta",
                    severidad=sev,
                    dt_utc=dt_utc,
                    lon=lon,
                    lat=lat,
                    url=item.get("reporte_acelerometrico_pdf") or "https://ultimosismo.igp.gob.pe/",
                    metadata={"codigo": codigo, "magnitud": mag_val, "profundidad_km": prof, "intensidad": intensidad},
                )
            )
    return features


def fetch_usgs(cutoff: datetime, igp_features: list[dict[str, Any]]) -> list[dict[str, Any]]:
    url = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"
    resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    resp.raise_for_status()
    features: list[dict[str, Any]] = []
    for feat in resp.json().get("features", []):
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        if len(coords) < 2:
            continue
        lon, lat = float(coords[0]), float(coords[1])
        depth = coords[2] if len(coords) >= 3 else None
        if not in_peru_bbox(lon, lat):
            continue
        props = feat.get("properties") or {}
        ts_ms = props.get("time")
        if ts_ms is None:
            continue
        dt_utc = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
        if dt_utc < cutoff:
            continue
        # Evitar duplicado si IGP ya reporto el mismo sismo (~2 min y ~0.5 grados)
        dup = False
        for igp in igp_features:
            i_lon, i_lat = igp["geometry"]["coordinates"]
            i_dt = datetime.strptime(igp["properties"]["fecha_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if abs((dt_utc - i_dt).total_seconds()) <= 180 and abs(lon - i_lon) <= 0.6 and abs(lat - i_lat) <= 0.6:
                dup = True
                break
        if dup:
            continue
        mag = props.get("mag")
        mag_val = float(mag) if mag is not None else 0.0
        place = props.get("place") or "Peru"
        sev = "alta" if mag_val >= 6.0 else ("media" if mag_val >= 4.5 else "baja")
        features.append(
            to_feature(
                event_id=f"usgs_{feat.get('id', make_id('usgs', place))}",
                capa="oficial",
                categoria="sismo",
                titulo=f"Sismo M{mag} - {place}",
                descripcion=f"Magnitud {mag} | Profundidad {depth} km | {place}",
                fuente="USGS",
                confiabilidad="alta",
                severidad=sev,
                dt_utc=dt_utc,
                lon=lon,
                lat=lat,
                url=props.get("url") or "",
                metadata={"magnitud": mag_val, "profundidad_km": depth},
            )
        )
    return features


def parse_iso_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    v = value.strip()
    if v.endswith("Z"):
        v = v[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(v)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def fetch_gdacs(cutoff: datetime) -> list[dict[str, Any]]:
    url = (
        "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH"
        "?alertlevel=Green;Orange;Red&eventlist=EQ;TC;FL;VO;WF&country=Peru"
    )
    resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    resp.raise_for_status()
    if not resp.text.strip():
        return []
    type_map = {
        "EQ": "sismo",
        "TC": "tormenta",
        "FL": "inundacion",
        "VO": "volcan",
        "WF": "incendio",
    }
    sev_map = {"Red": "alta", "Orange": "media", "Green": "baja"}
    features: list[dict[str, Any]] = []
    for feat in resp.json().get("features", []):
        geom = feat.get("geometry") or {}
        if geom.get("type") != "Point":
            continue
        lon, lat = float(geom["coordinates"][0]), float(geom["coordinates"][1])
        if not in_peru_bbox(lon, lat):
            continue
        props = feat.get("properties") or {}
        dt_utc = parse_iso_utc(props.get("datemodified")) or parse_iso_utc(props.get("fromdate"))
        if not dt_utc or dt_utc < cutoff:
            continue
        ev_type = props.get("eventtype", "")
        cat = type_map.get(ev_type, "otro")
        alert = props.get("alertlevel") or "Green"
        report_url = ""
        if isinstance(props.get("url"), dict):
            report_url = props["url"].get("report") or ""
        features.append(
            to_feature(
                event_id=f"gdacs_{ev_type}_{props.get('eventid', '')}",
                capa="oficial",
                categoria=cat,
                titulo=props.get("name") or f"Evento {cat} - GDACS",
                descripcion=props.get("description") or props.get("name") or "",
                fuente="GDACS",
                confiabilidad="alta",
                severidad=sev_map.get(alert, "baja"),
                dt_utc=dt_utc,
                lon=lon,
                lat=lat,
                url=report_url,
                metadata={"alertlevel": alert, "eventtype": ev_type},
            )
        )
    return features


def fetch_eonet(cutoff: datetime) -> list[dict[str, Any]]:
    url = "https://eonet.gsfc.nasa.gov/api/v3/events?status=open&days=2"
    resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    resp.raise_for_status()
    cat_map = {
        "wildfires": "incendio",
        "volcanoes": "volcan",
        "floods": "inundacion",
        "landslides": "huaico_deslizamiento",
        "severeStorms": "tormenta",
        "earthquakes": "sismo",
    }
    features: list[dict[str, Any]] = []
    for ev in resp.json().get("events", []):
        geoms = ev.get("geometry") or []
        if not geoms:
            continue
        latest = geoms[-1]
        if latest.get("type") != "Point":
            continue
        lon, lat = float(latest["coordinates"][0]), float(latest["coordinates"][1])
        if not in_peru_bbox(lon, lat):
            continue
        dt_utc = parse_iso_utc(latest.get("date"))
        if not dt_utc or dt_utc < cutoff:
            continue
        raw_cat = (ev.get("categories") or [{}])[0].get("id", "")
        cat = cat_map.get(raw_cat, "otro")
        src_url = (ev.get("sources") or [{}])[0].get("url", "")
        features.append(
            to_feature(
                event_id=f"eonet_{ev.get('id')}",
                capa="oficial",
                categoria=cat,
                titulo=ev.get("title") or "Evento NASA EONET",
                descripcion=ev.get("description") or ev.get("title") or "",
                fuente="NASA EONET",
                confiabilidad="alta",
                severidad="media",
                dt_utc=dt_utc,
                lon=lon,
                lat=lat,
                url=src_url,
                metadata={"eonet_category": raw_cat},
            )
        )
    return features


def fetch_firms(cutoff: datetime) -> list[dict[str, Any]]:
    api_key = os.environ.get("FIRMS_MAP_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OMITIDA: falta variable FIRMS_MAP_KEY")
    area = f"{PERU_BBOX[0]},{PERU_BBOX[1]},{PERU_BBOX[2]},{PERU_BBOX[3]}"
    url = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{api_key}/VIIRS_SNPP_NRT/{area}/1"
    resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    resp.raise_for_status()
    reader = csv.DictReader(io.StringIO(resp.text))
    features: list[dict[str, Any]] = []
    for row in reader:
        conf = (row.get("confidence") or "").lower()
        if conf == "l":
            continue  # ignorar baja confianza
        lat = float(row["latitude"])
        lon = float(row["longitude"])
        acq_date = row.get("acq_date", "")
        acq_time = str(row.get("acq_time", "")).zfill(4)
        dt_utc = datetime.strptime(f"{acq_date}{acq_time}", "%Y-%m-%d%H%M").replace(tzinfo=timezone.utc)
        if dt_utc < cutoff:
            continue
        frp = float(row.get("frp") or 0)
        sev = "alta" if conf == "h" or frp >= 50 else "media"
        features.append(
            to_feature(
                event_id=make_id("firms", f"{lat}_{lon}_{acq_date}_{acq_time}"),
                capa="oficial",
                categoria="incendio",
                titulo=f"Foco de calor (VIIRS, conf. {conf or 'n'})",
                descripcion=f"FRP: {frp} MW | Satelite: {row.get('satellite', 'VIIRS')}",
                fuente="NASA FIRMS",
                confiabilidad="alta",
                severidad=sev,
                dt_utc=dt_utc,
                lon=lon,
                lat=lat,
                url="https://firms.modaps.eosdis.nasa.gov/map/",
                metadata={"confidence": conf, "frp": frp},
            )
        )
    return features


def classify_news(norm_text: str) -> str | None:
    for cat, words in CATEGORY_KEYWORDS:
        for w in words:
            if re.search(rf"\b{re.escape(w)}\b", norm_text):
                return cat
    return None


def geolocate_peru(norm_text: str) -> tuple[str, float, float] | None:
    for place, lon, lat in PERU_PLACES:
        if re.search(rf"\b{re.escape(place)}\b", norm_text):
            return place.title(), lon, lat
    return None


def fetch_rss_news(cutoff: datetime) -> list[dict[str, Any]]:
    feeds = [
        (
            "Google News (Peru)",
            "https://news.google.com/rss/search?q=(huaico+OR+deslizamiento+OR+inundacion+OR+desborde+OR+derrumbe+OR+aluvion+OR+terremoto+OR+incendio+forestal)+Peru+when:1d&hl=es-419&gl=PE&ceid=PE:es-419",
        ),
        ("RPP Noticias", "https://rpp.pe/feed"),
    ]
    seen_titles: set[str] = set()
    # Agrupar noticias del mismo evento (categoria + lugar) dentro de la ventana
    groups: dict[tuple[str, str], dict[str, Any]] = {}

    for feed_name, url in feeds:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        for item in root.findall(".//item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_raw = (item.findtext("pubDate") or "").strip()
            desc_raw = re.sub(r"<[^>]+>", " ", item.findtext("description") or "").strip()
            source_el = item.find("source")
            medio = (source_el.text or "").strip() if source_el is not None else feed_name
            if not title or not pub_raw:
                continue
            try:
                dt_utc = parsedate_to_datetime(pub_raw)
                if dt_utc.tzinfo is None:
                    dt_utc = dt_utc.replace(tzinfo=timezone.utc)
                else:
                    dt_utc = dt_utc.astimezone(timezone.utc)
            except Exception:
                continue
            if dt_utc < cutoff:
                continue
            norm = normalize_text(f"{title} {desc_raw}")
            cat = classify_news(norm)
            if not cat:
                continue
            loc = geolocate_peru(norm)
            if not loc:
                continue
            clean_title = title.rsplit(" - ", 1)[0].strip() if " - " in title else title
            title_key = normalize_text(clean_title)[:70]
            if title_key in seen_titles:
                continue
            seen_titles.add(title_key)

            place_name, lon, lat = loc
            key = (cat, place_name)
            if key not in groups:
                groups[key] = {
                    "categoria": cat,
                    "place_name": place_name,
                    "lon": lon,
                    "lat": lat,
                    "articulos": [],
                }
            groups[key]["articulos"].append(
                {
                    "titulo": clean_title,
                    "fuente": medio,
                    "fecha_utc": dt_utc,
                    "fecha_peru": dt_utc.astimezone(TZ_PERU).strftime("%Y-%m-%d %H:%M"),
                    "url": link,
                }
            )

    features: list[dict[str, Any]] = []
    for (cat, place_name), g in groups.items():
        articulos = sorted(g["articulos"], key=lambda a: a["fecha_utc"], reverse=True)
        latest = articulos[0]
        medios_unicos = list(dict.fromkeys(a["fuente"] for a in articulos))
        n_art = len(articulos)
        n_medios = len(medios_unicos)

        if n_art > 1:
            fuente_label = f"{latest['fuente']} (+{n_art - 1})"
            desc = f"{n_art} notas agrupadas de {n_medios} medio(s) en {place_name}."
        else:
            fuente_label = latest["fuente"]
            desc = f"Reporte de {latest['fuente']}. Ubicacion aproximada: {place_name}."

        sev = "alta" if n_art >= 10 else "media"
        articulos_out = [
            {
                "titulo": a["titulo"],
                "fuente": a["fuente"],
                "fecha_peru": a["fecha_peru"],
                "url": a["url"],
            }
            for a in articulos
        ]
        features.append(
            to_feature(
                event_id=make_id("newsgrp", f"{cat}_{place_name}"),
                capa="noticias",
                categoria=cat,
                titulo=latest["titulo"],
                descripcion=desc,
                fuente=fuente_label,
                confiabilidad="por_verificar",
                severidad=sev,
                dt_utc=latest["fecha_utc"],
                lon=g["lon"],
                lat=g["lat"],
                url=latest["url"],
                ubicacion_aproximada=True,
                metadata={
                    "lugar_detectado": place_name,
                    "total_notas": n_art,
                    "total_medios": n_medios,
                    "medios": medios_unicos,
                    "articulos": articulos_out,
                },
            )
        )
    return features


def main() -> None:
    parser = argparse.ArgumentParser(description="Descarga eventos naturales en Peru.")
    parser.add_argument("--hours", type=int, default=24, help="Ventana de tiempo en horas (default: 24)")
    args = parser.parse_args()

    now_utc = datetime.now(timezone.utc)
    cutoff = now_utc - timedelta(hours=args.hours)

    all_features: list[dict[str, Any]] = []
    source_status: dict[str, dict[str, Any]] = {}

    igp_feats: list[dict[str, Any]] = []
    runners = [
        ("IGP", lambda: fetch_igp(cutoff)),
        ("USGS", lambda: fetch_usgs(cutoff, igp_feats)),
        ("GDACS", lambda: fetch_gdacs(cutoff)),
        ("NASA_EONET", lambda: fetch_eonet(cutoff)),
        ("NASA_FIRMS", lambda: fetch_firms(cutoff)),
        ("RSS_NOTICIAS", lambda: fetch_rss_news(cutoff)),
    ]

    for name, fn in runners:
        try:
            feats = fn()
            if name == "IGP":
                igp_feats = feats
            all_features.extend(feats)
            source_status[name] = {"estado": "ok", "eventos": len(feats)}
            print(f"[OK] {name}: {len(feats)} eventos")
        except Exception as exc:
            msg = str(exc)
            if msg.startswith("OMITIDA:"):
                source_status[name] = {"estado": "omitida", "detalle": msg}
                print(f"[OMITIDA] {name}: {msg}")
            else:
                source_status[name] = {"estado": "error", "detalle": msg}
                print(f"[ERROR] {name}: {msg}")

    # Ordenar del mas reciente al mas antiguo
    all_features.sort(key=lambda f: f["properties"]["fecha_utc"], reverse=True)

    # Conteos
    por_capa: dict[str, int] = {}
    por_categoria: dict[str, int] = {}
    for f in all_features:
        p = f["properties"]
        por_capa[p["capa"]] = por_capa.get(p["capa"], 0) + 1
        por_categoria[p["categoria"]] = por_categoria.get(p["categoria"], 0) + 1

    out_dir = Path(__file__).resolve().parent / "data"
    out_dir.mkdir(parents=True, exist_ok=True)

    geojson = {
        "type": "FeatureCollection",
        "metadata": {
            "actualizado_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "actualizado_peru": now_utc.astimezone(TZ_PERU).strftime("%Y-%m-%d %H:%M:%S"),
            "ventana_horas": args.hours,
            "total": len(all_features),
        },
        "features": all_features,
    }
    resumen = {
        **geojson["metadata"],
        "por_capa": por_capa,
        "por_categoria": por_categoria,
        "fuentes": source_status,
    }

    (out_dir / "eventos_peru_24h.geojson").write_text(json.dumps(geojson, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nTotal unificado ({args.hours}h): {len(all_features)} eventos -> {out_dir / 'eventos_peru_24h.geojson'}")


if __name__ == "__main__":
    main()
