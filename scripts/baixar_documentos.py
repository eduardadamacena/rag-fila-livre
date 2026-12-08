"""Baixa os documentos oficiais recomendados para a base de conhecimento.

Uso (com o venv ativado, na pasta do projeto):
    python scripts/baixar_documentos.py            # baixa o que ainda não existe
    python scripts/baixar_documentos.py --forcar   # baixa tudo de novo (normas atualizadas)

Os arquivos vão para data/documentos/<coleção>/. Depois clique em
"Sincronizar pasta" no painel do administrador (ou rode scripts/indexar_pasta.py).

Páginas de legislação (HTML) são salvas como .md com o texto já limpo.
PDFs são salvos como estão.
"""
import re
import sys
from datetime import date
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

from app import config  # noqa: E402

ANAC = "https://www.anac.gov.br/assuntos/legislacao/legislacao-1/resolucoes"
PUBLICACOES = "https://www.gov.br/anac/pt-br/centrais-de-conteudo/publicacoes/publicacoes-arquivos"

DOCUMENTOS = [
    {
        "colecao": "Normas ANAC",
        "arquivo": "Resolucao_ANAC_400_2016_condicoes_gerais_transporte_aereo.md",
        "titulo": "Resolução ANAC nº 400/2016 · Condições Gerais de Transporte Aéreo (texto compilado, inclui as alterações da Resolução nº 813/2026)",
        "url": f"{ANAC}/resolucoes-2016/resolucao-no-400-13-12-2016",
    },
    {
        "colecao": "Normas ANAC",
        "arquivo": "Resolucao_ANAC_280_2013_assistencia_especial_PNAE.md",
        "titulo": "Resolução ANAC nº 280/2013 · Passageiros com necessidade de assistência especial (texto compilado)",
        "url": f"{ANAC}/resolucoes-2013/resolucao-no-280-de-11-07-2013",
    },
    {
        "colecao": "Normas ANAC",
        "arquivo": "Resolucao_ANAC_515_2019_inspecao_de_seguranca.md",
        "titulo": "Resolução ANAC nº 515/2019 · Inspeção de segurança, líquidos e itens proibidos",
        "url": f"{ANAC}/2019/resolucao-no-515-08-05-2019",
    },
    {
        "colecao": "Normas ANAC",
        "arquivo": "Guia_ANAC_direitos_e_acessibilidade_do_passageiro.pdf",
        "titulo": "Guia de Direitos e Acessibilidade do Passageiro nos Aeroportos (ANAC)",
        "url": f"{PUBLICACOES}/guia_de_direitos_do_passageiro.pdf",
    },
    {
        "colecao": "Normas ANAC",
        "arquivo": "Dicas_ANAC_acessibilidade.pdf",
        "titulo": "Dicas ANAC · Acessibilidade",
        "url": f"{PUBLICACOES}/dicas_anac_acessibilidade_web.pdf",
    },
    {
        "colecao": "Menores",
        "arquivo": "Resolucao_CNJ_295_2019_viagem_nacional_menores.md",
        "titulo": "Resolução CNJ nº 295/2019 · Autorização de viagem nacional para crianças e adolescentes",
        "url": "https://atos.cnj.jus.br/atos/detalhar/3015",
    },
    {
        "colecao": "Menores",
        "arquivo": "Resolucao_CNJ_131_2011_viagem_internacional_menores.md",
        "titulo": "Resolução CNJ nº 131/2011 · Autorização de viagem ao exterior para crianças e adolescentes",
        "url": "https://atos.cnj.jus.br/atos/detalhar/116",
    },
]

# Onde fica o texto principal nas páginas da ANAC (Plone) e do CNJ.
IDS_CONTEUDO = ("parent-fieldname-text", "content-core", "conteudo", "content", "main")
IGNORAR = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form",
           "button", "svg", "select", "iframe"}
BLOCOS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
          "table", "section", "article", "blockquote", "dd", "dt"}
VAZIOS = {"br", "img", "hr", "input", "meta", "link", "area", "base", "col", "source", "wbr"}


