# Lambda Deploy Toolkit (Terraform + Poetry)

Este diretório concentra as funções Lambda do projeto.
O fluxo recomendado é gerar novas Lambdas via Plop, mantendo padrão de código, dependências e infraestrutura.

## Fluxo recomendado para criar uma Lambda

### 1. Gerar via Plop

```bash
cd templates
npm run plop
```

No menu:
- selecione o generator `lambda`
- informe o nome da Lambda
- escolha o template (`default` ou `textract`)
- informe o `project_name` quando solicitado (essa informação sera utilizada para configurar o remote state do terraform e prefixo do nome dos recursos a serem provisionados)

### 2. Entender o que é criado

Além de `apps/lambdas/<nome>/`, o generator pode criar infraestrutura base em `infra/modules/`:
- `default`: `lambda`, `apigw`, `ssm`
- `textract`: `lambda`, `s3`

O `root.hcl` também é criado automaticamente se ainda não existir.

### 3. Ajustar o `terragrunt.hcl` do módulo Lambda

Depois da geração, revise `infra/modules/lambda/terragrunt.hcl` e adicione/ajuste sua entrada em `lambda_configs`.

Exemplo:

```hcl
lambda_configs = {
  "minha-nova-funcao" = {
    memory_size = 256
    timeout     = 60

    environment = {
      LOG_LEVEL = "INFO"
    }

    secrets = {
      DB_PASSWORD = "/meu-projeto-DEFAULT/DB_PASSWORD"
    }

    events = {
      api = {
        method = "GET"
        path   = "/minha-nova-funcao"
      }
    }

    policies = {
      s3_read = {
        effect    = "Allow"
        actions   = ["s3:GetObject"]
        resources = ["arn:aws:s3:::meu-bucket/*"]
      }
    }
  }
}
```

Importante:
- A chave em `lambda_configs` deve ser idêntica ao nome da pasta em `apps/lambdas/<nome>`.
- Se os nomes não baterem, a Lambda é ignorada pelo módulo.

### 4. Aplicar infra/deploy

No módulo `infra/modules/lambda`:

```bash
terragrunt init
terragrunt plan
terragrunt apply
```

## Processo de Build e Deploy

Ao rodar `terragrunt apply`, o toolkit:

- Detecta mudanças por hash de arquivos da Lambda.
- Lê dependências de produção em `[project].dependencies` do `pyproject.toml`.
- Detecta runtime por `.python-version` (ou `requires-python`) e handler por assinatura `def nome(event, context):`.
- Faz deploy em ZIP por padrão e migra para Image (ECR + Docker) se o pacote ultrapassar 250MB descomprimido.

## Pontos de atenção

### Permissões IAM para S3

Na maioria dos casos você precisa dos dois ARNs:

```hcl
resources = [
  "arn:aws:s3:::meu-bucket",
  "arn:aws:s3:::meu-bucket/*"
]
```

### `environment` vs `secrets`

| Campo | Quando usar |
|---|---|
| `environment` | Valores não sensíveis (ex.: `LOG_LEVEL`, flags, endpoints públicos) |
| `secrets` | Segredos (senhas, tokens, API keys) |

Em `secrets`, use o caminho completo do SSM.
Padrão do módulo SSM: `/<project_name>-<NAMESPACE>/<KEY>`.

Exemplo:

```hcl
ssm_namespaces = {
  DEFAULT = ["API_TOKEN"]
  LAMBDA  = ["OPENAI_KEY"]
}
```

Isso gera paths como:
- `/meu-projeto-DEFAULT/API_TOKEN`
- `/meu-projeto-LAMBDA/OPENAI_KEY`

### Memória e timeout

```hcl
memory_size = 512
timeout     = 300
```

Limites AWS:
- memória: 128MB a 10240MB
- timeout: 1s a 900s

## Boas práticas

- Use `.lambdaignore` para excluir arquivos que não devem ir no pacote final.
- Adicione dependências sempre com `poetry add`.
- Não versione artefatos de build (`dist/`, `.build_manifest.json`).
- Mantenha handler com assinatura `(event, context)`.

## Troubleshooting

### Handler não encontrado

- Sintoma: fallback para `main.lambda_handler` ou erro em runtime.
- Causa comum: assinatura diferente de `(event, context)`.
- Correção: ajustar a função principal para assinatura padrão.

### SSM parameter não encontrado

- Sintoma: erro no `terraform apply` ao resolver `data.aws_ssm_parameter`.
- Causa comum: path incorreto ou parâmetro ausente.
- Correção: criar/ajustar parâmetro no SSM antes do apply.

### Dependências nativas falhando

- Sintoma: erro de build em libs com dependências de sistema.
- Correção: usar variações `*-binary` quando possível ou deploy por Image.

### Docker/ECR falha no push

- Sintoma: erro no `null_resource.docker_push`.
- Causa comum: Docker ausente, login ECR ausente ou permissão IAM insuficiente.
- Correção: validar Docker, `aws ecr get-login-password` e permissões.

## Como excluir uma Lambda

1. Remova a entrada da Lambda em `lambda_configs` no `infra/modules/lambda/terragrunt.hcl`.
2. Rode:

```bash
terragrunt apply
```

O Terraform destruirá os recursos vinculados à função removida do mapa.
O código em `apps/lambdas/` permanece no repositório.
