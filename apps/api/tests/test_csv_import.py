import pytest

from zonda.api.csv_import import MAX_ROWS, TEMPLATE, CsvFormatError, parse_shipments_csv

HEADER = (
    "referencia;destinatario;direccion;lat;lon;peso_kg;servicio_min;desde;hasta;prioridad;"
    "habilidades\n"
)


def parse(text: str, encoding: str = "utf-8"):  # type: ignore[no-untyped-def]
    return parse_shipments_csv(text.encode(encoding))


def test_template_is_valid() -> None:
    result = parse(TEMPLATE)
    assert result.errors == []
    assert [s.reference for _, s in result.shipments] == ["ENV-001", "ENV-002"]
    first = result.shipments[0][1]
    assert first.location.lat == pytest.approx(-32.8895)
    assert first.weight_kg == 3.5
    assert first.service_seconds == 300
    assert first.time_window is not None and first.time_window.start == "09:00"
    second = result.shipments[1][1]
    assert second.required_skills == ["refrigerado"]
    # Sin lat y lon: se va a ubicar con la dirección.
    assert second.location is None
    assert second.province == "Mendoza"


def test_comma_separated_with_dot_decimals_and_english_like_headers() -> None:
    text = (
        "Referencia,Destinatario,Dirección,Latitud,Longitud,Peso\nA1,Ana,Calle 1,-32.9,-68.8,1.5\n"
    )
    result = parse(text)
    assert result.errors == []
    assert result.shipments[0][1].weight_kg == 1.5


def test_excel_windows_encoding_with_bom_free_accents() -> None:
    text = HEADER + "A1;José Núñez;Peña 10;-32,9;-68,8;;;;;;\n"
    result = parse(text, encoding="cp1252")
    assert result.shipments[0][1].recipient_name == "José Núñez"


def test_reports_errors_per_row_with_spanish_column_names() -> None:
    text = HEADER + (
        "A1;Ana;Calle 1;;-68,8;;;;;;\n"  # falta lat pero está lon
        "A2;;Calle 2;-32,9;-68,8;;;;;;\n"  # falta destinatario
        "A3;Bea;Calle 3;-32,9;-68,8;muchos;;;;;\n"  # peso no numérico
        "A4;Ceci;Calle 4;-32,9;-68,8;;;13:00;09:00;;\n"  # ventana invertida
        "A5;Dani;Calle 5;-32,9;-68,8;;;10:00;;;\n"  # falta hasta
        "A6;Eli;Calle 6;95;-68,8;;;;;;\n"  # latitud fuera de rango
        "A1;Fede;Calle 7;-32,9;-68,8;;;;;;\n"  # referencia repetida... de una fila con error
        "A8;Gabi;Calle 8;-32,9;-68,8;;;;;;\n"  # válida
        "A8;Hugo;Calle 9;-32,9;-68,8;;;;;;\n"  # repetida de una válida
    )
    result = parse(text)
    by_row = {(e.row, e.field) for e in result.errors}
    assert (2, "lat/lon") in by_row
    assert (3, "destinatario") in by_row
    assert (4, "peso_kg") in by_row
    assert (5, "desde/hasta") in by_row
    assert (6, "desde/hasta") in by_row
    assert (7, "lat/lon") in by_row
    assert (10, "referencia") in by_row
    assert [s.reference for _, s in result.shipments] == ["A1", "A8"]
    assert result.total_rows == 9


def test_skips_empty_lines() -> None:
    result = parse(HEADER + "A1;Ana;Calle 1;-32,9;-68,8;;;;;;\n;;;;;;;;;;\n\n")
    assert result.total_rows == 1


def test_rejects_missing_columns() -> None:
    with pytest.raises(CsvFormatError, match="Faltan columnas: destinatario, direccion"):
        parse("referencia;lat;lon\nA1;-32,9;-68,8\n")


def test_coordinates_are_optional() -> None:
    result = parse("referencia;destinatario;direccion\nA1;Ana;San Martín 1200\n")
    assert result.errors == []
    assert result.shipments[0][1].location is None


def test_rejects_empty_and_huge_files() -> None:
    with pytest.raises(CsvFormatError):
        parse("")
    rows = "".join(f"A{i};Ana;Calle;-32,9;-68,8;;;;;;\n" for i in range(MAX_ROWS + 1))
    with pytest.raises(CsvFormatError, match="más de"):
        parse(HEADER + rows)
