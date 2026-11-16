"""Audita candidatos ao commit, inclusive arquivos já rastreados; não altera o Git."""

import argparse
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 10 * 1024 * 1024
FORBIDDEN_SUFFIXES = {
    ".mp4", ".mov", ".avi", ".mkv", ".webm", ".npy", ".npz", ".task",
    ".pkl", ".pickle", ".joblib", ".onnx", ".pt", ".pth", ".h5", ".hdf5",
    ".keras", ".tflite", ".ckpt", ".safetensors", ".bin", ".zip", ".7z", ".deflate",
    ".pem", ".key", ".p12", ".pfx", ".pyc",
}
SECRET_PATTERNS = (
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r'''(?i)(?:api[_-]?key|access[_-]?token|password|secret)\s*[=:]\s*['"]([A-Za-z0-9/+=_-]{16,})['"]'''),
)
PERSONAL_PATH = re.compile(r"(?i)(?:[A-Z]:[\\/]Users[\\/][A-Za-z0-9._-]+|/(?:Users|home)/[A-Za-z0-9._-]+)")


def inspect_file(path: Path, relative: str) -> list[str]:
    problems = []
    parts = Path(relative).parts
    name = path.name.lower()
    if path.is_symlink():
        return [f"{relative}: link simbólico exige revisão manual"]
    if not path.is_file():
        return [f"{relative}: candidato ausente; confira o índice"]
    if (path.suffix.lower() in FORBIDDEN_SUFFIXES
            or any(p.startswith('.venv') or p in {'.local', '__pycache__', '.aws', '.ssh'} for p in parts)
            or (name.startswith('.env') and name != '.env.example')
            or name in {'credentials.json', 'secrets.toml'}
            or '.local.' in name or name.startswith('service-account')):
        problems.append(f"{relative}: artefato/configuração local proibido no commit")
    size = path.stat().st_size
    if size > MAX_BYTES:
        return problems + [f"{relative}: {size} bytes supera o limite de revisão de 10 MiB"]
    content = path.read_bytes()
    if b'\x00' in content:
        return problems + [f"{relative}: binário exige revisão manual"]
    try:
        lines = content.decode('utf-8-sig').splitlines()
    except UnicodeDecodeError:
        return problems + [f"{relative}: conteúdo não UTF-8 exige revisão manual"]
    for number, line in enumerate(lines, 1):
        if any(pattern.search(line) for pattern in SECRET_PATTERNS):
            problems.append(f"{relative}:{number}: possível segredo (valor omitido)")
        if PERSONAL_PATH.search(line):
            problems.append(f"{relative}:{number}: caminho pessoal absoluto")
    return problems


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    result = subprocess.run(
        ['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'],
        cwd=ROOT, capture_output=True, check=True,
    )
    files = sorted(set(result.stdout.decode('utf-8').rstrip('\0').split('\0')) - {''})
    problems = []
    total = 0
    for relative in files:
        path = ROOT / relative
        problems.extend(inspect_file(path, relative))
        if path.is_file():
            total += path.stat().st_size
    print(f'{len(files)} candidatos; {total} bytes; {len(problems)} alertas.')
    for problem in problems:
        print(problem)
    print('Revisão por padrões: confira também git diff --cached antes de publicar.')
    return int(bool(problems))


if __name__ == '__main__':
    raise SystemExit(main())
