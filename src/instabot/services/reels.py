"""Coleta dos reels de um perfil: números de todos e vídeos dos extremos."""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from instabot.integrations.instagram import InstagramClient, InstagramError, Reel
from instabot.storage.reels import ReelRow, save_reels, set_file

MAX_REELS = 5  # em cada grupo
MAX_POSTS = 30
MIN_AGE_DAYS = 14


@dataclass(frozen=True)
class Result:
    most: list[Reel]
    least: list[Reel]
    examined: int
    # Preenchido se a busca parou antes do fim; os grupos usam o que foi visto até ali.
    warning: str | None = None
    failures: list[str] = field(default_factory=list)


def parse_username(value: str) -> str:
    """Normaliza o nome do perfil (com ou sem @); lança ValueError se for inválido."""
    name = value.strip().removeprefix("@").lower()
    if not re.fullmatch(r"[a-z0-9_](?:[a-z0-9._]*[a-z0-9_])?", name):
        raise ValueError(f"Perfil inválido: {value!r}")
    return name


def choose_groups(reels: list[Reel], now: datetime) -> tuple[list[Reel], list[Reel]]:
    """Separa os mais e os menos curtidos, no máximo MAX_REELS em cada grupo.

    Os recentes não entram nos menos curtidos, pois ainda ganham curtidas. Reels
    com curtidas desconhecidas ficam fora dos dois grupos.
    """
    ranked = sorted((r for r in reels if r.likes is not None), key=lambda r: r.likes, reverse=True)
    limit = now - timedelta(days=MIN_AGE_DAYS)
    old = [r for r in ranked[MAX_REELS:] if r.posted_at <= limit]
    return ranked[:MAX_REELS], old[::-1][:MAX_REELS]


def collect_reels(client: InstagramClient, username: str, folder: Path, db: Path) -> Result:
    """Grava os números dos reels recentes e baixa os mais e os menos curtidos."""
    found: list[Reel] = []
    warning = None
    try:
        for reel in client.recent_reels(username, MAX_POSTS):
            found.append(reel)
    except InstagramError as err:
        if not found:
            raise
        warning = str(err)

    now = datetime.now(UTC)
    most, least = choose_groups(found, now)
    groups = {r.shortcode: "mais" for r in most} | {r.shortcode: "menos" for r in least}
    # Antes dos downloads, para uma falha neles não perder os números.
    save_reels(db, [_to_row(r, username, groups.get(r.shortcode), now) for r in found])

    failures = []
    for reel in most + least:
        path = folder / username / reel.filename
        try:
            client.download(reel, path.parent)
        except InstagramError as err:
            failures.append(f"{reel.shortcode}: {err}")
            continue
        if path.is_file():
            set_file(db, reel.shortcode, path)
        else:
            failures.append(f"{reel.shortcode}: o vídeo não foi salvo")
    return Result(most, least, len(found), warning, failures)


def _to_row(reel: Reel, username: str, group: str | None, now: datetime) -> ReelRow:
    return ReelRow(
        shortcode=reel.shortcode,
        username=username,
        posted_at=reel.posted_at.isoformat(),
        likes=reel.likes,
        comments=reel.comments,
        caption=reel.caption,
        duration_s=reel.duration_s,
        followers=reel.followers,
        grupo=group,
        collected_at=now.isoformat(timespec="seconds"),
    )


def describe(result: Result, username: str) -> list[str]:
    """Monta o resumo da coleta, em linhas, para o terminal e a janela."""
    lines = []
    if result.warning:
        lines.append(f"@{username}: busca incompleta: {result.warning}")
    for title, reels in (("mais curtidos", result.most), ("menos curtidos", result.least)):
        if reels:
            lines.append(f"  {title}:")
        for reel in reels:
            lines.append(f"    {reel.likes} curtidas  https://www.instagram.com/reel/{reel.shortcode}/")
    lines += [f"  falha ao baixar {failure}" for failure in result.failures]
    saved = len(result.most) + len(result.least) - len(result.failures)
    lines.append(f"@{username}: números de {result.examined} reel(s) salvos, {saved} vídeo(s) na pasta")
    return lines
