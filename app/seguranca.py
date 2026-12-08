"""Senhas, validação de cadastro e chave das sessões."""
import hashlib
import hmac
import re
import secrets

from . import config

ITERACOES = 260_000
PADRAO_USUARIO = re.compile(r"^[a-z0-9._-]{3,30}$")
USUARIOS_RESERVADOS = {"admin", "administrador", "root", "suporte", "sistema"}
TAMANHO_MINIMO_SENHA = 6


def gerar_hash_senha(senha: str) -> str:
    """Gera o hash da senha com PBKDF2-SHA256 e sal aleatório (a senha nunca é salva)."""
    sal = secrets.token_bytes(16)
    resumo = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal, ITERACOES)
    return f"pbkdf2_sha256${ITERACOES}${sal.hex()}${resumo.hex()}"


def verificar_senha(senha: str, hash_salvo: str) -> bool:
    try:
        algoritmo, iteracoes, sal, resumo = hash_salvo.split("$")
        if algoritmo != "pbkdf2_sha256":
            return False
        calculado = hashlib.pbkdf2_hmac(
            "sha256", senha.encode("utf-8"), bytes.fromhex(sal), int(iteracoes)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calculado.hex(), resumo)


def validar_cadastro(nome: str, usuario: str, senha: str, confirmacao: str) -> list[str]:
    erros = []
    if len(nome) < 2:
        erros.append("Informe seu nome completo.")
    elif len(nome) > 80:
        erros.append("O nome pode ter no máximo 80 caracteres.")
    if not PADRAO_USUARIO.match(usuario):
        erros.append(
            "O usuário deve ter de 3 a 30 caracteres: letras minúsculas sem acento, "
            "números, ponto, hífen ou sublinhado."
        )
    elif usuario in USUARIOS_RESERVADOS:
        erros.append("Esse nome de usuário é reservado. Escolha outro.")
    if len(senha) < TAMANHO_MINIMO_SENHA:
        erros.append(f"A senha deve ter pelo menos {TAMANHO_MINIMO_SENHA} caracteres.")
    elif senha != confirmacao:
        erros.append("As senhas não conferem.")
    return erros


def carregar_chave_sessao() -> str:
    """Lê a chave que assina os cookies de sessão; cria uma nova na primeira execução."""
    arquivo = config.ARQUIVO_CHAVE_SESSAO
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    if arquivo.exists():
        chave = arquivo.read_text(encoding="utf-8").strip()
        if chave:
            return chave
    chave = secrets.token_urlsafe(48)
    arquivo.write_text(chave, encoding="utf-8")
    return chave
