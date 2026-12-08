# Assistente Fila Livre · RAG local

Sistema de perguntas e respostas sobre os documentos da empresa, rodando **100% no seu computador**.

- **LlamaIndex** orquestra o pipeline
- **bge-m3** (via Ollama) gera os embeddings
- **ChromaDB** guarda e busca os vetores
- **Ollama** roda o LLM que escreve as respostas (padrão `qwen2.5:7b`)
- **FastAPI** serve as páginas (login/cadastro, chat e painel do administrador)

## Perfis de acesso

| Perfil | Como entra | O que vê |
|---|---|---|
| **Administrador** | Usuário `admin`, senha `admin` (já vem criado no banco; existe só um) | Entra direto no **painel**. Gerencia documentos, usuários, perguntas sem resposta e configurações. Também pode abrir o **chat** pelo botão "Abrir o chat" e voltar pelo link "Painel do administrador" |
| **Funcionário** | Cria a conta na aba **Criar conta** da tela de login | Só o **chat**. Não vê nem envia documentos, vê apenas as fontes citadas nas respostas |

Qualquer conta criada pela tela de cadastro é sempre funcionário. O banco de dados tem uma regra que impede existir mais de um administrador.

> A senha `admin` serve para testes locais. Para trocar: `python scripts/trocar_senha_admin.py`

---

## 1. Requisitos

- **Python 3.11 ou 3.12**: https://www.python.org/downloads/ (no Windows, marque **"Add python.exe to PATH"**)
- **Ollama**: https://ollama.com/download
- Uns **8 GB de RAM** livres para o `qwen2.5:7b`. Em PC mais fraco, use `qwen2.5:3b` (troque `MODELO_LLM` no `.env`)
- Uns **6 GB de disco** para os modelos

## 2. Instalação (uma vez por computador)

Copie a pasta do projeto para o computador **sem** a pasta `.venv`. O venv não funciona em outra máquina (guarda caminhos e bibliotecas compiladas daquele sistema) e é recriado na instalação.

### Linux com Arch / CachyOS (placa NVIDIA)

**1. Ollama com suporte à GPU**
```bash
sudo pacman -Syu                  # atualize o sistema antes, para evitar erro 404 nos mirrors
sudo pacman -S ollama-cuda        # "ollama" sem -cuda roda só no processador
sudo systemctl enable --now ollama
ollama pull bge-m3
ollama pull qwen2.5:7b
```
Rode um comando por vez. Se o `ollama pull` disser que não conseguiu conectar, espere alguns segundos (o serviço ainda está subindo) e rode de novo.

**2. Projeto e venv** (o `uv` baixa um Python 3.12 só para o projeto, mesmo que o sistema use uma versão mais nova)
```bash
sudo pacman -S uv
cd fila-livre-rag
uv venv --python 3.12 .venv
source .venv/bin/activate.fish    # fish (padrão do CachyOS). Em bash/zsh: source .venv/bin/activate
uv pip install -r requirements.txt
cp .env.example .env
python scripts/verificar_ambiente.py
```

### Outros Linux / macOS

