"""Transcrição local da fala, com o faster-whisper."""

import ctypes
import importlib.util
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from instabot.integrations import ffmpeg

MODEL = "large-v3-turbo"
_MODEL_SIZE = "1,6 GB"


class TranscriptionError(Exception):
    """O modelo falhou ao transcrever um vídeo."""


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float


@dataclass(frozen=True)
class Transcription:
    language: str | None  # None quando não há fala
    text: str
    words: list[Word]


_SILENCE = Transcription(None, "", [])


class Transcriber:
    """Transcreve vídeos; só carrega o modelo no primeiro que tiver áudio."""

    def __init__(self, notify: Callable[[str], None]) -> None:
        self._notify = notify
        self._model = None
        self._on_gpu = False

    def transcribe(self, path: Path) -> Transcription:
        audio = ffmpeg.audio(path)
        if not audio:
            return _SILENCE
        if self._model is None:
            self._start()
        try:
            return self._run(audio)
        except RuntimeError as err:
            if not self._on_gpu:
                raise TranscriptionError(str(err)) from err
            # Bibliotecas ausentes e falta de memória só aparecem ao transcrever.
            self._use_cpu(str(err))
        try:
            return self._run(audio)
        except RuntimeError as err:
            raise TranscriptionError(str(err)) from err

    def _start(self) -> None:
        import ctranslate2

        if not ctranslate2.get_cuda_device_count():
            self._use_cpu("nenhuma placa NVIDIA encontrada")
            return
        try:
            _preload_cublas()
            self._model = self._load("cuda", "float16")
            self._on_gpu = True
        except (RuntimeError, OSError) as err:
            self._use_cpu(str(err))

    def _use_cpu(self, reason: str) -> None:
        self._notify(f"Transcrevendo na CPU, mais devagar: {reason}")
        self._model = None  # libera a memória da GPU
        self._on_gpu = False
        self._model = self._load("cpu", "int8")

    def _load(self, device: str, compute_type: str):
        from faster_whisper import WhisperModel

        return WhisperModel(self._model_path(), device=device, compute_type=compute_type)

    def _model_path(self) -> str:
        from faster_whisper import download_model
        from huggingface_hub.errors import LocalEntryNotFoundError

        try:
            path = download_model(MODEL, local_files_only=True)
            if (Path(path) / "model.bin").is_file():
                return path
        except LocalEntryNotFoundError:
            pass
        self._notify(f"Baixando o modelo de transcrição ({_MODEL_SIZE}, só na primeira vez)...")
        try:
            return download_model(MODEL)
        except Exception as err:  # a biblioteca repassa erros de rede de vários tipos
            raise ffmpeg.ToolMissingError(f"Não foi possível baixar o modelo de transcrição: {err}") from err

    def _run(self, audio: bytes) -> Transcription:
        import numpy as np

        # O áudio vem do ffmpeg: o faster-whisper 1.2.1 não abre arquivos com o PyAV atual.
        segments, info = self._model.transcribe(
            np.frombuffer(audio, np.float32), word_timestamps=True, vad_filter=True
        )
        segments = list(segments)  # a transcrição só acontece ao percorrer
        words = join_hyphens(
            Word(word.word.strip(), float(word.start), float(word.end))
            for segment in segments
            for word in segment.words or []
        )
        if not words:
            return _SILENCE
        return Transcription(info.language, "".join(segment.text for segment in segments).strip(), words)


def join_hyphens(words: Iterable[Word]) -> list[Word]:
    """Junta palavras como "three-point", que o modelo separa em "three" e "-point"."""
    joined: list[Word] = []
    for word in words:
        if joined and len(word.text) > 1 and word.text[0] == "-":
            first = joined.pop()
            word = Word(first.text + word.text, first.start, word.end)
        joined.append(word)
    return joined


def _preload_cublas() -> None:
    """Carrega a cuBLAS 12 do ambiente do projeto, que o ctranslate2 procura pelo nome."""
    try:
        spec = importlib.util.find_spec("nvidia.cublas")
    except ModuleNotFoundError:
        return
    if spec is None or not spec.submodule_search_locations:
        return
    folder = Path(next(iter(spec.submodule_search_locations))) / "lib"
    for name in ("libcublasLt.so.12", "libcublas.so.12"):
        if (folder / name).is_file():
            ctypes.CDLL(str(folder / name), mode=ctypes.RTLD_GLOBAL)
