import argparse

import pytest

from instabot.__main__ import username
from instabot.integrations.instagram import InstagramError, Reel
from instabot.services.reels import download_top_reels


class FakeClient:
    def __init__(self, likes, error=None):
        self.likes = likes
        self.error = error
        self.downloads = []

    def recent_reels(self, name, max_posts):
        for i, likes in enumerate(self.likes):
            yield Reel(f"r{i}", likes, None)
        if self.error:
            raise self.error

    def download(self, reel, folder):
        self.downloads.append((reel.likes, folder))
        return True


def test_baixa_os_cinco_mais_curtidos(tmp_path):
    client = FakeClient([10, 70, 30, 50, 20, 60, 40])
    download_top_reels(client, "fulano", tmp_path)
    assert client.downloads == [(n, tmp_path / "fulano") for n in (70, 60, 50, 40, 30)]


def test_perfil_com_poucos_reels(tmp_path):
    client = FakeClient([1, 2])
    assert len(download_top_reels(client, "fulano", tmp_path).reels) == 2


def test_busca_interrompida_usa_o_que_achou_e_avisa(tmp_path):
    client = FakeClient([1, 2], InstagramError("limite"))
    result = download_top_reels(client, "fulano", tmp_path)
    assert [r.likes for r in result.reels] == [2, 1]
    assert result.warning == "limite"


def test_falha_sem_nenhum_reel(tmp_path):
    with pytest.raises(InstagramError):
        download_top_reels(FakeClient([], InstagramError("limite")), "fulano", tmp_path)


def test_nome_do_perfil():
    assert username("@Fulano.x") == "fulano.x"
    for invalid in ("", "..", "../x", "a b"):
        with pytest.raises(argparse.ArgumentTypeError):
            username(invalid)
