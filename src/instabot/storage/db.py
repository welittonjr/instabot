"""Conexão com o banco SQLite e criação das tabelas."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

_TABLES = (
    """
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
    """,
    """
    CREATE TABLE IF NOT EXISTS features (
        shortcode   TEXT NOT NULL REFERENCES reels(shortcode),
        etapa       TEXT NOT NULL,
        versao      INTEGER NOT NULL,
        dados       TEXT NOT NULL,
        analyzed_at TEXT NOT NULL,
        PRIMARY KEY (shortcode, etapa)
    )
    """,
)


@contextmanager
def connect(db: Path) -> Iterator[sqlite3.Connection]:
    """Abre o banco e, ao sair, confirma as mudanças e fecha."""
    # Uma conexão por chamada: a janela coleta em outra thread, e conexões do
    # sqlite3 não podem mudar de thread.
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    try:
        with conn:
            for table in _TABLES:
                conn.execute(table)
            yield conn
    finally:
        conn.close()
