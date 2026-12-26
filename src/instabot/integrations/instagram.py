"""Acesso anônimo a perfis públicos do Instagram, baseado no instaloader."""

from collections.abc import Iterator
from dataclasses import dataclass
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
    likes: int
    post: instaloader.Post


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
            for post in islice(profile.get_posts(), max_posts):
                if post.is_video and post.video_url:
                    yield Reel(post.shortcode, post.likes or 0, post)
        except _ERRORS as err:
            raise InstagramError(str(err)) from err

    def download(self, reel: Reel, folder: Path) -> bool:
        """Baixa o vídeo; devolve False se ele já estava na pasta."""
        self._loader.dirname_pattern = str(folder)
        try:
            return self._loader.download_post(reel.post, target=folder.name)
        except (*_ERRORS, OSError) as err:
            raise InstagramError(str(err)) from err
