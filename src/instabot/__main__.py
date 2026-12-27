"""Ponto de entrada do bot: monta as camadas e inicia a execução."""

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from instabot.integrations.ffmpeg import ToolMissingError
from instabot.integrations.instagram import InstagramClient, InstagramError
from instabot.integrations.ollama import Vision
from instabot.integrations.whisper import Transcriber
from instabot.services.analysis import Stage, analyze, build_stages
from instabot.services.reels import MAX_REELS, collect_reels, describe, parse_username

REELS_DIR = Path("data") / "reels"
DB_PATH = Path("data") / "instabot.db"


def username(value: str) -> str:
    """Valida um perfil recebido pela linha de comando."""
    try:
        return parse_username(value)
    except ValueError as err:
        raise argparse.ArgumentTypeError(str(err)) from err


def make_stages(notify: Callable[[str], None]) -> Sequence[Stage]:
    """Monta as etapas da análise com os modelos locais."""
    return build_stages(Transcriber(notify), Vision())


def open_window(client: InstagramClient) -> None:
    """Abre a interface gráfica."""
    # Importado aqui para o uso pelo terminal não depender do Tkinter.
    try:
        import tkinter

        from instabot.handlers import gui
    except ImportError:
        sys.exit("Tkinter não encontrado. Use: instabot perfil1 perfil2 ou instabot --analisar")
    try:
        gui.run(client, REELS_DIR, DB_PATH, make_stages)
    except tkinter.TclError as err:
        sys.exit(f"Não foi possível abrir a janela: {err}")


def run_analysis(usernames: list[str]) -> None:
    """Analisa os vídeos já baixados e termina com código 1 se algum falhar."""
    total = failures = 0
    stages = make_stages(lambda message: print(message, flush=True))
    try:
        for outcome in analyze(DB_PATH, stages, usernames):
            total += 1
            label = f"@{outcome.video.username} {outcome.video.shortcode}: {outcome.stage}"
            if outcome.error:
                failures += 1
                print(f"{label}: falhou: {outcome.error}", file=sys.stderr)
            else:
                print(f"{label}: ok", flush=True)
    except ToolMissingError as err:
        sys.exit(str(err))
    print(f"{total - failures} análise(s) salva(s), {failures} falha(s)." if total else "Nada a analisar.")
    if failures:
        sys.exit(1)


def main() -> None:
    """Inicia o bot."""
    parser = argparse.ArgumentParser(
        prog="instabot",
        description=(
            "Salva os números dos reels recentes de perfis públicos e baixa "
            f"os {MAX_REELS} mais e os {MAX_REELS} menos curtidos de cada."
        ),
    )
    parser.add_argument("perfis", nargs="*", type=username, help="ex.: nasa natgeo; sem perfis, abre a janela")
    parser.add_argument(
        "--analisar", action="store_true",
        help="analisa os vídeos já baixados, sem acessar o Instagram; sem perfis, analisa todos",
    )
    args = parser.parse_args()
    if args.analisar:
        run_analysis(args.perfis)
        return

    client = InstagramClient()
    if not args.perfis:
        open_window(client)
        return
    failed = False
    for name in dict.fromkeys(args.perfis):
        print(f"@{name}: buscando reels...", flush=True)
        try:
            result = collect_reels(client, name, REELS_DIR, DB_PATH)
        except InstagramError as err:
            failed = True
            print(f"@{name}: falhou: {err}", file=sys.stderr)
            continue
        failed = failed or bool(result.failures)
        print("\n".join(describe(result, name)), flush=True)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
