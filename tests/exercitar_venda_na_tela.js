/*
 * A LEITURA DO TERMO DE VENDA NA TELA (04/12).
 *
 * 🔵 Dele: *"será enviado o termo da venda"* · *"busca pelo código do termo"* ·
 * *"se nao encontrar, operador escolhe na tela mas informa ele"*.
 *
 * 🚨 O QUE ISTO EXISTE PARA IMPEDIR: a Venda cair no resumo de veículos. O
 * `desenharLeitura` conta `r.veiculos`, e termo de venda não tem veículo
 * nenhum -- a tela diria "0 veículo(s)" e não diria o produto, a quantidade,
 * nem qual produto do Harmonit casou com o código do termo. O operador geraria
 * a OS às cegas.
 *
 * ⚠️ RODA O SCRIPT DE VERDADE, no molde do `exercitar_operacoes.js`: HTML em
 * 200 e suíte verde já deixaram passar uma tela inteira morta por um `let`
 * repetido. Aqui o `<script>` da página executa.
 *
 * Uso: node exercitar_venda_na_tela.js <operacoes.html>
 */
const fs = require("fs");

const html = fs.readFileSync(process.argv[2], "utf8");

/* 🚨 O QUE NÃO EXISTE NO HTML DEVOLVE `null` -- a mesma régua do exercitador
   vizinho. Mock que inventa elemento para qualquer id aprova tela quebrada. */
/* 🚨 OS IDS SAEM DO PRÓPRIO HTML, como no exercitador vizinho. Minha primeira
   versão listava seis ids à mão e o script estourou no `addEventListener` de um
   sétimo -- e a tentação ali é fazer o `getElementById` devolver nó novo para
   qualquer coisa, que é justamente o mock complacente que aprova tela
   quebrada. Id que não está no HTML continua devolvendo `null`. */
const IDS = [...html.matchAll(/id="([^"]+)"/g)].map((m) => m[1]);
const resultado = { erros: [] };
const nos = {};
function noFalso(id) {
  /* class list COM `toggle`: a pagina usa os quatro, e faltar um estoura o
     script inteiro -- foi o que aconteceu com `toggle`. */
  const classes = new Set();
  return { id, innerHTML: "", textContent: "", value: "", style: {},
           disabled: false, title: "", files: [], checked: false,
           dataset: {},
           classList: {
             add: (c) => classes.add(c),
             remove: (c) => classes.delete(c),
             contains: (c) => classes.has(c),
             toggle: (c, ligado) => {
               if (ligado === undefined) ligado = !classes.has(c);
               if (ligado) classes.add(c); else classes.delete(c);
             },
           },
           addEventListener() {}, appendChild() {}, querySelectorAll: () => [],
           querySelector: () => null, focus() {}, setAttribute() {},
           removeAttribute() {}, options: [], children: [] };
}
for (const id of IDS) nos[id] = noFalso(id);

/* ⚠️ SELETOR NÃO SE CONFERE POR REGEX, então ele ganha nó anônimo ESTÁVEL --
   o mesmo desenho do exercitador vizinho. É diferente de inventar nó para id
   qualquer: id eu sei conferir contra o HTML, seletor não. */
const anonimos = {};
function anonimo(sel) {
  if (!anonimos[sel]) anonimos[sel] = noFalso("__sel_" + sel);
  return anonimos[sel];
}

global.document = {
  getElementById: (id) => {
    if (nos[id]) return nos[id]
    resultado.ids_que_faltaram = resultado.ids_que_faltaram || []
    if (!resultado.ids_que_faltaram.includes(id)) resultado.ids_que_faltaram.push(id)
    return null
  },
  querySelector: (sel) => anonimo(sel),
  querySelectorAll: () => [],
  createElement: () => noFalso("criado"),
  addEventListener() {},
  body: noFalso("body"),
};
global.window = { location: { href: "" }, addEventListener() {} };
global.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
global.sessionStorage = global.localStorage;
global.montarSidebar = () => {};
global.alert = () => {};
global.confirm = () => true;
global.fetch = async () => ({ ok: true, status: 200, json: async () => ({}) });
global.FormData = class { append() {} };
global.setTimeout = global.setTimeout || ((f) => f());

const src = html.split("<script>").slice(1)
  .map((p) => p.split("</script>")[0]).join("\n");

try {
  /* ⚠️ `new Function` e nao `eval`: o escopo fica explicito e o `return` no fim
     entrega as funcoes que eu quero exercitar, sem depender de elas virarem
     globais por acidente. */
  const rodar = new Function(src + "\nreturn { desenharLeitura };");
  const api = rodar();

  /* ── CASO 1: o produto CASOU ──────────────────────────────────────────── */
  nos.leituraResumo.innerHTML = "";
  nos.leituraNaoLidos.innerHTML = "";
  api.desenharLeitura({
    perfil: "venda", termo: "439", data: "02/12/2026",
    cliente_documento: "07.999.837/0002-16",
    item: { codigo: "300031", descricao: "CARTAO RFID", quantidade: 5 },
    produto: { id: 8821, descricao: "CARTAO RFID" },
    itens: [], sem_placas: true, avisos_extracao: [],
  });
  resultado.achou = {
    resumo: nos.leituraResumo.innerHTML,
    caixa: nos.leituraNaoLidos.innerHTML,
  };

  /* ── CASO 2: NAO casou ────────────────────────────────────────────────── */
  nos.leituraResumo.innerHTML = "";
  nos.leituraNaoLidos.innerHTML = "";
  api.desenharLeitura({
    perfil: "venda", termo: "440", data: "03/12/2026",
    cliente_documento: "11.111.111/0001-11",
    item: { codigo: "999999", descricao: "ITEM QUE NAO EXISTE", quantidade: 2 },
    produto: null,
    itens: [], sem_placas: true,
    avisos_extracao: ["Nao achei no Harmonit nenhum produto com o codigo '999999'"],
  });
  resultado.nao_achou = {
    resumo: nos.leituraResumo.innerHTML,
    caixa: nos.leituraNaoLidos.innerHTML,
  };

  /* ── CASO 3: outro perfil NAO cai no caminho da venda ─────────────────── */
  nos.leituraResumo.innerHTML = "";
  api.desenharLeitura({
    perfil: "manutencao_troca", termo: "8952",
    resumo: { veiculos: 3, nao_convencionais: 0, sem_descricao: 0 },
    itens: [], sem_placa: [],
  });
  resultado.outro_perfil = nos.leituraResumo.innerHTML;
} catch (e) {
  resultado.erros.push(String(e && e.message || e));
}

process.stdout.write(JSON.stringify(resultado, null, 2));
