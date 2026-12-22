from pathlib import Path

import pytest

from zonda.infrastructure.media import InvalidImageError, MediaStore, image_kind, media_type

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 20
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 10


def test_recognizes_images_by_their_bytes() -> None:
    assert image_kind(PNG) == ("png", "image/png")
    assert image_kind(JPG) == ("jpg", "image/jpeg")
    assert image_kind(WEBP) == ("webp", "image/webp")
    with pytest.raises(InvalidImageError):
        image_kind(b"<svg onload=alert(1)>")


def test_saves_with_a_random_name_inside_the_folder(tmp_path: Path) -> None:
    store = MediaStore(tmp_path)
    relative = store.save("proofs/abc", PNG, max_bytes=1000)
    assert relative.startswith("proofs/abc/") and relative.endswith(".png")
    assert store.path(relative).read_bytes() == PNG
    assert media_type(relative) == "image/png"
    store.delete(relative)
    assert not store.path(relative).exists()


def test_rejects_big_empty_or_escaping_files(tmp_path: Path) -> None:
    store = MediaStore(tmp_path)
    with pytest.raises(InvalidImageError):
        store.save("proofs", PNG, max_bytes=5)
    with pytest.raises(InvalidImageError):
        store.save("proofs", b"", max_bytes=1000)
    with pytest.raises(InvalidImageError):
        store.path("../../etc/passwd")
