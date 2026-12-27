import json
import sqlite3
import subprocess
import sys

import pytest

from instabot import __main__ as cli
from instabot.integrations import ffmpeg
from instabot.integrations.whisper import Transcriber, Transcription, TranscriptionError, Word, join_hyphens
from instabot.services.analysis import (
    Stage,
    analyze,
    build_stages,
    count_pending,
    cut_metrics,
    group_cuts,
    results,
    select_stage,
    speech_metrics,
)
from instabot.storage.reels import ReelRow, save_reels, set_file


SPEECH = Transcription("en", "Stop. Now go", [Word("Stop.", 0.1, 0.4), Word("Now", 0.9, 1.0), Word("go", 3.0, 3.2)])
SILENCE = Transcription(None, "", [])


class FakeTranscriber:
    def __init__(self, error=None):
        self.error = error
        self.calls = 0

    def transcribe(self, path):
        self.calls += 1
        if self.error:
            raise self.error
        return SPEECH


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


def stage(version=1, extract=lambda path, required: {"nome": path.name}):
    return Stage("cortes", version, extract)


def run(db, stages, usernames=()):
    return [(o.video.shortcode, o.error) for o in analyze(db, stages, usernames)]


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
    assert run(db, [stage()]) == [("a", None), ("b", None)]
    assert run(db, [stage()]) == []
    assert run(db, [stage(version=2)]) == [("a", None), ("b", None)]
    assert saved(db)["a"] == (2, {"nome": "a.mp4"})


def test_so_os_perfis_pedidos(db):
    assert run(db, [stage()], ["bia"]) == [("b", None)]


def test_arquivo_ausente_ou_corrompido_nao_impede_os_outros(db, tmp_path):
    (tmp_path / "a.mp4").unlink()
    (failed, error), ok = run(db, [stage()])
    assert failed == "a" and "não encontrado" in error
    assert ok == ("b", None)

    def broken(path, required):
        raise ffmpeg.MediaError("corrompido")

    (tmp_path / "a.mp4").touch()
    assert run(db, [stage(2, broken)]) == [("a", "corrompido"), ("b", "corrompido")]
    assert list(saved(db)) == ["b"]


def test_ffmpeg_ausente_ou_com_falha(monkeypatch, tmp_path):
    def missing(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(ffmpeg.ToolMissingError, match="ffprobe não encontrado"):
        ffmpeg.duration(tmp_path / "x.mp4")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, b"", b"ruim\nmais"))
    with pytest.raises(ffmpeg.MediaError, match="^ruim$"):
        ffmpeg.scene_changes(tmp_path / "x.mp4", 0.1)


def test_analisar_nao_usa_o_instagram(monkeypatch, db, capsys):
    def forbidden():
        raise AssertionError("não deveria acessar o Instagram")

    monkeypatch.setattr(cli, "InstagramClient", forbidden)
    monkeypatch.setattr(cli, "DB_PATH", db)
    monkeypatch.setattr(cli, "Transcriber", lambda notify: FakeTranscriber())
    monkeypatch.setattr("sys.argv", ["instabot", "--analisar", "@Bia"])
    monkeypatch.setattr(ffmpeg, "duration", lambda path: 10.0)
    monkeypatch.setattr(ffmpeg, "scene_changes", lambda path, threshold: [1.0])
    cli.main()
    out = capsys.readouterr().out
    assert "@bia b: cortes: ok" in out and "@bia b: fala: ok" in out
    cli.main()
    assert capsys.readouterr().out == "Nada a analisar.\n"


def test_metricas_da_fala():
    metrics = speech_metrics(30, SPEECH)
    assert metrics["palavras"][0] == {"t": "Stop.", "ini": 0.1, "fim": 0.4}
    assert (metrics["idioma"], metrics["n_palavras"], metrics["palavras_por_min"]) == ("en", 3, 6)
    assert metrics["inicio_fala_s"] == 0.1
    assert metrics["pausas"] == 2  # a primeira tem exatamente 0,5 s
    assert metrics["texto_3s"] == "Stop. Now"


def test_palavra_com_hifen_conta_uma_vez():
    words = [Word("a", 0, 1), Word("three", 1, 2), Word("-point", 2, 3), Word("-", 3, 4)]
    assert join_hyphens(words) == [Word("a", 0, 1), Word("three-point", 1, 3), Word("-", 3, 4)]


