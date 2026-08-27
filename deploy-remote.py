#!/usr/bin/env python
"""Cross-platform remote deploy for consus-ai.

Connects to 192.168.1.38:22 as user "consus" over SSH, then on the remote host:
  1. cd ~/Projects/consus-ai
  2. git pull origin master
  3. build + up de los servicios pedidos (todos por defecto, via ./rebuild.sh)
Streams remote output live, waits for completion, and prints SUCCESS or ERROR
based on the remote exit code.

Usage:
    python deploy-remote.py <password>                    # todos los servicios
    python deploy-remote.py <password> api                # solo la API
    python deploy-remote.py <password> api redis          # varios
    python deploy-remote.py --password <pwd> --service api
    SSH_PASSWORD=<pwd> python deploy-remote.py api

Si SSH_PASSWORD esta seteada, TODOS los posicionales se leen como servicios.
Si no, el primero es la password y el resto son servicios. Los flags
--password / --service siempre desambiguan.

Requires the "paramiko" package (pip install paramiko).
"""
from __future__ import annotations

import os
import re
import select
import sys
from pathlib import Path

HOST = "192.168.1.38"
PORT = 22
USERNAME = "consus"
PROJECT_DIR = "~/Projects/consus-ai"
BRANCH = "master"

# Los nombres van interpolados en un comando de shell remoto, asi que sean
# nombres de servicio de compose y nada mas.
SERVICE_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")


def read_known_services() -> list[str] | None:
    """Servicios declarados en docker-compose.yml, para rechazar un typo antes
    de abrir la sesion SSH. Si no se puede leer devolvemos None y salteamos la
    validacion: es una ayuda, no una barrera.
    """
    try:
        lines = (Path(__file__).parent / "docker-compose.yml").read_text(
            encoding="utf-8"
        ).splitlines()
    except OSError:
        return None

    names: list[str] = []
    in_services = False
    for line in lines:
        if re.match(r"^services:\s*$", line):
            in_services = True
            continue
        if in_services:
            if re.match(r"^\S", line):  # volvimos al nivel raiz del yaml
                break
            match = re.match(r"^ {2}([a-z0-9][a-z0-9_.-]*):\s*$", line, re.IGNORECASE)
            if match:
                names.append(match.group(1))
    return names or None


def parse_args(argv: list[str]) -> tuple[str | None, list[str]]:
    services: list[str] = []
    positional: list[str] = []
    password: str | None = None

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("--password", "-p"):
            i += 1
            password = argv[i] if i < len(argv) else None
        elif arg in ("--service", "-s"):
            if i + 1 < len(argv):
                i += 1
                services.append(argv[i])
        elif arg.startswith("-"):
            raise ValueError(f"Unknown option: {arg}")
        else:
            positional.append(arg)
        i += 1

    if not password:
        # Con SSH_PASSWORD seteada nada de lo posicional es la password.
        password = os.environ.get("SSH_PASSWORD") or (
            positional.pop(0) if positional else None
        )
    services.extend(positional)

    return password, services


def build_remote_command(services: list[str]) -> str:
    # Sin servicios delegamos en rebuild.sh para no duplicar el comportamiento
    # del deploy completo.
    if services:
        names = " ".join(services)
        deploy = (
            f"docker compose build --no-cache {names} && "
            f"docker compose up -d --force-recreate {names}"
        )
    else:
        deploy = "./rebuild.sh"

    # `set -e` corta en el primer paso que falle, para que un git pull roto no
    # siga al deploy.
    return " && ".join(
        [
            "set -e",
            f"cd {PROJECT_DIR}",
            f"git pull origin {BRANCH}",
            deploy,
        ]
    )


def run_remote(password: str, remote_command: str) -> int:
    try:
        import paramiko
    except ImportError:
        print("ERROR: falta el paquete 'paramiko'.", file=sys.stderr)
        print("Instalalo con: pip install paramiko", file=sys.stderr)
        return 1

    client = paramiko.SSHClient()
    # Cachea la host key en el primer uso; cambiar a RejectPolicy para ser estricto.
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    try:
        client.connect(
            hostname=HOST,
            port=PORT,
            username=USERNAME,
            password=password,
            timeout=30,
            # Forzamos auth por password: sin esto un agente o una key del
            # usuario puede secuestrar el intento y colgar el script.
            allow_agent=False,
            look_for_keys=False,
        )
    except Exception as e:
        print("-" * 60, file=sys.stderr)
        print(f"ERROR: SSH connection failed: {e}", file=sys.stderr)
        return 1

    try:
        print(f"Connected to {USERNAME}@{HOST}:{PORT}")
        transport = client.get_transport()
        channel = transport.open_session()
        # Pedimos PTY para que las tools que chequean TTY (docker) se porten bien.
        channel.get_pty()
        channel.exec_command(remote_command)

        while True:
            select.select([channel], [], [], 0.5)
            wrote = False
            while channel.recv_ready():
                sys.stdout.buffer.write(channel.recv(4096))
                wrote = True
            while channel.recv_stderr_ready():
                sys.stderr.buffer.write(channel.recv_stderr(4096))
                wrote = True
            if wrote:
                sys.stdout.flush()
                sys.stderr.flush()
            elif channel.exit_status_ready():
                break

        return channel.recv_exit_status()
    finally:
        client.close()


def main() -> int:
    try:
        password, services = parse_args(sys.argv[1:])
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    if not password:
        print("ERROR: No password provided.", file=sys.stderr)
        print("Usage: python deploy-remote.py <password> [service...]", file=sys.stderr)
        print(
            "   or: SSH_PASSWORD=<password> python deploy-remote.py [service...]",
            file=sys.stderr,
        )
        return 1

    invalid = [s for s in services if not SERVICE_NAME_PATTERN.match(s)]
    if invalid:
        print(f"ERROR: Invalid service name(s): {', '.join(invalid)}", file=sys.stderr)
        return 1

    known = read_known_services()
    if known:
        unknown = [s for s in services if s not in known]
        if unknown:
            print(f"ERROR: Unknown service(s): {', '.join(unknown)}", file=sys.stderr)
            print(f"Available services: {', '.join(known)}", file=sys.stderr)
            return 1

    remote_command = build_remote_command(services)

    print(f"Deploying: {', '.join(services) if services else 'all services'}")
    print(f"Running: {remote_command}")
    print("-" * 60)

    exit_code = run_remote(password, remote_command)

    print("-" * 60)
    if exit_code == 0:
        print(f"SUCCESS: Deploy completed on {HOST}.")
    else:
        print(f"ERROR: Deploy failed on {HOST} (exit code {exit_code}).", file=sys.stderr)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
