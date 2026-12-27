"""Objetos falsos e funções usados por vários testes."""

import json
import sqlite3

from instabot.integrations.whisper import Transcription, Word
from instabot.services.analysis import analyze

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


HOOK = {"tipo": "lista", "motivo": "enumera", "texto_na_tela": " 34 estilos "}


class FakeVision:
    def __init__(self, answer=HOOK):
        self.answer = answer
        self.prompts = []

    def ask(self, prompt, images, schema):
        self.prompts.append(prompt)
        return self.answer


def run(db, stages, usernames=()):
    return [(o.video.shortcode, o.error) for o in analyze(db, stages, usernames)]


def saved(db):
    conn = sqlite3.connect(db)
    rows = {code: (version, json.loads(data)) for code, version, data in
            conn.execute("SELECT shortcode, versao, dados FROM features")}
    conn.close()
    return rows
