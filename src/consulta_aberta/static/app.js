"use strict";
const $ = (id) => document.getElementById(id);
let config, id = null, estado = null, gravador = null, relogio = null, segundos = 0, salvar = null;


// Só o identificador do atendimento fica no navegador, e some ao fechar a aba.
const guardarId = (v) => { id = v; try { v ? sessionStorage.setItem("atendimento", v) : sessionStorage.removeItem("atendimento"); } catch {} };
const lerId = () => { try { return sessionStorage.getItem("atendimento"); } catch { return null; } };

function avisar(texto, tipo = "") {
  const p = document.createElement("p");
  p.textContent = texto; p.className = tipo;
  $("aviso").replaceChildren(...(texto ? [p] : []));
}

async function api(caminho, metodo = "GET", dados) {
  const op = { method: metodo, headers: { "X-Consulta": "1" } };
  if (dados instanceof FormData) op.body = dados;
  else if (dados !== undefined) { op.headers["Content-Type"] = "application/json"; op.body = JSON.stringify(dados); }
  let r;
  try { r = await fetch(caminho, op); }
  catch { throw new Error("O programa não respondeu. Verifique se ele continua aberto."); }
  const corpo = r.status === 204 ? {} : await r.json().catch(() => ({}));
  if (!r.ok) {
    const erro = new Error(corpo.erro || "Não foi possível concluir.");
    erro.status = r.status; throw erro;
  }
  return corpo;
}
const base = () => `/api/atendimentos/${id}`;

async function tentar(funcao) {
  try { await funcao(); }
  catch (e) {
    avisar(e.message, "erro");
    if (e.status === 404 && id && /encerrado/.test(e.message)) { guardarId(null); estado = null; mostrar("inicio"); }
  }
}

function mostrar(tela) {
  for (const t of ["inicio", "conversa", "documentos"]) $(`tela-${t}`).hidden = t !== tela;
  $("encerrar").hidden = !id;
  $("paciente-atual").textContent = estado ? estado.paciente : "";
  scrollTo(0, 0);
}

async function acompanhar(inicial) {
  estado = inicial;
  ocupar(true);
  try {
    while (estado.tarefa && estado.tarefa.estado === "andando") {
      avisar(estado.tarefa.aviso || "Trabalhando");
      await new Promise((r) => setTimeout(r, 700));
      estado = await api(base());
    }
  } finally { ocupar(false); }
  if (estado.tarefa && estado.tarefa.estado === "erro") throw new Error(estado.tarefa.erro);
  avisar("");
}
function ocupar(sim) {
  document.querySelectorAll("main button, main textarea, #arquivo").forEach((e) => { e.disabled = sim; });
}

/* ---------- início ---------- */
$("profissao").addEventListener("change", rotulo);
function rotulo() {
  const p = config.profissoes.find((x) => x.id === $("profissao").value);
  $("rotulo-registro").textContent = p.id === "outro" ? "Registro (se houver)" : `${p.conselho} com estado`;
}
$("form-inicio").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const f = new FormData(ev.target);
  tentar(async () => {
    const r = await api("/api/atendimentos", "POST", { ...Object.fromEntries(f), consentimento: f.has("consentimento") });
    guardarId(r.id); estado = r;
    ev.target.elements.paciente.value = ""; ev.target.elements.consentimento.checked = false;
    $("conversa").value = ""; avisar(""); mostrar("conversa");
  });
});
$("encerrar").addEventListener("click", (ev) => {
  // Dois toques em vez de janela de confirmação.
  const b = ev.currentTarget;
  if (!b.dataset.certeza) {
    b.dataset.certeza = "1"; b.textContent = "Apagar tudo mesmo?";
    setTimeout(() => { delete b.dataset.certeza; b.textContent = "Encerrar e apagar"; }, 4000);
    return;
  }
  delete b.dataset.certeza; b.textContent = "Encerrar e apagar";
  tentar(async () => {
    if (gravador) { gravador.descartar = true; gravador.stop(); }
    await api(base(), "DELETE");
    guardarId(null); estado = null; $("conversa").value = "";
    $("lista-documentos").replaceChildren(); mostrar("inicio");
    avisar("Atendimento apagado deste programa. Os PDFs que você baixou continuam no computador.", "certo");
  });
});

