"""Stockage fichiers local (hors répertoire public), clés générées côté serveur.

La base ne référence que des clés relatives (`uploads/<projet>/<uuid>.geojson`) ;
toute résolution vérifie que le chemin reste dans `DATA_DIR` (anti path traversal).
"""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from app.core.config import get_settings


class StorageError(ValueError):
    pass


def data_root() -> Path:
    root = get_settings().data_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def new_key(area: str, project_id: str, extension: str) -> str:
    if area not in {"uploads", "outputs", "reports"}:
        raise StorageError("Zone de stockage inconnue.")
    if not project_id.isalnum():
        raise StorageError("Identifiant de projet invalide.")
    ext = extension.lower().lstrip(".")
    if not ext.isalnum():
        raise StorageError("Extension invalide.")
    return f"{area}/{project_id}/{uuid.uuid4().hex}.{ext}"


def resolve(key: str) -> Path:
    root = data_root()
    path = (root / key).resolve()
    if root != path and root not in path.parents:
        raise StorageError("Chemin de stockage hors du répertoire autorisé.")
    return path


def prepare(key: str) -> Path:
    path = resolve(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def delete_key(key: str | None) -> None:
    if not key:
        return
    try:
        path = resolve(key)
    except StorageError:
        return
    if path.is_file():
        path.unlink(missing_ok=True)


def delete_project_files(project_id: str) -> None:
    """Politique : à la suppression d'un projet, tous ses fichiers (uploads, résultats, rapports) sont effacés."""
    if not project_id.isalnum():
        return
    for area in ("uploads", "outputs", "reports"):
        folder = resolve(f"{area}/{project_id}")
        if folder.is_dir():
            shutil.rmtree(folder, ignore_errors=True)
