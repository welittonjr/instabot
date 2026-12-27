import json
from types import SimpleNamespace

import pytest
import requests
from helpers import HOOK, SILENCE, SPEECH, FakeTranscriber, FakeVision, run, saved

from instabot.integrations import ffmpeg
from instabot.integrations.ollama import Vision, VisionError
from instabot.integrations.whisper import TranscriptionError
from instabot.services.analysis import build_stages, speech_metrics
from instabot.services.hooks import build_prompt, classify_hook, first_sentence

SPOKEN = speech_metrics(30, SPEECH)
SILENT = speech_metrics(30, SILENCE)


@pytest.fixture
def media(monkeypatch):
    monkeypatch.setattr(ffmpeg, "duration", lambda path: 10.0)
    monkeypatch.setattr(ffmpeg, "scene_changes", lambda path, threshold: [])
    monkeypatch.setattr(ffmpeg, "frames", lambda path, times: [b"jpg"])


def test_classifica():
    result = classify_hook(FakeVision(), [b"jpg"], SPOKEN)
    assert (result["tipo"], result["texto_na_tela"]) == ("lista", "34 estilos")


@pytest.mark.parametrize("answer", [{}, HOOK | {"tipo": "novidade"}, HOOK | {"tipo": ["lista"]}, HOOK | {"motivo": None}])
def test_resposta_invalida_nao_e_gravada(media, db, answer):
    outcomes = run(db, build_stages(FakeTranscriber(), FakeVision(answer)))
    assert [bool(error) for _, error in outcomes] == [False] * 4 + [True] * 2
    assert all("tipo" not in data for _, data in saved(db).values())


def test_sem_fala_usa_so_os_quadros():
    prompt = build_prompt(SILENT)
    assert "não tem fala" in prompt and "<fala>" not in prompt
    assert "<fala>Stop. Now</fala>" in build_prompt(SPOKEN)


def test_primeira_frase():
    assert first_sentence(SPOKEN) == "Stop."
    assert first_sentence(SILENT) == ""
    assert len(first_sentence({"palavras": [{"t": "a"}] * 100}).split()) == 40


def test_pergunta_nao_leva_numeros_de_desempenho(media, db):
    vision = FakeVision()
    run(db, build_stages(FakeTranscriber(), vision))
    assert len(vision.prompts) == 2
    # O banco de teste tem os perfis "ana" e "bia", com curtidas e comentários.
    assert vision.prompts == [build_prompt(SPOKEN | {"palavras_por_min": 0})] * 2
    assert not any(word in vision.prompts[0].lower() for word in ("curtida", "comentário", "seguidor", "perfil"))
    run(db, build_stages(FakeTranscriber(), vision))
    assert len(vision.prompts) == 2  # não classifica de novo


def test_gancho_exige_a_fala(media, db):
    vision = FakeVision()
    outcomes = run(db, build_stages(FakeTranscriber(TranscriptionError("x")), vision))
    assert outcomes[4:] == [("a", "falta a etapa fala"), ("b", "falta a etapa fala")]
    assert vision.prompts == []


def respond(monkeypatch, status, content):
    body = {"message": {"content": content}}
    response = SimpleNamespace(status_code=status, ok=status < 400, text="erro", json=lambda: body)
    monkeypatch.setattr(requests, "post", lambda url, **kwargs: response)


def test_respostas_do_ollama(monkeypatch):
    respond(monkeypatch, 200, json.dumps(HOOK))
    assert Vision().ask("p", [b"jpg"], {}) == HOOK
    for content in ('{"tipo": "li', "[]"):
        respond(monkeypatch, 200, content)
        with pytest.raises(VisionError, match="fora do formato"):
            Vision().ask("p", [], {})
    respond(monkeypatch, 500, "")
    with pytest.raises(VisionError, match="500"):
        Vision().ask("p", [], {})
    respond(monkeypatch, 404, "")
    with pytest.raises(ffmpeg.ToolMissingError, match="ollama pull"):
        Vision().ask("p", [], {})


def test_ollama_desligado_mantem_as_etapas_anteriores(monkeypatch, media, db):
    def refuse(*args, **kwargs):
        raise requests.ConnectionError

    monkeypatch.setattr(requests, "post", refuse)
    with pytest.raises(ffmpeg.ToolMissingError, match="não está rodando"):
        run(db, build_stages(FakeTranscriber(), Vision()))
    assert run(db, build_stages(FakeTranscriber(), FakeVision())) == [("a", None), ("b", None)]
