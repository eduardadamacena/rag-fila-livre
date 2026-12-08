"""Aplicação web (FastAPI): páginas, login/cadastro e API do chat e do painel do administrador."""
import json
import logging
import os
import re
import shutil
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from starlette.middleware.sessions import SessionMiddleware

from . import config, rag
from . import database as db
from .seguranca import carregar_chave_sessao, validar_cadastro, verificar_senha

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(name)s  %(message)s")
log = logging.getLogger("fila_livre")

PASTA_APP = Path(__file__).resolve().parent


@asynccontextmanager
async def ciclo_de_vida(_app: FastAPI):
    db.inicializar()
    rag.configurar_modelos()
    rag.retomar_pendentes()
    log.info("Sistema pronto em http://%s:%s", "localhost" if config.HOST == "127.0.0.1" else config.HOST, config.PORTA)
    yield
    rag.encerrar()


app = FastAPI(title=f"Assistente {config.NOME_SISTEMA}", lifespan=ciclo_de_vida,
              docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    SessionMiddleware,
    secret_key=carregar_chave_sessao(),
    session_cookie="fila_livre_sessao",
    max_age=60 * 60 * 12,  # 12 horas
    same_site="lax",
)
app.mount("/static", StaticFiles(directory=PASTA_APP / "static"), name="static")
templates = Jinja2Templates(directory=PASTA_APP / "templates")
templates.env.globals["nome_sistema"] = config.NOME_SISTEMA
templates.env.globals["ano"] = datetime.now().year


# ---------------------------------------------------------------------------------
# Sessão e permissões
# ---------------------------------------------------------------------------------

def publico(usuario: dict) -> dict:
    """Dados do usuário que podem ir para a página (sem o hash da senha)."""
    partes = usuario["nome"].split()
    iniciais = (partes[0][0] + (partes[-1][0] if len(partes) > 1 else "")).upper()
    return {
        "id": usuario["id"], "nome": usuario["nome"], "usuario": usuario["usuario"],
        "papel": usuario["papel"], "primeiro_nome": partes[0], "iniciais": iniciais,
        "e_admin": usuario["papel"] == "admin",
    }


def usuario_logado(request: Request):
    usuario_id = request.session.get("usuario_id")
    if not usuario_id:
        return None
    usuario = db.buscar_usuario(usuario_id)
    if not usuario or not usuario["ativo"]:
        request.session.clear()
        return None
    return usuario


def pagina_inicial(usuario: dict) -> str:
    return "/admin" if usuario["papel"] == "admin" else "/chat"


def exigir_usuario(request: Request) -> dict:
    usuario = usuario_logado(request)
    if not usuario:
        raise HTTPException(status_code=401, detail="Sua sessão expirou. Entre novamente.")
    return usuario


def exigir_admin(request: Request) -> dict:
    usuario = exigir_usuario(request)
    if usuario["papel"] != "admin":
        raise HTTPException(status_code=403, detail="Acesso permitido apenas ao administrador.")
    return usuario