Instale o Ollama (https://ollama.com/download) e rode:
```bash
./instalar.sh
```

### Windows

1. Instale o Python e o Ollama (e abra o Ollama uma vez)
2. Dê dois cliques em **`instalar.bat`**

## 3. Primeira execução

**1. Baixe os documentos oficiais** (com o venv ativado, na pasta do projeto)
```bash
python scripts/baixar_documentos.py
```
Ele baixa para `data/documentos/` as Resoluções ANAC 400 (já com as mudanças da 813/2026), 280 e 515, os guias da ANAC e as Resoluções CNJ 295 e 131. Se algum falhar, o script mostra o link para baixar pelo navegador e a pasta onde salvar.

**2. Coloque à mão o que o script não baixa**
- `data/documentos/Companhias/`: contrato de transporte de cada companhia aérea (site oficial de cada uma)
- `data/documentos/Fila Livre/`: manuais e procedimentos internos

**3. Inicie o sistema**
```bash
./iniciar.sh            # Windows: iniciar.bat
```
O navegador abre em **http://localhost:8000**.

**4. Indexe os documentos:** entre como `admin` / `admin` e clique em **Sincronizar pasta**. Espere todos ficarem como **Indexado** (a Resolução 400 leva alguns minutos).

**5. Teste no chat** ("Abrir o chat"), conferindo se a fonte de cada resposta é o documento esperado:
- "Qual é o limite de peso da bagagem de mão?" → Resolução 400
- "Quem tem direito a assistência especial no aeroporto?" → Resolução 280
- "Uma criança de 10 anos pode viajar sozinha em voo nacional?" → Resolução CNJ 295

### Das próximas vezes

Só `./iniciar.sh`. Os documentos indexados ficam salvos em `data/chroma_db/`, não precisa sincronizar de novo.

## 4. Documentos da base de conhecimento

Os documentos do RAG ficam em **`data/documentos/`**. Cada subpasta vira uma coleção.

```
data/documentos/
├── Normas ANAC/          ← baixados pelo baixar_documentos.py
├── Menores/              ← baixados pelo baixar_documentos.py
├── Companhias/           ← você coloca
├── Fila Livre/           ← você coloca
└── arquivo_solto.pdf     ← solto na raiz = coleção "Geral"
```

Há dois jeitos de adicionar arquivos:
- **Pelo painel:** **Enviar documentos** → escolha os arquivos e a coleção → **Enviar e indexar**.
- **Pela pasta:** copie para `data/documentos/<coleção>/` e clique em **Sincronizar pasta** (ou rode `python scripts/indexar_pasta.py`).

Formatos aceitos: `.pdf`, `.txt` e `.md`. PDF escaneado (só imagem) precisa passar por OCR antes, pois não tem texto para ler. O painel avisa quando isso acontece.

### Quando uma norma mudar

```bash
python scripts/baixar_documentos.py --forcar
```
O `--forcar` baixa tudo de novo por cima dos arquivos antigos. Depois, no painel, clique em **Reindexar** na linha de cada documento que mudou. **Sincronizar pasta** só pega arquivos **novos**, não percebe que um arquivo existente foi atualizado.

Para trocar um documento por outra versão com outro nome, use **Substituir** na linha dele (em vez de enviar uma segunda cópia).

### Placa de vídeo com pouca memória (ex.: GTX 1660 Super, 6 GB)

Faça uma pergunta e rode `ollama ps`. Se a coluna PROCESSOR mostrar parte em CPU e as respostas estiverem lentas, coloque no `.env` `JANELA_CONTEXTO=4096` e, se precisar, `MODELO_LLM=qwen2.5:3b` (rode `ollama pull qwen2.5:3b` antes). Reinicie o sistema. Não precisa reindexar.

## 5. Estrutura do projeto

```
fila-livre-rag/
├── run.py                      ← inicia o sistema
├── requirements.txt            ← bibliotecas Python
├── .env.example                ← modelo das configurações (vira .env)
├── instalar.bat / instalar.sh  ← instalação automática
├── iniciar.bat / iniciar.sh    ← atalho para iniciar
├── app/
│   ├── main.py                 ← rotas: páginas, login/cadastro, API do chat e do admin
│   ├── rag.py                  ← pipeline RAG (LlamaIndex + bge-m3 + ChromaDB + Ollama)
│   ├── database.py             ← SQLite: usuários, conversas, documentos (cria o admin)
│   ├── seguranca.py            ← hash de senhas e validação do cadastro
│   ├── config.py               ← lê o .env
│   ├── templates/              ← páginas HTML (login, chat, admin)
│   └── static/                 ← CSS, JavaScript, ícones e fonte Inter
├── docs/
│   └── fluxo-rag.svg           ← diagrama do fluxo do RAG (usado neste README)
├── data/
│   ├── documentos/             ← COLOQUE OS PDFs AQUI
│   ├── chroma_db/              ← banco vetorial (criado sozinho)
│   └── app.db                  ← banco SQLite (criado sozinho)
└── scripts/
    ├── verificar_ambiente.py   ← confere Python, bibliotecas, Ollama e modelos
    ├── baixar_modelos.py       ← baixa os modelos do .env no Ollama
    ├── baixar_documentos.py    ← baixa as normas oficiais recomendadas
    ├── indexar_pasta.py        ← indexa pelo terminal os arquivos de data/documentos
    └── trocar_senha_admin.py   ← troca a senha do admin
```

## 6. Como o RAG funciona aqui

![Fluxo do RAG: fase de ingestão e fase de consulta](docs/fluxo-rag.svg)

As duas fases se encontram no ChromaDB: a ingestão grava os vetores ali e a consulta busca neles. Por isso a pergunta passa pelo mesmo bge-m3 que os documentos.

**Ingestão** (quando um documento é enviado ou sincronizado), em `app/rag.py`:

1. **Carregamento**: o `pypdf` extrai o texto de cada página (a página vira metadado para citar a fonte)
2. **Chunking**: o `SentenceSplitter` do LlamaIndex corta em pedaços de 512 tokens com 64 de sobreposição
3. **Embeddings**: o `bge-m3` no Ollama transforma cada pedaço em vetor
4. **Armazenamento**: os vetores vão para o ChromaDB (distância cosseno), com o id do documento para poder remover ou substituir depois

A indexação roda numa fila em segundo plano, então o painel continua funcionando enquanto PDFs grandes são processados.

**Consulta** (a cada pergunta):

1. Se a conversa já tem histórico, o LLM reescreve perguntas de continuação ("e para voos internacionais?") como pergunta completa
2. A pergunta vira vetor com o mesmo `bge-m3`
3. O ChromaDB devolve os **top-4** trechos mais parecidos
4. O prompt junta **instrução + contexto + pergunta** e vai para o LLM no Ollama
5. A resposta aparece em tempo real (streaming), com as **fontes** (arquivo e página) e os trechos usados
6. Se o assistente não encontra a informação, a pergunta vai para **Perguntas sem resposta** no painel

## 7. Configurações (`.env`)

| Variável | Padrão | Para que serve |
|---|---|---|
| `MODELO_LLM` | `qwen2.5:7b` | Modelo que escreve as respostas |
| `MODELO_EMBEDDING` | `bge-m3` | Modelo de embedding (trocou? use **Reindexar tudo**) |
| `TAMANHO_CHUNK` / `SOBREPOSICAO_CHUNK` | `512` / `64` | Tamanho dos pedaços (trocou? use **Reindexar tudo**) |
| `TOP_K` | `4` | Trechos buscados por pergunta |
| `SIMILARIDADE_MINIMA` | `0` (desligado) | Descarta trechos pouco parecidos (ex.: `0.45`) |
| `REESCREVER_PERGUNTA` | `1` | Melhora perguntas de continuação (uma chamada a mais ao LLM) |
| `HOST` | `127.0.0.1` | Use `0.0.0.0` para outros PCs da rede acessarem |
| `PORTA` | `8000` | Porta do site |

## 8. Problemas comuns

| Sintoma | O que fazer |
|---|---|
| "Não consegui me conectar ao Ollama" | Abra o aplicativo do Ollama (ou rode `ollama serve`) |
| "Um modelo não está instalado" | `python scripts/baixar_modelos.py` (ou `ollama pull bge-m3` e `ollama pull qwen2.5:7b`) |
| Documento com "Erro: Nenhum texto encontrado" | É PDF escaneado. Passe por OCR e envie de novo |
| Respostas muito lentas | Use um modelo menor (`MODELO_LLM=qwen2.5:3b`) ou `REESCREVER_PERGUNTA=0` |
| Porta 8000 ocupada | Mude `PORTA` no `.env` |
| Quer começar do zero | Feche o sistema e apague `data/app.db*`, `data/chroma_db/` e `data/.chave_sessao` |

## 9. Levando para outro computador

- **Só o sistema:** copie a pasta sem `.venv/` e sem `data/app.db*`, `data/chroma_db/`, `data/.chave_sessao`. Rode o instalador. O admin é criado de novo na primeira execução.
- **Com os documentos:** mantenha `data/documentos/` e clique em **Sincronizar pasta** depois de instalar.
- **Com tudo (usuários, conversas e vetores):** copie a pasta `data/` inteira.
