"""Inicia o Assistente Fila Livre.

Uso:  python run.py
Depois abra http://localhost:8000 no navegador (abre sozinho por padrão).
"""
import threading
import webbrowser

import uvicorn

from app import config


def main() -> None:
    endereco = f"http://localhost:{config.PORTA}"
    print("=" * 60)
    print(f"  Assistente {config.NOME_SISTEMA}")
    print(f"  Acesse: {endereco}")
    print(f"  Administrador: usuário '{config.USUARIO_ADMIN}' (senha inicial '{config.SENHA_ADMIN_INICIAL}')")
    print("  Para encerrar, pressione Ctrl + C")
    print("=" * 60)
    if config.ABRIR_NAVEGADOR:
        threading.Timer(2.5, lambda: webbrowser.open(endereco)).start()
    uvicorn.run("app.main:app", host=config.HOST, port=config.PORTA, log_level="info")


if __name__ == "__main__":
    main()
