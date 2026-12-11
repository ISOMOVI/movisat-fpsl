# Pareamento — fase 1 (só leitura), 10/12/2026

Pedido dele (10/12): *"19 e 4 ok, go"* — foco em **ter o dado certo**, e para as 60 placas que a planilha encerrou: *"cruzar com o histórico de OS para ver o que foi feito desde a data da planilha e assim já apurar as movimentações dos contratos"*.

Nada foi gravado em lugar nenhum. Todas as consultas foram de leitura (FPSL em modo `ro`); os scripts temporários foram apagados da VPS.

---

## 1. As fontes (lidas nas definições, não supostas)

| # | o quê | onde | quanto | data que vale |
|---|---|---|---|---|
| 1 | **Planilha** (carteira, 286 arquivos) | `carteira_placa` (estado da linha), `carteira_executado` (competência a competência), `carteira_ficha` (ENTRA · SAI · FIM_CARNE · VALOR) | 2.207 linhas · 24.877 competências | os arquivos são cópias de 02/12; **a data que vale é por linha**: a competência em que a planilha parou (`FIM_CARNE`/`SAI`) ou a última já cobrada. Última competência cobrada no geral: **2026-11** |
| 2 | **Contrato** | `contrato_placa` (estado por placa: ATIVA · EM_AVISO_PREVIO · RESCINDIDA · SUBSTITUIDA), `contrato_evento`, `contrato_termo` | 6.812 placas · 4.599 termos | `contrato_placa.desde` e `contrato_termo.assinado_em`. ⚠️ **Os termos param em 08/10/2026** e **1.543 não têm data** |
| 3 | **OS** | `os_historico` (OS que passaram pelo FPSL, com a placa e o equipamento dentro) e as operações do FPSL (`operacoes_lote`/`passo`) | 759 OS (08/2022 a 10/12/2026) · 227 operações (21/08 a 10/12/2026) | data da OS / da operação. ⚠️ **Não é o histórico inteiro do Harmonit** |
| 4 | **Equipamento** | `weso_equipamentos` (placa → número do rastreador), `harmonit_veiculos` (placa → cliente no Harmonit), `rastreadores` | 1.998 · 9.114 · 4.033 | ⚠️ o retrato da WESO no banco é de **02/07/2026**; a conferência ao vivo de 09/12 não foi gravada (só o resultado no `carteira_nao_gerou_091226.md`) |

## 2. A chave do pareamento, medida

| # | chave | cobertura nas 2.207 linhas da planilha | resultado |
|---|---|---|---|
| 1 | **rastreador** (número do equipamento) | 1.691 linhas têm rastreador na WESO de julho | **não serve de chave entre planilha e contrato hoje**: nenhum dos dois guarda o rastreador, e nas 295 que não casam pela placa ele juntou **0 pares**. Serve para conferir equipamento, não para parear — e só com a WESO atual |
| 2 | **chassi** | 66 linhas são chassi | 26 casam com o contrato; 40 ficam sem par |
| 3 | **placa** (a chave do próprio FPSL, com equivalência Mercosul) | 1.984 linhas têm placa | **1.689 casam** com o contrato do mesmo cliente (85%), 7 casam em outro cliente, 288 não casam |
| 4 | sem placa | 223 linhas `(em branco)` | não pareiam por chave nenhuma |

📏 Achado de dado errado: **4 rastreadores aparecem em 2 placas ativas** ao mesmo tempo no contrato.

## 3. A classificação (planilha × contrato × prova datada depois da planilha)

Régua: **(a) confere** = a planilha cobra e o contrato está ativo, ou a planilha parou e o contrato também · **(b) mudou depois, com prova** = termo assinado, operação do FPSL ou OS **com data depois** do corte da linha · **(c) sem explicação** = nenhuma prova depois.

