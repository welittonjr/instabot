"""Janela do bot: uma aba por etapa, com execução e resultados."""

import queue
import subprocess
import threading
import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from tkinter import ttk
from typing import Any

from instabot.integrations.ffmpeg import ToolMissingError
from instabot.integrations.instagram import InstagramClient, InstagramError
from instabot.services.analysis import Stage, analyze, count_pending, results, select_stage
from instabot.services.reels import MAX_REELS, collect_reels, describe, parse_username

ALL = "Todos os perfis"

type Notify = Callable[[str], None]
type Progress = Callable[[int, int], None]
type Work = Callable[[Notify, Progress], None]


@dataclass(frozen=True)
class Column:
    title: str
    width: int
    value: Callable[[Any], Any]  # recebe o ReelResult; o valor cru serve para ordenar
    stretch: bool = False


def _metric(key: str) -> Callable[[Any], Any]:
    return lambda reel: reel.data[key] if reel.data else None


def format_value(value: Any) -> str:
    """Formata um valor para a tabela, no padrão brasileiro."""
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.1f}".replace(".", ",")
    if isinstance(value, int):
        return f"{value:,}".replace(",", ".")
    # O Tk não quebra linhas dentro da célula.
    return " ".join(str(value).split())


_REEL = (
    Column("Perfil", 100, lambda r: r.username),
    Column("Vídeo", 115, lambda r: r.shortcode),
    Column("Grupo", 65, lambda r: r.grupo),
    Column("Curtidas", 80, lambda r: r.likes),
)
COLLECT_COLUMNS = (
    *_REEL,
    Column("Comentários", 100, lambda r: r.comments),
    Column("Data", 90, lambda r: r.posted_at[:10]),
    Column("Legenda", 260, lambda r: r.caption, stretch=True),
)
CUTS_COLUMNS = (
    *_REEL,
    Column("Duração (s)", 95, _metric("duracao_s")),
    Column("Cortes", 65, _metric("cortes")),
    Column("Cortes/min", 90, _metric("cortes_por_min")),
    Column("Plano médio (s)", 120, _metric("plano_medio_s")),
    Column("Cortes até 3 s", 105, _metric("cortes_3s"), stretch=True),
)
SPEECH_COLUMNS = (
    *_REEL,
    Column("Idioma", 65, _metric("idioma")),
    Column("Palavras/min", 100, _metric("palavras_por_min")),
    Column("Pausas", 65, _metric("pausas")),
    Column("Primeiros 3 s", 300, _metric("texto_3s"), stretch=True),
)

HOOK_COLUMNS = (
    *_REEL,
    Column("Gancho", 110, _metric("tipo")),
    Column("Texto na tela", 200, _metric("texto_na_tela")),
    Column("Motivo", 300, _metric("motivo"), stretch=True),
)


class Table(ttk.Frame):
    """Tabela de reels; clicar no título de uma coluna ordena por ela."""

    def __init__(self, parent: tk.Misc, columns: Sequence[Column], on_select: Callable[[], None]) -> None:
        super().__init__(parent)
        self._columns = columns
        self._reels: dict[str, Any] = {}
        self._sort: tuple[int, bool] | None = None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        ids = [f"c{i}" for i in range(len(columns))]
        self.tree = ttk.Treeview(self, columns=ids, show="headings", selectmode="browse", height=8)
        for i, column in enumerate(columns):
            self.tree.heading(ids[i], text=column.title, command=lambda i=i: self._sort_by(i))
            self.tree.column(ids[i], width=column.width, minwidth=50, stretch=column.stretch)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(self, command=self.tree.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: on_select())

    def show(self, reels: Sequence[Any]) -> None:
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        self._reels = {reel.shortcode: reel for reel in reels}
        for code, reel in self._reels.items():
            self.tree.insert("", "end", iid=code, values=[format_value(c.value(reel)) for c in self._columns])
        self._apply_sort()
        if selected and selected[0] in self._reels:
            self.tree.selection_set(selected[0])

    def selected(self) -> Any | None:
        selection = self.tree.selection()
        return self._reels.get(selection[0]) if selection else None

    def _sort_by(self, index: int) -> None:
        # Começa pelo maior, que é o que interessa nos números.
        descending = not self._sort[1] if self._sort and self._sort[0] == index else True
        self._sort = (index, descending)
        self._apply_sort()

    def _apply_sort(self) -> None:
        if self._sort is None:
            return
        index, descending = self._sort
        value = self._columns[index].value
        known = [code for code, reel in self._reels.items() if value(reel) is not None]
        unknown = [code for code, reel in self._reels.items() if value(reel) is None]
        known.sort(key=lambda code: value(self._reels[code]), reverse=descending)
        for position, code in enumerate(known + unknown):
            self.tree.move(code, "", position)


