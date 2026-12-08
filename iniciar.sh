#!/usr/bin/env bash
# Inicia o Assistente Fila Livre (Linux e macOS)
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "Ambiente não encontrado. Rode primeiro: ./instalar.sh"
  exit 1
fi
source .venv/bin/activate
python run.py
