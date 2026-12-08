#!/usr/bin/env bash
# Instalador do Assistente Fila Livre (Linux e macOS)
set -e
cd "$(dirname "$0")"
echo "=== Instalando o Assistente Fila Livre ==="

PY=""
for candidato in python3.12 python3.11 python3 python; do
  if command -v "$candidato" >/dev/null 2>&1; then PY="$candidato"; break; fi
done
if [ -z "$PY" ]; then
  echo "Python não encontrado. Instale o Python 3.11 ou 3.12: https://www.python.org/downloads/"
  exit 1
fi
echo "Usando $($PY --version)"

echo
echo "[1/4] Criando o ambiente virtual (.venv)..."
"$PY" -m venv .venv
source .venv/bin/activate

echo
echo "[2/4] Instalando as bibliotecas (pode levar alguns minutos)..."
python -m pip install --upgrade pip
pip install -r requirements.txt

echo
echo "[3/4] Criando o arquivo de configuração..."
[ -f .env ] || cp .env.example .env

echo
echo "[4/4] Baixando os modelos no Ollama..."
if command -v ollama >/dev/null 2>&1; then
  python scripts/baixar_modelos.py || true
else
  echo "Ollama não encontrado. Instale em https://ollama.com/download e depois rode:"
  echo "  source .venv/bin/activate && python scripts/baixar_modelos.py"
fi

echo
python scripts/verificar_ambiente.py || true
echo "Para iniciar o sistema:  ./iniciar.sh"