class StageTab(ttk.Frame):
    """Aba de uma etapa: controles, tabela e, se pedido, o texto do vídeo escolhido."""

    profile_label = "Perfil:"

    def __init__(
        self,
        app: "App",
        stage: str | None,
        columns: Sequence[Column],
        action: str,
        hint: str,
        detail: Callable[[dict], str] | None = None,
    ) -> None:
        super().__init__(app.notebook, padding=12)
        self._app = app
        self._stage = stage
        self._describe = detail
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        controls = ttk.Frame(self)
        controls.grid(row=0, column=0, sticky="ew")
        self.build_controls(controls)
        self.button = ttk.Button(controls, text=action, command=self.start)
        self.button.pack(side="left", padx=(8, 0))
        ttk.Label(self, text=hint).grid(row=1, column=0, sticky="w", pady=8)

        self.table = Table(self, columns, self._on_select)
        self.table.grid(row=2, column=0, sticky="nsew")
        self.detail: tk.Text | None = None
        if detail:
            self.detail = tk.Text(self, height=5, wrap="word", state="disabled")
            self.detail.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        self.open_button = ttk.Button(self, text="Abrir vídeo", command=self._open_video)
        self.open_button.grid(row=4, column=0, sticky="e", pady=(8, 0))
        self._on_select()

    def build_controls(self, parent: ttk.Frame) -> None:
        ttk.Label(parent, text=self.profile_label).pack(side="left")
        self.profile = ttk.Combobox(parent, state="readonly", values=[ALL], width=28)
        self.profile.set(ALL)
        self.profile.pack(side="left", padx=(8, 0))
        self.profile.bind("<<ComboboxSelected>>", lambda _event: self.refresh())

    def refresh(self) -> None:
        """Relê os resultados do banco."""
        reels = results(self._app.db, self._stage)
        names = sorted({reel.username for reel in reels})
        self.profile.configure(values=[ALL, *names])
        if self.profile.get() not in names:
            self.profile.set(ALL)
        chosen = self._usernames()
        self.table.show([reel for reel in reels if not chosen or reel.username in chosen])
        self._on_select()

    def start(self) -> None:
        name, usernames, app = self._stage, self._usernames(), self._app

        def work(notify: Notify, progress: Progress) -> None:
            stages = select_stage(app.make_stages(notify), name)
            total = count_pending(app.db, stages, usernames)
            if not total:
                notify("Nada a analisar: os vídeos baixados já têm esta etapa.")
                return
            failures = 0
            progress(0, total)
            for done, outcome in enumerate(analyze(app.db, stages, usernames), 1):
                if outcome.error:
                    failures += 1
                    notify(f"@{outcome.video.username} {outcome.video.shortcode}: {outcome.stage}: {outcome.error}")
                progress(done, total)
            notify(f"{total - failures} análise(s) salva(s), {failures} falha(s).")

        app.run_task(work)

    def _usernames(self) -> list[str]:
        return [] if self.profile.get() == ALL else [self.profile.get()]

    def _on_select(self) -> None:
        reel = self.table.selected()
        self.open_button.state(["!disabled" if reel and reel.file else "disabled"])
        if self.detail is not None and self._describe is not None:
            if reel is None:
                text = "Escolha um vídeo para ler o texto completo."
            elif reel.data is None:
                text = "Este vídeo ainda não passou por esta etapa."
            else:
                text = self._describe(reel.data)
            _set_text(self.detail, text)

    def _open_video(self) -> None:
        reel = self.table.selected()
        if reel is None or reel.file is None:
            return
        if reel.file.is_file():
            self._app.open_path(reel.file)
        else:
            self._app.write(f"Arquivo não encontrado: {reel.file}")


class CollectTab(StageTab):
    """Aba da coleta, a única que acessa o Instagram."""

    # Aqui o filtro só muda a tabela; quem será coletado vem do campo de texto.
    profile_label = "Mostrar:"

    def build_controls(self, parent: ttk.Frame) -> None:
        super().build_controls(parent)
        ttk.Label(parent, text="Coletar perfis:").pack(side="left", padx=(24, 0))
        self.entry = ttk.Entry(parent, width=30)
        self.entry.pack(side="left", padx=(8, 0), fill="x", expand=True)
        self.entry.bind("<Return>", lambda _event: self.start())

    def start(self) -> None:
        app = self._app
        try:
            names = [parse_username(n) for n in self.entry.get().replace(",", " ").split()]
        except ValueError as err:
            app.write(str(err))
            return
        if not names:
            app.write("Digite pelo menos um perfil.")
            return

        def work(notify: Notify, _progress: Progress) -> None:
            for name in dict.fromkeys(names):
                notify(f"@{name}: buscando reels (pode levar alguns minutos)...")
                try:
                    result = collect_reels(app.client, name, app.folder, app.db)
                except InstagramError as err:
                    notify(f"@{name}: falhou: {err}")
                    continue
                notify("\n".join(describe(result, name)))

        app.run_task(work)


