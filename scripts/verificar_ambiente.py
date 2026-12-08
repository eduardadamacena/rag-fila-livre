"""Confere se tudo o que o sistema precisa está instalado.

Uso:  python scripts/verificar_ambiente.py
"""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

OK, FALHA, AVISO = "[ OK ]", "[FALTA]", "[AVISO]"
problemas = 0


def linha(status, texto):
    print(f"  {status}  {texto}")


print("\nVerificando o ambiente do Assistente Fila Livre\n")

versao = sys.version_info
if (3, 10) <= versao[:2] <= (3, 13):
    linha(OK, f"Python {versao.major}.{versao.minor}.{versao.micro}")
else:
    linha(AVISO, f"Python {versao.major}.{versao.minor}. Recomendado: 3.11 ou 3.12")

PACOTES = {
    "fastapi": "fastapi", "uvicorn": "uvicorn", "jinja2": "jinja2", "multipart": "python-multipart",
    "itsdangerous": "itsdangerous", "dotenv": "python-dotenv", "httpx": "httpx", "pypdf": "pypdf",
    "chromadb": "chromadb", "llama_index.core": "llama-index-core",
    "llama_index.vector_stores.chroma": "llama-index-vector-stores-chroma",
    "llama_index.embeddings.ollama": "llama-index-embeddings-ollama",
    "llama_index.llms.ollama": "llama-index-llms-ollama",
}
for modulo, pacote in PACOTES.items():
    try:
        importlib.import_module(modulo)
        linha(OK, pacote)
    except Exception as erro:  # noqa: BLE001
        problemas += 1
        linha(FALHA, f"{pacote} ({erro.__class__.__name__}). Rode: pip install -r requirements.txt")

try:
    import httpx
    from app import config

    resposta = httpx.get(f"{config.OLLAMA_URL}/api/tags", timeout=3)
    resposta.raise_for_status()
    instalados = {m["name"] for m in resposta.json().get("models", [])}
    linha(OK, f"Ollama respondendo em {config.OLLAMA_URL}")
    for modelo in (config.MODELO_EMBEDDING, config.MODELO_LLM):
        alvo = modelo if ":" in modelo else f"{modelo}:latest"
        if modelo in instalados or alvo in instalados:
            linha(OK, f"modelo {modelo}")
        else:
            problemas += 1
            linha(FALHA, f"modelo {modelo}. Rode: ollama pull {modelo}")
except ImportError:
    pass
except Exception:  # noqa: BLE001
    problemas += 1
    linha(FALHA, "Ollama não respondeu. Instale em https://ollama.com/download e deixe-o aberto.")

print()
if problemas:
    print(f"  {problemas} item(ns) precisam de atenção (veja acima).\n")
    sys.exit(1)
print("  Tudo certo! Rode:  python run.py\n")
