"""Baixa no Ollama os modelos configurados no .env (por padrão bge-m3 e qwen2.5:7b).

Uso:  python scripts/baixar_modelos.py
O Ollama precisa estar instalado e aberto.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

from app import config  # noqa: E402


def baixar(modelo: str) -> bool:
    print(f"\nBaixando {modelo} ...")
    ultimo = ""
    try:
        with httpx.stream("POST", f"{config.OLLAMA_URL}/api/pull",
                          json={"model": modelo, "stream": True}, timeout=None) as resposta:
            resposta.raise_for_status()
            for linha in resposta.iter_lines():
                if not linha:
                    continue
                dados = json.loads(linha)
                if "error" in dados:
                    print(f"  Erro: {dados['error']}")
                    return False
                status = dados.get("status", "")
                total, feito = dados.get("total"), dados.get("completed")
                if total and feito:
                    texto = f"  {status}: {feito / total:6.1%} de {total / 1e9:.2f} GB"
                    print("\r" + texto.ljust(70), end="", flush=True)
                elif status != ultimo:
                    print(f"\n  {status}", end="", flush=True)
                ultimo = status
        print(f"\n  {modelo} pronto.")
        return True
    except httpx.ConnectError:
        print(f"  Não consegui falar com o Ollama em {config.OLLAMA_URL}.")
        print("  Instale em https://ollama.com/download, abra o programa e rode este script de novo.")
        return False


if __name__ == "__main__":
    resultados = [baixar(m) for m in (config.MODELO_EMBEDDING, config.MODELO_LLM)]
    sys.exit(0 if all(resultados) else 1)
