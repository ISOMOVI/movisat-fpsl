# 35 — Cadastros, e o padrão de tela de Cadastros, Contratos e Financeiro

📘 O plano (frases dele, telas, dúvidas respondidas, sequência aprovada) vive em
`Desktop\Financeiro_Direcionamento.md` na máquina dele. Aqui fica **como o
código faz**.

## 1. O padrão de tela (08/12/2026)

🔵 Escolhido por ele no mockup, proposta 3: *"o 3 é o certo - go conclua"*.

- A barra lateral vertical do FPSL continua (grupos, subgrupos, ocultar por clique).
- O **cabeçalho é o do GRID**: busca · botão **Filtros** (abre o painel de
  campos, com contador) · **Ordenar** · linha do **total** com as etiquetas dos
  filtros aplicados, removíveis.
- Grid enxuto + **Abrir**; paginação **10 · 25 · 50 · 100 · Todos, nasce em 10**.
- A ficha abre numa **gaveta lateral, em abas**; o vínculo técnico (código do
  Harmonit, origem da ficha) fica na aba **Vínculos**.
- **Nenhum comentário na tela** — a `tests/conferir_prosa_na_tela.py` cobra
  teto 0 das telas novas.

**Onde está:** `frontend/grade.js` + `frontend/grade.css` (classes `grd-`, para
não colidir com `.pilula`, `.modal__*` e afins, que são escopados por tela).
A tela só declara colunas, filtros (`select`/`texto`/`data`, cada um com seu
`testar`) e ordens; `criarGrade` desenha, filtra, ordena, pagina e **exporta o
CSV da lista filtrada inteira** (não só a página). `criarAbas` e `criarGaveta`
montam a ficha. Busca, filtro e página rodam no navegador sobre a lista toda
(`?todos=1`): ~1.000 linhas não pedem paginação no servidor.

**No padrão:** `CAD_2.2 Empresas e Pessoas` e `CAD_2.3 Parceiros` (08/12).
O resto segue a sequência da seção 7 do plano.

## 2. Empresas e Pessoas — as rotas (`/painel/api/cadastros`)

| rota | o quê |
|---|---|
| `GET /empresas?todos=1` | a lista inteira, sem o `TETO` de 300; cada linha traz `criado_em` e `tem_contrato` (os filtros da tela) |
| `GET /empresas/conferir/{documento}` | 🆕 08/12, **só leitura**: `{documento, ja_cadastrado, no_harmonit:[ficha_do_erp…]}` — consulta o Harmonit **ao vivo** (`ObterClientePorCpfCnpj`). 422 para documento inválido, 502 se o Harmonit não responde |
| `POST /empresas` com `vincular_harmonit: true` | a ficha nasce vinculada: **o servidor relê o ERP** e só vincula se achar **exatamente um** cliente — o id nunca vem da tela. Grava `fonte='harmonit'` e `harmonit_id` |

🔵 A "Nova entidade" (*"valide se o nova entidade bate com os do harmonit se
possivel - via API"*): digita o documento → se o FPSL já tem, oferece abrir; se
o Harmonit tem **um**, mostra e oferece **"Usar estes dados"** (ficha vinculada);
se tem mais de um, mostra os ids e deixa cadastrar do zero; se não tem, ficha
em branco.

`cadastro_harmonit.ficha_do_erp(c)` traduz o cliente do ERP para os campos da
ficha (telefone formatado de `contatoPrincipal.telefone` ou `.celular`).

📏 **O "Responsável"** (🔵 *"é o contato principal do contato cliente
harmonit"*): o `contatoPrincipal` do Harmonit **não tem nome** — só
`telefone`, `telefone2`, `celular`, `email`, `contatoPrincipalId`, e nenhuma
das 91 rotas devolve o contato (swagger lido em 08/12). A coluna mostra o
contato principal por telefone e e-mail. O espelho `harmonit_clientes` ainda
**não guarda telefone** (0 de 961 fichas têm; 7 de 8 clientes do ERP trazem) —
é o passo em paralelo da seção 7 do plano.

Testes: `tests/teste_cadastros.py` (146), seções [15] e [16].
