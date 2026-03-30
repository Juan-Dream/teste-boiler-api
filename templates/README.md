# Templates (Plop)

Este diretório concentra os geradores do projeto.
O objetivo e criar app/infra sob demanda, com padrão único e menos setup manual.

## Pre-requisitos

- Node.js + npm
- Poetry (para os templates Python)
- Bootstrap global executado com `npm run config`

## Como executar

```bash
npm install
npm run config
npm run plop
```

## Geradores disponíveis

### `lambda`

Gera uma nova Lambda Python em `apps/lambdas/<name>/` e infra relacionada.

Prompts principais:
- nome da lambda
- trigger/template (`default` ou `textract`)

Infra gerada pelo Plop:
- Trigger `default`: `lambda`, `apigw`, `ssm`
- Trigger `textract`: `lambda`, `s3`

Observações:
- Executa `poetry install` automaticamente na lambda criada.
- Não cria `root.hcl` nem `iam-oidc` (isso vem do `npm run config`).
- Se um módulo ja existir, o generator nao sobrescreve a pasta e exibe aviso.

### `api`

Hoje gera módulos de infraestrutura para API:
- `bedrock-guardrails`
- `ecr`
- `ecs`
- `s3`
- `ssm`

### `infra-stack`

Gera infraestrutura por modo de seleção:
- `Todos os módulos`
- `Preset Lambda`
- `Preset API`
- `Seleção manual por modulo`

Regras:
- O Plop depende da base global já criada (`infra/modules/root.hcl` e `infra/modules/iam-oidc`).
- Se a base global não existir, exibe erro orientando rodar `npm run config`.
- Lembretes pós-geração aparecem de forma modular, de acordo com os módulos escolhidos.

## Estrutura de templates

```text
templates/
├── plopfile.js
└── plop/
    ├── apps/lambdas/
    │   ├── common/
    │   ├── lambda-default/
    │   ├── lambda-textract/
    │   └── partials/
    └── infra/
        ├── modules/
        └── partials/
```

## Dicas de manutenção

- Reaproveite blocos comuns em `plop/infra/partials` e `plop/apps/lambdas/partials`.
- Ao criar novo modulo, adicione templates em `plop/infra/modules/<modulo>/`.
- Sempre atualize este README quando alterar prompts, fluxo ou módulos gerados.