class ExtratorTexto(HTMLParser):
    """Extrai o texto de dentro do elemento com o id escolhido (ou do <body> inteiro)."""

    def __init__(self, id_alvo=None):
        super().__init__(convert_charrefs=True)
        self.id_alvo = id_alvo
        self.dentro = id_alvo is None
        self.profundidade = 0
        self.ignorando = 0
        self.partes = []

    def handle_starttag(self, tag, attrs):
        if tag in VAZIOS:
            if self.dentro and not self.ignorando and tag == "br":
                self.partes.append("\n")
            return
        if not self.dentro:
            if dict(attrs).get("id") == self.id_alvo:
                self.dentro, self.profundidade = True, 1
            return
        self.profundidade += 1
        if tag in IGNORAR:
            self.ignorando += 1
        elif not self.ignorando:
            if tag in BLOCOS:
                self.partes.append("\n")
            if tag in ("h1", "h2", "h3", "h4"):
                self.partes.append("## ")
            if tag == "li":
                self.partes.append("- ")
            if tag in ("td", "th"):
                self.partes.append(" | ")

    def handle_endtag(self, tag):
        if tag in VAZIOS or not self.dentro:
            return
        if tag in IGNORAR and self.ignorando:
            self.ignorando -= 1
        elif tag in BLOCOS and not self.ignorando:
            self.partes.append("\n")
        self.profundidade -= 1
        if self.id_alvo is not None and self.profundidade <= 0:
            self.dentro = False

    def handle_data(self, data):
        if self.dentro and not self.ignorando:
            self.partes.append(data)

    def texto(self):
        bruto = unescape("".join(self.partes)).replace("\xa0", " ")
        linhas = [re.sub(r"[ \t]+", " ", linha).strip() for linha in bruto.splitlines()]
        texto = "\n".join(linhas)
        return re.sub(r"\n{3,}", "\n\n", texto).strip()


def html_para_texto(html: str) -> str:
    for id_alvo in IDS_CONTEUDO:
        if re.search(rf'id=["\']{id_alvo}["\']', html):
            extrator = ExtratorTexto(id_alvo)
            extrator.feed(html)
            texto = extrator.texto()
            if len(texto) > 1500:
                return texto
    extrator = ExtratorTexto()
    extrator.feed(html)
    return extrator.texto()


def baixar(cliente: httpx.Client, doc: dict, forcar: bool) -> str:
    destino = config.PASTA_DOCUMENTOS / doc["colecao"] / doc["arquivo"]
    if destino.exists() and not forcar:
        return "já existe (use --forcar para baixar de novo)"
    resposta = cliente.get(doc["url"])
    resposta.raise_for_status()
    destino.parent.mkdir(parents=True, exist_ok=True)

    if doc["arquivo"].endswith(".pdf"):
        if not resposta.content.startswith(b"%PDF"):
            raise ValueError("o endereço não devolveu um PDF")
        destino.write_bytes(resposta.content)
        return f"PDF salvo ({len(resposta.content) // 1024} KB)"

    texto = html_para_texto(resposta.text)
    if len(texto) < 1500:
        raise ValueError("pouco texto encontrado na página; baixe manualmente pelo navegador")
    cabecalho = (f"# {doc['titulo']}\n\n"
                 f"Fonte oficial: {doc['url']}\n"
                 f"Baixado em: {date.today().strftime('%d/%m/%Y')}\n\n---\n\n")
    destino.write_text(cabecalho + texto + "\n", encoding="utf-8")
    return f"texto salvo ({len(texto) // 1000} mil caracteres)"


def main() -> None:
    forcar = "--forcar" in sys.argv
    print(f"\nBaixando documentos para {config.PASTA_DOCUMENTOS}\n")
    falhas = []
    cabecalhos = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AssistenteFilaLivre/1.0"}
    with httpx.Client(headers=cabecalhos, follow_redirects=True, timeout=60) as cliente:
        for doc in DOCUMENTOS:
            nome = f"{doc['colecao']}/{doc['arquivo']}"
            try:
                print(f"  [ OK ]  {nome}: {baixar(cliente, doc, forcar)}")
            except Exception as erro:  # noqa: BLE001
                falhas.append(doc)
                print(f"  [ERRO]  {nome}: {erro}")

    print()
    if falhas:
        print("Baixe estes pelo navegador e salve na pasta indicada:")
        for doc in falhas:
            print(f"  - {doc['url']}\n    → data/documentos/{doc['colecao']}/")
        print()
    print("Próximo passo: no painel do administrador, clique em 'Sincronizar pasta'")
    print("(ou rode: python scripts/indexar_pasta.py)\n")
    print("Lembre-se de adicionar também, em data/documentos/Companhias/, os contratos de")
    print("transporte das companhias aéreas (baixe no site de cada uma) e, em")
    print("data/documentos/Fila Livre/, os manuais e procedimentos internos.\n")


if __name__ == "__main__":
    main()