| # | grupo | linhas | leitura |
|---|---|---|---|
| 1 | **(a) confere** | **1.392** (63%) | planilha e contrato dizem o mesmo |
| 2 | **(b) planilha parou, contrato ativo — mudou depois** | 31 | o contrato foi renovado, transferido ou trocado depois: o contrato está mais novo |
| 3 | **(c) planilha parou, contrato ativo — sem prova depois** | 89 | ver §4 (é o grupo das 120 placas) |
| 4 | **(b) planilha cobra, contrato inativo — mudou depois** | 8 | ex.: substituição termo 8967 (OS 17166, 02/12) |
| 5 | **planilha cobra, contrato inativo — inativação ANTES da última cobrança** | **126** | o contrato rescindiu/substituiu (com termo e data) e **a planilha seguiu cobrando**. Ex.: FXK 2I98 rescindida em 25/02/2022 (termo 8760), cobrada até 2026-11. **(revisto 10/12)** pelo conceito dele, sem placa ativa não há cobrança: aqui o dado certo é o do contrato — **cobrança indevida**, salvo onde a WESO ainda mostra o veículo (§7.3) |
| 6 | **(c) planilha cobra, contrato inativo — contrato sem data** | 51 | não dá para saber quem está certo sem o termo |
| 7 | **(b) placa fora do contrato do cliente — com prova** | 14 | ex.: rescisão termo 8355 (operação 18/09), upgrade termo 8961 (02/12) |
| 8 | **(c) placa da planilha fora do contrato do cliente** | 281 | 117 placa, 135 "outro" (isca, código), 40 chassi; **4 parecem digitação** (SVJ 7H67 × SVJ7H47; IDW670… × 1DW670…; GEOPROBE 6620 × 6610; MIP 1 × MIP2) |
| 9 | **(c) linha sem placa na planilha** | 223 | precisa da placa vinda da planilha original |
| 10 | **contrato ativo sem linha na planilha** (clientes que TÊM planilha) — com movimento depois | 8 | ex.: TMF6D93 ativa no contrato, mas rescisão termo 8975 em 03/12 → **contrato desatualizado** |
| 11 | **contrato ativo sem linha na planilha — sem explicação** | 480 | placas que o contrato diz ativas e a planilha não cobra |

Exemplos (5 por grupo, quando há): `(a)` CFZ 4B06, DSW 4J03, ERF 1153, FFA 6413 (cnpj 00265252000142, cobrando e ATIVA) · FEE 2310 (CALADA e RESCINDIDA) — `(b) cobra×inativo` ENZ 4177, ETB 7324 (substituição termo 8967, 02/12), ETB 7325 (OS 17166), EVK 1236 (ressarcimento 23/11), GZP 8D54 (rescisão termo 8937, 04/11) — `(c) fora do contrato` FKJ 2244, FFH 9517, FKF 9024, TXU 1E23, TXU 1E24 — `(c) contrato sem data` ERF 0325, BWP 5138, NRZ 1E87, OOJ 3037 (termo 2604 sem data) — `contrato ativo sem planilha` B32635, 1DW670GXVEC665197, B10217, BW212D-40, ASC100 (cnpj 26388566000126).

## 4. As 120 placas encerradas pela planilha — e as 60 com rastreador instalado

🚨 **O achado que muda a leitura:** das 120, **102 estão CALADA** (o carnê terminou) e só 18 ENCERRADA (cancelada). **Nas 60 com rastreador instalado, 58 são CALADA.** A planilha parou de cobrar porque as parcelas acabaram, **não porque o cliente saiu** — e o contrato continua ATIVO e o equipamento continua no veículo. **(revisto 10/12)** Pelo conceito dele, **carnê terminado não encerra contrato**, e placa ativa é placa cobrável: as que seguem ativas no contrato E na WESO de hoje são **placa ativa sem cobrança** (§7.3).

As 60, pela prova e pelo termo mais recente:

| # | grupo | placas | o que significa | exemplos |
|---|---|---|---|---|
| 1 | **prova depois do corte** | 8 | ver abaixo, caso a caso | DOT0C95, ROI9F62, PUD7B86, QSZ0I97, EMU0I04, FQO2G08, GCA3A82, GFA2I18 |
| 2 | **termo em 2026** (contrato vivo, aditado/renovado neste ano) | 6 | **a planilha ficou para trás**: o contrato foi renovado e o carnê não | EPW0I21 (upgrade 8741, 19/06), FBI8A36 (upgrade 8687, 04/09), GFW9A88 (upgrade 8638, 20/03), EPV4B03 e GDY3A20 (MAGARIO, 05/03) |
| 3 | **último termo em 2025** | 19 | carnê terminou ~1 ano depois do último termo; sem renovação registrada | TEE3D78 (CAVAN ROCBRA), COP7E89, EVK2D03, FZM6J93, GGW5I64 (ECOMIX) |
| 4 | **último termo antes de 2025** | 25 | contrato antigo, carnê terminou, equipamento ativo — **monitorado sem cobrança** | DPE9F65, FQK1G92, ROF3I24, FEU8D97, QBG4J15 |
| 5 | **sem termo datado** | 2 | não dá para datar | FEN1C57, FNJ3H55 (PARTY TO GO) |

