"""Capa de persistencia y gestión de conexiones MongoDB."""

from __future__ import annotations

from typing import Any

from pymongo import MongoClient
from pymongo.database import Database

from .config import get_settings

_mongo_client: MongoClient[dict[str, Any]] | None = None


class DatabaseError(Exception):
    """Excepción base para errores de persistencia en la base de datos."""


class DuplicateEntityError(DatabaseError):
    """Se lanza cuando se intenta insertar un registro que viola un índice único."""


def get_mongo_client() -> MongoClient[dict[str, Any]]:
    """Obtiene o inicializa la instancia compartida de MongoClient."""
    global _mongo_client
    if _mongo_client is None:
        settings = get_settings()
        _mongo_client = MongoClient(
            settings.mongo_uri,
            serverSelectionTimeoutMS=5_000,
            connectTimeoutMS=5_000,
        )
    return _mongo_client


def get_mongo_db() -> Database[dict[str, Any]]:
    """Retorna la base de datos configurada en MongoDB."""
    settings = get_settings()
    client = get_mongo_client()
    return client[settings.mongo_database]


def close_mongo_client() -> None:
    """Cierra limpiamente la conexión activa de MongoDB."""
    global _mongo_client
    if _mongo_client is not None:
        _mongo_client.close()
        _mongo_client = None
