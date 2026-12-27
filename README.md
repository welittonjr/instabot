# instabot

Salva os números dos reels recentes de perfis públicos do Instagram e baixa os 5
mais e os 5 menos curtidos de cada perfil, para comparação. Não usa login nem senha. Funciona por uma janela ou pelo terminal.

## Instalação

Requer [uv](https://docs.astral.sh/uv/) e Python 3.12 ou mais novo. A análise dos
vídeos requer também o `ffmpeg`.

```bash
uv sync
```

## Como usar

Na raiz do projeto:

```bash
uv run instabot                # abre a janela
uv run instabot nasa natgeo    # direto pelo terminal
```

A janela tem uma aba por etapa:

- **Coletar**: digite um ou mais perfis (separados por espaço ou vírgula) e clique
  em **Coletar**.
- **Cortes**: mede a duração e o ritmo de cortes dos vídeos baixados.
- **Fala**: transcreve os vídeos. Clique em um deles para ler o texto completo.
- **Gancho**: classifica como o vídeo prende a atenção nos 3 primeiros segundos (pergunta,
  promessa, lista etc.). A classificação pode errar.

Clique no título de uma coluna para ordenar. Roda uma tarefa por vez, e fechar a
janela a interrompe; o que já foi salvo é mantido.

Os vídeos ficam em `data/reels/<perfil>/`, com o nome `<data>_<código>.mp4`.
Os que já estão na pasta não são baixados de novo.

Curtidas, comentários, legenda, duração, data e seguidores de todos os reels
examinados ficam em `data/instabot.db` (SQLite). Uma nova coleta atualiza os números.

## Análise dos vídeos

```bash
uv run instabot --analisar          # todos os vídeos baixados
uv run instabot --analisar nasa     # só os de um perfil
```

Mede a duração e o ritmo de cortes, transcreve a fala com o tempo de cada palavra e
grava tudo em `data/instabot.db`. Não acessa o Instagram e pula os vídeos já
analisados.

O gancho usa um modelo local do [Ollama](https://ollama.com), que precisa estar rodando. Baixe o
modelo uma vez com `ollama pull qwen3.5:4b` (3,3 GB). Sem o Ollama, as outras etapas funcionam.

A transcrição roda na sua máquina. Na primeira vez, baixa um modelo de 1,6 GB. Usa a
placa NVIDIA (cerca de 2 GB de memória) ou, sem ela, a CPU, mais devagar. As
bibliotecas da NVIDIA instaladas pelo `uv sync` somam cerca de 640 MB de download.

Nomes e termos raros podem sair errados. A contagem de cortes é
aproximada: movimentos bruscos e telas divididas podem confundi-la.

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
│   ├── services/       # reels.py: coleta; analysis.py: análise dos vídeos
│   ├── integrations/   # instagram.py, ffmpeg.py, whisper.py e ollama.py
│   ├── storage/        # números e características no SQLite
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
