"""Guardado de fotos y firmas de entrega en una carpeta del servidor.

Solo se aceptan imágenes JPEG, PNG o WebP, y se reconoce el tipo por los primeros bytes del
archivo, no por el nombre ni por lo que diga el navegador. Los archivos se guardan con un
nombre al azar dentro de media_dir, así que nunca se usa un nombre que mande el usuario.
"""

from __future__ import annotations

import uuid
from pathlib import Path

SIGNATURES = {
    b"\xff\xd8\xff": ("jpg", "image/jpeg"),
    b"\x89PNG\r\n\x1a\n": ("png", "image/png"),
}


class InvalidImageError(ValueError):
    pass


def image_kind(data: bytes) -> tuple[str, str]:
    """Extensión y tipo MIME de la imagen, o InvalidImageError si no es una imagen aceptada."""
    for magic, kind in SIGNATURES.items():
        if data.startswith(magic):
            return kind
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ("webp", "image/webp")
    raise InvalidImageError("El archivo no es una imagen JPEG, PNG o WebP")


def media_type(path: str) -> str:
    return {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}.get(
        path.rsplit(".", 1)[-1], "application/octet-stream"
    )


class MediaStore:
    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).resolve()

    def save(self, folder: str, data: bytes, max_bytes: int) -> str:
        """Guarda la imagen y devuelve su ruta relativa (por ejemplo "proofs/<id>/<uuid>.jpg")."""
        if not data:
            raise InvalidImageError("El archivo está vacío")
        if len(data) > max_bytes:
            raise InvalidImageError(f"La imagen pesa más de {max_bytes // (1024 * 1024)} MB")
        ext, _ = image_kind(data)
        relative = f"{folder}/{uuid.uuid4().hex}.{ext}"
        target = self.path(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return relative

    def path(self, relative: str) -> Path:
        """Ruta absoluta de un archivo guardado. Rechaza cualquier ruta que salga de la carpeta."""
        target = (self._root / relative).resolve()
        if not target.is_relative_to(self._root):
            raise InvalidImageError("Ruta de archivo inválida")
        return target

    def delete(self, relative: str | None) -> None:
        if relative:
            self.path(relative).unlink(missing_ok=True)
