// Tela de login e cadastro: troca de abas, mostrar senha e conferência das senhas.
(function () {
  const abas = document.querySelectorAll("[data-aba]");
  const formularios = {
    entrar: document.getElementById("form-entrar"),
    cadastro: document.getElementById("form-cadastro"),
  };

  function mostrarAba(nome, focar) {
    abas.forEach((aba) => aba.setAttribute("aria-selected", String(aba.dataset.aba === nome)));
    Object.entries(formularios).forEach(([chave, form]) => { form.hidden = chave !== nome; });
    document.title = (nome === "cadastro" ? "Criar conta" : "Entrar") + document.title.slice(document.title.indexOf(" ·"));
    const url = nome === "cadastro" ? "/login?aba=cadastro" : "/login";
    history.replaceState(null, "", url);
    if (focar) {
      const primeiro = formularios[nome].querySelector("input");
      if (primeiro) primeiro.focus();
    }
  }

  abas.forEach((aba) => aba.addEventListener("click", () => {
    const alerta = document.querySelector(".alerta");
    if (alerta) alerta.remove();
    mostrarAba(aba.dataset.aba, true);
  }));

  document.querySelectorAll("[data-ir-aba]").forEach((link) => link.addEventListener("click", (evento) => {
    evento.preventDefault();
    const alerta = document.querySelector(".alerta");
    if (alerta) alerta.remove();
    mostrarAba(link.dataset.irAba, true);
  }));

  document.querySelectorAll(".mostrar-senha").forEach((botao) => {
    botao.addEventListener("click", () => {
      const campo = document.getElementById(botao.dataset.alvo);
      const visivel = campo.type === "text";
      campo.type = visivel ? "password" : "text";
      botao.setAttribute("aria-label", visivel ? "Mostrar senha" : "Esconder senha");
      botao.querySelector("use").setAttribute("href", "/static/img/icones.svg#" + (visivel ? "olho" : "olho-fechado"));
    });
  });

  const senha = document.getElementById("cad-senha");
  const confirmacao = document.getElementById("cad-confirmacao");
  function conferirSenhas() {
    confirmacao.setCustomValidity(
      confirmacao.value && confirmacao.value !== senha.value ? "As senhas não conferem." : ""
    );
  }
  senha.addEventListener("input", conferirSenhas);
  confirmacao.addEventListener("input", conferirSenhas);

  const usuarioCadastro = document.getElementById("cad-usuario");
  usuarioCadastro.addEventListener("input", () => {
    const limpo = usuarioCadastro.value.toLowerCase().replace(/\s+/g, "");
    if (limpo !== usuarioCadastro.value) usuarioCadastro.value = limpo;
  });

  const visivel = Object.values(formularios).find((form) => !form.hidden);
  const vazio = visivel && [...visivel.querySelectorAll("input")].find((campo) => !campo.value);
  if (vazio && window.matchMedia("(min-width: 900px)").matches) vazio.focus();
})();
