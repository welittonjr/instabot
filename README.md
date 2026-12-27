# instabot

Salva os números dos reels recentes de perfis públicos do Instagram e baixa os 5
mais e os 5 menos curtidos de cada perfil, para comparação. Não usa login nem senha. Funciona por uma janela ou pelo terminal.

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

Curtidas, comentários, legenda, duração, data e seguidores de todos os reels
examinados ficam em `data/instabot.db` (SQLite). Uma nova coleta atualiza os números.

## Limitações

- A comparação usa curtidas: sem login, o Instagram não informa as visualizações.
- Reels com menos de 14 dias não entram nos menos curtidos, pois ainda ganham
  curtidas. Com poucos reels, esse grupo pode ficar menor ou vazio.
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
│   ├── services/       # reels.py: coleta e escolha dos reels
│   ├── integrations/   # instagram.py: acesso ao Instagram (instaloader)
│   ├── storage/        # reels.py: números no SQLite
│   ├── jobs/           # tarefas agendadas (vazio)
│   └── config/         # configurações e segredos (vazio)
├── data/               # vídeos e banco (fora do git)
└── tests/
    ├── unit/
    └── integration/    # vazio
```

## Testes

```bash
uv run pytest
```

Os testes não acessam o Instagram.
