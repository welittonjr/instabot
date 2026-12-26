# instabot

Bot em Python. Por enquanto, só a estrutura de pastas.

```
instabot/
├── src/instabot/
│   ├── handlers/       # recebem mensagens, comandos e eventos
│   ├── services/       # regras do bot: o que fazer e responder
│   ├── integrations/   # clientes de APIs externas
│   ├── storage/        # leitura e gravação de dados
│   ├── jobs/           # tarefas agendadas
│   └── config/         # configurações e segredos
├── data/               # banco local e arquivos gerados (fora do git)
└── tests/
    ├── unit/
    └── integration/
```

## Fluxo

```
evento  → handlers ┐
                   ├→ services → integrations / storage
horário → jobs     ┘
```

## Regras

- `handlers` e `jobs` não têm regra de negócio; só chamam `services`.
- `integrations` e `storage` não conhecem `services`.
- Só `config` lê variáveis de ambiente.

## Como executar

Na raiz do projeto:

```bash
uv run instabot                # abre a janela
uv run instabot nasa natgeo    # direto pelo terminal
```

Baixa até 5 reels de cada perfil público, os mais curtidos entre os 30 posts
mais recentes, em `data/reels/<perfil>/`. Não usa login.
