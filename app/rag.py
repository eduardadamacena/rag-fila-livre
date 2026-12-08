"""Pipeline RAG do sistema.

Ingestão:  arquivo → texto por página → chunks (SentenceSplitter) → embeddings (bge-m3) → ChromaDB
Consulta:  pergunta → embedding → busca top-k no ChromaDB → prompt (instrução + contexto + pergunta)
           → LLM no Ollama → resposta em streaming + fontes

O LlamaIndex orquestra as duas fases. A indexação roda numa fila em segundo plano
(uma por vez), para o painel continuar respondendo enquanto PDFs grandes são processados.
"""
import logging
import math
import re
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import chromadb
import httpx
from chromadb.config import Settings as ConfiguracaoChroma
from llama_index.core import Document, Settings, VectorStoreIndex
from llama_index.core.llms import ChatMessage, MessageRole
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.schema import MetadataMode
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.llms.ollama import Ollama
from llama_index.vector_stores.chroma import ChromaVectorStore
from pypdf import PdfReader

from . import config
from . import database as db

try:
    from ollama import ResponseError as ErroOllama
except ImportError:  # pragma: no cover
    ErroOllama = None

log = logging.getLogger("fila_livre.rag")

_trava = threading.RLock()
_fila = ThreadPoolExecutor(max_workers=1, thread_name_prefix="indexacao")
_cliente_chroma = None
_colecao = None
_index = None


class ErroIndexacao(Exception):
    """Erro esperado na indexação, com mensagem pronta para mostrar no painel."""


# ---------------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------------

PROMPT_SISTEMA = f"""Você é o assistente interno da empresa {config.NOME_SISTEMA}. Você responde dúvidas dos funcionários usando os documentos oficiais da empresa.

Regras:
1. Use somente as informações do CONTEXTO enviado junto com a pergunta. Não use conhecimento próprio e não invente nada.
2. Se o contexto não tiver a informação pedida, responda exatamente: "{config.RESPOSTA_NAO_ENCONTRADA}"
3. Responda em português do Brasil, de forma clara, direta e educada.
4. Ao usar uma informação, indique o número do trecho entre colchetes, por exemplo [1] ou [2].
5. Se a mensagem for só um cumprimento ou agradecimento, responda de forma breve e cordial."""

PROMPT_USUARIO = """CONTEXTO (trechos dos documentos da empresa):
{contexto}

PERGUNTA: {pergunta}"""

PROMPT_REESCRITA = """Abaixo está uma conversa e a nova pergunta do usuário. Reescreva a nova pergunta para que ela possa ser entendida sozinha, sem a conversa. Não responda a pergunta. Se ela já fizer sentido sozinha, repita-a sem mudanças. Escreva apenas a pergunta reescrita, em uma linha.

Conversa:
{historico}

Nova pergunta: {pergunta}

Pergunta reescrita:"""


# ---------------------------------------------------------------------------------
# Modelos e banco vetorial
# ---------------------------------------------------------------------------------

def configurar_modelos() -> None:
    """Define o modelo de embedding e o LLM (ambos servidos pelo Ollama)."""
    Settings.embed_model = OllamaEmbedding(
        model_name=config.MODELO_EMBEDDING,
        base_url=config.OLLAMA_URL,
        keep_alive="30m",
    )
    Settings.llm = Ollama(
        model=config.MODELO_LLM,
        base_url=config.OLLAMA_URL,
        temperature=config.TEMPERATURA,
        context_window=config.JANELA_CONTEXTO,
        request_timeout=config.TEMPO_LIMITE_LLM,
        keep_alive="30m",
    )


def _divisor() -> SentenceSplitter:
    return SentenceSplitter(chunk_size=config.TAMANHO_CHUNK, chunk_overlap=config.SOBREPOSICAO_CHUNK)


def _obter_colecao():
    global _cliente_chroma, _colecao
    with _trava:
        if _colecao is None:
            config.PASTA_CHROMA.mkdir(parents=True, exist_ok=True)
            _cliente_chroma = chromadb.PersistentClient(
                path=str(config.PASTA_CHROMA),
                settings=ConfiguracaoChroma(anonymized_telemetry=False),
            )
            _colecao = _cliente_chroma.get_or_create_collection(
                config.NOME_COLECAO_CHROMA, metadata={"hnsw:space": "cosine"}
            )
        return _colecao


