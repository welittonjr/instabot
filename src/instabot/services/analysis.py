"""Extração das características dos vídeos baixados, sem acesso ao Instagram."""

from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from instabot.integrations import ffmpeg
from instabot.integrations.ollama import Vision, VisionError
from instabot.integrations.whisper import MODEL, Transcriber, Transcription, TranscriptionError
from instabot.services.hooks import FRAME_TIMES, classify_hook
from instabot.storage.features import ReelResult, Video, list_results, load_feature, pending_videos, save_feature

# Calibrados com contagem visual; veja docs/specs/02-duracao-e-cortes.md.
# Ao mudar qualquer um, suba a versão da etapa "cortes".
CUT_THRESHOLD = 0.13
MIN_CUT_GAP_S = 0.3
# Intervalo entre palavras que conta como pausa; ao mudar, suba a versão da etapa "fala".
MIN_PAUSE_S = 0.5


@dataclass(frozen=True)
class Stage:
    name: str
    version: int
    # Recebe o vídeo e os dados da etapa indicada em requires (vazios se não houver).
    extract: Callable[[Path, dict], dict]
    requires: str | None = None


@dataclass(frozen=True)
class Outcome:
    video: Video
    stage: str
    error: str | None = None


def group_cuts(times: Sequence[float]) -> list[float]:
    """Conta uma vez só as transições animadas, que mudam vários quadros seguidos."""
    cuts: list[float] = []
    for time in times:
        if not cuts or time - cuts[-1] >= MIN_CUT_GAP_S:
            cuts.append(time)
    return cuts


def cut_metrics(duration_s: float, cuts: Sequence[float]) -> dict:
    """Calcula o ritmo de cortes."""
    if duration_s <= 0:
        raise ffmpeg.MediaError("vídeo sem duração")
    return {
        "duracao_s": round(duration_s, 3),
        "cortes_s": [round(cut, 3) for cut in cuts],
        "cortes": len(cuts),
        "cortes_por_min": round(len(cuts) / duration_s * 60, 2),
        "plano_medio_s": round(duration_s / (len(cuts) + 1), 2),
        "cortes_3s": sum(cut < 3 for cut in cuts),
    }


def speech_metrics(duration_s: float, speech: Transcription) -> dict:
    """Calcula o ritmo da fala; sem fala, as contagens são zero."""
    words = speech.words
    # O arredondamento evita que 0,5 s vire 0,4999... na subtração.
    gaps = [round(after.start - before.end, 3) for before, after in pairwise(words)]
    return {
        "idioma": speech.language,
        "modelo": MODEL,
        "texto": speech.text,
        "palavras": [{"t": w.text, "ini": round(w.start, 3), "fim": round(w.end, 3)} for w in words],
        "n_palavras": len(words),
        "palavras_por_min": round(len(words) / duration_s * 60, 1),
        "inicio_fala_s": round(words[0].start, 3) if words else None,
        "pausas": sum(gap >= MIN_PAUSE_S for gap in gaps),
        "texto_3s": " ".join(w.text for w in words if w.start < 3),
    }


def _extract_cuts(path: Path, _required: dict) -> dict:
    return cut_metrics(ffmpeg.duration(path), group_cuts(ffmpeg.scene_changes(path, CUT_THRESHOLD)))


def build_stages(transcriber: Transcriber, vision: Vision) -> tuple[Stage, ...]:
    """Monta as etapas da análise, na ordem em que devem rodar."""

    def extract_speech(path: Path, cuts: dict) -> dict:
        return speech_metrics(cuts["duracao_s"], transcriber.transcribe(path))

    def extract_hook(path: Path, speech: dict) -> dict:
        return classify_hook(vision, ffmpeg.frames(path, FRAME_TIMES), speech)

    return (
        Stage("cortes", 1, _extract_cuts),
        Stage("fala", 2, extract_speech, requires="cortes"),
        Stage("gancho", 1, extract_hook, requires="fala"),
    )


def select_stage(stages: Sequence[Stage], name: str) -> list[Stage]:
    """Devolve a etapa pedida, precedida das que ela exige."""
    by_name = {stage.name: stage for stage in stages}
    selected: list[Stage] = []
    required: str | None = name
    while required:
        selected.insert(0, by_name[required])
        required = by_name[required].requires
    return selected


def count_pending(db: Path, stages: Sequence[Stage], usernames: Collection[str] = ()) -> int:
    """Conta quantas análises faltam, somando as etapas."""
    return sum(len(pending_videos(db, stage.name, stage.version, usernames)) for stage in stages)


def results(db: Path, stage: str | None = None) -> list[ReelResult]:
    """Lista os reels coletados ou, com stage, os vídeos baixados e o resultado dela."""
    return list_results(db, stage)


def analyze(db: Path, stages: Sequence[Stage], usernames: Collection[str] = ()) -> Iterator[Outcome]:
    """Executa as etapas pendentes de cada vídeo; a falha de um não impede os outros."""
    for stage in stages:
        for video in pending_videos(db, stage.name, stage.version, usernames):
            try:
                if not video.file.is_file():
                    raise ffmpeg.MediaError(f"arquivo não encontrado: {video.file}")
                required = load_feature(db, video.shortcode, stage.requires) if stage.requires else {}
                if required is None:
                    raise ffmpeg.MediaError(f"falta a etapa {stage.requires}")
                data = stage.extract(video.file, required)
            except (ffmpeg.MediaError, TranscriptionError, VisionError) as err:
                yield Outcome(video, stage.name, str(err))
                continue
            save_feature(db, video.shortcode, stage.name, stage.version, data)
            yield Outcome(video, stage.name)
