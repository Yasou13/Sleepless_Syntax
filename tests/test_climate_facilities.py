import csv
import hashlib
import io
from unittest.mock import Mock, patch

import pytest
from pyproj import Transformer

from resilience.sources import climate_facilities
from resilience.sources.climate_facilities import ClimateFacilitiesError


def _catalog_csv() -> bytes:
    columns = ["WKT", "id", "codine", "municipio", "provincia", "nom_espacio_climatico",
               "descripcion", "tipologia", "titularidad", "direccion_postal", "horario_publico",
               "tf_contacto", "email_contacto", "hay_lavabos", "hay_agua_potable", "es_accesible",
               "con_mascota", "fecha_resolucion", "link_resolucion_dogv", "y_25830", "x_25830"]
    project = Transformer.from_crs("EPSG:4326", "EPSG:25830", always_xy=True)
    inside_x, inside_y = project.transform(-0.4, 39.435)
    outside_x, outside_y = project.transform(-0.8, 39.435)
    rows = [
        {"WKT": f"POINT ({inside_x} {inside_y})", "id": "12", "codine": "46000",
         "municipio": "València", "provincia": "Valencia/València", "nom_espacio_climatico": "Centre A",
         "descripcion": "Edificio público", "tipologia": "Interior", "titularidad": "Pública",
         "direccion_postal": "Calle 1", "horario_publico": "09:00-14:00", "tf_contacto": "123",
         "email_contacto": "private@example.invalid", "hay_lavabos": "Si", "hay_agua_potable": "Sí",
         "es_accesible": "Sí", "con_mascota": "No", "fecha_resolucion": "", "link_resolucion_dogv": "",
         "y_25830": str(inside_y), "x_25830": str(inside_x)},
        {"WKT": f"POINT ({outside_x} {outside_y})", "id": "13", "codine": "46000",
         "municipio": "València", "provincia": "Valencia/València", "nom_espacio_climatico": "Far away",
         "descripcion": "Edificio público", "tipologia": "Interior", "titularidad": "Pública",
         "direccion_postal": "Calle 2", "horario_publico": "", "tf_contacto": "",
         "email_contacto": "", "hay_lavabos": "", "hay_agua_potable": "", "es_accesible": "",
         "con_mascota": "", "fecha_resolucion": "", "link_resolucion_dogv": "",
         "y_25830": str(outside_y), "x_25830": str(outside_x)},
    ]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def test_official_csv_is_projected_filtered_and_redacted():
    csv_bytes = _catalog_csv()
    response = Mock(content=csv_bytes, headers={"Content-Type": "text/csv; charset=UTF-8"})
    with patch.object(climate_facilities.requests, "get", return_value=response) as get:
        result = climate_facilities.fetch_climate_facilities(timeout=9)
    get.assert_called_once()
    assert get.call_args.kwargs["verify"] is True
    assert get.call_args.kwargs["timeout"] == 9
    assert get.call_args.kwargs["params"]["outputformat"] == "csv"
    assert result["metadata"]["source_crs"] == "EPSG:25830"
    assert result["metadata"]["crs"] == "EPSG:4326"
    assert result["metadata"]["record_count_source"] == 2
    assert result["metadata"]["record_count"] == 1
    assert result["metadata"]["excluded_outside_core_buffer"] == 1
    feature = result["features"][0]
    props = feature["properties"]
    assert feature["id"] == "12"
    assert props["availability"] == "unknown"
    assert props["capacity"] is None
    assert props["kind"] == "OBSERVED"
    assert props["name"] == "Centre A"
    assert "email_contacto" not in props
    assert "tf_contacto" not in props
    longitude, latitude = feature["geometry"]["coordinates"]
    assert longitude == pytest.approx(-0.4, abs=1e-5)
    assert latitude == pytest.approx(39.435, abs=1e-5)
    assert result["metadata"]["source_csv_sha256"] == hashlib.sha256(csv_bytes).hexdigest()


def test_source_service_failures_are_reported():
    response = Mock(content=b"service unavailable", headers={"Content-Type": "text/html"})
    with patch.object(climate_facilities.requests, "get", return_value=response):
        with pytest.raises(ClimateFacilitiesError, match="did not return CSV"):
            climate_facilities.fetch_climate_facilities()
