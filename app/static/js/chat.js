// Página do chat: histórico de conversas, envio de perguntas com resposta em streaming,
// fontes de cada resposta e avaliação (ajudou / não ajudou).
(() => {
  "use strict";
  const { escapar, icone, api, aviso, markdown, confirmar } = Comum;

  const areaMensagens = document.getElementById("mensagens");
  const lista = document.getElementById("lista-mensagens");
  const boasVindas = document.getElementById("boas-vindas");
  const historico = document.getElementById("historico");
  const form = document.getElementById("form-pergunta");
  const campo = document.getElementById("pergunta");
  const botaoEnviar = document.getElementById("botao-enviar");
  const titulo = document.getElementById("titulo-conversa");
  const definirLateral = Comum.configurarLateral() || (() => {});

  let conversaAtual = null;
  let conversas = [];
  let enviando = false;

  document.querySelectorAll("time[data-data]").forEach((el) => { el.textContent = Comum.data(el.dataset.data); });
  if (window.matchMedia("(max-width: 600px)").matches) campo.placeholder = "Digite sua pergunta…";

  // ---------------------------------------------------------------- histórico
  function grupoDaData(iso) {
    const d = new Date(iso);
    const hoje = new Date();
    const inicioHoje = new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate());
    const dias = Math.floor((inicioHoje - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 86400000);
    if (dias <= 0) return "Hoje";
    if (dias === 1) return "Ontem";
    if (dias < 7) return "Últimos 7 dias";
    if (dias < 30) return "Últimos 30 dias";
    return "Mais antigas";
  }

  function renderizarHistorico() {
    if (!conversas.length) {
      historico.innerHTML = '<p class="historico-vazio">Suas conversas aparecem aqui.</p>';
      return;
    }
    let html = "";
    let grupoAtual = null;
    for (const conversa of conversas) {
      const grupo = grupoDaData(conversa.atualizada_em);
      if (grupo !== grupoAtual) {
        html += `<p class="historico-grupo">${grupo}</p>`;
        grupoAtual = grupo;
      }
      html += `
        <div class="historico-item${conversa.id === conversaAtual ? " ativo" : ""}">
          <a href="#conversa-${conversa.id}" data-conversa="${conversa.id}" title="${escapar(conversa.titulo)}">${escapar(conversa.titulo)}</a>
          <button type="button" class="historico-excluir" data-excluir="${conversa.id}" aria-label="Excluir conversa" title="Excluir conversa">${icone("lixeira", 15)}</button>
        </div>`;
    }
    historico.innerHTML = html;
  }

  async function carregarHistorico() {
    try {
      conversas = await api("/api/conversas");
      renderizarHistorico();
    } catch (erro) {
      aviso(erro.message, "erro");
    }
  }

  // ---------------------------------------------------------------- mensagens
  function bolhaUsuario(texto) {
    const div = document.createElement("div");
    div.className = "msg msg-usuario";
    div.innerHTML = `<div class="msg-bolha">${escapar(texto).replace(/\n/g, "<br>")}</div>`;
    return div;
  }

  function bolhaAssistente() {
    const div = document.createElement("div");
    div.className = "msg msg-assistente";
    div.innerHTML = `
      <span class="msg-avatar">${icone("robo", 18)}</span>
      <div class="msg-cartao"><div class="msg-texto"></div><div class="msg-extra"></div></div>`;
    return div;
  }

  function rotuloFonte(fonte) {
    return `${fonte.arquivo}${fonte.pagina ? " · p. " + fonte.pagina : ""}`;
  }

  function htmlFontes(fontes) {
    if (!fontes || !fontes.length) return "";
    const citadas = fontes.filter((f) => f.citada);
    const chips = (citadas.length ? citadas : fontes).map((f) => `
      <span class="fonte" title="${escapar(f.colecao ? "Coleção: " + f.colecao : rotuloFonte(f))}">
        <b>${f.numero}</b>${escapar(rotuloFonte(f))}
      </span>`).join("");
    const trechos = fontes.map((f) => {
      const similaridade = typeof f.similaridade === "number"
        ? `similaridade ${f.similaridade.toFixed(2).replace(".", ",")}` : "";
      const texto = f.texto || "";
      return `
        <div class="trecho">
          <div class="trecho-topo"><span><b>[${f.numero}]</b> ${escapar(rotuloFonte(f))}</span><span>${similaridade}</span></div>
          <p>${escapar(texto)}${texto.length >= 700 ? "…" : ""}</p>
        </div>`;
    }).join("");
    return `
      <div class="fontes"><span class="fontes-rotulo">Fontes</span>${chips}</div>
      <details class="trechos"><summary>Ver trechos consultados (${fontes.length})</summary>${trechos}</details>`;
  }

  function htmlFeedback(id, feedback) {
    if (!id) return "";
    const botao = (valor, nomeIcone, rotulo) => `
      <button type="button" class="botao-feedback${feedback === valor ? " ativo" : ""}" data-valor="${valor}"
              aria-label="${rotulo}" aria-pressed="${feedback === valor}" title="${rotulo}">${icone(nomeIcone, 16)}</button>`;
    return `
      <div class="feedback" data-mensagem="${id}">
        <span>A resposta ajudou?</span>
        ${botao(1, "joinha", "Sim, ajudou")}
        ${botao(-1, "joinha-baixo", "Não ajudou")}
      </div>`;
  }

  function preencherAssistente(bolha, dados) {
    const cartao = bolha.querySelector(".msg-cartao");
    const texto = bolha.querySelector(".msg-texto");
    const extra = bolha.querySelector(".msg-extra");
    cartao.classList.remove("carregando");
    texto.classList.remove("escrevendo");
    if (dados.erro) {
      cartao.classList.add("msg-erro");
      texto.innerHTML = `<p>${icone("alerta", 16)} ${escapar(dados.erro)}</p>`;
      extra.innerHTML = "";
      return;
    }
    cartao.classList.toggle("msg-sem-resposta", Boolean(dados.sem_resposta));
    texto.innerHTML = markdown(dados.conteudo || "");
    extra.innerHTML = htmlFontes(dados.fontes) + htmlFeedback(dados.id, dados.feedback);
  }

  function mostrarBoasVindas() {
    lista.innerHTML = "";
    lista.appendChild(boasVindas);
  }

  function rolarParaFim(forcar) {
    const pertoDoFim = areaMensagens.scrollHeight - areaMensagens.scrollTop - areaMensagens.clientHeight < 180;
    if (forcar || pertoDoFim) areaMensagens.scrollTop = areaMensagens.scrollHeight;
  }

  // ---------------------------------------------------------------- conversas
  async function abrirConversa(id) {
    if (enviando) return;
    try {
      const dados = await api(`/api/conversas/${id}`);
      conversaAtual = dados.conversa.id;
      titulo.textContent = dados.conversa.titulo;
      lista.innerHTML = "";
      for (const mensagem of dados.mensagens) {
        if (mensagem.papel === "usuario") {
          lista.appendChild(bolhaUsuario(mensagem.conteudo));
        } else {
          const bolha = bolhaAssistente();
          preencherAssistente(bolha, mensagem);
          lista.appendChild(bolha);
        }
      }
      history.replaceState(null, "", `#conversa-${conversaAtual}`);
      renderizarHistorico();
      areaMensagens.scrollTop = areaMensagens.scrollHeight;
      definirLateral(false);
    } catch (erro) {
      aviso(erro.message, "erro");
      novaConversa();
    }
  }

  function novaConversa() {
    if (enviando) return;
    conversaAtual = null;
    titulo.textContent = "Nova conversa";
    mostrarBoasVindas();
    history.replaceState(null, "", window.location.pathname);
    renderizarHistorico();
    definirLateral(false);
    campo.focus();
  }

  function definirEnviando(ativo) {
    enviando = ativo;
    botaoEnviar.disabled = ativo;
    form.classList.toggle("ocupado", ativo);
  }

  async function enviar(pergunta) {
    definirEnviando(true);
    if (boasVindas.parentNode) boasVindas.remove();
    lista.appendChild(bolhaUsuario(pergunta));
    const bolha = bolhaAssistente();
    const cartao = bolha.querySelector(".msg-cartao");
    const texto = bolha.querySelector(".msg-texto");
    cartao.classList.add("carregando");
    texto.innerHTML = '<div class="digitando"><span></span><span></span><span></span><em>Buscando nos documentos…</em></div>';
    lista.appendChild(bolha);
    rolarParaFim(true);

    let acumulado = "";
    let terminou = false;
    try {
      const resposta = await fetch("/api/chat", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pergunta, conversa_id: conversaAtual }),
      });
      if (resposta.status === 401) { window.location.href = "/login"; return; }
      if (!resposta.ok) {
        let dados = {};
        try { dados = await resposta.json(); } catch (_) { /* sem corpo */ }
        throw new Error(typeof dados.detail === "string" ? dados.detail : "Não foi possível enviar a pergunta.");
      }

      const leitor = resposta.body.getReader();
      const decodificador = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { value, done } = await leitor.read();
        if (done) break;
        buffer += decodificador.decode(value, { stream: true });
        let fimLinha;
        while ((fimLinha = buffer.indexOf("\n")) >= 0) {
          const linha = buffer.slice(0, fimLinha).trim();
          buffer = buffer.slice(fimLinha + 1);
          if (!linha) continue;
          const evento = JSON.parse(linha);

          if (evento.tipo === "inicio") {
            if (evento.conversa_nova) {
              conversaAtual = evento.conversa_id;
              titulo.textContent = evento.titulo;
              history.replaceState(null, "", `#conversa-${conversaAtual}`);
            }
          } else if (evento.tipo === "etapa") {
            const etapa = texto.querySelector(".digitando em");
            if (etapa) etapa.textContent = evento.texto;
          } else if (evento.tipo === "token") {
            acumulado += evento.texto;
            cartao.classList.remove("carregando");
            texto.classList.add("escrevendo");
            texto.innerHTML = markdown(acumulado);
            rolarParaFim();
          } else if (evento.tipo === "fim") {
            terminou = true;
            preencherAssistente(bolha, {
              conteudo: evento.resposta, fontes: evento.fontes,
              sem_resposta: evento.sem_resposta, id: evento.mensagem_id,
            });
            rolarParaFim();
          } else if (evento.tipo === "erro") {
            terminou = true;
            preencherAssistente(bolha, { erro: evento.mensagem });
            if (evento.conversa_removida) {
              conversaAtual = null;
              titulo.textContent = "Nova conversa";
              history.replaceState(null, "", window.location.pathname);
            }
            if (!campo.value) campo.value = pergunta;
          }
        }
      }
      if (!terminou) throw new Error("A conexão foi interrompida antes do fim da resposta.");
    } catch (erro) {
      preencherAssistente(bolha, { erro: erro.message });
      if (!campo.value) campo.value = pergunta;
    } finally {
      definirEnviando(false);
      ajustarAltura();
      carregarHistorico();
      campo.focus();
    }
  }

  // ---------------------------------------------------------------- eventos
  function ajustarAltura() {
    campo.style.height = "auto";
    campo.style.height = Math.min(campo.scrollHeight, 200) + "px";
  }

  form.addEventListener("submit", (evento) => {
    evento.preventDefault();
    const pergunta = campo.value.trim();
    if (!pergunta || enviando) return;
    campo.value = "";
    ajustarAltura();
    enviar(pergunta);
  });

  campo.addEventListener("input", ajustarAltura);
  campo.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter" && !evento.shiftKey && !evento.isComposing) {
      evento.preventDefault();
      form.requestSubmit();
    }
  });

  document.getElementById("nova-conversa").addEventListener("click", novaConversa);

  historico.addEventListener("click", async (evento) => {
    const link = evento.target.closest("[data-conversa]");
    if (link) {
      evento.preventDefault();
      abrirConversa(Number(link.dataset.conversa));
      return;
    }
    const excluir = evento.target.closest("[data-excluir]");
    if (excluir) {
      const id = Number(excluir.dataset.excluir);
      const ok = await confirmar({
        titulo: "Excluir conversa?",
        texto: "A conversa e todas as mensagens dela serão apagadas.",
        botao: "Excluir", perigo: true,
      });
      if (!ok) return;
      try {
        await api(`/api/conversas/${id}`, { method: "DELETE" });
        if (id === conversaAtual) novaConversa();
        await carregarHistorico();
        aviso("Conversa excluída.");
      } catch (erro) {
        aviso(erro.message, "erro");
      }
    }
  });

  lista.addEventListener("click", async (evento) => {
    const botao = evento.target.closest(".botao-feedback");
    if (!botao) return;
    const caixa = botao.closest(".feedback");
    const valor = botao.classList.contains("ativo") ? 0 : Number(botao.dataset.valor);
    try {
      await api(`/api/mensagens/${caixa.dataset.mensagem}/feedback`, { method: "POST", json: { valor } });
      caixa.querySelectorAll(".botao-feedback").forEach((b) => {
        const ativo = Number(b.dataset.valor) === valor;
        b.classList.toggle("ativo", ativo);
        b.setAttribute("aria-pressed", String(ativo));
      });
      if (valor !== 0) aviso("Obrigado pela avaliação!");
    } catch (erro) {
      aviso(erro.message, "erro");
    }
  });

  // ---------------------------------------------------------------- início
  carregarHistorico().then(() => {
    const encontrado = window.location.hash.match(/^#conversa-(\d+)$/);
    if (encontrado) abrirConversa(Number(encontrado[1]));
  });
  if (window.matchMedia("(min-width: 900px)").matches) campo.focus();
})();
