"""Escolha e download dos melhores reels de um perfil."""

import re
from dataclasses import dataclass
from pathlib import Path

from instabot.integrations.instagram import InstagramClient, InstagramError, Reel

MAX_REELS = 5
MAX_POSTS = 30


@dataclass(frozen=True)
class Result:
    reels: list[Reel]
    # Preenchido se a busca parou antes do fim; os reels são os melhores até ali.
    warning: str | None = None


def parse_username(value: str) -> str:
    """Normaliza o nome do perfil (com ou sem @); lança ValueError se for inválido."""
    name = value.strip().removeprefix("@").lower()
    if not re.fullmatch(r"[a-z0-9_](?:[a-z0-9._]*[a-z0-9_])?", name):
        raise ValueError(f"Perfil inválido: {value!r}")
    return name


def download_top_reels(client: InstagramClient, username: str, folder: Path) -> Result:
    """Baixa os reels mais curtidos entre os posts recentes, no máximo MAX_REELS."""
    found: list[Reel] = []
    warning = None
    try:
        for reel in client.recent_reels(username, MAX_POSTS):
            found.append(reel)
    except InstagramError as err:
        if not found:
            raise
        warning = str(err)
    best = sorted(found, key=lambda reel: reel.likes, reverse=True)[:MAX_REELS]
    for reel in best:
        client.download(reel, folder / username)
    return Result(best, warning)