As 8 com prova depois do corte:
1. **DOT0C95** (CAVAN PRÉ-MOLDADO) e **ROI9F62** (CAVAN ROCBRA): **rescisão assinada em 01/10/2026** (termos 8880 e 8873) — ~~a planilha está certa e o contrato está desatualizado~~ **(revisto 10/12: ERRADO — eu li uma linha só.** As duas têm uma linha antiga em aviso prévio (8880/8873) e uma linha NOVA ativa desde 15/09 (termos 8864/8870; a ROI9F62 passou de um CNPJ da CAVAN para o outro). A planilha diz o mesmo (antiga ENCERRADA, nova COBRAVEL) e a WESO de hoje tem as duas. Contrato e planilha estão coerentes; ver §7.5.)
2. **QSZ0I97** (F.M.T. INDUSTRIAL): substituição termo 8884 em 01/10 — o contrato já reflete (ATIVA desde 01/10).
3. **PUD7B86** (ELITE TRANSPORTES): **transferência para novo titular**, termo 8973, operação de 08/12 — o titular mudou.
4. **EMU0I04, FQO2G08, GCA3A82, GFA2I18** (TRZ COMERCIAL): troca de equipamento em 16/11 e **upgrade termo 8961 em 02/12** — contrato vivo; **a planilha deveria voltar a cobrar**.

## 5. O que eu NÃO consegui medir, e por quê

