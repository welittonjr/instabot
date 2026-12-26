"""Janela do bot: recebe os perfis digitados e chama o serviço de reels."""

import queue
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from instabot.integrations.instagram import InstagramClient, InstagramError
from instabot.services.reels import MAX_REELS, download_top_reels, parse_username


class App:
    def __init__(self, root: tk.Tk, client: InstagramClient, folder: Path) -> None:
        self.root = root
        self._client = client
        self._folder = folder
        # O Tkinter só pode ser usado na thread principal; o download manda
        # as mensagens por esta fila. None indica o fim.
        self._messages: queue.Queue[str | None] = queue.Queue()

        root.title("instabot")
        root.minsize(560, 400)
        ttk.Style(root).theme_use("clam")
        frame = ttk.Frame(root, padding=16)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(4, weight=1)

        ttk.Label(frame, text="Perfis do Instagram (separe com espaço ou vírgula):").grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        self.entry = ttk.Entry(frame)
        self.entry.grid(row=1, column=0, sticky="ew", pady=8)
        self.entry.bind("<Return>", lambda _event: self.start())
        self.entry.focus()
        self.button = ttk.Button(frame, text="Baixar reels", command=self.start)
        self.button.grid(row=1, column=1, padx=(8, 0))
        ttk.Label(
            frame, text=f"Até {MAX_REELS} reels por perfil, os mais curtidos entre os posts recentes."
        ).grid(row=2, column=0, columnspan=2, sticky="w")
        self.progress = ttk.Progressbar(frame, mode="indeterminate")
        self.progress.grid(row=3, column=0, columnspan=2, sticky="ew", pady=8)

        self.log = tk.Text(frame, height=12, wrap="word", state="disabled")
        self.log.grid(row=4, column=0, sticky="nsew", columnspan=2)
        scroll = ttk.Scrollbar(frame, command=self.log.yview)
        scroll.grid(row=4, column=2, sticky="ns")
        self.log.configure(yscrollcommand=scroll.set)
        ttk.Button(frame, text="Abrir pasta", command=self.open_folder).grid(
            row=5, column=0, columnspan=2, sticky="e", pady=(8, 0)
        )

    def start(self) -> None:
        """Valida os perfis e inicia o download em segundo plano."""
        if self.button.instate(["disabled"]):
            return
        try:
            names = [parse_username(n) for n in self.entry.get().replace(",", " ").split()]
        except ValueError as err:
            self._write(str(err))
            return
        if not names:
            self._write("Digite pelo menos um perfil.")
            return
        self.button.state(["disabled"])
        self.progress.start()
        threading.Thread(target=self._work, args=(list(dict.fromkeys(names)),), daemon=True).start()
        self._poll()

    def _work(self, names: list[str]) -> None:
        send = self._messages.put
        try:
            for name in names:
                send(f"@{name}: buscando reels (pode levar alguns minutos)...")
                try:
                    result = download_top_reels(self._client, name, self._folder)
                except InstagramError as err:
                    send(f"@{name}: falhou: {err}")
                    continue
                if result.warning:
                    send(f"@{name}: busca incompleta: {result.warning}")
                for reel in result.reels:
                    send(f"   {reel.likes} curtidas - {reel.shortcode}")
                send(f"@{name}: {len(result.reels)} reel(s) em {self._folder / name}")
        except Exception as err:  # sem isto a janela ficaria ocupada para sempre
            send(f"Erro inesperado: {err!r}")
        finally:
            send(None)

    def _poll(self) -> None:
        while True:
            try:
                message = self._messages.get_nowait()
            except queue.Empty:
                self.root.after(100, self._poll)
                return
            if message is None:
                self.progress.stop()
                self.button.state(["!disabled"])
                return
            self._write(message)

    def _write(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.configure(state="disabled")
        self.log.see("end")

    def open_folder(self) -> None:
        """Abre a pasta dos vídeos no gerenciador de arquivos."""
        self._folder.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.Popen(["xdg-open", str(self._folder.resolve())])
        except OSError:
            self._write(f"Abra a pasta manualmente: {self._folder.resolve()}")


def run(client: InstagramClient, folder: Path) -> None:
    """Abre a janela e espera até ela ser fechada."""
    root = tk.Tk(className="instabot")
    App(root, client, folder)
    root.mainloop()
