#!/bin/bash
# Mac e Linux: dê dois cliques ou rode ./iniciar.command
cd "$(dirname "$0")" || exit 1
PY=""
for p in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$p" >/dev/null && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then PY=$p; break; fi
done
if [ -z "$PY" ]; then
  echo "Instale o Python 3.10 ou mais recente em https://www.python.org/downloads/ e tente de novo."
  exit 1
fi
if [ ! -x .venv/bin/consulta-aberta ]; then
  echo "Preparando o programa. Isso só acontece na primeira vez."
  "$PY" -m venv .venv && .venv/bin/pip install --quiet . || { echo "A instalação falhou."; exit 1; }
fi
exec .venv/bin/consulta-aberta "$@"