class App:
    def __init__(
        self,
        root: tk.Tk,
        client: InstagramClient,
        folder: Path,
        db: Path,
        make_stages: Callable[[Notify], Sequence[Stage]],
    ) -> None:
        self.root = root
        self.client = client
        self.folder = folder
        self.db = db
        self.make_stages = make_stages
        # O Tkinter só pode ser usado na thread principal; a tarefa manda por esta
        # fila textos, progresso (feitos, total) e, no fim, None.
        self._messages: queue.Queue[str | tuple[int, int] | None] = queue.Queue()
        self._busy = False

        root.title("instabot")
        root.geometry("1000x720")
        root.minsize(760, 560)
        ttk.Style(root).theme_use("clam")
        frame = ttk.Frame(root, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)

        self.notebook = ttk.Notebook(frame)
        self.notebook.grid(row=0, column=0, sticky="nsew")
        self.collect = CollectTab(
            self, None, COLLECT_COLUMNS, "Coletar",
            f"Salva os números dos reels recentes e baixa os {MAX_REELS} mais e os {MAX_REELS} menos curtidos.",
        )  # fmt: skip
        self.cuts = StageTab(
            self, "cortes", CUTS_COLUMNS, "Analisar cortes",
            "Mede a duração e o ritmo de cortes dos vídeos baixados. A contagem é aproximada.",
        )  # fmt: skip
        self.speech = StageTab(
            self, "fala", SPEECH_COLUMNS, "Transcrever fala",
            "Transcreve os vídeos nesta máquina. Mede antes os cortes dos que ainda não os têm.",
            lambda data: data["texto"] or "Nenhuma fala encontrada.",
        )  # fmt: skip
        self.hook = StageTab(
            self, "gancho", HOOK_COLUMNS, "Classificar ganchos",
            "Classifica o começo dos vídeos com um modelo local. Pode errar: confira os que importam.",
            lambda data: f"{data['tipo']}: {data['motivo']}\n\nTexto na tela: {data['texto_na_tela'] or 'nenhum'}",
        )  # fmt: skip
        self.tabs = (self.collect, self.cuts, self.speech, self.hook)
        for tab, title in zip(self.tabs, ("1. Coletar", "2. Cortes", "3. Fala", "4. Gancho"), strict=True):
            self.notebook.add(tab, text=title)

        self.progress = ttk.Progressbar(frame)
        self.progress.grid(row=1, column=0, sticky="ew", pady=8)
        self.log = tk.Text(frame, height=7, wrap="word", state="disabled")
        self.log.grid(row=2, column=0, sticky="ew")
        scroll = ttk.Scrollbar(frame, command=self.log.yview)
        scroll.grid(row=2, column=1, sticky="ns")
        self.log.configure(yscrollcommand=scroll.set)
        ttk.Button(frame, text="Abrir pasta dos vídeos", command=self._open_folder).grid(
            row=3, column=0, sticky="e", pady=(8, 0)
        )
        self.refresh()
        self.collect.entry.focus()

    def refresh(self) -> None:
        for tab in self.tabs:
            tab.refresh()

    def run_task(self, work: Work) -> None:
        """Executa uma tarefa em segundo plano, se não houver outra em andamento."""
        if self._busy:
            return
        self._set_busy(True)
        threading.Thread(target=self._work, args=(work,), daemon=True).start()
        self._poll()

    def _work(self, work: Work) -> None:
        # Roda fora da thread principal: não altere widgets aqui.
        send = self._messages.put
        try:
            work(send, lambda done, total: send((done, total)))
        except ToolMissingError as err:
            send(str(err))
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
                self._set_busy(False)
                self.refresh()
                return
            if isinstance(message, tuple):
                done, total = message
                self.progress.stop()
                self.progress.configure(mode="determinate", maximum=total, value=done)
            else:
                self.write(message)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        for tab in self.tabs:
            tab.button.state(["disabled" if busy else "!disabled"])
        self.progress.stop()
        self.progress.configure(mode="indeterminate" if busy else "determinate", value=0)
        if busy:
            self.progress.start()

    def write(self, text: str) -> None:
        """Acrescenta um texto às mensagens."""
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.configure(state="disabled")
        self.log.see("end")

    def open_path(self, path: Path) -> None:
        """Abre um arquivo ou uma pasta no programa padrão."""
        try:
            subprocess.Popen(["xdg-open", str(path.resolve())])
        except OSError:
            self.write(f"Abra manualmente: {path.resolve()}")

    def _open_folder(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self.open_path(self.folder)


def _set_text(widget: tk.Text, text: str) -> None:
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", text)
    widget.configure(state="disabled")


def run(client: InstagramClient, folder: Path, db: Path, make_stages: Callable[[Notify], Sequence[Stage]]) -> None:
    """Abre a janela e espera até ela ser fechada."""
    root = tk.Tk(className="instabot")
    App(root, client, folder, db, make_stages)
    root.mainloop()
