"""B1: belediye kaynaklı Generalitat sığınak kayıtlarını yerel AOI'ye indirger."""
from __future__ import annotations

import csv
import math
import re
from collections import Counter
from datetime import datetime
from html import unescape
from pathlib import Path
from urllib.parse import urlparse

from shapely.geometry import Point

from resilience.geo.preprocess import buffered_polygons, core_polygon, to_metric, transformer

CATALOG_URL = "https://analisi.transparenciacatalunya.cat/d/9gu7-iwci"
CSV_URL = "https://analisi.transparenciacatalunya.cat/api/v3/views/9gu7-iwci/export.csv?accessType=DOWNLOAD"
LICENSE = "Generalitat de Catalunya — Departament d'Interior i Seguretat Pública, condicions de reutilització"
LICENSE_URL = "https://web.gencat.cat/ca/generalitat/dades-indicadors/dades-obertes/llicencies"
DETAIL_LICENSE_URL = "https://www.barcelona.cat/ca/avis-legal"
MUNICIPAL_ORIGIN = "Ajuntament de Barcelona"
REQUIRED_COLUMNS = {"Nom", "Indicador Refugi", "Municipi", "Codi Municipi", "Latitud", "Longitud",
                    "Accessibilitat", "Aigua potable", "Climatització", "Àrea Descans", "Lavabos",
                    "Adreça", "Informació web", "Tipologia Refugi", "Origen Identificador", "Última Actualització"}

# Yalnız açık/kapalı anlamı belirgin türler kullanılır; karma tipler detay sayfası gerektirir.
INDOOR = {"Biblioteques", "_Microrefugis", "Museus", "Mercats", "Centres comercials", "Centres de culte", "Oficines"}
OUTDOOR = {"Parcs i Jardins", "Interiors d’Illa", "Jocs d'aigua", "Patis d'Escola", "Patis d'Escola Bressol"}


def text_or_none(value: str | None) -> str | None:
    return value.strip() if value and value.strip() not in {"", "Camp no informat"} else None


def select_rows(path: Path, cfg: dict) -> tuple[list[dict], dict]:
    """Aynı core, CRS ve tampon; mitre'nin 1500 m ötesindeki sivri uçları dışarıda bırakır."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not REQUIRED_COLUMNS.issubset(reader.fieldnames or []):
            raise ValueError("Generalitat CSV beklenen alanları içermiyor")
        rows = list(reader)
    city = [r for r in rows if r["Codi Municipi"] == "080193" and r["Municipi"] == "Barcelona"]
    municipal = [r for r in city if r["Origen Identificador"] == MUNICIPAL_ORIGIN]
    ids = Counter(r["Indicador Refugi"] for r in municipal)
    metric_crs = cfg["metric_crs"]
    core = to_metric(core_polygon(cfg), metric_crs)
    buffer, _ = buffered_polygons(cfg)
    project = transformer("EPSG:4326", metric_crs)
    selected, rejected = [], []
    inside_mitre = 0
    for row in municipal:
        identifier = row["Indicador Refugi"]
        try:
            if not identifier or ids[identifier] != 1 or not text_or_none(row["Nom"]):
                raise ValueError("Eksik ad/kimlik veya yinelenen kimlik")
            lon, lat = float(row["Longitud"]), float(row["Latitud"])
            # Barcelona belediye kayıtları için kaba coğrafi kalite kontrolü.
            if not (math.isfinite(lon) and math.isfinite(lat) and 2.0 <= lon <= 2.3 and 41.2 <= lat <= 41.6):
                raise ValueError("Geçersiz Barcelona koordinatı")
            source_date = datetime.strptime(row["Última Actualització"], "%d/%m/%Y %H:%M:%S").date().isoformat()
        except (ValueError, TypeError) as exc:
            rejected.append({"source_id": identifier, "reason": str(exc)})
            continue
        point = Point(*project.transform(lon, lat))
        if not buffer.covers(point):
            continue
        inside_mitre += 1
        distance = core.distance(point)
        if distance > cfg["buffer_m"]:
            continue
        selected.append({"row": row, "lon": lon, "lat": lat, "source_date": source_date,
                         "in_core": core.covers(point), "distance_to_core_m": round(distance, 2)})
    selected.sort(key=lambda x: x["row"]["Indicador Refugi"])
    return selected, {"catalonia_rows": len(rows), "barcelona_rows": len(city),
                      "barcelona_municipal_origin_rows": len(municipal), "inside_project_buffer": inside_mitre,
                      "excluded_mitre_over_buffer_m": inside_mitre - len(selected), "invalid_municipal_rows": rejected,
                      "core_rows": sum(r["in_core"] for r in selected),
                      "buffer_rows": sum(not r["in_core"] for r in selected)}


def detail_url(row: dict, supplements: dict | None = None) -> str | None:
    supplement = (supplements or {}).get(row["Indicador Refugi"], {})
    url = text_or_none(row["Informació web"]) or supplement.get("url")
    if url and urlparse(url).scheme == "https" and urlparse(url).netloc == "www.barcelona.cat" and "/llistat-refugis/" in url:
        return url
    return None


def _clean_html(value: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).split())


def parse_detail(html: str) -> dict:
    """Yayımlanan Horaris tablosunu ve açık/kapalı alan etiketlerini kayıpsız eşler."""
    title_match = re.search(r'<meta property="og:title" content="([^"]+)"', html)
    title = unescape(title_match.group(1)) if title_match else None
    schedule = []
    section = re.search(r'<div id="horari"[^>]*>.*?</table>', html, flags=re.S)
    if section:
        table = re.search(r"<tbody>(.*?)</tbody>", section.group(), flags=re.S)
        if table:
            for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table.group(1), flags=re.S):
                cells = [_clean_html(cell) for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S)]
                if len(cells) >= 3 and any(cells):
                    schedule.append({"period": cells[0] or None, "days": cells[1] or None,
                                     "hours": cells[2] or None, "price": cells[3] or None if len(cells) > 3 else None,
                                     "observations": cells[4] or None if len(cells) > 4 else None})
    scope = re.search(r'<div class="caracteristic">(.*?)</ul>', html, flags=re.S)
    labels = [_clean_html(x) for x in re.findall(r"<li[^>]*>(.*?)</li>", scope.group(), flags=re.S)] if scope else []
    indoor = any(label in labels for label in ("Interior", "A l'interior"))
    outdoor = any(label in labels for label in ("Exterior", "A l'aire lliure"))
    space = "mixed" if indoor and outdoor else "indoor" if indoor else "outdoor" if outdoor else None
    coords = re.search(r"[?&]hasta=(-?\d+\.\d+),(-?\d+\.\d+)", unescape(html))
    detail_point = [float(coords.group(2)), float(coords.group(1))] if coords else None
    district = re.search(r"<dt>Districte:\s*</dt>\s*<dd[^>]*>(.*?)</dd>", html, flags=re.S)
    warning = re.search(r'<div class="description warning row">(.*?)</div>', html, flags=re.S)
    warning_text = _clean_html(warning.group(1)) if warning else None
    return {"detail_title": title, "schedule": schedule, "space_type": space,
            "detail_labels": labels, "detail_point": detail_point,
            "detail_district": _clean_html(district.group(1)) if district else None,
            "detail_warning": warning_text or None}


def classify(typology: str, detail: dict) -> tuple[str, str | None]:
    if detail.get("space_type"):
        return detail["space_type"], "municipal_detail"
    if typology in INDOOR:
        return "indoor", "municipal_typology"
    if typology in OUTDOOR:
        return "outdoor", "municipal_typology"
    return "unknown", None
