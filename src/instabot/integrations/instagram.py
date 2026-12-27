"""Acesso anônimo a perfis públicos do Instagram, baseado no instaloader."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path

import instaloader
from instaloader.exceptions import InstaloaderException
from requests.exceptions import RequestException


class InstagramError(Exception):
    """O Instagram recusou a consulta ou não respondeu como esperado."""


_ERRORS = (InstaloaderException, RequestException, KeyError, ValueError)


@dataclass(frozen=True)
class Reel:
    shortcode: str
    posted_at: datetime  # UTC
    likes: int | None
    comments: int | None
    caption: str | None
    duration_s: float | None
    followers: int | None  # do perfil, na data da consulta
    post: instaloader.Post

    @property
    def filename(self) -> str:
        """Nome do vídeo salvo; segue o filename_pattern de InstagramClient."""
        return f"{self.posted_at:%Y-%m-%d}_{self.shortcode}.mp4"


def _count(post: instaloader.Post, key: str, normalized: int | None) -> int | None:
    """Lê um número do post; devolve None se ele for desconhecido.

    O instaloader troca números ausentes por 0, então o valor original decide
    se um 0 é real.
    """
    value = post._node.get(key)
    if value is None:
        value = normalized or None
    return value if value is not None and value >= 0 else None


def _to_reel(post: instaloader.Post, followers: int | None) -> Reel:
    # Sem login, get_posts() já traz cada post completo: nada aqui gera requisição.
    likes = None
    if not post._node.get("like_and_view_counts_disabled"):
        likes = _count(post, "like_count", post.likes)
    return Reel(
        shortcode=post.shortcode,
        posted_at=post.date_utc.replace(tzinfo=UTC),
        likes=likes,
        comments=_count(post, "comment_count", post.comments),
        caption=post.caption,
        duration_s=post.video_duration,
        followers=followers,
        post=post,
    )


def _followers(profile: instaloader.Profile) -> int | None:
    try:
        return profile.followers
    except KeyError:
        return None


class InstagramClient:
    def __init__(self) -> None:
        self._loader = instaloader.Instaloader(
            quiet=True,
            filename_pattern="{date_utc:%Y-%m-%d}_{shortcode}",
            download_pictures=False,
            download_video_thumbnails=False,
            download_comments=False,
            save_metadata=False,
            post_metadata_txt_pattern="",
            iphone_support=False,
            # Não insiste quando o Instagram limita o acesso.
            max_connection_attempts=1,
        )

    def recent_reels(self, username: str, max_posts: int) -> Iterator[Reel]:
        """Percorre os posts recentes do perfil e devolve só os vídeos."""
        try:
            profile = instaloader.Profile.from_username(self._loader.context, username)
            followers = _followers(profile)
            for post in islice(profile.get_posts(), max_posts):
                if post.is_video and post.video_url:
                    yield _to_reel(post, followers)
        except _ERRORS as err:
            raise InstagramError(str(err)) from err

    def download(self, reel: Reel, folder: Path) -> bool:
        """Baixa o vídeo; devolve False se ele já estava na pasta."""
        self._loader.dirname_pattern = str(folder)
        try:
            return self._loader.download_post(reel.post, target=folder.name)
        except (*_ERRORS, OSError) as err:
            raise InstagramError(str(err)) from err
