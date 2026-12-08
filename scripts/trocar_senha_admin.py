"""Troca a senha do administrador (o usuário continua sendo 'admin').

Uso:  python scripts/trocar_senha_admin.py
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, database  # noqa: E402

database.inicializar()
nova = getpass.getpass("Nova senha do administrador: ")
if len(nova) < 4:
    print("A senha precisa ter pelo menos 4 caracteres.")
    sys.exit(1)
if getpass.getpass("Repita a nova senha: ") != nova:
    print("As senhas não conferem. Nada foi alterado.")
    sys.exit(1)
database.trocar_senha(config.USUARIO_ADMIN, nova)
print("Senha do administrador alterada.")
