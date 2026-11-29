"""Sobe o app completo (React + API real) em uma porta só, para notebook e celulares.

Uso: python scripts/run_demo.py [--host IP] [--port 8000] [--rebuild]
"""

import argparse
import ipaddress
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FRONTEND = ROOT / "frontend"
DIST = FRONTEND / "dist"
PRIVATE_NETWORKS = tuple(ipaddress.ip_network(c) for c in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def is_private(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return ip.version == 4 and any(ip in network for network in PRIVATE_NETWORKS)


def route_ip() -> str | None:
    """IP da interface que o sistema usaria para sair para a rede (sem enviar pacotes)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))
            return probe.getsockname()[0]
    except OSError:
        return None


def candidate_ips() -> list[str]:
    found = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(info[4][0])
    except OSError:
        pass
    return found


def pick_lan_ip(route: str | None, candidates: list[str]) -> str | None:
    """Prefere o IP da rota padrão; senão, o primeiro privado, com 192.168.x à frente."""
    if route and is_private(route):
        return route
    private = [ip for ip in dict.fromkeys(candidates) if is_private(ip)]
    private.sort(key=lambda ip: not ip.startswith("192.168."))
    return private[0] if private else None


def newest_source_mtime(frontend: Path) -> float:
    paths = [frontend / name for name in ("index.html", "package.json", "package-lock.json", "vite.config.ts")]
    for folder in ("src", "public"):
        base = frontend / folder
        if base.is_dir():
            paths.extend(path for path in base.rglob("*") if path.is_file())
    return max((path.stat().st_mtime for path in paths if path.exists()), default=0.0)


def needs_build(frontend: Path, dist: Path) -> bool:
    index = dist / "index.html"
    return not index.is_file() or index.stat().st_mtime < newest_source_mtime(frontend)


def build_frontend() -> None:
    npm = shutil.which("npm")
    if npm is None:
        sys.exit("Node.js/npm não encontrado. Instale o Node 22+ (cd frontend && npm ci && npm run build).")
    if not (FRONTEND / "node_modules").is_dir():
        subprocess.run([npm, "ci"], cwd=FRONTEND, check=True)
    subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True)


def print_qr(url: str) -> None:
    try:
        import segno
    except ImportError:
        print("(instale 'segno' para ver o QR code: pip install -r requirements-api.txt)")
        return
    qr = segno.make(url, error="m")
    try:
        qr.terminal(compact=True)
    except UnicodeEncodeError:
        # Console sem UTF-8: desenha com letras ASCII, preto = "##" e branco = espaços.
        border = 2
        size = len(qr.matrix) + 2 * border
        for y in range(-border, len(qr.matrix) + border):
            row = qr.matrix[y] if 0 <= y < len(qr.matrix) else ()
            print("".join(
                "##" if 0 <= x < len(row) and row[x] else "  " for x in range(-border, size - border)
            ))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", help="IP do notebook na rede (padrão: detectado automaticamente)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--rebuild", action="store_true", help="força novo build do frontend")
    parser.add_argument("--no-build", action="store_true", help="não gera o frontend, mesmo desatualizado")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True, encoding="utf-8", errors="replace")

    host = args.host or pick_lan_ip(route_ip(), candidate_ips())
    if host is None:
        print("Não encontrei um IP de rede privada. Conecte o notebook ao Wi-Fi (ou ligue o hotspot) "
              "ou informe --host <IP>.", file=sys.stderr)
        return 2

    if not args.no_build and (args.rebuild or needs_build(FRONTEND, DIST)):
        print("Gerando o frontend...")
        build_frontend()
    if not (DIST / "index.html").is_file():
        print("frontend/dist não existe. Rode sem --no-build.", file=sys.stderr)
        return 2

    os.environ.update({
        "API_HOST": host, "API_PORT": str(args.port), "ANALYSIS_MODE": "real", "FRONTEND_DIST": str(DIST),
    })
    from src.api.real_engine import check_real_engine
    from src.api.settings import Settings

    settings = Settings.from_env()  # valida o IP: só loopback ou rede privada
    engine_ok = check_real_engine()
    url = f"http://{host}:{args.port}/"
    print()
    print(f"  Abra no celular (mesma rede Wi-Fi): {url}")
    print()
    print_qr(url)
    print("  Se o QR code não abrir, digite o endereço acima no navegador do celular.")
    print()
    if engine_ok:
        print("Motor de análise: pronto (engine_available: true).")
    else:
        print("ATENÇÃO: motor de análise indisponível (engine_available: false). "
              "O envio de vídeo vai responder erro até corrigir os modelos/dependências.")
    print("Se o Windows perguntar, permita o acesso em REDES PRIVADAS. Ctrl+C para encerrar.\n")

    import logging

    import uvicorn
    from src.api.main import create_app

    logging.basicConfig(level=logging.INFO)
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