def test_metricas_sem_fala():
    metrics = speech_metrics(30, SILENCE)
    assert (metrics["idioma"], metrics["inicio_fala_s"], metrics["texto"], metrics["texto_3s"]) == (None, None, "", "")
    assert (metrics["n_palavras"], metrics["palavras_por_min"], metrics["pausas"]) == (0, 0, 0)


def test_metricas_com_uma_palavra():
    metrics = speech_metrics(30, Transcription("pt", "Oi", [Word("Oi", 1, 1.2)]))
    assert (metrics["n_palavras"], metrics["pausas"], metrics["inicio_fala_s"]) == (1, 0, 1)


def test_falha_na_fala_mantem_os_cortes(monkeypatch, db):
    monkeypatch.setattr(ffmpeg, "duration", lambda path: 10.0)
    monkeypatch.setattr(ffmpeg, "scene_changes", lambda path, threshold: [])
    broken = FakeTranscriber(TranscriptionError("sem memória"))
    assert run(db, build_stages(broken)) == [("a", None), ("b", None), ("a", "sem memória"), ("b", "sem memória")]
    assert all("cortes" in data for _, data in saved(db).values())
    fixed = FakeTranscriber()
    assert run(db, build_stages(fixed)) == [("a", None), ("b", None)]
    assert run(db, build_stages(fixed)) == []
    assert fixed.calls == 2  # sem pendentes, nem chama o transcritor


def test_fala_exige_os_cortes(monkeypatch, db):
    def broken(path):
        raise ffmpeg.MediaError("corrompido")

    monkeypatch.setattr(ffmpeg, "duration", broken)
    transcriber = FakeTranscriber()
    assert run(db, build_stages(transcriber))[2:] == [("a", "falta a etapa cortes"), ("b", "falta a etapa cortes")]
    assert transcriber.calls == 0


def test_video_sem_audio_e_tratado_como_sem_fala(monkeypatch, tmp_path):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, b"\n", b""))
    assert ffmpeg.audio(tmp_path / "x.mp4") is None
    assert Transcriber(notify=print).transcribe(tmp_path / "x.mp4") == SILENCE
    assert "faster_whisper" not in sys.modules


def test_falha_na_gpu_continua_na_cpu(monkeypatch, tmp_path):
    messages, loads = [], []
    transcriber = Transcriber(messages.append)
    monkeypatch.setattr(ffmpeg, "audio", lambda path: b"som")

    def start():
        transcriber._model, transcriber._on_gpu = "cuda", True

    def load(device, compute_type):
        loads.append(device)
        return device

    def transcribe(audio):
        if transcriber._model == "cuda":
            raise RuntimeError("CUDA out of memory")
        return SPEECH

    monkeypatch.setattr(transcriber, "_start", start)
    monkeypatch.setattr(transcriber, "_load", load)
    monkeypatch.setattr(transcriber, "_run", transcribe)
    assert transcriber.transcribe(tmp_path / "a.mp4") == SPEECH
    assert transcriber.transcribe(tmp_path / "b.mp4") == SPEECH
    assert loads == ["cpu"]
    assert len(messages) == 1 and "CPU" in messages[0]


def test_escolher_uma_etapa_inclui_a_que_ela_exige():
    stages = build_stages(FakeTranscriber())
    assert [s.name for s in select_stage(stages, "cortes")] == ["cortes"]
    assert [s.name for s in select_stage(stages, "fala")] == ["cortes", "fala"]


def test_contagem_de_pendentes(db):
    stages = [stage()]
    assert (count_pending(db, stages), count_pending(db, stages, ["bia"])) == (2, 1)
    run(db, stages, ["bia"])
    assert (count_pending(db, stages), count_pending(db, stages, ["bia"])) == (1, 0)


def test_resultados_por_etapa(db):
    run(db, [stage()], ["bia"])
    assert [r.shortcode for r in results(db)] == ["a", "b", "c"]
    by_code = {r.shortcode: r.data for r in results(db, "cortes")}
    assert by_code == {"a": None, "b": {"nome": "b.mp4"}}  # c não foi baixado
    assert all(r.data is None for r in results(db, "fala"))