/* ---------- conversa ---------- */
const tempo = () => { $("tempo").textContent = `${String(Math.floor(segundos / 60)).padStart(2, "0")}:${String(segundos % 60).padStart(2, "0")}`; };
$("gravar").addEventListener("click", () => gravador ? gravador.stop() : tentar(gravar));
$("pausar").addEventListener("click", () => {
  if (gravador.state === "recording") { gravador.pause(); $("pausar").textContent = "Retomar"; }
  else { gravador.resume(); $("pausar").textContent = "Pausar"; }
});
async function gravar() {
  let som;
  try { som = await navigator.mediaDevices.getUserMedia({ audio: true }); }
  catch { throw new Error("O navegador não liberou o microfone. Autorize o uso e tente de novo."); }
  const tipo = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg"].find((t) => MediaRecorder.isTypeSupported(t));
  const partes = [];
  gravador = new MediaRecorder(som, { mimeType: tipo, audioBitsPerSecond: 32000 });
  const este = gravador;
  este.ondataavailable = (e) => { if (e.data.size) partes.push(e.data); };
  este.onstop = () => {
    som.getTracks().forEach((t) => t.stop());
    clearInterval(relogio); gravador = null; painel(false);
    if (este.descartar) return;
    const nome = `gravacao.${tipo.includes("mp4") ? "m4a" : tipo.includes("ogg") ? "ogg" : "webm"}`;
    tentar(() => enviarAudio(new Blob(partes, { type: tipo }), nome));
  };
  este.start(1000);
  segundos = 0; tempo(); painel(true); avisar("");
  relogio = setInterval(() => { if (este.state === "recording") { segundos += 1; tempo(); } }, 1000);
}
function painel(gravando) {
  $("tela-conversa").classList.toggle("gravando", gravando);
  $("gravar").textContent = gravando ? "Parar e transcrever" : "Gravar";
  $("pausar").textContent = "Pausar";
  $("pausar").hidden = $("tempo").hidden = !gravando;
  $("enviar-arquivo").hidden = gravando;
  $("ir-documentos").disabled = gravando;
}
$("arquivo").addEventListener("change", (ev) => {
  const a = ev.target.files[0];
  if (a) tentar(async () => { await enviarAudio(a, a.name); });
  ev.target.value = "";
});
async function enviarAudio(blob, nome) {
  await guardarConversa();
  const f = new FormData(); f.append("audio", blob, nome);
  await acompanhar(await api(`${base()}/audio`, "POST", f));
  $("conversa").value = estado.conversa;
  avisar("Transcrição pronta. Leia e corrija o que for preciso.", "certo");
}
async function guardarConversa() {
  estado = await api(`${base()}/conversa`, "PUT", { texto: $("conversa").value });
}
$("ir-documentos").addEventListener("click", () => tentar(async () => {
  if (!$("conversa").value.trim()) throw new Error("Grave ou escreva a conversa primeiro.");
  await guardarConversa(); avisar(""); desenhar(); mostrar("documentos");
}));
$("voltar").addEventListener("click", () => { avisar(estado.documentos.some((d) => d.criado) ? "Se você mudar a conversa, os rascunhos serão apagados." : ""); mostrar("conversa"); });

/* ---------- documentos ---------- */
function el(tag, props = {}, ...filhos) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...filhos); return e;
}
const botao = (texto, acao, classe = "") => el("button", { type: "button", textContent: texto, className: classe, onclick: () => tentar(acao) });

function desenhar() { $("lista-documentos").replaceChildren(...estado.documentos.map(cartao)); }

