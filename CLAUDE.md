# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Estado atual

Bot em Python (>= 3.12), ainda só com o esqueleto: os pacotes em `src/instabot/` contêm apenas `__init__.py` com docstrings. Não há ponto de entrada, dependências de runtime nem linter configurado. A documentação e as docstrings são em português.

## Comandos

```bash
uv sync                                        # cria .venv e instala o pacote (editável) + pytest
uv run pytest                                  # todos os testes
uv run pytest tests/unit/test_x.py::test_nome  # um único teste
uv build                                       # gera sdist e wheel em dist/ (hatchling)
```

Enquanto não houver testes, `uv run pytest` termina com código 5 ("no tests ran"); isso não é uma falha de configuração.

## Arquitetura

```
evento  → handlers ┐
                   ├→ services → integrations / storage
horário → jobs     ┘
```

Regras de dependência entre as camadas:

- `handlers` (mensagens, comandos, eventos) e `jobs` (tarefas agendadas) não têm regra de negócio; só chamam `services`.
- `services` concentra as regras do bot: o que fazer e o que responder.
- `integrations` (clientes de APIs externas) e `storage` (leitura e gravação de dados) não conhecem `services`.
- Só `config` lê variáveis de ambiente. As variáveis esperadas ficam em `.env.example` (hoje, `BOT_TOKEN`).

O projeto usa src layout: importe `instabot.…`, nunca `src.instabot.…`.

`data/` guarda o banco local e arquivos gerados, e fica fora do git (exceto `.gitkeep`).
