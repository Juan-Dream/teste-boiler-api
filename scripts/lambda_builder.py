import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

try:
    import tomllib  # type: ignore
except ImportError:
    try:
        import tomli as tomllib  # type: ignore[no-redef]
    except ImportError:
        tomllib = None  # type: ignore[assignment]


def get_metadata(lambda_path: Path):
    """
    Detecta runtime pelo .python-version ou pelo requires-python do pyproject.toml.
    Varre arquivos .py na raiz em busca do handler: def nome(event, context).
    """
    runtime = "python3.12"
    python_version_file = lambda_path / ".python-version"

    if python_version_file.exists():
        version = python_version_file.read_text().strip()
        major_minor = ".".join(version.split(".")[:2])
        runtime = f"python{major_minor}"
    else:
        pyproject_file = lambda_path / "pyproject.toml"
        if pyproject_file.exists():
            content = pyproject_file.read_text(encoding="utf-8")
            match = re.search(r'requires-python\s*=\s*">=(\d+\.\d+)', content)
            if match:
                runtime = f"python{match.group(1)}"

    for py_file in lambda_path.glob("*.py"):
        if py_file.name in {"setup.py", "conftest.py"} or py_file.name.startswith("."):
            continue

        content = py_file.read_text(encoding="utf-8")
        match = re.search(
            r"def\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(\s*event\b[^,]*,\s*context\b[^)]*\)\s*:",
            content,
        )
        if match:
            func_name = match.group(1)
            handler = f"{py_file.stem}.{func_name}"
            return runtime, handler

    print(
        f"[lambda_builder] WARNING: nenhum handler encontrado em {lambda_path}, usando fallback.",
        file=sys.stderr,
    )
    return runtime, "main.lambda_handler"


