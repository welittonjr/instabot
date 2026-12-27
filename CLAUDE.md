# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Estado atual

Bot em Python (>= 3.12) que salva os números dos reels recentes de perfis públicos do Instagram e baixa os 5 mais e os 5 menos curtidos de cada, com o `instaloader`. Tem janela (Tkinter) e uso pelo terminal. `jobs` e `config` ainda contêm só `__init__.py` com docstrings. Não há linter configurado. A documentação, as docstrings e as mensagens ao usuário são em português.

## Specs

O pipeline é desenvolvido por specs em `docs/specs/`. Antes de trabalhar nele, leia `docs/specs/README.md`: ali estão o andamento, a ordem e as regras. Faça uma spec por vez.

## Comandos

```bash
uv sync                                        # cria .venv e instala o pacote (editável) + pytest
uv run instabot                                # abre a janela
uv run instabot nasa natgeo                    # baixa pelo terminal (acessa o Instagram)
uv run instabot --analisar                     # mede cortes, transcreve a fala e classifica o gancho
uv run pytest                                  # todos os testes
uv run pytest tests/unit/test_x.py::test_nome  # um único teste
uv build                                       # gera sdist e wheel em dist/ (hatchling)
```

Os testes não acessam a rede: usam um cliente falso no lugar de `InstagramClient`. Da janela, só a formatação dos valores tem teste automático.

## Arquitetura

```
evento  → handlers ┐
                   ├→ services → integrations / storage
horário → jobs     ┘
```

`__main__.py` monta as camadas: com perfis nos argumentos, chama o serviço direto; sem argumentos, abre `handlers/gui.py`. Os dois caminhos usam `collect_reels` (`services/reels.py`), que recebe os posts de `InstagramClient` (`integrations/instagram.py`) e grava em `storage/reels.py`; `describe` monta o resumo exibido pelos dois.

`--analisar` usa `analyze` (`services/analysis.py`), que executa as etapas de `build_stages` nos vídeos pendentes e grava em `features`. Ao mudar o cálculo de uma etapa, suba a versão dela para reprocessar. As medições vêm de `integrations/ffmpeg.py` e a transcrição, de `integrations/whisper.py`, que só importa o `faster-whisper` ao transcrever e passa para a CPU se a GPU falhar. Só o primeiro download do modelo usa a rede. O gancho (`services/hooks.py`) usa um modelo de visão local pelo Ollama (`integrations/ollama.py`); não envie a ele curtidas, grupo nem perfil. As tabelas ficam em `storage/db.py`.

Regras de dependência entre as camadas:

- `handlers` (mensagens, comandos, eventos) e `jobs` (tarefas agendadas) não têm regra de negócio; só chamam `services`.
- `services` concentra as regras do bot: o que fazer e o que responder.
- `integrations` (clientes de APIs externas) e `storage` (leitura e gravação de dados) não conhecem `services`.
- Só `config` lê variáveis de ambiente. As variáveis esperadas ficam em `.env.example` (hoje, só `BOT_TOKEN`, que nenhum código usa).

O projeto usa src layout: importe `instabot.…`, nunca `src.instabot.…`.

`data/` guarda os arquivos gerados (vídeos em `data/reels/<perfil>/`, números em `data/instabot.db`) e fica fora do git (exceto `.gitkeep`). O caminho é relativo ao diretório atual, então execute o bot na raiz do projeto.

## Acesso ao Instagram

- **Sem login.** O login foi implementado e removido por decisão do usuário; não o reintroduza sem que ele peça.
- Sem login, `Profile.get_reels()` responde 401 e as visualizações vêm vazias. Por isso o cliente usa `get_posts()`, filtra os vídeos e o serviço ordena por curtidas.
- O instaloader troca números ausentes por 0. `_count` lê o valor original em `post._node` (atributo privado: confira ao atualizar a biblioteca) para gravar `NULL`.
- Cada post examinado custa uma requisição, com pausas do instaloader: 30 posts (`MAX_POSTS`) levam cerca de 1min30. Aumentar esse número eleva o risco de bloqueio temporário.
- `max_connection_attempts=1` é intencional: não insistir quando o Instagram limita o acesso. Se a busca parar no meio, o serviço usa o que já encontrou e devolve um aviso em `Result.warning`.

## Janela

`handlers/gui.py` tem uma aba por etapa: `CollectTab` para a coleta e `StageTab` para as análises. Para uma etapa nova, defina as colunas da tabela e crie outra `StageTab` em `App`; o nome dela deve ser o mesmo de `build_stages`.

As tarefas rodam em uma thread separada, uma por vez (`App.run_task`), e o Tkinter só pode ser usado na thread principal. A thread manda mensagens por uma fila, lida por `App._poll`; nunca altere widgets em `App._work` nem nas funções `work` das abas.
