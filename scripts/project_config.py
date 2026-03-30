import re
import subprocess
from pathlib import Path
from typing import Dict


class Color:
    CYAN = "\033[96m"
    BOLD = "\033[1m"
    RESET = "\033[0m"
    DIM = "\033[2m"


# Paths globais
ROOT_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = ROOT_DIR / "templates/plop/infra/modules"
PARTIALS_DIR = ROOT_DIR / "templates/plop/infra/partials"
TARGET_INFRA_DIR = ROOT_DIR / "infra/modules"


def render_template(src_path: Path, dest_path: Path, context: Dict[str, str]) -> None:
    with open(src_path, "r", encoding="utf-8") as f:
        content = f.read()

    def resolve_partials(text: str) -> str:
        pattern = re.compile(r"\{\{>\s*([a-zA-Z0-9_-]+)\s*\}\}")

        def fetch_partial(match: re.Match[str]) -> str:
            partial_name = str(match.group(1))

            partial_files = list(PARTIALS_DIR.glob(f"{partial_name}.*.hbs"))

            if not partial_files:
                print(
                    f" Aviso: Partial '{partial_name}' não encontrado em {PARTIALS_DIR}"
                )
                return str(match.group(0))

            with open(partial_files[0], "r", encoding="utf-8") as f_partial:
                partial_content = f_partial.read()

            return resolve_partials(partial_content)

        return pattern.sub(fetch_partial, text)

    content = resolve_partials(content)

    for key, value in context.items():
        content = content.replace(f"{{{{{key}}}}}", value)
        content = content.replace(f"{{{{ {key} }}}}", value)

    # Cria pastas de destino se não existir
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    with open(dest_path, "w", encoding="utf-8") as f:
        f.write(content)


def main() -> None:
    print(f"{Color.BOLD}Iniciando configuração base do projeto...{Color.RESET}\n")

    print(
        f"{Color.BOLD}LEMBRETE:{Color.RESET}\n"
        "O nome do projeto será utilizado como base para nomenclatura de todos os recursos provisionados\n"
        "via Terraform (ex: <project_name>-ecs-cluster, <project_name>-guardrails)."
    )
    # Coleta de dados
    project_name = input(
        f"\n{Color.CYAN}{Color.BOLD} ❯ {Color.RESET}Qual o nome do projeto? (ex: meu-app): "
    ).strip()

    print("\nProvedores suportados:\n1 - GitHub\n2 - Bitbucket")
    provider_choice = input(
        f"{Color.CYAN}{Color.BOLD} ❯ {Color.RESET}Qual o provedor do repositório para o OIDC? [1/2]: "
    ).strip()
    git_provider = "github" if provider_choice == "1" else "bitbucket"

    context = {"project_name": project_name, "git_provider": git_provider}

    print("\n Gerando arquivos...")

    # Gera root.hcl
    root_src = TEMPLATES_DIR / "root.hcl.hbs"
    root_dest = TARGET_INFRA_DIR / "root.hcl"

    if root_src.exists():
        render_template(root_src, root_dest, context)
        print(f" Gerado: {root_dest.relative_to(ROOT_DIR)}")
    else:
        print(f" Aviso: Template não encontrado em {root_src}")

    # Gera IAM baseado no provider
    iam_src_dir = TEMPLATES_DIR / f"iam-{git_provider}"
    iam_dest_dir = TARGET_INFRA_DIR / "iam-oidc"

    if iam_src_dir.exists():
        for template_file in iam_src_dir.glob("*.hbs"):
            dest_filename = template_file.name.replace(".hbs", "")
            dest_path = iam_dest_dir / dest_filename
            render_template(template_file, dest_path, context)
            print(f" Gerado: {dest_path.relative_to(ROOT_DIR)}")
    else:
        print(f" Aviso: Diretório de templates IAM não encontrado em {iam_src_dir}")

    print("\n Base de infraestrutura gerada com sucesso!")

    print("\n Configurando novo repositório Git...")

    try:
        # Inicializa o repositório
        subprocess.run(
            ["git", "init", "-b", "main"], cwd=ROOT_DIR, check=True, capture_output=True
        )

        repo_url = input(
            f"{Color.CYAN}{Color.BOLD} ❯ {Color.RESET}Cole a URL do repositório do cliente: "
        ).strip()

        if repo_url:
            subprocess.run(
                ["git", "remote", "add", "origin", repo_url], cwd=ROOT_DIR, check=True
            )
            print(f"\n Repositório inicializado e vinculado a: {repo_url}")
        else:
            print(
                "\n Repositório local inicializado! Lembre-se de adicionar um 'remote' depois."
            )

    except subprocess.CalledProcessError as e:
        print(f"\n Erro ao tentar configurar o Git automaticamente: {e}")


if __name__ == "__main__":
    main()
