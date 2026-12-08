// Painel do administrador: base de conhecimento, usuários, perguntas sem resposta e configurações.
(() => {
  "use strict";
  const { escapar, icone, api, aviso, data, confirmar } = Comum;
  const definirLateral = Comum.configurarLateral() || (() => {});

  const SECOES = ["documentos", "usuarios", "sem-resposta", "configuracoes"];
  const STATUS = {
    na_fila: ["Na fila", "pill-info"],
    indexando: ["Indexando…", "pill-aviso"],
    indexado: ["Indexado", "pill-ok"],
    erro: ["Erro", "pill-erro"],
  };

  const contador = document.getElementById("contador-sem-resposta");
  function atualizarContador(total) {
    contador.hidden = !total;
    contador.textContent = total > 99 ? "99+" : String(total);
  }

  function iniciais(nome) {
    const partes = String(nome || "?").trim().split(/\s+/);
    return ((partes[0] || "?")[0] + (partes.length > 1 ? partes[partes.length - 1][0] : "")).toUpperCase();
  }

  // ---------------------------------------------------------------- seções
  function mostrarSecao(nome) {
    if (!SECOES.includes(nome)) nome = "documentos";
    document.querySelectorAll("[data-secao-conteudo]").forEach((secao) => {
      secao.hidden = secao.dataset.secaoConteudo !== nome;
    });
    document.querySelectorAll("[data-secao]").forEach((link) => {
      const ativo = link.dataset.secao === nome;
      link.classList.toggle("ativo", ativo);
      if (ativo) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current");
    });
    definirLateral(false);
    ({
      documentos: carregarDocumentos,
      usuarios: carregarUsuarios,
      "sem-resposta": carregarSemResposta,
      configuracoes: carregarStatus,
    })[nome]();
  }
  window.addEventListener("hashchange", () => mostrarSecao(window.location.hash.slice(1)));

  // ---------------------------------------------------------------- documentos
  const tabelaDocumentos = document.getElementById("tabela-documentos");
  const busca = document.getElementById("busca-documentos");
  const chips = document.getElementById("chips-colecoes");
  let documentos = [];
  let colecoes = [];
  let filtroColecao = "";
  let temporizador = null;

  async function carregarDocumentos(silencioso = false) {
    try {
      const [dados, resumo] = await Promise.all([api("/api/admin/documentos"), api("/api/admin/resumo")]);
      documentos = dados.documentos;
      colecoes = dados.colecoes;
      if (filtroColecao && !colecoes.includes(filtroColecao)) filtroColecao = "";
      document.querySelectorAll("[data-resumo]").forEach((el) => {
        el.textContent = Number(resumo[el.dataset.resumo] ?? 0).toLocaleString("pt-BR");
      });
      atualizarContador(resumo.sem_resposta);
      renderizarChips();
      renderizarTabela();
      document.getElementById("lista-colecoes").innerHTML =
        colecoes.map((c) => `<option value="${escapar(c)}"></option>`).join("");
      clearTimeout(temporizador);
      if (documentos.some((d) => d.status === "na_fila" || d.status === "indexando")) {
        temporizador = setTimeout(() => carregarDocumentos(true), 2500);
      }
    } catch (erro) {
      if (!silencioso) aviso(erro.message, "erro");
    }
  }

  function renderizarChips() {
    if (!colecoes.length) { chips.innerHTML = ""; return; }
    const contagem = (c) => documentos.filter((d) => d.colecao === c).length;
    const chip = (valor, rotulo, total) => `
      <button type="button" class="chip${filtroColecao === valor ? " ativo" : ""}" data-colecao="${escapar(valor)}" aria-pressed="${filtroColecao === valor}">
        ${escapar(rotulo)} <span>${total}</span>
      </button>`;
    chips.innerHTML = chip("", "Todas", documentos.length) + colecoes.map((c) => chip(c, c, contagem(c))).join("");
  }

  function renderizarTabela() {
    if (!documentos.length) {
      tabelaDocumentos.innerHTML = `
        <tr><td colspan="5" class="tabela-vazia">
          ${icone("livro", 28)}
          <strong>Nenhum documento na base ainda</strong>
          <span>Clique em <b>Enviar documentos</b> ou copie os PDFs para a pasta <code>data/documentos</code> e clique em <b>Sincronizar pasta</b>.</span>
        </td></tr>`;
      return;
    }
    const termo = busca.value.trim().toLowerCase();
    const visiveis = documentos.filter((d) =>
      (!filtroColecao || d.colecao === filtroColecao) &&
      (!termo || d.nome_arquivo.toLowerCase().includes(termo) || d.colecao.toLowerCase().includes(termo)));
    if (!visiveis.length) {
      tabelaDocumentos.innerHTML = '<tr><td colspan="5" class="tabela-vazia"><span>Nenhum documento encontrado com esse filtro.</span></td></tr>';
      return;
    }
    tabelaDocumentos.innerHTML = visiveis.map((d) => {
      const [rotulo, classe] = STATUS[d.status] || [d.status, ""];
      const ocupado = d.status === "na_fila" || d.status === "indexando";
      let detalhe = "";
      if (d.status === "indexado") detalhe = `${d.paginas ?? "?"} pág. · ${d.trechos ?? 0} ${d.trechos === 1 ? "trecho" : "trechos"}`;
      else if (d.status === "erro") detalhe = d.erro || "";
      else if (ocupado) detalhe = "Processando com o bge-m3…";
      const acoes = ocupado ? '<span class="texto-suave">Aguarde…</span>' : `
        <button type="button" class="botao-texto" data-acao="reindexar" data-id="${d.id}" title="Processar de novo">${icone("atualizar", 15)}<span>Reindexar</span></button>
        <button type="button" class="botao-texto" data-acao="substituir" data-id="${d.id}" title="Enviar nova versão">${icone("trocar", 15)}<span>Substituir</span></button>
        <button type="button" class="botao-texto perigo" data-acao="remover" data-id="${d.id}" title="Remover da base">${icone("lixeira", 15)}<span>Remover</span></button>`;
      return `
        <tr>
          <td>
            <div class="doc-nome">
              <span class="doc-icone">${icone("arquivo", 18)}</span>
              <div><strong>${escapar(d.nome_arquivo)}</strong><small class="${d.status === "erro" ? "texto-erro" : ""}" title="${escapar(detalhe)}">${escapar(detalhe)}</small></div>
            </div>
          </td>
          <td class="sem-quebra">${escapar(d.colecao)}</td>
          <td class="sem-quebra">${data(d.atualizado_em, true)}</td>
          <td><span class="pill ${classe}">${rotulo}</span></td>
          <td class="direita"><div class="acoes-linha">${acoes}</div></td>
        </tr>`;
    }).join("");
  }

  busca.addEventListener("input", renderizarTabela);
  chips.addEventListener("click", (evento) => {
    const chip = evento.target.closest("[data-colecao]");
    if (!chip) return;
    filtroColecao = chip.dataset.colecao;
    renderizarChips();
    renderizarTabela();
  });

  // ações das linhas
  const entradaSubstituir = document.getElementById("entrada-substituir");
  let idSubstituir = null;

  tabelaDocumentos.addEventListener("click", async (evento) => {
    const botao = evento.target.closest("[data-acao]");
    if (!botao) return;
    const id = Number(botao.dataset.id);
    const documento = documentos.find((d) => d.id === id);
    if (!documento) return;
    try {
      if (botao.dataset.acao === "reindexar") {
        await api(`/api/admin/documentos/${id}/reindexar`, { method: "POST" });
        aviso(`${documento.nome_arquivo} voltou para a fila de indexação.`);
        carregarDocumentos();
      } else if (botao.dataset.acao === "substituir") {
        idSubstituir = id;
        entradaSubstituir.value = "";
        entradaSubstituir.click();
      } else if (botao.dataset.acao === "remover") {
        const ok = await confirmar({
          titulo: "Remover documento?",
          texto: `${documento.nome_arquivo} será apagado da pasta e do banco vetorial. O assistente deixa de usar esse conteúdo.`,
          botao: "Remover", perigo: true,
        });
        if (!ok) return;
        await api(`/api/admin/documentos/${id}`, { method: "DELETE" });
        aviso("Documento removido da base.");
        carregarDocumentos();
      }
    } catch (erro) {
      aviso(erro.message, "erro");
    }
  });

  entradaSubstituir.addEventListener("change", async () => {
    const arquivo = entradaSubstituir.files[0];
    if (!arquivo || !idSubstituir) return;
    const formulario = new FormData();
    formulario.append("arquivo", arquivo);
    try {
      await api(`/api/admin/documentos/${idSubstituir}/substituir`, { method: "POST", body: formulario });
      aviso(`Nova versão enviada: ${arquivo.name}. Indexando…`);
      carregarDocumentos();
    } catch (erro) {
      aviso(erro.message, "erro");
    } finally {
      idSubstituir = null;
    }
  });

  document.getElementById("botao-sincronizar").addEventListener("click", async (evento) => {
    const botao = evento.currentTarget;
    botao.disabled = true;
    try {
      const resultado = await api("/api/admin/sincronizar", { method: "POST" });
      const partes = [];
      partes.push(resultado.novos ? `${resultado.novos} arquivo(s) novo(s) na fila de indexação` : "Nenhum arquivo novo na pasta");
      if (resultado.ausentes) partes.push(`${resultado.ausentes} não estão mais na pasta`);
      aviso(partes.join(" · ") + ".");
      carregarDocumentos();
    } catch (erro) {
      aviso(erro.message, "erro");
    } finally {
      botao.disabled = false;
    }
  });

  // ---------------------------------------------------------------- envio de arquivos
  const dialogoEnvio = document.getElementById("dialogo-envio");
  const formEnvio = document.getElementById("form-envio");
  const zona = document.getElementById("zona-envio");
  const entradaArquivos = document.getElementById("entrada-arquivos");
  const listaEscolhidos = document.getElementById("arquivos-escolhidos");
  const campoColecao = document.getElementById("campo-colecao");
  const botaoConfirmarEnvio = document.getElementById("botao-confirmar-envio");
  let escolhidos = [];

  function tamanhoLegivel(bytes) {
    if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1).replace(".", ",")} MB`;
  }

  function renderizarEscolhidos() {
    listaEscolhidos.innerHTML = escolhidos.map((arquivo, indice) => `
      <li>
        ${icone("arquivo", 16)}
        <span>${escapar(arquivo.name)}</span>
        <small>${tamanhoLegivel(arquivo.size)}</small>
        <button type="button" class="botao-icone pequeno" data-tirar="${indice}" aria-label="Tirar ${escapar(arquivo.name)}">${icone("fechar", 14)}</button>
      </li>`).join("");
    botaoConfirmarEnvio.disabled = escolhidos.length === 0;
  }

  function adicionarArquivos(lista) {
    for (const arquivo of lista) {
      const extensao = arquivo.name.toLowerCase().split(".").pop();
      if (!["pdf", "txt", "md"].includes(extensao)) {
        aviso(`${arquivo.name}: formato não aceito.`, "erro");
        continue;
      }
      if (!escolhidos.some((e) => e.name === arquivo.name && e.size === arquivo.size)) escolhidos.push(arquivo);
    }
    renderizarEscolhidos();
  }

  document.getElementById("botao-abrir-envio").addEventListener("click", () => {
    escolhidos = [];
    renderizarEscolhidos();
    campoColecao.value = filtroColecao || "";
    dialogoEnvio.showModal();
  });
  dialogoEnvio.querySelectorAll("[data-fechar-dialogo]").forEach((b) => b.addEventListener("click", () => dialogoEnvio.close()));
  zona.addEventListener("click", () => entradaArquivos.click());
  entradaArquivos.addEventListener("change", () => { adicionarArquivos(entradaArquivos.files); entradaArquivos.value = ""; });
  ["dragenter", "dragover"].forEach((tipo) => zona.addEventListener(tipo, (e) => { e.preventDefault(); zona.classList.add("arrastando"); }));
  ["dragleave", "drop"].forEach((tipo) => zona.addEventListener(tipo, (e) => { e.preventDefault(); zona.classList.remove("arrastando"); }));
  zona.addEventListener("drop", (e) => adicionarArquivos(e.dataTransfer.files));
  listaEscolhidos.addEventListener("click", (evento) => {
    const botao = evento.target.closest("[data-tirar]");
    if (!botao) return;
    escolhidos.splice(Number(botao.dataset.tirar), 1);
    renderizarEscolhidos();
  });

  formEnvio.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (!escolhidos.length) return;
    const formulario = new FormData();
    escolhidos.forEach((arquivo) => formulario.append("arquivos", arquivo));
    formulario.append("colecao", campoColecao.value.trim());
    botaoConfirmarEnvio.disabled = true;
    botaoConfirmarEnvio.lastChild.textContent = " Enviando…";
    try {
      const resultado = await api("/api/admin/documentos", { method: "POST", body: formulario });
      if (resultado.enviados.length) aviso(`${resultado.enviados.length} arquivo(s) enviado(s). A indexação começou.`);
      resultado.erros.forEach((mensagem) => aviso(mensagem, "erro"));
      dialogoEnvio.close();
      carregarDocumentos();
    } catch (erro) {
      aviso(erro.message, "erro");
    } finally {
      botaoConfirmarEnvio.lastChild.textContent = " Enviar e indexar";
      renderizarEscolhidos();
    }
  });

  // ---------------------------------------------------------------- usuários
  const tabelaUsuarios = document.getElementById("tabela-usuarios");

  async function carregarUsuarios() {
    try {
      const usuarios = await api("/api/admin/usuarios");
      const funcionarios = usuarios.filter((u) => u.papel !== "admin").length;
      tabelaUsuarios.innerHTML = usuarios.map((u) => {
        const admin = u.papel === "admin";
        const acao = admin ? '<span class="texto-suave">—</span>' : `
          <button type="button" class="botao-texto${u.ativo ? " perigo" : ""}" data-usuario="${u.id}" data-ativo="${u.ativo ? 0 : 1}">
            ${u.ativo ? "Desativar" : "Reativar"}
          </button>`;
        return `
          <tr class="${u.ativo ? "" : "linha-inativa"}">
            <td><div class="doc-nome"><span class="avatar avatar-pequeno">${escapar(iniciais(u.nome))}</span><strong>${escapar(u.nome)}</strong></div></td>
            <td>@${escapar(u.usuario)}</td>
            <td><span class="pill ${admin ? "pill-marinho" : "pill-neutro"}">${admin ? "Administrador" : "Funcionário"}</span></td>
            <td class="sem-quebra">${data(u.criado_em)}</td>
            <td>${u.perguntas}</td>
            <td><span class="pill ${u.ativo ? "pill-ok" : "pill-erro"}">${u.ativo ? "Ativo" : "Desativado"}</span></td>
            <td class="direita">${acao}</td>
          </tr>`;
      }).join("") + (funcionarios ? "" : `
          <tr><td colspan="7" class="tabela-vazia"><span>Nenhum funcionário cadastrado ainda. Eles criam a conta pela tela de login, na aba <b>Criar conta</b>.</span></td></tr>`);
    } catch (erro) {
      aviso(erro.message, "erro");
    }
  }

  tabelaUsuarios.addEventListener("click", async (evento) => {
    const botao = evento.target.closest("[data-usuario]");
    if (!botao) return;
    const ativar = botao.dataset.ativo === "1";
    if (!ativar) {
      const ok = await confirmar({
        titulo: "Desativar conta?",
        texto: "A pessoa não conseguirá mais entrar no sistema até a conta ser reativada.",
        botao: "Desativar", perigo: true,
      });
      if (!ok) return;
    }
    try {
      await api(`/api/admin/usuarios/${botao.dataset.usuario}/ativo`, { method: "POST", json: { ativo: ativar } });
      aviso(ativar ? "Conta reativada." : "Conta desativada.");
      carregarUsuarios();
    } catch (erro) {
      aviso(erro.message, "erro");
    }
  });

  // ---------------------------------------------------------------- perguntas sem resposta
  const listaSemResposta = document.getElementById("lista-sem-resposta");

  async function carregarSemResposta() {
    try {
      const perguntas = await api("/api/admin/sem-resposta");
      atualizarContador(perguntas.length);
      if (!perguntas.length) {
        listaSemResposta.innerHTML = `
          <div class="vazio">
            ${icone("check", 28)}
            <strong>Nenhuma pergunta pendente</strong>
            <span>Quando o assistente não encontrar uma resposta nos documentos, a pergunta aparece aqui.</span>
          </div>`;
        return;
      }
      listaSemResposta.innerHTML = perguntas.map((p) => `
        <div class="cartao-pergunta">
          <div>
            <p>“${escapar(p.pergunta)}”</p>
            <small>${escapar(p.usuario_nome || "Usuário removido")} · ${data(p.criada_em, true)}</small>
          </div>
          <button type="button" class="botao botao-contorno pequeno" data-resolver="${p.id}">${icone("check", 15)} Marcar como resolvida</button>
        </div>`).join("");
    } catch (erro) {
      aviso(erro.message, "erro");
    }
  }

  listaSemResposta.addEventListener("click", async (evento) => {
    const botao = evento.target.closest("[data-resolver]");
    if (!botao) return;
    try {
      await api(`/api/admin/sem-resposta/${botao.dataset.resolver}/resolver`, { method: "POST" });
      carregarSemResposta();
    } catch (erro) {
      aviso(erro.message, "erro");
    }
  });

  // ---------------------------------------------------------------- configurações
  async function carregarStatus() {
    const caixa = document.getElementById("status-ollama");
    try {
      const dados = await api("/api/admin/status");
      const ollama = dados.ollama;
      const linhaModelo = (m) => {
        let situacao = "sem conexão";
        if (m.instalado) situacao = "instalado";
        else if (ollama.online) situacao = `não instalado. Rode: ollama pull ${m.nome}`;
        return `
          <div class="status-linha">
            <span class="ponto ${m.instalado ? "ponto-ok" : "ponto-erro"}"></span>
            <div><strong>${escapar(m.nome)}</strong><small>${escapar(m.papel)} · ${escapar(situacao)}</small></div>
          </div>`;
      };
      caixa.innerHTML = `
        <div class="status-linha">
          <span class="ponto ${ollama.online ? "ponto-ok" : "ponto-erro"}"></span>
          <div><strong>${ollama.online ? "Ollama conectado" : "Ollama não encontrado"}</strong><small>${escapar(ollama.url)}</small></div>
        </div>
        ${ollama.modelos.map(linhaModelo).join("")}
        ${ollama.online ? "" : '<p class="texto-suave pequeno">Abra o aplicativo do Ollama (ou rode <code>ollama serve</code> no terminal) e clique em Atualizar.</p>'}`;
      document.getElementById("lista-configuracao").innerHTML = Object.entries(dados.configuracao)
        .map(([chave, valor]) => `<div><dt>${escapar(chave)}</dt><dd>${escapar(valor)}</dd></div>`).join("");
      document.getElementById("pasta-documentos").textContent = dados.pasta_documentos;
    } catch (erro) {
      aviso(erro.message, "erro");
    }
  }

  document.getElementById("botao-atualizar-status").addEventListener("click", carregarStatus);
  document.getElementById("botao-reindexar-tudo").addEventListener("click", async () => {
    const ok = await confirmar({
      titulo: "Reindexar todos os documentos?",
      texto: "O banco vetorial será apagado e todos os documentos serão processados de novo. Durante esse tempo, o assistente pode responder sem parte do conteúdo.",
      botao: "Reindexar tudo",
    });
    if (!ok) return;
    try {
      const resultado = await api("/api/admin/reindexar-tudo", { method: "POST" });
      aviso(`${resultado.documentos} documento(s) na fila de indexação.`);
      window.location.hash = "documentos";
    } catch (erro) {
      aviso(erro.message, "erro");
    }
  });

  // ---------------------------------------------------------------- início
  mostrarSecao(window.location.hash.slice(1) || "documentos");
  if (window.location.hash.slice(1) !== "documentos" && window.location.hash) {
    api("/api/admin/resumo").then((r) => atualizarContador(r.sem_resposta)).catch(() => {});
  }
})();