def redirecionar(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


# ---------------------------------------------------------------------------------
# Páginas
# ---------------------------------------------------------------------------------

def tela_login(request: Request, aba="entrar", erros=None, valores=None, status=200):
    return templates.TemplateResponse(
        request, "login.html",
        {"aba": aba, "erros": erros or [], "valores": valores or {}},
        status_code=status,
    )


@app.get("/")
def inicio(request: Request):
    usuario = usuario_logado(request)
    return redirecionar(pagina_inicial(usuario) if usuario else "/login")


@app.get("/login")
def pagina_login(request: Request, aba: str = "entrar"):
    usuario = usuario_logado(request)
    if usuario:
        return redirecionar(pagina_inicial(usuario))
    return tela_login(request, aba="cadastro" if aba == "cadastro" else "entrar")


@app.post("/login")
def fazer_login(request: Request, usuario: str = Form(""), senha: str = Form("")):
    login = usuario.strip().lower()
    conta = db.buscar_usuario_por_login(login) if login else None
    if not conta or not verificar_senha(senha, conta["senha_hash"]):
        return tela_login(request, erros=["Usuário ou senha incorretos."],
                          valores={"usuario": usuario}, status=401)
    if not conta["ativo"]:
        return tela_login(request, erros=["Sua conta está desativada. Fale com o administrador."],
                          valores={"usuario": usuario}, status=403)
    request.session.clear()
    request.session["usuario_id"] = conta["id"]
    return redirecionar(pagina_inicial(conta))


@app.post("/cadastro")
def cadastrar(request: Request, nome: str = Form(""), usuario: str = Form(""),
              senha: str = Form(""), confirmacao: str = Form("")):
    nome = " ".join(nome.split())
    login = usuario.strip().lower()
    erros = validar_cadastro(nome, login, senha, confirmacao)
    if not erros:
        try:
            novo_id = db.criar_funcionario(nome, login, senha)
        except db.UsuarioJaExiste:
            erros.append("Esse nome de usuário já está em uso. Escolha outro.")
    if erros:
        return tela_login(request, aba="cadastro", erros=erros,
                          valores={"nome": nome, "usuario_cadastro": usuario}, status=400)
    request.session.clear()
    request.session["usuario_id"] = novo_id
    return redirecionar("/chat")


@app.post("/sair")
def sair(request: Request):
    request.session.clear()
    return redirecionar("/login")


@app.get("/chat")
def pagina_chat(request: Request):
    usuario = usuario_logado(request)
    if not usuario:
        return redirecionar("/login")
    return templates.TemplateResponse(request, "chat.html", {
        "usuario": publico(usuario),
        "ultima_atualizacao": db.ultima_atualizacao_base(),
    })


@app.get("/admin")
def pagina_admin(request: Request):
    usuario = usuario_logado(request)
    if not usuario:
        return redirecionar("/login")
    if usuario["papel"] != "admin":
        return redirecionar("/chat")
    return templates.TemplateResponse(request, "admin.html", {"usuario": publico(usuario)})


# ---------------------------------------------------------------------------------
# API do chat
# ---------------------------------------------------------------------------------

class PedidoChat(BaseModel):
    pergunta: str
    conversa_id: int | None = None


class PedidoFeedback(BaseModel):
    valor: int  # 1 = ajudou, -1 = não ajudou, 0 = remover


def _linha(evento: dict) -> str:
    return json.dumps(evento, ensure_ascii=False) + "\n"


def _titulo(pergunta: str) -> str:
    titulo = " ".join(pergunta.split())
    return titulo if len(titulo) <= 60 else titulo[:57].rstrip() + "…"


@app.get("/api/conversas")
def api_listar_conversas(usuario: dict = Depends(exigir_usuario)):
    return db.listar_conversas(usuario["id"])


@app.get("/api/conversas/{conversa_id}")
def api_abrir_conversa(conversa_id: int, usuario: dict = Depends(exigir_usuario)):
    conversa = db.buscar_conversa(conversa_id, usuario["id"])
    if not conversa:
        raise HTTPException(404, "Conversa não encontrada.")
    return {"conversa": conversa, "mensagens": db.listar_mensagens(conversa_id)}


@app.delete("/api/conversas/{conversa_id}")
def api_excluir_conversa(conversa_id: int, usuario: dict = Depends(exigir_usuario)):
    if not db.excluir_conversa(conversa_id, usuario["id"]):
        raise HTTPException(404, "Conversa não encontrada.")
    return {"ok": True}


@app.post("/api/mensagens/{mensagem_id}/feedback")
def api_feedback(mensagem_id: int, pedido: PedidoFeedback, usuario: dict = Depends(exigir_usuario)):
    if pedido.valor not in (-1, 0, 1):
        raise HTTPException(400, "Valor inválido.")
    if not db.definir_feedback(mensagem_id, usuario["id"], pedido.valor or None):
        raise HTTPException(404, "Mensagem não encontrada.")
    return {"ok": True}


@app.post("/api/chat")
def api_chat(pedido: PedidoChat, usuario: dict = Depends(exigir_usuario)):
    pergunta = pedido.pergunta.strip()
    if not pergunta:
        raise HTTPException(400, "Digite uma pergunta.")
    if len(pergunta) > 2000:
        raise HTTPException(400, "A pergunta é muito longa (máximo de 2000 caracteres).")

    conversa_nova = pedido.conversa_id is None
    if conversa_nova:
        conversa_id = db.criar_conversa(usuario["id"], _titulo(pergunta))
    else:
        conversa = db.buscar_conversa(pedido.conversa_id, usuario["id"])
        if not conversa:
            raise HTTPException(404, "Conversa não encontrada.")
        conversa_id = conversa["id"]
    historico = db.historico_recente(conversa_id, config.MENSAGENS_HISTORICO)

    def gerar():
        yield _linha({"tipo": "inicio", "conversa_id": conversa_id,
                      "conversa_nova": conversa_nova, "titulo": _titulo(pergunta)})
        try:
            final = None
            for evento in rag.responder(pergunta, historico):
                if evento["tipo"] == "fim":
                    final = evento
                else:
                    yield _linha(evento)
            db.salvar_mensagem(conversa_id, "usuario", pergunta)
            mensagem_id = db.salvar_mensagem(conversa_id, "assistente", final["resposta"],
                                             fontes=final["fontes"],
                                             sem_resposta=final["sem_resposta"])
            if final["sem_resposta"] and not final.get("base_vazia"):
                db.registrar_sem_resposta(pergunta, usuario["id"])
            db.tocar_conversa(conversa_id)
            yield _linha({**final, "mensagem_id": mensagem_id})
        except Exception as erro:
            if rag.erro_de_conexao(erro):
                log.warning("Pergunta sem resposta: Ollama fora do ar em %s", config.OLLAMA_URL)
            else:
                log.exception("Erro ao responder a pergunta")
            if conversa_nova and not db.listar_mensagens(conversa_id):
                db.excluir_conversa(conversa_id, usuario["id"])
            yield _linha({"tipo": "erro", "mensagem": rag.mensagem_erro_amigavel(erro),
                          "conversa_removida": conversa_nova})

    return StreamingResponse(gerar(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------------------------------------------------------------------------------
# API do administrador
# ---------------------------------------------------------------------------------

class PedidoAtivo(BaseModel):
    ativo: bool


def _limpar_colecao(nome: str) -> str:
    nome = re.sub(r"[^\w\s-]", "", " ".join((nome or "").split()), flags=re.UNICODE)
    nome = nome.strip(" ._-")[:60]
    return nome or config.COLECAO_PADRAO


def _limpar_nome_arquivo(nome: str) -> str:
    nome = (nome or "").replace("\\", "/").split("/")[-1]
    base, extensao = os.path.splitext(nome)
    base = re.sub(r"[^\w\s().-]", "", base, flags=re.UNICODE)
    base = " ".join(base.split()).strip(" ._-")[:120]
    return (base or "documento") + extensao.lower()


def _salvar_upload(arquivo: UploadFile, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("wb") as saida:
        shutil.copyfileobj(arquivo.file, saida)


def _validar_upload(arquivo: UploadFile, nome: str):
    """Devolve uma mensagem de erro, ou None se o arquivo pode ser aceito."""
    extensao = Path(nome).suffix.lower()
    if extensao not in config.EXTENSOES_ACEITAS:
        return "formato não aceito (use PDF, TXT ou MD)"
    if extensao == ".pdf":
        inicio = arquivo.file.read(5)
        arquivo.file.seek(0)
        if inicio != b"%PDF-":
            return "o arquivo não parece ser um PDF válido"
    return None


def _apagar_arquivo(caminho_relativo: str) -> None:
    caminho = config.PASTA_DOCUMENTOS / caminho_relativo
    if caminho.is_file():
        caminho.unlink()
    pasta = caminho.parent
    if pasta != config.PASTA_DOCUMENTOS and pasta.is_dir() and not any(pasta.iterdir()):
        pasta.rmdir()


def _documento_ou_404(documento_id: int) -> dict:
    documento = db.buscar_documento(documento_id)
    if not documento:
        raise HTTPException(404, "Documento não encontrado.")
    return documento


def _bloquear_se_indexando(documento: dict) -> None:
    if documento["status"] in ("na_fila", "indexando"):
        raise HTTPException(409, "Aguarde a indexação deste documento terminar.")


@app.get("/api/admin/resumo")
def api_resumo(_admin: dict = Depends(exigir_admin)):
    documentos = db.listar_documentos()
    return {
        "documentos": len(documentos),
        "indexados": sum(d["status"] == "indexado" for d in documentos),
        "com_erro": sum(d["status"] == "erro" for d in documentos),
        "trechos": rag.total_trechos(),
        "sem_resposta": db.contar_sem_resposta(),
        "ultima_atualizacao": db.ultima_atualizacao_base(),
    }


@app.get("/api/admin/documentos")
def api_listar_documentos(_admin: dict = Depends(exigir_admin)):
    return {"documentos": db.listar_documentos(), "colecoes": db.listar_colecoes()}


@app.post("/api/admin/documentos")
def api_enviar_documentos(arquivos: list[UploadFile] = File(...), colecao: str = Form(""),
                          admin: dict = Depends(exigir_admin)):
    colecao = _limpar_colecao(colecao)
    enviados, erros = [], []
    for arquivo in arquivos:
        nome = _limpar_nome_arquivo(arquivo.filename)
        problema = _validar_upload(arquivo, nome)
        if problema:
            erros.append(f"{arquivo.filename}: {problema}.")
            continue
        caminho = f"{colecao}/{nome}"
        if db.buscar_documento_por_caminho(caminho):
            erros.append(f"{nome}: já existe na coleção {colecao}. Use Substituir para enviar outra versão.")
            continue
        _salvar_upload(arquivo, config.PASTA_DOCUMENTOS / caminho)
        documento_id = db.criar_documento(nome, caminho, colecao, admin["id"])
        rag.enfileirar(documento_id)
        enviados.append(nome)
    return {"enviados": enviados, "erros": erros}


@app.post("/api/admin/documentos/{documento_id}/reindexar")
def api_reindexar_documento(documento_id: int, _admin: dict = Depends(exigir_admin)):
    documento = _documento_ou_404(documento_id)
    _bloquear_se_indexando(documento)
    rag.enfileirar(documento_id)
    return {"ok": True}


@app.post("/api/admin/documentos/{documento_id}/substituir")
def api_substituir_documento(documento_id: int, arquivo: UploadFile = File(...),
                             admin: dict = Depends(exigir_admin)):
    documento = _documento_ou_404(documento_id)
    _bloquear_se_indexando(documento)
    nome = _limpar_nome_arquivo(arquivo.filename)
    problema = _validar_upload(arquivo, nome)
    if problema:
        raise HTTPException(400, f"{arquivo.filename}: {problema}.")
    novo_caminho = f"{documento['colecao']}/{nome}"
    outro = db.buscar_documento_por_caminho(novo_caminho)
    if outro and outro["id"] != documento_id:
        raise HTTPException(409, f"Já existe outro documento chamado {nome} nesta coleção.")
    if novo_caminho != documento["caminho"]:
        _apagar_arquivo(documento["caminho"])
    _salvar_upload(arquivo, config.PASTA_DOCUMENTOS / novo_caminho)
    db.atualizar_documento(documento_id, nome_arquivo=nome, caminho=novo_caminho,
                           enviado_por=admin["id"])
    rag.enfileirar(documento_id)
    return {"ok": True}


@app.delete("/api/admin/documentos/{documento_id}")
def api_remover_documento(documento_id: int, _admin: dict = Depends(exigir_admin)):
    documento = _documento_ou_404(documento_id)
    _bloquear_se_indexando(documento)
    rag.remover_vetores(documento_id)
    _apagar_arquivo(documento["caminho"])
    db.excluir_documento(documento_id)
    return {"ok": True}


@app.post("/api/admin/sincronizar")
def api_sincronizar(admin: dict = Depends(exigir_admin)):
    return rag.sincronizar_pasta(admin["id"])


@app.post("/api/admin/reindexar-tudo")
def api_reindexar_tudo(_admin: dict = Depends(exigir_admin)):
    if db.existe_indexacao_em_andamento():
        raise HTTPException(409, "Aguarde as indexações em andamento terminarem.")
    return {"documentos": rag.reindexar_tudo()}


@app.get("/api/admin/usuarios")
def api_listar_usuarios(_admin: dict = Depends(exigir_admin)):
    return db.listar_usuarios()


@app.post("/api/admin/usuarios/{usuario_id}/ativo")
def api_ativar_usuario(usuario_id: int, pedido: PedidoAtivo, _admin: dict = Depends(exigir_admin)):
    if not db.definir_ativo(usuario_id, pedido.ativo):
        raise HTTPException(400, "Só é possível ativar ou desativar contas de funcionário.")
    return {"ok": True}


@app.get("/api/admin/sem-resposta")
def api_sem_resposta(_admin: dict = Depends(exigir_admin)):
    return db.listar_sem_resposta()


@app.post("/api/admin/sem-resposta/{pergunta_id}/resolver")
def api_resolver_sem_resposta(pergunta_id: int, _admin: dict = Depends(exigir_admin)):
    if not db.resolver_sem_resposta(pergunta_id):
        raise HTTPException(404, "Pergunta não encontrada.")
    return {"ok": True}


@app.get("/api/admin/status")
def api_status(_admin: dict = Depends(exigir_admin)):
    return {
        "ollama": rag.status_ollama(),
        "configuracao": {
            "Modelo de embedding": config.MODELO_EMBEDDING,
            "Modelo de linguagem (LLM)": config.MODELO_LLM,
            "Banco vetorial": "ChromaDB (data/chroma_db)",
            "Tamanho do chunk": f"{config.TAMANHO_CHUNK} tokens (sobreposição {config.SOBREPOSICAO_CHUNK})",
            "Trechos por pergunta (top-k)": str(config.TOP_K),
            "Similaridade mínima": "desligada" if config.SIMILARIDADE_MINIMA <= 0
                                   else f"{config.SIMILARIDADE_MINIMA:.2f}",
            "Janela de contexto do LLM": f"{config.JANELA_CONTEXTO} tokens",
            "Reescrever perguntas de continuação": "sim" if config.REESCREVER_PERGUNTA else "não",
        },
        "pasta_documentos": str(config.PASTA_DOCUMENTOS),
    }