def get_python_bin(lambda_path: Path) -> str:
    """
    Resolve o binário Python correto para a lambda.
    Em ambientes CI/CD (sem pyenv), faz fallback seguro para o sys.executable.
    """
    python_version_file = lambda_path / ".python-version"

    if python_version_file.exists():
        version = python_version_file.read_text().strip()
        candidate = Path.home() / ".pyenv" / "versions" / version / "bin" / "python3"
        if candidate.exists():
            print(
                f"[lambda_builder] Python resolvido via .python-version: {candidate}",
                file=sys.stderr,
            )
            return str(candidate)

    # Adicionamos o try/except para proteger contra a ausência do pyenv no sistema
    try:
        result = subprocess.run(
            ["pyenv", "which", "python3"],
            cwd=lambda_path,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            python_bin = result.stdout.strip()
            print(
                f"[lambda_builder] Python resolvido via pyenv: {python_bin}",
                file=sys.stderr,
            )
            return python_bin
    except FileNotFoundError:
        # pyenv não está instalado (comum em pipelines de CI/CD)
        pass

    print(
        f"[lambda_builder] WARNING: pyenv não encontrado, usando sys.executable: {sys.executable}",
        file=sys.stderr,
    )
    return sys.executable


def get_dependencies(lambda_path: Path) -> list[str]:
    """Lê dependências de produção do pyproject.toml."""
    if tomllib is None:
        print(
            "[lambda_builder] WARNING: tomllib/tomli não disponível, tentando parsear deps via regex.",
            file=sys.stderr,
        )
        return _get_dependencies_fallback(lambda_path)

    pyproject_file = lambda_path / "pyproject.toml"
    if not pyproject_file.exists():
        return []

    with open(pyproject_file, "rb") as f:
        data = cast(dict[str, Any], tomllib.load(f))

    project: dict[str, list[str]] = data.get("project", {})  # type: ignore[arg-type]
    deps: list[str] = project.get("dependencies", [])

    return [re.sub(r"\s*\(([^)]+)\)", r"\1", dep) for dep in deps]


def _get_dependencies_fallback(lambda_path: Path) -> list[str]:
    """Fallback regex para dependências."""
    pyproject_file = lambda_path / "pyproject.toml"
    content = pyproject_file.read_text(encoding="utf-8")
    match = re.search(r"\[project\].*?dependencies\s*=\s*\[(.*?)\]", content, re.DOTALL)
    if not match:
        return []
    raw = match.group(1)
    deps = re.findall(r'"([^"]+)"', raw)
    return [re.sub(r"\s*\(([^)]+)\)", r"\1", str(dep)) for dep in deps]


def get_ignore_patterns(lambda_path: Path):
    """Retorna lista de arquivos para ignorar na cópia."""
    patterns = [
        "dist",
        ".build_temp",
        "__pycache__",
        ".venv",
        "poetry.lock",
        "pyproject.toml",
        "requirements.txt",
        ".python-version",
        ".build_manifest.json",
        "*.pyc",
        ".git*",
        "*.egg-info",
        "tests",
        "test_*.py",
        "*_test.py",
        "Dockerfile",
    ]

    ignore_file = lambda_path / ".lambdaignore"
    if ignore_file.exists():
        with open(ignore_file, "r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if stripped and not stripped.startswith("#"):
                    patterns.append(stripped)

    return patterns


def _should_use_docker_build() -> bool:
    """Decide se o build de deps deve usar Docker."""
    flag = str(os.environ.get("LAMBDA_BUILD_USE_DOCKER", "1")).lower()
    if flag in {"0", "false", "no"}:
        return False

    result = subprocess.run(
        ["docker", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "Docker não encontrado, mas LAMBDA_BUILD_USE_DOCKER está habilitado. "
            "Instale Docker ou defina LAMBDA_BUILD_USE_DOCKER=0."
        )
    return True


def install_dependencies(lambda_path: Path, build_dir: Path, runtime: str):
    """Instala dependências no diretório de build."""
    python_bin = get_python_bin(lambda_path)
    deps = get_dependencies(lambda_path)

    if not deps:
        print(
            "[lambda_builder] Nenhuma dependência encontrada, pulando pip install.",
            file=sys.stderr,
        )
        return

    print(f"[lambda_builder] Dependências encontradas: {deps}", file=sys.stderr)

    if _should_use_docker_build():
        base_image = runtime.replace("python", "python:")
        uid = os.getuid()
        gid = os.getgid()
        result = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--entrypoint",
                "python",
                "--user",
                f"{uid}:{gid}",
                "-v",
                f"{lambda_path}:/var/task",
                "-v",
                f"{build_dir}:/build",
                "-w",
                "/var/task",
                f"public.ecr.aws/lambda/{base_image}",
                "-m",
                "pip",
                "install",
                *deps,
                "--target",
                "/build",
                "--no-cache-dir",
                "--upgrade",
            ],
            cwd=lambda_path,
            stdout=sys.stderr,
            stderr=sys.stderr,
            check=False,
        )
    else:
        result = subprocess.run(
            [
                python_bin,
                "-m",
                "pip",
                "install",
                *deps,
                "--target",
                str(build_dir),
                "--no-cache-dir",
                "--upgrade",
            ],
            cwd=lambda_path,
            stdout=sys.stderr,
            stderr=sys.stderr,
            check=False,
        )

    if result.returncode != 0:
        raise RuntimeError(
            f"pip install falhou com código {result.returncode}. Dependências: {deps}"
        )


def copy_source(lambda_path: Path, build_dir: Path):
    """Copia o código fonte para o diretório de build."""
    patterns = get_ignore_patterns(lambda_path)
    ignore_func = shutil.ignore_patterns(*patterns)

    for item in lambda_path.iterdir():
        if item.is_file() and not any(item.match(p) for p in patterns):
            shutil.copy2(item, build_dir / item.name)
        elif item.is_dir() and not any(item.match(p) for p in patterns):
            dest = build_dir / item.name
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(item, dest, ignore=ignore_func)


def get_folder_size_mb(folder_path: Path) -> float:
    """Retorna tamanho da pasta em MB."""
    if not folder_path.exists():
        return 0.0
    total_size = sum(f.stat().st_size for f in folder_path.rglob("*") if f.is_file())
    return total_size / (1024 * 1024)


def parse_input() -> tuple[Path, str]:
    """Lida com a entrada de dados (CLI vs Terraform/stdin)."""
    if len(sys.argv) > 1:
        parser = argparse.ArgumentParser()
        parser.add_argument("lambda_path")
        parser.add_argument("--hash", default="dummy-hash-123")
        args = parser.parse_args()
        print(f"[MODO DEV] Iniciando build para: {args.lambda_path}", file=sys.stderr)
        return Path(args.lambda_path).resolve(), args.hash

    try:
        input_data = json.load(sys.stdin)
        return Path(input_data["lambda_path"]).resolve(), input_data["source_hash"]
    except json.JSONDecodeError:
        print(json.dumps({"error": "Nenhum JSON recebido."}), file=sys.stderr)
        sys.exit(1)


def check_cache(lambda_path: Path, source_hash: str) -> bool:
    """Verifica se o cache é válido e imprime o payload se for."""
    manifest_path = lambda_path / ".build_manifest.json"
    if not manifest_path.exists():
        return False

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("hash") == source_hash:
            payload = manifest.get("payload", {})
            artifact_path = Path(str(payload.get("artifact_path", "")))
            if artifact_path.exists():
                print(
                    f"[lambda_builder] Cache hit para {lambda_path} (hash igual).",
                    file=sys.stderr,
                )
                print(json.dumps(payload))
                return True
    except Exception:
        pass
    return False


def build_docker(lambda_path: Path, runtime: str, handler: str) -> str:
    """Gera o Dockerfile para deploys pesados."""
    deps = get_dependencies(lambda_path)
    deps_str = " ".join(f'"{d}"' for d in deps) if deps else ""
    base_image = runtime.replace("python", "python:")

    dockerfile_content = f"""FROM public.ecr.aws/lambda/{base_image}
COPY . ${{LAMBDA_TASK_ROOT}}
RUN pip install {deps_str} --target ${{LAMBDA_TASK_ROOT}} --no-cache-dir
CMD ["{handler}"]
"""
    (lambda_path / "Dockerfile").write_text(dockerfile_content)
    return str(lambda_path)


def main():
    lambda_path, source_hash = parse_input()

    # 1. Verifica Cache
    if check_cache(lambda_path, source_hash):
        return

    # 2. Configura e limpa diretórios
    runtime, handler = get_metadata(lambda_path)
    dist_dir = lambda_path / "dist"
    zip_path = dist_dir / "package.zip"
    build_dir = lambda_path / ".build_temp"

    for path in [build_dir, dist_dir]:
        if path.exists():
            shutil.rmtree(path)
    build_dir.mkdir(parents=True)
    dist_dir.mkdir(parents=True)

    try:
        # 3. Prepara o build temporário
        print("[lambda_builder] Instalando dependências...", file=sys.stderr)
        install_dependencies(lambda_path, build_dir, runtime)

        print("[lambda_builder] Copiando código fonte...", file=sys.stderr)
        copy_source(lambda_path, build_dir)

        # 4. Define estratégia (Zip vs Docker)
        size_mb = get_folder_size_mb(build_dir)
        LIMIT_MB = 250.0
        is_container = size_mb > LIMIT_MB

        if is_container:
            print(
                f"[lambda_builder] Pacote com {size_mb:.2f}MB. Mudando para ECR/Docker.",
                file=sys.stderr,
            )
            deploy_type = "Image"
            artifact_path = build_docker(lambda_path, runtime, handler)
            shutil.rmtree(build_dir)  # Docker compila do zero
        else:
            print(
                f"[lambda_builder] Pacote com {size_mb:.2f}MB. Mantendo ZIP.",
                file=sys.stderr,
            )
            deploy_type = "Zip"
            artifact_path = str(zip_path)
            shutil.make_archive(
                str(dist_dir / "package"), "zip", root_dir=str(build_dir)
            )

        # 5. Monta e salva o resultado
        payload = {
            "deploy_type": deploy_type,
            "artifact_path": artifact_path,
            "runtime": runtime,
            "handler": handler,
            "is_container": str(is_container).lower(),
            "size_mb": str(round(size_mb, 2)),
        }

        manifest_path = lambda_path / ".build_manifest.json"
        manifest_path.write_text(
            json.dumps({"hash": source_hash, "payload": payload}, indent=2),
            encoding="utf-8",
        )

        print(json.dumps(payload))

    except Exception as e:
        print(json.dumps({"error": str(e)}), file=sys.stderr)
        sys.exit(1)
    finally:
        if build_dir.exists():
            shutil.rmtree(build_dir)


if __name__ == "__main__":
    main()
