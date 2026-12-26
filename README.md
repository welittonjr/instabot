# instabot

Baixa os reels mais curtidos de perfis públicos do Instagram, até 5 de cada
perfil. Não usa login nem senha. Funciona por uma janela ou pelo terminal.

## Instalação

Requer [uv](https://docs.astral.sh/uv/) e Python 3.12 ou mais novo.

```bash
uv sync
```

## Como usar

Na raiz do projeto:

```bash
uv run instabot                # abre a janela
uv run instabot nasa natgeo    # direto pelo terminal
```

Na janela, digite um ou mais perfis (separados por espaço ou vírgula) e clique
em **Baixar reels**. Fechar a janela interrompe o download.

Os vídeos ficam em `data/reels/<perfil>/`, com o nome `<data>_<código>.mp4`.
Os que já estão na pasta não são baixados de novo.

## Limitações

- "Melhores" quer dizer mais curtidos: sem login, o Instagram não informa as
  visualizações.
- Só entram na busca os 30 posts mais recentes do perfil, contando fotos. Os
  limites são `MAX_POSTS` e `MAX_REELS`, em `src/instabot/services/reels.py`.
- Cada perfil pode levar um ou dois minutos.
- Com muitas consultas, o Instagram pode bloquear o acesso por um tempo. Use
  poucos perfis por vez.
- Perfis privados não funcionam.

Os vídeos pertencem a quem os criou: peça autorização antes de repostar.

## Estrutura

```
instabot/
├── src/instabot/
│   ├── __main__.py     # ponto de entrada: terminal ou janela
│   ├── handlers/       # gui.py: a janela
│   ├── services/       # reels.py: escolha dos melhores reels
│   ├── integrations/   # instagram.py: acesso ao Instagram (instaloader)
│   ├── storage/        # leitura e gravação de dados (vazio)
│   ├── jobs/           # tarefas agendadas (vazio)
│   └── config/         # configurações e segredos (vazio)
├── data/               # vídeos baixados (fora do git)
└── tests/
    ├── unit/
    └── integration/    # vazio
```

## Testes

```bash
uv run pytest
```

Os testes não acessam o Instagram.
