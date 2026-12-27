"""Extração das características dos vídeos baixados, sem acesso ao Instagram."""

from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from instabot.integrations import ffmpeg
from instabot.storage.features import Video, pending_videos, save_feature

# Calibrados com contagem visual; veja docs/specs/02-duracao-e-cortes.md.
# Ao mudar qualquer um, suba a versão da etapa "cortes".
CUT_THRESHOLD = 0.13
MIN_CUT_GAP_S = 0.3


@dataclass(frozen=True)
class Stage:
    name: str
    version: int
    extract: Callable[[Path], dict]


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


def _extract_cuts(path: Path) -> dict:
    return cut_metrics(ffmpeg.duration(path), group_cuts(ffmpeg.scene_changes(path, CUT_THRESHOLD)))


STAGES = (Stage("cortes", 1, _extract_cuts),)


def analyze(db: Path, usernames: Collection[str] = (), stages: Sequence[Stage] = STAGES) -> Iterator[Outcome]:
    """Executa as etapas pendentes de cada vídeo; a falha de um não impede os outros."""
    for stage in stages:
        for video in pending_videos(db, stage.name, stage.version, usernames):
            try:
                if not video.file.is_file():
                    raise ffmpeg.MediaError(f"arquivo não encontrado: {video.file}")
                data = stage.extract(video.file)
            except ffmpeg.MediaError as err:
                yield Outcome(video, stage.name, str(err))
                continue
            save_feature(db, video.shortcode, stage.name, stage.version, data)
            yield Outcome(video, stage.name)
