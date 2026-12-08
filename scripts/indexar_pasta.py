"""Indexa pelo terminal todos os arquivos novos de data/documentos (o mesmo que o botão
"Sincronizar pasta" do painel). Útil para carregar muitos PDFs de uma vez.

Uso:  python scripts/indexar_pasta.py
O Ollama precisa estar aberto. Não precisa deixar o sistema (run.py) rodando.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, database, rag  # noqa: E402

database.inicializar()
rag.configurar_modelos()
rag.retomar_pendentes()  # documentos que ficaram pela metade numa execução anterior
admin = database.buscar_usuario_por_login(config.USUARIO_ADMIN)
resultado = rag.sincronizar_pasta(admin["id"] if admin else None)
print(f"Arquivos novos: {resultado['novos']} · fora da pasta: {resultado['ausentes']}")

while database.existe_indexacao_em_andamento():
    pendentes = len(database.documentos_pendentes())
    print(f"\r  Indexando... {pendentes} documento(s) restante(s)   ", end="", flush=True)
    time.sleep(2)

print("\n")
for documento in database.listar_documentos():
    if documento["status"] == "indexado":
        print(f"  [ OK ]  {documento['caminho']}  ({documento['trechos']} trechos)")
    else:
        print(f"  [ERRO]  {documento['caminho']}  {documento['erro'] or ''}")
rag.encerrar()
