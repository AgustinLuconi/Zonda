"""Usuarios y roles del sistema."""

from __future__ import annotations

import enum
from dataclasses import dataclass


class Role(enum.StrEnum):
    ADMIN = "admin"
    """Administra usuarios, flota y configuración."""
    DISPATCHER = "dispatcher"
    """Carga envíos y planifica las rutas del día."""
    DRIVER = "driver"
    """Ve sus rutas y registra las entregas."""


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    id: str
    email: str
    full_name: str
    role: Role