def _obter_index() -> VectorStoreIndex:
    global _index
    with _trava:
        if _index is None:
            armazenamento = ChromaVectorStore(chroma_collection=_obter_colecao())
            _index = VectorStoreIndex.from_vector_store(armazenamento)
        return _index


def total_trechos() -> int:
    return _obter_colecao().count()


def remover_vetores(documento_id: int) -> None:
    """Apaga do ChromaDB todos os trechos de um documento."""
    with _trava:
        _obter_colecao().delete(where={"documento_id": documento_id})


# ---------------------------------------------------------------------------------
# Ingestão
# ---------------------------------------------------------------------------------

def _limpar_texto(texto: str) -> str:
    texto = texto.replace("\x00", " ")
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


def carregar_arquivo(caminho: Path):
    """Lê o arquivo e devolve (lista de Documents do LlamaIndex, total de páginas)."""
    extensao = caminho.suffix.lower()
    if extensao == ".pdf":
        try:
            leitor = PdfReader(str(caminho))
            if leitor.is_encrypted:
                leitor.decrypt("")
            paginas = leitor.pages
            documentos = []
            for numero, pagina in enumerate(paginas, start=1):
                texto = _limpar_texto(pagina.extract_text() or "")
                if texto:
                    documentos.append(Document(text=texto, metadata={"pagina": numero}))
            return documentos, len(paginas)
        except Exception as erro:
            raise ErroIndexacao(f"Não foi possível ler o PDF ({erro}).") from erro
    texto = _limpar_texto(caminho.read_text(encoding="utf-8", errors="replace"))
    return ([Document(text=texto, metadata={})] if texto else []), 1


def _indexar(documento_id: int) -> None:
    documento = db.buscar_documento(documento_id)
    if documento is None:
        return
    db.atualizar_documento(documento_id, status="indexando", erro=None)
    try:
        caminho = config.PASTA_DOCUMENTOS / documento["caminho"]
        if not caminho.is_file():
            raise ErroIndexacao("Arquivo não encontrado na pasta data/documentos.")

        # 1. Carregamento
        documentos, paginas = carregar_arquivo(caminho)
        if not documentos:
            raise ErroIndexacao(
                "Nenhum texto encontrado. Provavelmente é um PDF escaneado (imagem) "
                "e precisa passar por OCR antes de ser enviado."
            )
        for item in documentos:
            item.metadata.update({
                "documento_id": documento_id,
                "arquivo": documento["nome_arquivo"],
                "colecao": documento["colecao"],
            })
            # Metadados ficam guardados, mas não entram no texto do embedding nem do prompt
            item.excluded_embed_metadata_keys = list(item.metadata.keys())
            item.excluded_llm_metadata_keys = list(item.metadata.keys())

        # 2. Chunking
        trechos = _divisor().get_nodes_from_documents(documentos)

        # 3. Embeddings (bge-m3 no Ollama)
        textos = [t.get_content(metadata_mode=MetadataMode.EMBED) for t in trechos]
        vetores = Settings.embed_model.get_text_embedding_batch(textos)
        for trecho, vetor in zip(trechos, vetores):
            trecho.embedding = vetor

        # 4. Armazenamento no ChromaDB (troca a versão antiga, se houver)
        with _trava:
            remover_vetores(documento_id)
            _obter_index().insert_nodes(trechos)

        if db.buscar_documento(documento_id) is None:  # removido durante a indexação
            remover_vetores(documento_id)
            return
        db.atualizar_documento(documento_id, status="indexado", erro=None,
                               paginas=paginas, trechos=len(trechos))
        log.info("Indexado: %s (%d trechos)", documento["nome_arquivo"], len(trechos))
    except ErroIndexacao as erro:
        remover_vetores(documento_id)
        db.atualizar_documento(documento_id, status="erro", erro=str(erro), trechos=0)
    except Exception as erro:
        if erro_de_conexao(erro):
            log.warning("Falha ao indexar %s: Ollama fora do ar", documento["nome_arquivo"])
        else:
            log.exception("Falha ao indexar %s", documento["nome_arquivo"])
        remover_vetores(documento_id)
        db.atualizar_documento(documento_id, status="erro",
                               erro=mensagem_erro_amigavel(erro), trechos=0)


def enfileirar(documento_id: int) -> None:
    db.atualizar_documento(documento_id, status="na_fila", erro=None)
    _fila.submit(_indexar, documento_id)


