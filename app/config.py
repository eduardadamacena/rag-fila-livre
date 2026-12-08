"""Configurações do sistema.

Os valores podem ser alterados no arquivo .env (na raiz do projeto).
Se uma variável não estiver no .env, vale o padrão definido aqui.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")


def _texto(nome: str, padrao: str) -> str:
    valor = os.getenv(nome)
    return valor.strip() if valor and valor.strip() else padrao


def _inteiro(nome: str, padrao: int) -> int:
    try:
        return int(_texto(nome, str(padrao)))
    except ValueError:
        return padrao


def _decimal(nome: str, padrao: float) -> float:
    try:
        return float(_texto(nome, str(padrao)).replace(",", "."))
    except ValueError:
        return padrao


def _booleano(nome: str, padrao: bool) -> bool:
    return _texto(nome, "1" if padrao else "0").lower() in {"1", "true", "sim", "s", "yes", "on"}


# --- Sistema -----------------------------------------------------------------
NOME_SISTEMA = _texto("NOME_SISTEMA", "Fila Livre")
HOST = _texto("HOST", "127.0.0.1")          # 0.0.0.0 libera o acesso para outros PCs da rede
PORTA = _inteiro("PORTA", 8000)
ABRIR_NAVEGADOR = _booleano("ABRIR_NAVEGADOR", True)

# --- Ollama (embeddings e LLM) -----------------------------------------------
OLLAMA_URL = _texto("OLLAMA_URL", "http://localhost:11434").rstrip("/")
MODELO_LLM = _texto("MODELO_LLM", "qwen2.5:7b")
MODELO_EMBEDDING = _texto("MODELO_EMBEDDING", "bge-m3")
JANELA_CONTEXTO = _inteiro("JANELA_CONTEXTO", 8192)     # num_ctx enviado ao Ollama
TEMPERATURA = _decimal("TEMPERATURA", 0.1)
TEMPO_LIMITE_LLM = _decimal("TEMPO_LIMITE_LLM", 300.0)  # segundos

# --- RAG -----------------------------------------------------------------------
TAMANHO_CHUNK = _inteiro("TAMANHO_CHUNK", 512)          # em tokens
SOBREPOSICAO_CHUNK = _inteiro("SOBREPOSICAO_CHUNK", 64)
TOP_K = _inteiro("TOP_K", 4)                            # trechos recuperados por pergunta
SIMILARIDADE_MINIMA = _decimal("SIMILARIDADE_MINIMA", 0.0)  # 0 = desligado
REESCREVER_PERGUNTA = _booleano("REESCREVER_PERGUNTA", True)
MENSAGENS_HISTORICO = _inteiro("MENSAGENS_HISTORICO", 6)

# --- Pastas e arquivos ---------------------------------------------------------
PASTA_DADOS = Path(_texto("PASTA_DADOS", str(RAIZ / "data")))
PASTA_DOCUMENTOS = PASTA_DADOS / "documentos"   # os PDFs do RAG ficam aqui
PASTA_CHROMA = PASTA_DADOS / "chroma_db"        # banco vetorial (gerado sozinho)
ARQUIVO_BANCO = PASTA_DADOS / "app.db"          # usuários, conversas etc. (gerado sozinho)
ARQUIVO_CHAVE_SESSAO = PASTA_DADOS / ".chave_sessao"

NOME_COLECAO_CHROMA = "base_conhecimento"
EXTENSOES_ACEITAS = (".pdf", ".txt", ".md")
COLECAO_PADRAO = "Geral"

# --- Administrador (único, criado junto com o banco) ---------------------------
USUARIO_ADMIN = "admin"
SENHA_ADMIN_INICIAL = "admin"

RESPOSTA_NAO_ENCONTRADA = "Não encontrei essa informação na base de conhecimento."
