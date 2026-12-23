"""Comandos de administración.

Crear el primer administrador (la contraseña se pide por consola o se toma de
ZONDA_ADMIN_PASSWORD):

    uv run zonda create-admin --email admin@empresa.com --name "Nombre Apellido"
    uv run zonda worker                    # calcula en segundo plano los planes en cola
"""

from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys

from sqlalchemy import select

from zonda.domain.users import Role
from zonda.infrastructure.db.models import UserRow
from zonda.infrastructure.db.session import get_sessionmaker
from zonda.infrastructure.security import MIN_PASSWORD_LENGTH, hash_password


def create_admin(email: str, name: str, password: str) -> str:
    email = email.strip().lower()
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"La contraseña tiene que tener al menos {MIN_PASSWORD_LENGTH} caracteres")
    with get_sessionmaker()() as session:
        if session.scalars(select(UserRow).where(UserRow.email == email)).first():
            raise ValueError(f"Ya existe un usuario con el email {email}")
        row = UserRow(
            email=email,
            full_name=name,
            password_hash=hash_password(password),
            role=Role.ADMIN,
            is_active=True,
        )
        session.add(row)
        session.commit()
        return str(row.id)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="zonda")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser("create-admin", help="Crea un usuario administrador")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    worker = sub.add_parser("worker", help="Calcula en segundo plano los planes en cola")
    worker.add_argument("--once", action="store_true", help="Calcula lo pendiente y termina")
    args = parser.parse_args(argv)

    if args.command == "worker":
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
        from zonda.worker import run_worker

        run_worker(once=args.once)
        return 0

    password = os.environ.get("ZONDA_ADMIN_PASSWORD") or getpass.getpass("Contraseña: ")
    try:
        user_id = create_admin(args.email, args.name, password)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Administrador creado ({user_id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