def retomar_pendentes() -> None:
    """Na inicialização, volta para a fila o que estava pendente quando o sistema fechou."""
    for documento_id in db.documentos_pendentes():
        enfileirar(documento_id)


def _arquivo_ignorado(relativo: Path) -> bool:
    return any(parte.startswith((".", "_")) for parte in relativo.parts)


def sincronizar_pasta(usuario_id) -> dict:
    """Indexa arquivos colocados direto em data/documentos e tira da base os que sumiram.

    Cada subpasta de data/documentos vira uma coleção. Arquivos e pastas que começam
    com "_" ou "." são ignorados (por exemplo, o _LEIA-ME.txt).
    """
    raiz = config.PASTA_DOCUMENTOS
    raiz.mkdir(parents=True, exist_ok=True)
    encontrados, novos = set(), 0
    for arquivo in sorted(raiz.rglob("*")):
        if not arquivo.is_file() or arquivo.suffix.lower() not in config.EXTENSOES_ACEITAS:
            continue
        relativo = arquivo.relative_to(raiz)
        if _arquivo_ignorado(relativo):
            continue
        caminho = relativo.as_posix()
        encontrados.add(caminho)
        if db.buscar_documento_por_caminho(caminho) is None:
            colecao = relativo.parts[0] if len(relativo.parts) > 1 else config.COLECAO_PADRAO
            documento_id = db.criar_documento(arquivo.name, caminho, colecao, usuario_id)
            enfileirar(documento_id)
            novos += 1

    ausentes = 0
    for documento in db.listar_documentos():
        if documento["caminho"] in encontrados or documento["status"] in ("na_fila", "indexando"):
            continue
        if documento["status"] == "erro" and "não está mais na pasta" in (documento["erro"] or ""):
            continue
        remover_vetores(documento["id"])
        db.atualizar_documento(documento["id"], status="erro", trechos=0,
                               erro="O arquivo não está mais na pasta data/documentos.")
        ausentes += 1
    return {"novos": novos, "ausentes": ausentes}


def reindexar_tudo() -> int:
    """Recria o banco vetorial do zero e indexa todos os documentos de novo.

    Necessário quando o modelo de embedding ou o tamanho dos chunks muda no .env.
    """
    global _colecao, _index
    with _trava:
        _obter_colecao()
        _cliente_chroma.delete_collection(config.NOME_COLECAO_CHROMA)
        _colecao = None
        _index = None
        _obter_colecao()
    documentos = db.listar_documentos()
    for documento in documentos:
        enfileirar(documento["id"])
    return len(documentos)


# ---------------------------------------------------------------------------------
# Consulta
# ---------------------------------------------------------------------------------

def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.lower()


def _similaridade(pontuacao) -> float:
    """O Chroma devolve exp(-distância). Com distância cosseno, isso vira similaridade cosseno."""
    if not pontuacao or pontuacao <= 0:
        return 0.0
    return max(0.0, min(1.0, 1.0 + math.log(pontuacao)))


def _para_mensagens(historico):
    papeis = {"usuario": MessageRole.USER, "assistente": MessageRole.ASSISTANT}
    return [ChatMessage(role=papeis[m["papel"]], content=m["conteudo"]) for m in historico]


def _reescrever_pergunta(pergunta: str, historico) -> str:
    """Transforma perguntas de continuação ("e para voos internacionais?") em perguntas completas."""
    if not historico or not config.REESCREVER_PERGUNTA:
        return pergunta
    conversa = "\n".join(
        f"{'Usuário' if m['papel'] == 'usuario' else 'Assistente'}: {m['conteudo'][:600]}"
        for m in historico[-4:]
    )
    texto = Settings.llm.complete(
        PROMPT_REESCRITA.format(historico=conversa, pergunta=pergunta)
    ).text.strip()
    linha = texto.splitlines()[0].strip().strip('"“”\'').strip() if texto else ""
    if not linha or len(linha) > 400:
        return pergunta
    return linha