1. **O histórico inteiro de OS do Harmonit** — o FPSL guarda só as 759 OS que passaram por ele e as 227 operações desde 21/08. Para as 52 das 60 sem prova (e as 291 sem par), só a consulta ao Harmonit por placa responde; não fiz, por parcimônia (o pool do Harmonit cai sob carga).
2. **A WESO de hoje** — o banco tem o retrato de 02/07; a leitura ao vivo de 09/12 não foi gravada. Por isso o rastreador não pôde servir de chave.
3. **Termos depois de 08/10/2026** — não estão no contrato (há termos do FPSL de novembro e dezembro, como 8937, 8943, 8961, 8967, 8973, 8975, que aparecem só nas operações). E 1.543 termos não têm data.
4. **O valor em R$** de cada grupo — fica para a fase 2, quando o destino de cada grupo estiver decidido.
5. **Se os 3 clientes do Harmonit com nome diferente do nosso** (ex.: DPE9F65 — NILZA DAL BO × DAL'BO ALAMBRADOS) são transferência ou só nome — o Harmonit guarda o id do cliente, não o documento, nesta tabela.

## 6. Dúvidas (numeradas, por tipo)

**A. Informação que só você tem**
1. Quando o **carnê termina** (CALADA), o contrato termina junto, ou a mensalidade deveria continuar (renovar o carnê)? Isso decide 102 das 120 linhas — e 58 das 60 com rastreador.

**C. Autorização para executar (tudo só leitura)**
2. Consultar no Harmonit, **ritmado e fora do horário**, as OS por placa das 52 (das 60) sem prova — e, em seguida, das 291 sem par?
3. Ler a **WESO ao vivo** (retrato de hoje, gravado só em arquivo) para refazer o rastreador como chave e conferir os 4 rastreadores em 2 placas?
4. Investigar por que o **contrato parou de receber termos em 08/10** (a carga/motor do contrato), sem alterar nada?

**D. Decisão**
5. As **126 linhas** que a planilha cobrou **depois** de o contrato registrar rescisão/substituição com termo assinado: o dado certo é o do contrato (parar de cobrar) ou o da planilha? (Hoje a regra "a planilha é a lei" cobra.)
6. As rescisões assinadas e ainda ATIVAS no contrato (**DOT0C95, ROI9F62**, e o TMF6D93 rescindido em 03/12) entram na fase de **escrita** (atualizar o contrato) quando a fase 2 estiver aprovada?

---

## 7. Fase 1b — respostas dele (10/12)

Tudo só leitura. O arquivo de veículos foi copiado para o `/tmp` da VPS, lido e apagado; os scripts também. A única marca deixada foram **2 linhas de log de chamada** no banco do FPSL: o próprio cliente do Harmonit registra cada leitura, e foram as 2 leituras de OS usadas para medir o custo.

### 7.1 O conceito, aplicado
🔵 *"o fato do contrato não ter mais placas ativas não encerra ele. O fato de não ter placas ativas indica que não há mais cobranças, são coisas diferentes."*
- Contrato ≠ placa ativa. **Carnê terminado (CALADA) não encerra contrato.**
- **Placa ativa = placa que se cobra**; sem placa ativa, sem cobrança.
- O saldo de placas é **líquido** pelos termos (700 entram, 699 saem = saldo 1).

A pergunta da fase 1 ("a mensalidade continua depois do carnê?") estava mal posta. A revisão abaixo usa esta régua.

### 7.2 (C2) A "função de histórico de OS" do FPSL, e a proposta
- **O que é:** o painel **Histórico de OS** (`painel/routers/os_scan_router.py`). Ele varre o Harmonit **uma OS por número**, só para frente a partir da 16450 (24/07/2026), e guarda cada uma em `os_historico` com oficina (placa e equipamento), termo, situação e técnicos. Hoje são **759 OS (16450 a 17220)**. A aba é `os_historico`, e o checkpoint é editável.
- **Por que não é instantâneo:** a API do Harmonit **não lista OS por placa nem por cliente**, só por número. Não existe atalho por placa; o atalho é **varrer para trás**, por número.
- **Custo medido** (2 leituras): **0,2 a 0,8 s por OS**. A numeração anda cerca de 2.000 OS por ano: a OS 13000 é de 09/2024, a 15000 de 09/2025 e a 16450 de 07/2026.
- **Proposta:**
  1. Varrer da **OS 13000 à 16449** (cerca de 3.450 leituras, setembro de 2024 até a primeira OS já guardada). Se a data da planilha de algum cliente for anterior, estende-se depois.
  2. **Ritmo:** 1 leitura a cada 1,5 s, **fora do horário (20:00 às 06:00)**, em 4 blocos de cerca de 900 (aproximadamente 23 min cada). Para no primeiro sinal do disjuntor do Harmonit ou depois de 5 falhas seguidas. Hoje o FPSL já faz cerca de 1.700 leituras por dia de dia; isto soma cerca de 900 por noite.
  3. **Gravar numa tabela separada** (`os_historico_antigo`), e **não** em `os_historico` nem no checkpoint, que alimentam a varredura de 5 min e o painel da Operação: mexer neles faria a varredura voltar para trás.
  4. Ligar OS → placa pela oficina (`veiculoPlaca`) e pela descrição, e OS → termo pelo `termo_da_descricao`, que já existe. Daí sai a prova datada de cada uma das 52 sem prova e das 291 sem par.
- **O que não cobre:** OS sem oficina e sem placa na descrição (texto livre antigo) não ligam a placa nenhuma; fica medido quantas são.

### 7.3 (C3) O arquivo `veiculos_2026-12-10_11-15.xls`
- **O que é:** exportação de veículos da **WESO** (tabela HTML com extensão `.xls`), de 10/12 às 11:15.
  - **1.900 veículos** (1.873 placas distintas, 1.713 com formato de placa), 276 razões sociais.
  - **Colunas:** Placa, Apelido, Razão Social, Nome Fantasia, Perfil (FULL MANAGER 1.003, SMART 444, PRÓ 267…), Numero de Série, Rastreador, Grupo de Eventos, Telefone, Operadora, IccId, Apn, Marca, Modelo, Data Cadastro, Acessórios (vazia).
  - ⚠️ **"Rastreador" é o MODELO** (21 valores). O número do aparelho é **"Numero de Série"** (1.882 distintos). Só uma série aparece em várias placas, e é um balde de cadastro provisório (ADEFINIR…, TERMO3367, ABC1234 e mais 12 placas reais).
  - O arquivo **não tem CNPJ**: o cruzamento é por placa.
  - A série serve para conferir equipamento, mas **não serve de chave contra contrato e planilha**: nenhum dos dois guarda a série.
- **Os grupos separados pela WESO de hoje** (por placa e só formato de placa; por isso os números não são iguais aos da §3, que contou linhas da planilha dentro de cada cliente):

| # | grupo | placas | na WESO hoje | fora da WESO | leitura com o conceito |
|---|---|---|---|---|---|
| 1 | planilha cobra e contrato ativo | 1.151 | 721 | **430** | as 721 conferem. As **430 são cobradas e ativas no contrato, mas não estão na WESO**: outra plataforma, ou equipamento que saiu? (dúvida A1) |
| 2 | **planilha cobra e contrato inativo** (os 185 da §3) | 168 | 38 | **130** | **130: cobrança sem placa ativa** → o dado certo é o contrato (parar de cobrar). **38: a WESO ainda monitora** → contrato desatualizado ou faltou retirar da WESO |
| 3 | **planilha parou e contrato ativo** (as 120) | 120 | **60** | 60 | **60: placa ativa sem cobrança** (59 são CALADA): o carnê acabou e a placa não. **60 fora:** a placa saiu e o contrato não registrou (os termos de saída depois de 08/10 não entram, §7.4), ou outra plataforma |
| 4 | contrato ativo sem linha na planilha (todos os clientes) | 1.140 | **187** | 953 | **187: placa ativa sem cobrança.** 953 fora: contrato desatualizado, ou cliente sem planilha, ou outra plataforma |
| 5 | placa da planilha fora de todo contrato | 113 | 71 | 42 | 71 monitoradas sem contrato: falta termo, ou a placa mudou |

### 7.4 (C4) Por que o contrato "parou" em 08/10
**Ele nunca foi alimentado de forma contínua.**
- Os **4.599 termos** de `contrato_termo` são **todos `origem = 'carga'`**: uma carga histórica única (`painel/contratos_carga.py`, etapa C5) rodada em **13 e 14/10**, a partir da auditoria dos PDFs (Termos Harmonit × Clicksign). O último termo é o nº **8916**, e o último assinado é de 08/10. "Parou em 08/10" é só a data de corte da carga.
- Depois disso, a única entrada é o envio manual do PDF na tela de Contratos (`POST /painel/api/…/gravar`, que grava com outra origem), e ele **nunca foi usado** (0 termos).
- As operações do FPSL que **geram** termo novo (8937, 8943, 8961, 8967, 8973, 8975…) não o registram no contrato. A carga é idempotente ("rodar de novo é seguro").
- Isso explica parte do grupo 3 (fora da WESO) e o TMF6D93.

### 7.5 (D6) DOT0C95, ROI9F62, TMF6D93
| placa | WESO hoje | contrato | planilha | leitura |
|---|---|---|---|---|
| DOT0C95 | **sim** (SMART, cadastrada em 06/10) | antiga EM_AVISO_PREVIO (termo 8880) + **nova ATIVA desde 15/09 (termo 8864)** | antiga ENCERRADA + nova COBRAVEL | **ativa de verdade**: re-contratada. Coerente |
| ROI9F62 | **sim** (SMART) | antiga EM_AVISO_PREVIO em outro CNPJ da CAVAN (8873) + **nova ATIVA desde 15/09 (8870)** | antiga ENCERRADA + nova COBRAVEL | **ativa de verdade**: passou de uma CAVAN para a outra. Coerente |
| TMF6D93 | **não** | ATIVA (termo 7244, 2025) | — | **rescindida de fato** (termo 8975, 03/12, e saiu da WESO); o contrato não sabe, porque o termo 8975 não entrou (§7.4) |

### 7.6 Dúvidas (numeradas, por tipo)

**A. Informação que só você tem**
1. A WESO é a **única** plataforma de rastreamento? O contrato tem 2.763 placas ativas e a WESO tem 1.900 veículos; **430 placas cobradas e ativas no contrato não aparecem na WESO**.
2. A exportação de veículos da WESO traz **todos** os veículos cadastrados ou só os ativos? Veículo retirado sai da WESO?

**C. Autorização para executar**
3. Posso rodar a varredura para trás das **OS 13000 a 16449** (cerca de 3.450 leituras, 4 noites, 20h às 6h, numa tabela separada, sem tocar no painel da Operação)?

**D. Decisão**
4. Como os termos novos passam a entrar no contrato: **(a)** o FPSL registra o termo quando a operação o gera ou assina; ou **(b)** repetir a carga da auditoria periodicamente?
5. As **130 placas que a planilha cobra sem placa ativa** (contrato inativo e fora da WESO): param de ser cobradas na fase de correção?
6. As **60 + 187 placas ativas na WESO e no contrato sem cobrança**: entram na cobrança?
