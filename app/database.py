"""Banco de dados SQLite (arquivo data/app.db).

Guarda usuários, conversas, mensagens, a lista de documentos da base de
conhecimento e as perguntas que ficaram sem resposta. Os vetores dos
documentos ficam no ChromaDB (data/chroma_db), não aqui.
"""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from . import config
from .seguranca import gerar_hash_senha

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT NOT NULL,
    usuario     TEXT NOT NULL UNIQUE COLLATE NOCASE,
    senha_hash  TEXT NOT NULL,
    papel       TEXT NOT NULL CHECK (papel IN ('admin', 'funcionario')),
    ativo       INTEGER NOT NULL DEFAULT 1,
    criado_em   TEXT NOT NULL
);

-- Regra garantida pelo próprio banco: no máximo UM administrador.
CREATE UNIQUE INDEX IF NOT EXISTS idx_admin_unico ON usuarios (papel) WHERE papel = 'admin';

CREATE TABLE IF NOT EXISTS documentos (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    nome_arquivo  TEXT NOT NULL,
    caminho       TEXT NOT NULL UNIQUE,   -- relativo a data/documentos
    colecao       TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'na_fila'
                  CHECK (status IN ('na_fila', 'indexando', 'indexado', 'erro')),
    erro          TEXT,
    paginas       INTEGER,
    trechos       INTEGER,
    enviado_por   INTEGER REFERENCES usuarios (id) ON DELETE SET NULL,
    atualizado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversas (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id    INTEGER NOT NULL REFERENCES usuarios (id) ON DELETE CASCADE,
    titulo        TEXT NOT NULL,
    criada_em     TEXT NOT NULL,
    atualizada_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mensagens (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    conversa_id  INTEGER NOT NULL REFERENCES conversas (id) ON DELETE CASCADE,
    papel        TEXT NOT NULL CHECK (papel IN ('usuario', 'assistente')),
    conteudo     TEXT NOT NULL,
    fontes       TEXT,                    -- lista de fontes em JSON
    sem_resposta INTEGER NOT NULL DEFAULT 0,
    feedback     INTEGER,                 -- 1 = ajudou, -1 = não ajudou
    criada_em    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS perguntas_sem_resposta (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    pergunta    TEXT NOT NULL,
    usuario_id  INTEGER REFERENCES usuarios (id) ON DELETE SET NULL,
    resolvida   INTEGER NOT NULL DEFAULT 0,
    criada_em   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_conversas_usuario ON conversas (usuario_id, atualizada_em);
CREATE INDEX IF NOT EXISTS idx_mensagens_conversa ON mensagens (conversa_id, id);
"""


class UsuarioJaExiste(Exception):
    pass


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def conectar():
    conexao = sqlite3.connect(config.ARQUIVO_BANCO, timeout=30)
    conexao.row_factory = sqlite3.Row
    conexao.execute("PRAGMA foreign_keys = ON")
    try:
        yield conexao
        conexao.commit()
    finally:
        conexao.close()


def _dict(linha):
    return dict(linha) if linha is not None else None


def inicializar() -> None:
    """Cria as pastas, as tabelas e o administrador (somente se ainda não existir)."""
    config.PASTA_DADOS.mkdir(parents=True, exist_ok=True)
    config.PASTA_DOCUMENTOS.mkdir(parents=True, exist_ok=True)
    with conectar() as c:
        c.execute("PRAGMA journal_mode = WAL")
        c.executescript(ESQUEMA)
        existe_admin = c.execute("SELECT 1 FROM usuarios WHERE papel = 'admin'").fetchone()
        if not existe_admin:
            c.execute(
                "INSERT INTO usuarios (nome, usuario, senha_hash, papel, criado_em) "
                "VALUES (?, ?, ?, 'admin', ?)",
                ("Administrador", config.USUARIO_ADMIN,
                 gerar_hash_senha(config.SENHA_ADMIN_INICIAL), agora()),
            )


# --- Usuários --------------------------------------------------------------------

def buscar_usuario(usuario_id: int):
    with conectar() as c:
        return _dict(c.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone())


def buscar_usuario_por_login(usuario: str):
    with conectar() as c:
        return _dict(c.execute("SELECT * FROM usuarios WHERE usuario = ?", (usuario,)).fetchone())


def criar_funcionario(nome: str, usuario: str, senha: str) -> int:
    """Todo cadastro feito pela tela de login vira funcionário. Nunca cria admin."""
    try:
        with conectar() as c:
            cursor = c.execute(
                "INSERT INTO usuarios (nome, usuario, senha_hash, papel, criado_em) "
                "VALUES (?, ?, ?, 'funcionario', ?)",
                (nome, usuario, gerar_hash_senha(senha), agora()),
            )
            return cursor.lastrowid
    except sqlite3.IntegrityError as erro:
        raise UsuarioJaExiste(usuario) from erro


def listar_usuarios():
    with conectar() as c:
        linhas = c.execute(
            """
            SELECT u.id, u.nome, u.usuario, u.papel, u.ativo, u.criado_em,
                   COUNT(DISTINCT cv.id) AS conversas,
                   COUNT(m.id) AS perguntas
              FROM usuarios u
              LEFT JOIN conversas cv ON cv.usuario_id = u.id
              LEFT JOIN mensagens m ON m.conversa_id = cv.id AND m.papel = 'usuario'
             GROUP BY u.id
             ORDER BY (u.papel = 'admin') DESC, u.nome COLLATE NOCASE
            """
        ).fetchall()
        return [dict(linha) for linha in linhas]


def definir_ativo(usuario_id: int, ativo: bool) -> bool:
    """Ativa ou desativa um funcionário. O administrador não pode ser desativado."""
    with conectar() as c:
        cursor = c.execute(
            "UPDATE usuarios SET ativo = ? WHERE id = ? AND papel = 'funcionario'",
            (1 if ativo else 0, usuario_id),
        )
        return cursor.rowcount > 0


def trocar_senha(usuario: str, nova_senha: str) -> bool:
    with conectar() as c:
        cursor = c.execute(
            "UPDATE usuarios SET senha_hash = ? WHERE usuario = ?",
            (gerar_hash_senha(nova_senha), usuario),
        )
        return cursor.rowcount > 0


# --- Conversas e mensagens ---------------------------------------------------------

def listar_conversas(usuario_id: int):
    with conectar() as c:
        linhas = c.execute(
            "SELECT id, titulo, criada_em, atualizada_em FROM conversas "
            "WHERE usuario_id = ? ORDER BY atualizada_em DESC, id DESC LIMIT 200",
            (usuario_id,),
        ).fetchall()
        return [dict(linha) for linha in linhas]


def buscar_conversa(conversa_id: int, usuario_id: int):
    with conectar() as c:
        return _dict(c.execute(
            "SELECT id, titulo, criada_em, atualizada_em FROM conversas "
            "WHERE id = ? AND usuario_id = ?",
            (conversa_id, usuario_id),
        ).fetchone())


def criar_conversa(usuario_id: int, titulo: str) -> int:
    momento = agora()
    with conectar() as c:
        cursor = c.execute(
            "INSERT INTO conversas (usuario_id, titulo, criada_em, atualizada_em) VALUES (?, ?, ?, ?)",
            (usuario_id, titulo, momento, momento),
        )
        return cursor.lastrowid


def tocar_conversa(conversa_id: int) -> None:
    with conectar() as c:
        c.execute("UPDATE conversas SET atualizada_em = ? WHERE id = ?", (agora(), conversa_id))


def excluir_conversa(conversa_id: int, usuario_id: int) -> bool:
    with conectar() as c:
        cursor = c.execute(
            "DELETE FROM conversas WHERE id = ? AND usuario_id = ?", (conversa_id, usuario_id)
        )
        return cursor.rowcount > 0


def _mensagem(linha):
    mensagem = dict(linha)
    mensagem["fontes"] = json.loads(mensagem["fontes"]) if mensagem["fontes"] else []
    mensagem["sem_resposta"] = bool(mensagem["sem_resposta"])
    return mensagem


def listar_mensagens(conversa_id: int):
    with conectar() as c:
        linhas = c.execute(
            "SELECT * FROM mensagens WHERE conversa_id = ? ORDER BY id", (conversa_id,)
        ).fetchall()
        return [_mensagem(linha) for linha in linhas]


def historico_recente(conversa_id: int, limite: int):
    """Últimas mensagens da conversa (mais antigas primeiro), usadas como memória do chat."""
    if limite <= 0:
        return []
    with conectar() as c:
        linhas = c.execute(
            "SELECT papel, conteudo FROM mensagens WHERE conversa_id = ? ORDER BY id DESC LIMIT ?",
            (conversa_id, limite),
        ).fetchall()
        return [dict(linha) for linha in reversed(linhas)]


def salvar_mensagem(conversa_id: int, papel: str, conteudo: str,
                    fontes=None, sem_resposta: bool = False) -> int:
    with conectar() as c:
        cursor = c.execute(
            "INSERT INTO mensagens (conversa_id, papel, conteudo, fontes, sem_resposta, criada_em) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (conversa_id, papel, conteudo,
             json.dumps(fontes, ensure_ascii=False) if fontes else None,
             1 if sem_resposta else 0, agora()),
        )
        return cursor.lastrowid


def definir_feedback(mensagem_id: int, usuario_id: int, valor) -> bool:
    with conectar() as c:
        cursor = c.execute(
            """
            UPDATE mensagens SET feedback = ?
             WHERE id = ? AND papel = 'assistente'
               AND conversa_id IN (SELECT id FROM conversas WHERE usuario_id = ?)
            """,
            (valor, mensagem_id, usuario_id),
        )
        return cursor.rowcount > 0


# --- Documentos da base de conhecimento --------------------------------------------

def listar_documentos():
    with conectar() as c:
        linhas = c.execute(
            """
            SELECT d.*, u.nome AS enviado_por_nome
              FROM documentos d
              LEFT JOIN usuarios u ON u.id = d.enviado_por
             ORDER BY d.atualizado_em DESC, d.id DESC
            """
        ).fetchall()
        return [dict(linha) for linha in linhas]


def buscar_documento(documento_id: int):
    with conectar() as c:
        return _dict(c.execute("SELECT * FROM documentos WHERE id = ?", (documento_id,)).fetchone())


def buscar_documento_por_caminho(caminho: str):
    with conectar() as c:
        return _dict(c.execute("SELECT * FROM documentos WHERE caminho = ?", (caminho,)).fetchone())


def criar_documento(nome_arquivo: str, caminho: str, colecao: str, enviado_por) -> int:
    with conectar() as c:
        cursor = c.execute(
            "INSERT INTO documentos (nome_arquivo, caminho, colecao, status, enviado_por, atualizado_em) "
            "VALUES (?, ?, ?, 'na_fila', ?, ?)",
            (nome_arquivo, caminho, colecao, enviado_por, agora()),
        )
        return cursor.lastrowid


CAMPOS_DOCUMENTO = {"nome_arquivo", "caminho", "colecao", "status", "erro",
                    "paginas", "trechos", "enviado_por"}


def atualizar_documento(documento_id: int, **campos) -> None:
    campos = {k: v for k, v in campos.items() if k in CAMPOS_DOCUMENTO}
    campos["atualizado_em"] = agora()
    trechos_sql = ", ".join(f"{nome} = ?" for nome in campos)
    with conectar() as c:
        c.execute(f"UPDATE documentos SET {trechos_sql} WHERE id = ?",
                  (*campos.values(), documento_id))


def excluir_documento(documento_id: int) -> None:
    with conectar() as c:
        c.execute("DELETE FROM documentos WHERE id = ?", (documento_id,))


def documentos_pendentes():
    with conectar() as c:
        linhas = c.execute(
            "SELECT id FROM documentos WHERE status IN ('na_fila', 'indexando') ORDER BY id"
        ).fetchall()
        return [linha["id"] for linha in linhas]


def existe_indexacao_em_andamento() -> bool:
    with conectar() as c:
        return c.execute(
            "SELECT 1 FROM documentos WHERE status IN ('na_fila', 'indexando') LIMIT 1"
        ).fetchone() is not None


def ultima_atualizacao_base():
    with conectar() as c:
        linha = c.execute(
            "SELECT MAX(atualizado_em) AS ultima FROM documentos WHERE status = 'indexado'"
        ).fetchone()
        return linha["ultima"] if linha else None


def listar_colecoes():
    with conectar() as c:
        linhas = c.execute(
            "SELECT DISTINCT colecao FROM documentos ORDER BY colecao COLLATE NOCASE"
        ).fetchall()
        return [linha["colecao"] for linha in linhas]


# --- Perguntas sem resposta ----------------------------------------------------------

def registrar_sem_resposta(pergunta: str, usuario_id: int) -> None:
    with conectar() as c:
        c.execute(
            "INSERT INTO perguntas_sem_resposta (pergunta, usuario_id, criada_em) VALUES (?, ?, ?)",
            (pergunta, usuario_id, agora()),
        )


def listar_sem_resposta():
    with conectar() as c:
        linhas = c.execute(
            """
            SELECT p.id, p.pergunta, p.criada_em, u.nome AS usuario_nome
              FROM perguntas_sem_resposta p
              LEFT JOIN usuarios u ON u.id = p.usuario_id
             WHERE p.resolvida = 0
             ORDER BY p.id DESC
            """
        ).fetchall()
        return [dict(linha) for linha in linhas]


def contar_sem_resposta() -> int:
    with conectar() as c:
        return c.execute(
            "SELECT COUNT(*) FROM perguntas_sem_resposta WHERE resolvida = 0"
        ).fetchone()[0]


def resolver_sem_resposta(pergunta_id: int) -> bool:
    with conectar() as c:
        cursor = c.execute(
            "UPDATE perguntas_sem_resposta SET resolvida = 1 WHERE id = ?", (pergunta_id,)
        )
        return cursor.rowcount > 0
