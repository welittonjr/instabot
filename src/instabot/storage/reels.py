"""Tabela dos reels: números coletados e arquivos baixados."""

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS reels (
    shortcode    TEXT PRIMARY KEY,
    username     TEXT NOT NULL,
    posted_at    TEXT NOT NULL,
    likes        INTEGER,
    comments     INTEGER,
    caption      TEXT,
    duration_s   REAL,
    followers    INTEGER,
    grupo        TEXT CHECK (grupo IN ('mais', 'menos')),
    file         TEXT,
    collected_at TEXT NOT NULL
)
"""

# Não inclui file: uma nova coleta não pode apagar o caminho já registrado.
_UPSERT = """
INSERT INTO reels (shortcode, username, posted_at, likes, comments, caption,
                   duration_s, followers, grupo, collected_at)
VALUES (:shortcode, :username, :posted_at, :likes, :comments, :caption,
        :duration_s, :followers, :grupo, :collected_at)
ON CONFLICT (shortcode) DO UPDATE SET
    username = excluded.username,
    posted_at = excluded.posted_at,
    likes = excluded.likes,
    comments = excluded.comments,
    caption = excluded.caption,
    duration_s = excluded.duration_s,
    followers = excluded.followers,
    grupo = excluded.grupo,
    collected_at = excluded.collected_at
"""


@dataclass(frozen=True)
class ReelRow:
    shortcode: str
    username: str
    posted_at: str
    likes: int | None
    comments: int | None
    caption: str | None
    duration_s: float | None
    followers: int | None
    grupo: str | None
    collected_at: str


@contextmanager
def _connect(db: Path) -> Iterator[sqlite3.Connection]:
    # Uma conexão por chamada: a janela coleta em outra thread, e conexões do
    # sqlite3 não podem mudar de thread.
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    try:
        with conn:
            conn.execute(_SCHEMA)
            yield conn
    finally:
        conn.close()


def save_reels(db: Path, rows: Iterable[ReelRow]) -> None:
    """Grava os reels, atualizando os que já existem."""
    with _connect(db) as conn:
        conn.executemany(_UPSERT, [asdict(row) for row in rows])


def set_file(db: Path, shortcode: str, file: Path) -> None:
    """Registra onde está o vídeo de um reel já gravado."""
    with _connect(db) as conn:
        conn.execute("UPDATE reels SET file = ? WHERE shortcode = ?", (file.as_posix(), shortcode))
