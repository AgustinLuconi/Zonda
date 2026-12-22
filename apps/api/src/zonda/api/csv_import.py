"""Lectura de envíos desde un archivo CSV.

Acepta lo que suele exportar Excel en Argentina: separador ``;`` o ``,``, decimales con coma,
codificación UTF-8 (con o sin BOM) o Windows-1252, y encabezados en castellano sin importar
mayúsculas ni tildes.
"""

from __future__ import annotations

import csv
import io
import unicodedata
from dataclasses import dataclass, field

from pydantic import ValidationError

from zonda.api.schemas import ShipmentIn

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000

# Encabezado normalizado -> campo. Varias formas de escribir lo mismo.
COLUMNS: dict[str, str] = {
    "referencia": "reference",
    "codigo": "reference",
    "destinatario": "recipient_name",
    "cliente": "recipient_name",
    "direccion": "address",
    "domicilio": "address",
    "lat": "lat",
    "latitud": "lat",
    "lon": "lon",
    "lng": "lon",
    "longitud": "lon",
    "peso_kg": "weight_kg",
    "peso": "weight_kg",
    "servicio_min": "service_minutes",
    "desde": "window_start",
    "hasta": "window_end",
    "prioridad": "priority",
    "habilidades": "required_skills",
    "provincia": "province",
}
REQUIRED = ("reference", "recipient_name", "address")

# lat y lon son opcionales: si faltan, la dirección se ubica con Georef.
TEMPLATE = (
    "referencia;destinatario;direccion;provincia;lat;lon;peso_kg;servicio_min;desde;hasta;"
    "prioridad;habilidades\n"
    "ENV-001;María Gómez;San Martín 1200, Mendoza;Mendoza;-32,8895;-68,8458;3,5;5;09:00;13:00;0;\n"
    "ENV-002;Kiosco El Sol;Belgrano 450, Godoy Cruz;Mendoza;;;12;10;;;10;refrigerado\n"
)


@dataclass(frozen=True, slots=True)
class RowError:
    row: int
    field: str | None
    message: str


@dataclass(slots=True)
class ParseResult:
    total_rows: int = 0
    shipments: list[tuple[int, ShipmentIn]] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)


class CsvFormatError(ValueError):
    """El archivo no se puede leer como CSV de envíos."""


def _normalize_header(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return plain.strip().lower().replace(" ", "_")


def _decode(content: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise CsvFormatError("No se pudo leer el archivo: guardalo como CSV en UTF-8")


def _number(value: str) -> float:
    text = value.strip().replace(" ", "")
    if "," in text and "." in text:
        # 1.234,5 -> 1234.5
        text = text.replace(".", "").replace(",", ".")
    else:
        text = text.replace(",", ".")
    return float(text)


# Campo del esquema -> nombre de la columna que ve el usuario.
FIELD_LABELS = {
    "reference": "referencia",
    "recipient_name": "destinatario",
    "address": "direccion",
    "location": "lat/lon",
    "province": "provincia",
    "weight_kg": "peso_kg",
    "service_seconds": "servicio_min",
    "time_window": "desde/hasta",
    "priority": "prioridad",
    "required_skills": "habilidades",
}


def _field_name(loc: tuple[int | str, ...]) -> str:
    first = str(loc[0]) if loc else ""
    return FIELD_LABELS.get(first, first)


def parse_shipments_csv(content: bytes) -> ParseResult:
    if len(content) > MAX_BYTES:
        raise CsvFormatError("El archivo supera los 2 MB")
    text = _decode(content)
    if not text.strip():
        raise CsvFormatError("El archivo está vacío")

    first_line = text.splitlines()[0]
    delimiter = ";" if first_line.count(";") >= first_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if reader.fieldnames is None:
        raise CsvFormatError("El archivo no tiene encabezados")

    mapping: dict[str, str] = {}
    for header in reader.fieldnames:
        key = COLUMNS.get(_normalize_header(header or ""))
        if key and key not in mapping.values():
            mapping[header] = key
    missing = [c for c in REQUIRED if c not in mapping.values()]
    if missing:
        labels = {
            "reference": "referencia",
            "recipient_name": "destinatario",
            "address": "direccion",
        }
        raise CsvFormatError("Faltan columnas: " + ", ".join(labels[m] for m in missing))

    result = ParseResult()
    seen: dict[str, int] = {}
    for line_number, raw in enumerate(reader, start=2):
        values = {mapping[k]: (v or "").strip() for k, v in raw.items() if k in mapping}
        if not any(values.values()):
            continue  # fila vacía
        result.total_rows += 1
        if result.total_rows > MAX_ROWS:
            raise CsvFormatError(f"El archivo tiene más de {MAX_ROWS} envíos")

        errors = _row_errors(line_number, values)
        if errors:
            result.errors.extend(errors)
            continue
        try:
            shipment = _to_shipment(values)
        except ValidationError as exc:
            for err in exc.errors():
                result.errors.append(
                    RowError(line_number, _field_name(tuple(err["loc"])), _message(err["msg"]))
                )
            continue

        if shipment.reference in seen:
            result.errors.append(
                RowError(
                    line_number,
                    "referencia",
                    f"Repetida: ya aparece en la fila {seen[shipment.reference]}",
                )
            )
            continue
        seen[shipment.reference] = line_number
        result.shipments.append((line_number, shipment))
    return result


def _row_errors(row: int, values: dict[str, str]) -> list[RowError]:
    errors = []
    for key, label in (
        ("reference", "referencia"),
        ("recipient_name", "destinatario"),
        ("address", "direccion"),
    ):
        if not values.get(key):
            errors.append(RowError(row, label, "Falta el dato"))
    if bool(values.get("lat")) != bool(values.get("lon")):
        errors.append(RowError(row, "lat/lon", "Completá lat y lon, o dejá las dos vacías"))
    for key, label in (
        ("lat", "lat"),
        ("lon", "lon"),
        ("weight_kg", "peso_kg"),
        ("service_minutes", "servicio_min"),
        ("priority", "prioridad"),
    ):
        if values.get(key):
            try:
                _number(values[key])
            except ValueError:
                errors.append(RowError(row, label, f"No es un número: {values[key]!r}"))
    if bool(values.get("window_start")) != bool(values.get("window_end")):
        errors.append(RowError(row, "desde/hasta", "Completá las dos horas o ninguna"))
    return errors


def _to_shipment(values: dict[str, str]) -> ShipmentIn:
    data: dict[str, object] = {
        "reference": values["reference"],
        "recipient_name": values["recipient_name"],
        "address": values["address"],
    }
    if values.get("lat") and values.get("lon"):
        data["location"] = {"lat": _number(values["lat"]), "lon": _number(values["lon"])}
    if values.get("province"):
        data["province"] = values["province"]
    if values.get("weight_kg"):
        data["weight_kg"] = _number(values["weight_kg"])
    if values.get("service_minutes"):
        data["service_seconds"] = round(_number(values["service_minutes"]) * 60)
    if values.get("priority"):
        data["priority"] = int(_number(values["priority"]))
    if values.get("window_start"):
        data["time_window"] = {"start": values["window_start"], "end": values["window_end"]}
    if values.get("required_skills"):
        data["required_skills"] = [
            s.strip() for s in values["required_skills"].split("|") if s.strip()
        ]
    return ShipmentIn.model_validate(data)


def _message(msg: str) -> str:
    # Pydantic agrega "Value error, " a los errores de los validadores propios.
    return msg.removeprefix("Value error, ")
