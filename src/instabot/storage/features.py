"""Tabela das características extraídas dos vídeos."""

import json
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from instabot.storage.db import connect


@dataclass(frozen=True)
class Video:
    shortcode: str
    username: str
    file: Path


def pending_videos(db: Path, stage: str, version: int, usernames: Collection[str] = ()) -> list[Video]:
    """Lista os vídeos baixados sem a etapa nesta versão; sem usernames, de todos os perfis."""
    query = """
        SELECT r.shortcode, r.username, r.file FROM reels r
        LEFT JOIN features f ON f.shortcode = r.shortcode AND f.etapa = ?
        WHERE r.file IS NOT NULL AND (f.versao IS NULL OR f.versao <> ?)
    """
    if usernames:
        query += f" AND r.username IN ({', '.join('?' * len(usernames))})"
    query += " ORDER BY r.username, r.posted_at"
    with connect(db) as conn:
        rows = conn.execute(query, [stage, version, *usernames]).fetchall()
    return [Video(shortcode, username, Path(file)) for shortcode, username, file in rows]


def load_feature(db: Path, shortcode: str, stage: str) -> dict | None:
    """Lê o resultado de uma etapa; None se ela ainda não foi feita."""
    with connect(db) as conn:
        row = conn.execute(
            "SELECT dados FROM features WHERE shortcode = ? AND etapa = ?", (shortcode, stage)
        ).fetchone()
    return json.loads(row[0]) if row else None


def save_feature(db: Path, shortcode: str, stage: str, version: int, data: dict) -> None:
    """Grava o resultado de uma etapa, no lugar do anterior."""
    now = datetime.now(UTC).isoformat(timespec="seconds")
    with connect(db) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO features (shortcode, etapa, versao, dados, analyzed_at) VALUES (?, ?, ?, ?, ?)",
            (shortcode, stage, version, json.dumps(data, ensure_ascii=False), now),
        )