def responder(pergunta: str, historico):
    """Gera os eventos da resposta: etapas, pedaços de texto (tokens) e o evento final."""
    if total_trechos() == 0:
        yield {
            "tipo": "fim",
            "resposta": "A base de conhecimento ainda está vazia. Peça ao administrador para "
                        "adicionar os documentos da empresa.",
            "fontes": [], "sem_resposta": True, "base_vazia": True,
        }
        return

    # Recuperação
    yield {"tipo": "etapa", "texto": "Buscando nos documentos…"}
    consulta = _reescrever_pergunta(pergunta, historico)
    nos = _obter_index().as_retriever(similarity_top_k=config.TOP_K).retrieve(consulta)

    fontes = []
    for no in nos:
        similaridade = _similaridade(no.score)
        if similaridade < config.SIMILARIDADE_MINIMA:
            continue
        meta = no.node.metadata
        fontes.append({
            "numero": len(fontes) + 1,
            "arquivo": meta.get("arquivo", "documento"),
            "pagina": meta.get("pagina"),
            "colecao": meta.get("colecao", ""),
            "similaridade": round(similaridade, 3),
            "texto": no.node.get_content(metadata_mode=MetadataMode.NONE),
        })

    if not fontes:
        yield {"tipo": "fim", "resposta": config.RESPOSTA_NAO_ENCONTRADA,
               "fontes": [], "sem_resposta": True}
        return

    # Geração: instrução + contexto + pergunta
    yield {"tipo": "etapa", "texto": "Gerando resposta…"}
    contexto = "\n\n".join(
        f"[{f['numero']}] (fonte: {f['arquivo']}"
        f"{', página ' + str(f['pagina']) if f['pagina'] else ''})\n{f['texto']}"
        for f in fontes
    )
    mensagens = [
        ChatMessage(role=MessageRole.SYSTEM, content=PROMPT_SISTEMA),
        *_para_mensagens(historico),
        ChatMessage(role=MessageRole.USER,
                    content=PROMPT_USUARIO.format(contexto=contexto, pergunta=pergunta)),
    ]

    resposta = ""
    for parte in Settings.llm.stream_chat(mensagens):
        pedaco = parte.delta or ""
        if pedaco:
            resposta += pedaco
            yield {"tipo": "token", "texto": pedaco}

    resposta = resposta.strip() or config.RESPOSTA_NAO_ENCONTRADA
    sem_resposta = "nao encontrei" in _normalizar(resposta[:120])

    citados = {int(n) for n in re.findall(r"\[(\d{1,2})\]", resposta)}
    for fonte in fontes:
        fonte["citada"] = fonte["numero"] in citados
        fonte["texto"] = fonte["texto"][:700]

    yield {"tipo": "fim", "resposta": resposta,
           "fontes": [] if sem_resposta else fontes, "sem_resposta": sem_resposta}


# ---------------------------------------------------------------------------------
# Diagnóstico
# ---------------------------------------------------------------------------------

def erro_de_conexao(erro: Exception) -> bool:
    return isinstance(erro, (ConnectionError, httpx.ConnectError)) or "failed to connect" in str(erro).lower()


def mensagem_erro_amigavel(erro: Exception) -> str:
    texto = str(erro)
    minusculo = texto.lower()
    if erro_de_conexao(erro):
        return (f"Não consegui me conectar ao Ollama em {config.OLLAMA_URL}. "
                "Verifique se o Ollama está instalado e aberto.")
    if ErroOllama is not None and isinstance(erro, ErroOllama) and erro.status_code == 404:
        return (f"Um modelo não está instalado no Ollama ({erro.error}). Rode no terminal: "
                f"ollama pull {config.MODELO_LLM} e ollama pull {config.MODELO_EMBEDDING}")
    if isinstance(erro, httpx.TimeoutException) or "timed out" in minusculo:
        return ("O Ollama demorou demais para responder. Tente de novo ou use um modelo menor "
                "(MODELO_LLM no arquivo .env).")
    return f"Erro inesperado: {texto}"


def _modelo_instalado(modelo: str, instalados) -> bool:
    alvo = modelo if ":" in modelo else f"{modelo}:latest"
    return modelo in instalados or alvo in instalados


def status_ollama() -> dict:
    modelos = [
        {"papel": "LLM (geração)", "nome": config.MODELO_LLM},
        {"papel": "Embedding", "nome": config.MODELO_EMBEDDING},
    ]
    try:
        resposta = httpx.get(f"{config.OLLAMA_URL}/api/tags", timeout=3)
        resposta.raise_for_status()
        instalados = {m.get("name", "") for m in resposta.json().get("models", [])}
        online = True
    except Exception:
        instalados, online = set(), False
    for modelo in modelos:
        modelo["instalado"] = online and _modelo_instalado(modelo["nome"], instalados)
    return {"online": online, "url": config.OLLAMA_URL, "modelos": modelos}


def encerrar() -> None:
    _fila.shutdown(wait=False, cancel_futures=True)
