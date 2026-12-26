"""Ponto de entrada do bot: monta as camadas e inicia a execução."""

import argparse
import sys
from pathlib import Path

from instabot.integrations.instagram import InstagramClient, InstagramError
from instabot.services.reels import MAX_REELS, download_top_reels, parse_username

REELS_DIR = Path("data") / "reels"


def username(value: str) -> str:
    """Valida um perfil recebido pela linha de comando."""
    try:
        return parse_username(value)
    except ValueError as err:
        raise argparse.ArgumentTypeError(str(err)) from err


def open_window(client: InstagramClient) -> None:
    """Abre a interface gráfica."""
    # Importado aqui para o uso pelo terminal não depender do Tkinter.
    try:
        import tkinter

        from instabot.handlers import gui
    except ImportError:
        sys.exit("Tkinter não encontrado. Use: instabot perfil1 perfil2")
    try:
        gui.run(client, REELS_DIR)
    except tkinter.TclError as err:
        sys.exit(f"Não foi possível abrir a janela: {err}")


def main() -> None:
    """Inicia o bot."""
    parser = argparse.ArgumentParser(
        prog="instabot",
        description=f"Baixa os reels mais curtidos de perfis públicos (até {MAX_REELS} de cada).",
    )
    parser.add_argument("perfis", nargs="*", type=username, help="ex.: nasa natgeo; sem perfis, abre a janela")
    args = parser.parse_args()

    client = InstagramClient()
    if not args.perfis:
        open_window(client)
        return
    failed = False
    for name in dict.fromkeys(args.perfis):
        print(f"@{name}: buscando reels...", flush=True)
        try:
            result = download_top_reels(client, name, REELS_DIR)
        except InstagramError as err:
            failed = True
            print(f"@{name}: falhou: {err}", file=sys.stderr)
            continue
        if result.warning:
            print(f"@{name}: busca incompleta: {result.warning}", file=sys.stderr)
        for reel in result.reels:
            print(f"  {reel.likes} curtidas  https://www.instagram.com/reel/{reel.shortcode}/")
        print(f"@{name}: {len(result.reels)} reel(s) em {REELS_DIR / name}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
