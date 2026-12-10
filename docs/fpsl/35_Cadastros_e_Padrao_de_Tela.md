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

**No padrão (08/12):** `CAD_2.1 Resumo`, `CAD_2.2 Empresas e Pessoas`, `CAD_2.3 Parceiros` e `CAD_2.4 Interno`.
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

## 3. Interno — a ficha do colaborador (08/12/2026)

🔵 Dele: *"aqui manteremos os cadastros dos colaboradores, então é uma Ficha,
só que interna"* e *"la ficarão controle de logs ocultos por botões com caixa
de dialogo de hora de login e logout por dia e se possivel dados de MicroSIP e
IP e nome maquina"*.

- **Grid:** uma linha por PESSOA — conta do FPSL, atendente do MoviZap ou os
  dois, cruzados pelo e-mail. Colunas Nome · E-mail · Setor · Situação; filtros
  Situação, Sistemas (FPSL e MoviZap / só um), Setor, Time.
- **Ficha (gaveta):** aba **Dados** (logins, estado, times, jornada, ramal +
  setor e observação editáveis) e aba **Acessos** (permissões do FPSL só para
  ler; sistemas e e-mails editáveis, **sem senha**) com os botões **Entradas e
  saídas** e **Máquina e ramal**, que abrem diálogos.
- **Tabela nova `cadastro_interno`** (chave: e-mail em minúscula). 🚨 Não dá
  acesso a ninguém: conceder continua na `CFG_2.1`.
- **Rotas:** `GET/POST /interno/ficha` e `GET /interno/acessos/{atendente_id}?dias=`
  (1 a 90), esta lida do MoviZap pela ponte.
- **De onde vem o log:** o MoviZap não guardava histórico (só o último
  `logou_em`). A **migração 132** criou `atendente_dia` — uma linha por pessoa
  e por dia: 1º login, último login, nº de logins, 1º e último sinal da aba
  (`painel_visto_em`, a cada 55 s) e o IP do login por senha. "Saída" é o
  **último sinal do painel** (não há logout explícito) e a tela a chama de
  "Última atividade". **O histórico começa em 08/12/2026.** Máquina, IP e
  versão vêm do agente do MicroSIP (`agente_ligacao`).
- Testes: `teste_cadastros` seção [17] (158 no total), `teste_roteadores_painel`
  (182), `teste_ponte_interno_0812` no MoviZap.

## 4. O telefone do contato principal (08/12/2026)

🔵 Resposta 3 dele: *"isso mesmo"* (guardar o telefone e usar e-mail + telefone
como contato). O espelho `harmonit_clientes` ganhou `telefone` (ALTER se faltar),
gravado por `cadastro_harmonit.telefone_do_contato` (fixo, ou celular sem fixo,
`(ddd) numero`); o "Preencher do que já se sabe" leva para a ficha com
`COALESCE` — espelho sem telefone não apaga o da ficha; ficha manual não é
tocada. 📏 Rodado em 08/12 ~21:11: fichas com telefone **0 → 823 de 963**;
espelho 836 de 962 com telefone; 2 clientes novos do ERP. Cópia das duas
tabelas antes: `data/cadastro_empresa_antes_telefone_0812.sql` e
`data/harmonit_clientes_antes_telefone_0812.sql`. Teste: `teste_cadastros` [16b].

## 5. 08/12, noite — telas limpas, Gerar na grade padrão, Caio → Thiago

- 🔵 *"ainda tem lixo nas telas... limpe-as"*: a varredura de prosa lê o HTML
  ESTÁTICO e não via o texto que o SCRIPT desenha (o topo da Contas a Receber
  tinha 7 frases). Limpo: topo da CAR vira 4 números (mensalidade do contrato,
  cobrado, recebido, em aberto), espelho e lote só com dado; frases tiradas da
  Movimentação, Gerar, Conferência e Técnicos. Dinheiro com separador de milhar.
- 🔵 *"esse nao é o grid que pedi"*: a **Gerar** usa a grade padrão (busca,
  Filtros, Ordenar, 10, Abrir) com a coluna **No lote** e incluir/tirar na
  ficha; marcar em massa no rodapé. 🚨 O `carregar()` escrevia "Carregando…"
  no contêiner da grade e a apagava — consertado.
