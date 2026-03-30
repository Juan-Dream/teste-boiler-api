# Sample Chat AI API - Base de Templates

Este repositório funciona como uma base para geração sob demanda.
A ideia principal e manter o monorepo enxuto e criar apps/infra apenas com o que o projeto precisar.

## Como o repositório funciona

- A pasta `templates/` contem os geradores Plop (`templates/plopfile.js`) e os arquivos `.hbs`.
- Apps e módulos de infraestrutura sao gerados conforme a demanda do projeto.

## Fluxo rápido

```bash
npm run config
npm run plop
```

No menu do Plop, temos:

- `lambda`: gera app Lambda em `apps/lambdas/<nome>` e os módulos de infra associados ao trigger.
  - `default` -> `lambda`, `apigw`, `ssm`
  - `textract` -> `lambda`, `s3`
- `api`: gera os módulos de infra para API (`bedrock-guardrails`, `ecr`, `ecs`, `s3`, `ssm`).
- `infra-stack`: gera módulos de infra por preset (`all`, `lambda`, `api`) ou seleção manual.

## Estrutura esperada

```text
.
├── apps/
│   ├── api/                  # Exemplo de app existente no repo
│   └── lambdas/              # Lambdas geradas sob demanda
├── infra/
│   └── modules/              # Criada sob demanda pelos generators
└── templates/                # Geradores + templates .hbs
```

## Lembretes importantes apos gerar infra

- Revisar buckets no modulo `s3`.
- Ajustar `vpc_id` e `subnet_ids` no modulo `ecs` quando esse modulo existir.
- Definir parâmetros/variáveis no modulo `ssm`.

## Convenções gerais

- `.gitignore` na raiz controla artefatos globais.
- Cada app em `apps/` usa seu próprio `pyproject.toml` para isolamento de dependências.
- Padrões de lint/format devem seguir o que estiver definido na raiz e no app.

## Documentação relacionada

- Uso dos generators: `templates/README.md`
- API de exemplo: `apps/api/README.md`
- Material legado de infra: `infra-backup/README.md`

## CI/CD de Lambdas (GitHub Actions)

O deploy de Lambdas via workflow em `.github/workflows/lambda-deploy.yml`.

Fluxo atual:
- Trigger em `push` para qualquer branch, somente quando houver mudança em `apps/lambdas/**`.
- Em branches diferentes de `main`: executa `terragrunt plan` (validação).
- Na branch `main`: executa `terragrunt apply` (deploy).
- Antes de seguir, o workflow verifica se `infra/modules/lambda` existe.

Autenticação AWS:
- Feita via OIDC (`aws-actions/configure-aws-credentials`).
- Role utilizada via variável `AWS_ROLE` no workflow.
- Região padrão definida em `AWS_REGION`.

Observação:
- Mudanças em Terraform de Lambda (`infra/modules/lambda/**`) nao disparam esse workflow por path atualmente.
- Para incluir esse comportamento, basta ajustar o bloco `on.push.paths`.
- Não esqueça de configurar o bloco para sua lambda, permissões, variáveis e etc no arquivo `infra/modules/lambda/terragrunt.hcl` para que o terraform seja executado.

