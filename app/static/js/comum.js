// Funções usadas pelo chat e pelo painel do administrador.
"use strict";

const Comum = (() => {
  function escapar(texto) {
    return String(texto ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function icone(nome, tamanho = 18) {
    return `<svg class="ic" width="${tamanho}" height="${tamanho}" aria-hidden="true" focusable="false"><use href="/static/img/icones.svg#${nome}"></use></svg>`;
  }

  async function api(url, opcoes = {}) {
    const config = { credentials: "same-origin", ...opcoes };
    if (config.json !== undefined) {
      config.body = JSON.stringify(config.json);
      config.headers = { "Content-Type": "application/json", ...(config.headers || {}) };
      delete config.json;
    }
    const resposta = await fetch(url, config);
    if (resposta.status === 401) {
      window.location.href = "/login";
      throw new Error("Sua sessão expirou.");
    }
    let dados = null;
    try { dados = await resposta.json(); } catch (_) { /* sem corpo */ }
    if (!resposta.ok) {
      const detalhe = dados && dados.detail;
      throw new Error(typeof detalhe === "string" ? detalhe : "Não foi possível concluir a ação.");
    }
    return dados;
  }

  function aviso(texto, tipo = "info") {
    const area = document.getElementById("toasts");
    if (!area) return;
    const item = document.createElement("div");
    item.className = `toast toast-${tipo}`;
    item.innerHTML = `${icone(tipo === "erro" ? "alerta" : "check")}<span>${escapar(texto)}</span>`;
    area.appendChild(item);
    setTimeout(() => item.classList.add("saindo"), 4200);
    setTimeout(() => item.remove(), 4600);
  }

  function data(iso, comHora = false) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    const opcoes = { day: "2-digit", month: "2-digit", year: "numeric" };
    if (comHora) Object.assign(opcoes, { hour: "2-digit", minute: "2-digit" });
    return d.toLocaleString("pt-BR", opcoes);
  }

  function dataRelativa(iso) {
    const d = new Date(iso);
    const hoje = new Date();
    const inicioHoje = new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate());
    const dias = Math.floor((inicioHoje - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 86400000);
    if (dias <= 0) return d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
    if (dias === 1) return "ontem";
    return data(iso);
  }

  // Markdown simples e seguro (o texto é escapado antes de qualquer formatação).
  function markdown(texto) {
    const linhas = escapar(texto).split(/\r?\n/);
    const html = [];
    let lista = null;
    const fecharLista = () => { if (lista) { html.push(`</${lista}>`); lista = null; } };
    const inline = (t) => t
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>")
      .replace(/\[(\d{1,2})\]/g, '<span class="cit">$1</span>');
    for (const linha of linhas) {
      const item = linha.match(/^\s*[-*•]\s+(.*)$/);
      const numerado = linha.match(/^\s*\d+[.)]\s+(.*)$/);
      const titulo = linha.match(/^\s*#{1,4}\s+(.*)$/);
      if (item || numerado) {
        const tipo = item ? "ul" : "ol";
        if (lista !== tipo) { fecharLista(); html.push(`<${tipo}>`); lista = tipo; }
        html.push(`<li>${inline((item || numerado)[1])}</li>`);
      } else if (titulo) {
        fecharLista();
        html.push(`<p class="md-titulo">${inline(titulo[1])}</p>`);
      } else if (linha.trim() === "") {
        fecharLista();
      } else {
        fecharLista();
        html.push(`<p>${inline(linha)}</p>`);
      }
    }
    fecharLista();
    return html.join("");
  }

  function confirmar({ titulo, texto, botao = "Confirmar", perigo = false }) {
    return new Promise((resolver) => {
      let dialogo = document.getElementById("dialogo-confirmar");
      if (!dialogo) {
        dialogo = document.createElement("dialog");
        dialogo.id = "dialogo-confirmar";
        dialogo.className = "dialogo dialogo-pequeno";
        document.body.appendChild(dialogo);
      }
      dialogo.innerHTML = `
        <form method="dialog" class="dialogo-corpo">
          <h2>${escapar(titulo)}</h2>
          <p>${escapar(texto)}</p>
          <div class="dialogo-acoes">
            <button value="nao" class="botao botao-contorno">Cancelar</button>
            <button value="sim" class="botao ${perigo ? "botao-perigo" : "botao-primario"}">${escapar(botao)}</button>
          </div>
        </form>`;
      dialogo.addEventListener("close", () => resolver(dialogo.returnValue === "sim"), { once: true });
      dialogo.showModal();
    });
  }

  function configurarLateral() {
    const lateral = document.getElementById("lateral");
    const fundo = document.querySelector(".fundo-lateral");
    const abrir = document.getElementById("abrir-lateral");
    if (!lateral || !abrir) return;
    const definir = (aberta) => {
      lateral.classList.toggle("aberta", aberta);
      if (fundo) fundo.hidden = !aberta;
    };
    abrir.addEventListener("click", () => definir(true));
    document.querySelectorAll("[data-fechar-lateral]").forEach((el) => el.addEventListener("click", () => definir(false)));
    return definir;
  }

  return { escapar, icone, api, aviso, data, dataRelativa, markdown, confirmar, configurarLateral };
})();
