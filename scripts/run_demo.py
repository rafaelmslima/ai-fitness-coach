"""Sobe o app completo (React + API real) em uma porta só, para notebook e celulares.

Uso: python scripts/run_demo.py [--host IP] [--port 8000] [--rebuild] [--https | --tunnel]

--https  serve https://IP:porta com certificado autoassinado (a câmera do celular exige contexto seguro).
--tunnel abre um túnel https público via cloudflared (precisa estar instalado; nada é baixado).
"""

import argparse
import ipaddress
import os
import re
import threading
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
CERT_DIR = ROOT / ".local" / "certs"
LIVE_PATH = "#/ao-vivo"
TUNNEL_URL = re.compile(r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)*\.trycloudflare\.com")
INSTALL_HINT = "winget install --id Cloudflare.cloudflared"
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


def find_openssl() -> str | None:
    found = shutil.which("openssl")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")):
        for sub in ("Git/usr/bin/openssl.exe", "Git/mingw64/bin/openssl.exe"):
            candidate = Path(base) / sub if base else None
            if candidate and candidate.is_file():
                return str(candidate)
    return None


def _san_entries(hosts: list[str]) -> list[str]:
    entries = []
    for host in dict.fromkeys(hosts):
        try:
            ipaddress.ip_address(host)
            entries.append(f"IP:{host}")
        except ValueError:
            entries.append(f"DNS:{host}")
    return entries


def _cert_is_valid(openssl: str, cert: Path, hosts: list[str]) -> bool:
    """Certificado existente que cobre todos os hosts e ainda vale por mais de 7 dias."""
    check = subprocess.run([openssl, "x509", "-in", str(cert), "-noout", "-checkend", str(7 * 86400)],
                           capture_output=True)
    if check.returncode != 0:
        return False
    san = subprocess.run([openssl, "x509", "-in", str(cert), "-noout", "-ext", "subjectAltName"],
                         capture_output=True, text=True)
    if san.returncode != 0:
        return False
    text = san.stdout.replace("IP Address:", "IP:")
    return all(entry in text for entry in _san_entries(hosts))


def generate_self_signed(cert_dir: Path, hosts: list[str]) -> tuple[Path, Path]:
    """Gera (ou reaproveita) certificado autoassinado com os hosts no SAN. Retorna (cert, chave).

    Usa o `openssl` do sistema (vem com o Git for Windows); não adiciona dependência Python.
    """
    openssl = find_openssl()
    if openssl is None:
        raise RuntimeError("openssl não encontrado. Instale o Git for Windows ou rode: "
                           "winget install ShiningLight.OpenSSL.Light")
    cert_dir.mkdir(parents=True, exist_ok=True)
    cert, key = cert_dir / "demo-cert.pem", cert_dir / "demo-key.pem"
    if cert.is_file() and key.is_file() and _cert_is_valid(openssl, cert, hosts):
        return cert, key
    subprocess.run(
        [openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "365", "-sha256",
         "-keyout", str(key), "-out", str(cert), "-subj", "/CN=AI Fitness Coach demo",
         "-addext", "subjectAltName=" + ",".join(_san_entries(hosts)),
         "-addext", "extendedKeyUsage=serverAuth"],
        check=True, capture_output=True,
    )
    return cert, key


def parse_tunnel_url(line: str) -> str | None:
    match = TUNNEL_URL.search(line)
    return match.group(0) if match else None


def find_cloudflared() -> str | None:
    found = shutil.which("cloudflared")
    if found:
        return found
    for name in ("cloudflared.exe", "cloudflared"):
        candidate = ROOT / ".local" / "tools" / name
        if candidate.is_file():
            return str(candidate)
    return None


def start_tunnel(cloudflared: str, port: int) -> subprocess.Popen:
    """Roda o cloudflared e imprime o QR assim que a URL pública aparece no log dele."""
    proc = subprocess.Popen(
        [cloudflared, "tunnel", "--url", f"http://127.0.0.1:{port}"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
    )

    def pump() -> None:
        announced = False
        for line in proc.stdout:
            url = None if announced else parse_tunnel_url(line)
            if url:
                announced = True
                print(f"\n  Abra no celular (qualquer rede): {url}/{LIVE_PATH}\n")
                print_qr(f"{url}/{LIVE_PATH}")

    threading.Thread(target=pump, daemon=True).start()
    return proc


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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--https", action="store_true", help="https com certificado autoassinado (câmera no celular)")
    mode.add_argument("--tunnel", action="store_true", help="túnel https público via cloudflared")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True, encoding="utf-8", errors="replace")

    cloudflared = None
    if args.tunnel:
        cloudflared = find_cloudflared()
        if cloudflared is None:
            print(f"cloudflared não encontrado. Instale com:\n  {INSTALL_HINT}\n"
                  "e abra um novo terminal (ou coloque cloudflared.exe em .local/tools/).", file=sys.stderr)
            return 3

    host = "127.0.0.1" if args.tunnel else (args.host or pick_lan_ip(route_ip(), candidate_ips()))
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
    ssl_options: dict[str, str] = {}
    if args.https:
        try:
            cert, key = generate_self_signed(CERT_DIR, [host, "127.0.0.1", "localhost"])
        except (RuntimeError, subprocess.CalledProcessError) as error:
            print(f"Não consegui gerar o certificado https: {error}", file=sys.stderr)
            return 4
        ssl_options = {"ssl_certfile": str(cert), "ssl_keyfile": str(key)}
        url = f"https://{host}:{args.port}/{LIVE_PATH}"
        print()
        print(f"  Abra no celular (mesma rede Wi-Fi): {url}")
        print()
        print_qr(url)
        print("  O celular vai avisar que a conexão não é segura (certificado próprio): toque em")
        print("  Avançado / Mostrar detalhes e depois em continuar. É só nesta demonstração.")
        print()
    elif args.tunnel:
        print("\n  Abrindo o túnel https (cloudflared); o endereço e o QR aparecem em instantes...\n")
    else:
        url = f"http://{host}:{args.port}/"
        print()
        print(f"  Abra no celular (mesma rede Wi-Fi): {url}")
        print()
        print_qr(url)
        print("  Se o QR code não abrir, digite o endereço acima no navegador do celular.")
        print("  Obs.: para a câmera ao vivo no celular use --https (ou --tunnel); por http a câmera não abre.")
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
    tunnel = start_tunnel(cloudflared, settings.port) if cloudflared else None
    try:
        uvicorn.run(create_app(settings), host=settings.host, port=settings.port, access_log=False, **ssl_options)
    finally:
        if tunnel is not None:
            tunnel.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
