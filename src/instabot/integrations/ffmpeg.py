"""Medições em arquivos de vídeo, feitas com ffmpeg e ffprobe."""

import re
import subprocess
from collections.abc import Sequence
from pathlib import Path

_TIMEOUT_S = 300


class MediaError(Exception):
    """O vídeo não pôde ser lido."""


class ToolMissingError(Exception):
    """Falta um programa ou modelo de que a análise depende."""


def duration(path: Path) -> float:
    """Devolve a duração do vídeo, em segundos."""
    output = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)])
    try:
        return float(output)
    except ValueError as err:
        raise MediaError(f"duração desconhecida: {output.strip()!r}") from err


def scene_changes(path: Path, threshold: float) -> list[float]:
    """Devolve os tempos, em segundos, dos quadros que mudam mais que threshold (0 a 1)."""
    # -xerror: sem ele, um arquivo truncado seria analisado só em parte, em silêncio.
    output = _run([
        "ffmpeg", "-v", "error", "-nostdin", "-xerror", "-i", str(path),
        "-vf", f"select='gt(scene,{threshold})',metadata=print:file=-",
        "-an", "-f", "null", "/dev/null",
    ])  # fmt: skip
    return [float(value) for value in re.findall(r"pts_time:([\d.]+)", output)]


def audio(path: Path) -> bytes | None:
    """Devolve o som em 16 kHz, um canal, float32; None se não houver trilha de áudio."""
    streams = _run([
        "ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(path)
    ])  # fmt: skip
    if not streams.strip():
        return None
    return _run_bytes([
        "ffmpeg", "-v", "error", "-nostdin", "-xerror", "-i", str(path),
        "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-",
    ])  # fmt: skip


def frames(path: Path, times: Sequence[float]) -> list[bytes]:
    """Devolve em JPEG o quadro de cada tempo; os que passam do fim do vídeo ficam de fora."""
    images = [
        _run_bytes([
            "ffmpeg", "-v", "error", "-nostdin", "-ss", str(time), "-i", str(path), "-frames:v", "1",
            "-vf", "scale=540:-2", "-c:v", "mjpeg", "-q:v", "3", "-f", "image2pipe", "-",
        ])
        for time in times
    ]  # fmt: skip
    images = [image for image in images if image]
    if not images:
        raise MediaError("nenhum quadro encontrado")
    return images


def _run(command: list[str]) -> str:
    return _run_bytes(command).decode(errors="replace")


def _run_bytes(command: list[str]) -> bytes:
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=_TIMEOUT_S)
    except FileNotFoundError as err:
        raise ToolMissingError(f"{command[0]} não encontrado. Instale o ffmpeg.") from err
    except subprocess.TimeoutExpired as err:
        raise MediaError(f"{command[0]} passou de {_TIMEOUT_S} s") from err
    if done.returncode:
        lines = done.stderr.decode(errors="replace").strip().splitlines()
        raise MediaError(lines[0] if lines else f"{command[0]} terminou com código {done.returncode}")
    return done.stdout