- 🔵 *"ainda tem nome de Caio aparecendo no painel"* (decisão de 08/12: *"Editar
  onde aparece caio para Thiago"*): os **55** lotes de `operacoes_lote.usuario`
  passaram de `Caio` a `Thiago` (cópia: `data/operacoes_lote_caio_antes_0812.json`),
  e a conta antiga do MoviZap (atendente **28686**, inativa) virou nome `Thiago`,
  login `Thiago_antigo`, e-mail vazio (cópia no MoviZap:
  `/home/claude/backups/atendente_28686_antes_0812.json`, fora do git). A empresa cliente "CAIO COLUCI" é
  cliente, e fica.


## 6. 09/12/2026 — a mescla do Cadastro com o MoviZap (backend)

🔵 Dele, 08/12: *"deve permanecer em FPSL porém acessado pelo movizap"*. O FPSL
é a base oficial de entidades; o `cliente` do MoviZap passa a ser espelho dela.
O lado do MoviZap está em `movizap_painel/docs/19_Mescla_Cadastro.md`.

**2.2a: o Cadastro se atualiza sozinho.** `scripts/cadastro_diario.py` roda em
cron às 05:20 e às 17:20 e grava em `~/logs/fpsl_cadastro_diario.log`.
- Chama as MESMAS funções dos botões "Atualizar espelho" e "Preencher do que já
  se sabe" (`atualizar_espelho` e `semear_empresas`), com
  `atualizado_por = 'rotina-cadastro'`.
- Ficha `manual` continua preservada.
- Espelho que falha não roda a semeadura.
- Primeira rodada (09/12, 12:01):
  - espelho 962 → 962 (o contador do ERP também dava 962);
  - 921 fichas atualizadas, 0 criadas, 41 sem documento no espelho;
  - base de 963 fichas: 912 `harmonit` e 51 `contrato`.

**2.2b: `GET /api/cadastro/entidades[?desde=ISO]`.** Fica em `fpsl_weso/routers/cadastro_ponte.py`.
- Chave `X-Ponte-Key` (`verificar_segredo`), **só leitura**.
- Devolve `{entidades:[{documento, tipo_pessoa, razao, fantasia, email,
  telefone, cidade, uf, harmonit_id, ativo, origem, situacao, atualizado_em}], total}`.
- `origem` é a `fonte` da ficha (`harmonit`, `contrato`, `manual`).
- Teste: `tests/teste_cadastro_ponte_0912.py`. Ele PEDE a rota ao app real,
  porque router incluído não aparece em `app.routes`.

⚠️ **O CNPJ alfanumérico não entra aqui:** `cnpj` guarda só dígitos, e a
Pastelaria Velasco (`WQ0P6GLD000108`) fica sem ficha. Pendente.


## 🆕 09/12/2026 — documento escrito no nome (decisão dele: "2 sim")

Regra: tirar do nome o documento escrito nele **só quando é IGUAL ao documento
da ficha** (prova por valor). Função `cadastro_tabelas.nome_sem_documento`,
aplicada na **semeadura** (`cadastros_router.semear_empresas`, nos dois ramos:
espelho do Harmonit e contrato) — é ela que reescreve a razão a cada rodada
(05:20/17:20), então limpar só a ficha deixaria o número voltar. Ficha
`fonte='manual'` continua preservada. Nome que é SÓ o documento não vira vazio.
Teste: `tests/teste_nome_sem_documento_0912.py`.
- 📏 Medido 09/12: pela regra, **1 caso** nas três camadas ("Fabiano Araújo
  97193054368", espelho do Harmonit) — limpo no FPSL e no MoviZap (cliente
  1413); cópia em `~/backups/nome_com_documento_antes_2026-12-09.json`. O
  Harmonit NÃO foi escrito (o nome lá continua com o número; a semeadura limpa
  na entrada).
- Os "50" do levantamento eram números de qualquer tipo no nome. Ficaram, em
  `Desktop\clientes_numero_no_nome_091226.md`: **48** com número DIFERENTE do
  documento (em geral o CPF do dono no nome da empresa), **5** MEI com a raiz do
  CNPJ (parte da razão social do MEI) e **1** ficha sem documento.
