import argparse
import sqlite3
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from instabot.__main__ import username
from instabot.integrations.instagram import InstagramError, Reel, _to_reel
from instabot.services.reels import choose_groups, collect_reels, describe

NOW = datetime.now(UTC)


def make_reel(code, likes, days=60):
    return Reel(code, NOW - timedelta(days=days), likes, 1, "legenda", 30.0, 1000, None)


class FakeClient:
    def __init__(self, reels, error=None, broken=()):
        self.reels = reels
        self.error = error
        self.broken = broken

    def recent_reels(self, name, max_posts):
        yield from self.reels
        if self.error:
            raise self.error

    def download(self, reel, folder):
        if reel.shortcode in self.broken:
            raise InstagramError("sem vídeo")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / reel.filename).touch()
        return True


@pytest.fixture
def collect(tmp_path):
    def run(client):
        return collect_reels(client, "fulano", tmp_path / "reels", tmp_path / "t.db")

    return run


@pytest.fixture
def rows(tmp_path):
    def read():
        conn = sqlite3.connect(tmp_path / "t.db")
        conn.row_factory = sqlite3.Row
        result = {r["shortcode"]: dict(r) for r in conn.execute("SELECT * FROM reels")}
        conn.close()
        return result

    return read


def likes_of(likes, days=60):
    return [make_reel(f"r{n}", n, days) for n in likes]


def test_doze_reels_formam_dois_grupos_de_cinco():
    most, least = choose_groups(likes_of([3, 12, 7, 1, 9, 5, 11, 2, 8, 4, 10, 6]), NOW)
    assert [r.likes for r in most] == [12, 11, 10, 9, 8]
    assert [r.likes for r in least] == [1, 2, 3, 4, 5]


def test_com_poucos_reels_os_mais_curtidos_tem_prioridade():
    most, least = choose_groups(likes_of(range(1, 8)), NOW)
    assert [r.likes for r in most] == [7, 6, 5, 4, 3]
    assert [r.likes for r in least] == [1, 2]


def test_recente_so_entra_nos_mais_curtidos():
    reels = [make_reel("alto", 99, days=1), make_reel("baixo", 0, days=13), *likes_of(range(1, 7))]
    most, least = choose_groups(reels, NOW)
    assert most[0].shortcode == "alto"
    assert [r.likes for r in least] == [1, 2]


def test_curtidas_desconhecidas_sao_gravadas_fora_dos_grupos(collect, rows):
    result = collect(FakeClient([make_reel("oculto", None), make_reel("zero", 0)]))
    assert [r.shortcode for r in result.most] == ["zero"]
    assert result.least == []
    saved = rows()
    assert (saved["oculto"]["likes"], saved["oculto"]["grupo"]) == (None, None)
    assert (saved["zero"]["likes"], saved["zero"]["grupo"]) == (0, "mais")


def test_grava_todos_e_registra_so_os_baixados(collect, rows, tmp_path):
    collect(FakeClient(likes_of(range(1, 13))))
    saved = rows()
    assert len(saved) == 12
    assert saved["r6"]["file"] is None
    path = tmp_path / "reels" / "fulano" / make_reel("r12", 12).filename
    assert saved["r12"]["file"] == path.as_posix()
    assert sum(r["file"] is not None for r in saved.values()) == 10


def test_nova_coleta_atualiza_sem_duplicar_nem_perder_o_arquivo(collect, rows):
    collect(FakeClient([make_reel("a", 1)]))
    file = rows()["a"]["file"]
    collect(FakeClient([make_reel("a", None)]))
    saved = rows()
    assert len(saved) == 1
    assert (saved["a"]["likes"], saved["a"]["grupo"], saved["a"]["file"]) == (None, None, file)


def test_busca_interrompida_usa_o_que_achou_e_avisa(collect, rows):
    result = collect(FakeClient(likes_of([1, 2]), InstagramError("limite")))
    assert [r.likes for r in result.most] == [2, 1]
    assert result.warning == "limite"
    assert len(rows()) == 2


def test_falha_sem_nenhum_reel(collect):
    with pytest.raises(InstagramError):
        collect(FakeClient([], InstagramError("limite")))


def test_falha_em_um_download_nao_impede_os_outros(collect, rows):
    result = collect(FakeClient(likes_of([1, 2, 3]), broken=("r3",)))
    assert result.failures == ["r3: sem vídeo"]
    saved = rows()
    assert (saved["r3"]["likes"], saved["r3"]["file"]) == (3, None)
    assert saved["r1"]["file"] and saved["r2"]["file"]
    assert "2 vídeo(s) na pasta" in describe(result, "fulano")[-1]


@pytest.mark.parametrize(
    ("node", "normalized", "expected"),
    [
        ({"like_count": 5}, 5, 5),
        ({"like_count": 0}, 0, 0),
        ({"like_count": None}, 0, None),
        ({}, 0, None),
        ({}, 7, 7),
        ({"like_count": -1}, -1, None),
        ({"like_count": 3, "like_and_view_counts_disabled": True}, 3, None),
    ],
)
def test_curtidas_ausentes_ou_ocultas_nao_viram_zero(node, normalized, expected):
    post = SimpleNamespace(
        _node=node, shortcode="a_-b", date_utc=datetime(2026, 1, 2), likes=normalized,
        comments=0, caption=None, video_duration=None,
    )
    reel = _to_reel(post, None)
    assert reel.likes == expected
    assert reel.comments is None
    assert reel.filename == "2026-01-02_a_-b.mp4"


def test_nome_do_perfil():
    assert username("@Fulano.x") == "fulano.x"
    for invalid in ("", "..", "../x", "a b"):
        with pytest.raises(argparse.ArgumentTypeError):
            username(invalid)