function cartao(d) {
  const caminho = `${base()}/documentos/${d.id}`;
  const c = el("article", { className: "documento", id: `doc-${d.id}` });
  const criar = async () => { await acompanhar(await api(caminho, "POST")); desenhar(); };
  const topo = el("div", { className: "topo" }, el("h2", { textContent: d.titulo }));
  c.append(topo);
  if (!d.criado) { topo.append(botao("Criar rascunho", criar)); return c; }
  if (d.nao_se_aplica) {
    topo.append(el("span", { className: "estado", textContent: "Não se aplica" }));
    c.append(el("p", { className: "dica", textContent: d.nao_se_aplica }), el("div", { className: "acoes" },
        botao("Tentar de novo", criar), botao("Escrever eu mesmo", () => { d.nao_se_aplica = ""; desenhar(); })));
    return c;
  }
  const rotulos = d.assinado ? "Assinado" : d.aprovado ? "Aprovado" : d.pendencias ? `${d.pendencias} para confirmar` : "Rascunho";
  topo.append(el("span", { className: `estado ${d.aprovado ? "certo" : ""}`, textContent: rotulos }));
  const corpo = el("div", { className: "corpo" });
  c.append(corpo);

  if (d.aprovado) {
    const acoes = el("div", { className: "acoes" },
      el("a", { className: "botao", href: `${caminho}/pdf`, textContent: d.assinado ? "Baixar PDF assinado" : "Baixar PDF" }));
    if (!d.assinado && config.assinatura) acoes.append(botao("Assinar digitalmente", () => assinar(caminho, corpo), "principal"));
    if (!d.assinado) acoes.append(botao("Editar", () => { d.aprovado = false; desenhar(); }));
    corpo.append(acoes);
    if (d.assinado) corpo.append(el("p", { className: "dica", textContent: `Assinado com o certificado de ${d.assinante}.` }));
    return c;
  }

  const area = el("textarea", { value: d.texto, rows: Math.min(26, d.texto.split("\n").length + 5) });
  area.setAttribute("aria-label", `Texto: ${d.titulo}`);
  area.addEventListener("input", () => {
    d.texto = area.value; revisei.checked = false;
    clearTimeout(salvar); salvar = setTimeout(() => tentar(() => api(caminho, "PUT", { texto: area.value })), 800);
  });
  const revisei = el("input", { type: "checkbox" });
  corpo.append(area);
  if (d.apontamentos) {
    const lista = el("ul", {}, ...d.apontamentos.map((a) => el("li", { textContent: a })));
    corpo.append(d.apontamentos.length
      ? el("div", { className: "apontamentos" }, "Confira estes pontos na conversa:", lista)
      : el("p", { className: "dica", textContent: "A segunda leitura não apontou diferenças. Isso não garante que não existam." }));
  }
  corpo.append(el("label", { className: "marcar" }, revisei, el("span", { textContent: "Li o documento inteiro e confirmo o conteúdo." })),
    el("div", { className: "acoes" },
      botao("Aprovar e gerar PDF", async () => {
        clearTimeout(salvar);
        estado = await api(`${caminho}/aprovacao`, "POST", { texto: area.value, revisei: revisei.checked });
        avisar("Documento aprovado.", "certo"); desenhar();
      }, "principal"),
      ...(config.demo ? [] : [botao("Pedir segunda leitura", async () => {
        clearTimeout(salvar);
        await api(caminho, "PUT", { texto: area.value });
        await acompanhar(await api(`${caminho}/conferencia`, "POST")); desenhar();
      })]),
      botao("Refazer rascunho", criar)));
  return c;
}

async function assinar(caminho, corpo) {
  const campo = corpo.querySelector("input");
  try {
    const r = await api(`${caminho}/assinatura`, "POST", { cpf: campo ? campo.value : "" });
    location.href = r.url;
  } catch (e) {
    if (e.status !== 422) throw e;
    if (campo) throw new Error("O CPF informado não é válido.");
    const novo = el("input", { inputMode: "numeric", autocomplete: "off", placeholder: "000.000.000-00" });
    corpo.prepend(el("label", { className: "cpf" }, "CPF do titular do certificado", novo));
    novo.focus();
  }
}

const RETORNOS = {
  ok: ["Documento assinado.", "certo"],
  recusada: ["A assinatura não foi autorizada.", "erro"],
  expirou: ["O pedido de assinatura expirou. Tente de novo.", "erro"],
  mudou: ["O documento mudou depois do pedido. Aprove e assine de novo.", "erro"],
  varios: ["A conta tem mais de um certificado, e esta versão ainda não permite escolher.", "erro"],
  erro: ["Não foi possível assinar. Confira se o certificado é seu e tente de novo.", "erro"],
};

addEventListener("beforeunload", (e) => { if (gravador) e.preventDefault(); });

tentar(async () => {
  config = await api("/api/config");
  $("profissao").replaceChildren(...config.profissoes.map((p) => el("option", { value: p.id, textContent: p.nome })));
  rotulo();
  $("destino-audio").textContent = config.destino_audio;
  $("destino-texto").textContent = config.destino_texto;
  $("faixa-demo").hidden = !config.demo;
  const retorno = RETORNOS[new URLSearchParams(location.hash.slice(1)).get("assinatura")];
  history.replaceState(null, "", "/");
  const anterior = lerId();
  if (!anterior) { mostrar("inicio"); return; }
  id = anterior;
  await acompanhar(await api(base()));
  $("conversa").value = estado.conversa;
  if (estado.documentos.some((d) => d.criado)) { desenhar(); mostrar("documentos"); } else mostrar("conversa");
  if (retorno) avisar(...retorno);
});
