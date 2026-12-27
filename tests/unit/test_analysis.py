import json
import sqlite3
import subprocess

import pytest

from instabot import __main__ as cli
from instabot.integrations import ffmpeg
from instabot.services.analysis import Stage, analyze, cut_metrics, group_cuts
from instabot.storage.reels import ReelRow, save_reels, set_file


@pytest.fixture
def db(tmp_path):
    """Banco com a (ana), b (bia) e c (bia, não baixado)."""
    path = tmp_path / "t.db"
    save_reels(path, [
        ReelRow(code, user, "2026-01-01", 1, 1, None, None, 1, None, "2026-02-01")
        for code, user in (("a", "ana"), ("b", "bia"), ("c", "bia"))
    ])
    for code in "ab":
        (tmp_path / f"{code}.mp4").touch()
        set_file(path, code, tmp_path / f"{code}.mp4")
    return path


def stage(version=1, extract=lambda path: {"nome": path.name}):
    return Stage("cortes", version, extract)


def run(db, *args, **kwargs):
    return [(o.video.shortcode, o.error) for o in analyze(db, *args, **kwargs)]


def saved(db):
    conn = sqlite3.connect(db)
    rows = {code: (version, json.loads(data)) for code, version, data in
            conn.execute("SELECT shortcode, versao, dados FROM features")}
    conn.close()
    return rows


def test_metricas_com_cortes():
    assert cut_metrics(30, [1.2, 2.999, 3.0, 10]) == {
        "duracao_s": 30, "cortes_s": [1.2, 2.999, 3.0, 10], "cortes": 4,
        "cortes_por_min": 8, "plano_medio_s": 6, "cortes_3s": 2,
    }


def test_metricas_sem_cortes():
    metrics = cut_metrics(40, [])
    assert (metrics["cortes"], metrics["cortes_por_min"], metrics["plano_medio_s"]) == (0, 0, 40)


def test_transicao_animada_conta_uma_vez():
    assert group_cuts([]) == []
    assert group_cuts([1.0, 1.04, 1.25, 1.31, 5.0]) == [1.0, 1.31, 5.0]


def test_nao_reprocessa_a_mesma_versao(db):
    assert run(db, stages=[stage()]) == [("a", None), ("b", None)]
    assert run(db, stages=[stage()]) == []
    assert run(db, stages=[stage(version=2)]) == [("a", None), ("b", None)]
    assert saved(db)["a"] == (2, {"nome": "a.mp4"})


def test_so_os_perfis_pedidos(db):
    assert run(db, ["bia"], [stage()]) == [("b", None)]


def test_arquivo_ausente_ou_corrompido_nao_impede_os_outros(db, tmp_path):
    (tmp_path / "a.mp4").unlink()
    (failed, error), ok = run(db, stages=[stage()])
    assert failed == "a" and "não encontrado" in error
    assert ok == ("b", None)

    def broken(path):
        raise ffmpeg.MediaError("corrompido")

    (tmp_path / "a.mp4").touch()
    assert run(db, stages=[stage(2, broken)]) == [("a", "corrompido"), ("b", "corrompido")]
    assert list(saved(db)) == ["b"]


def test_ffmpeg_ausente_ou_com_falha(monkeypatch, tmp_path):
    def missing(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(ffmpeg.ToolMissingError, match="ffprobe não encontrado"):
        ffmpeg.duration(tmp_path / "x.mp4")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "ruim\nmais"))
    with pytest.raises(ffmpeg.MediaError, match="^ruim$"):
        ffmpeg.scene_changes(tmp_path / "x.mp4", 0.1)


def test_analisar_nao_usa_o_instagram(monkeypatch, db, capsys):
    def forbidden():
        raise AssertionError("não deveria acessar o Instagram")

    monkeypatch.setattr(cli, "InstagramClient", forbidden)
    monkeypatch.setattr(cli, "DB_PATH", db)
    monkeypatch.setattr("sys.argv", ["instabot", "--analisar", "@Bia"])
    monkeypatch.setattr(ffmpeg, "duration", lambda path: 10.0)
    monkeypatch.setattr(ffmpeg, "scene_changes", lambda path, threshold: [1.0])
    cli.main()
    assert "@bia b: cortes: ok" in capsys.readouterr().out
    cli.main()
    assert capsys.readouterr().out == "Nada a analisar.\n"
