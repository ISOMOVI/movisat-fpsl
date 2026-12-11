# Placas ATIVAS na WESO sem cobrança — lista para conferir (10/12/2026)

Pedido dele (10/12): *"6+187 acho que sim"*, em resposta a "as 60 + 187 placas ativas na WESO e no contrato sem cobrança: entram na cobrança?" (`pareamento_fase1_101226.md` §7, dúvida 6).

**Nada foi gravado.** Leitura do `fpsl.db` em modo só-leitura + o arquivo da WESO `veiculos_2026-12-10_11-15.xls` (só os veículos ativos). A simulação do caminho que já existe rodou numa cópia do banco, apagada no fim.

## 1. Resumo

| | número |
|---|---|
| linhas (cliente × placa) | **329** em **92 clientes** |
| grupo "planilha parou" (a placa tem linha na planilha, nenhuma COBRÁVEL) | 104 — **100 CALADA** (carnê terminou), o resto ENCERRADA |
| grupo "sem linha na planilha" | 225 |
| com valor proposto | **193** — soma **R$ 17.039,74 por mês** |
| sem preço | **136** (o cliente não tem nenhuma placa cobrável na planilha) |
| de onde vem o valor | 104 = o que a planilha cobrava desta placa · 32 = valor único do cliente · 57 = o valor mais comum do cliente (o cliente tem preços diferentes) · 136 sem preço |

**Regra da lista (reproduzível):** placa `ATIVA` em `contrato_placa` **e** presente na WESO de 10/12 **e** sem nenhuma linha `COBRAVEL` em `carteira_placa` (de qualquer cliente).

⚠️ **Não são 60 + 187.** Contando como a §7.3 contou (placa distinta, só formato de placa), dá **101 + 221**. A §7.3 separou o grupo "planilha parou" pelas categorias da §3 (por cliente); aqui a régua é a de cima, em qualquer cliente. Não reconstruí a contagem antiga: **esta lista é a medida que se repete.** Ela inclui ainda 5 identificadores sem formato de placa (chassi/outro) e 4 placa(s) em dois contratos (DPE9565, DPE9F65, PUD7186, PUD7B86).

## 2. Como uma placa entra na cobrança hoje — e por que nenhum caminho serve

A pré-fatura cobra as linhas `COBRÁVEIS` da `carteira_placa` (**a planilha é a lei**, desde 09/12). Uma placa só passa a ser cobrada se ganhar uma linha COBRÁVEL ali. Os caminhos que escrevem nela:

| # | caminho | serve para estas? | medido |
|---|---|---|---|
| 1 | **reaplicar o termo** (`carteira_inventario.aplicar_termo`, o que todo termo novo roda) | **não** | simulei os 189 termos vigentes numa cópia: as 329 entram, mas **287 sem valor** (ele não usa o valor antigo da planilha), e mexe **fora da lista**: 64 linhas novas, 19 encerramentos/situações, 6 valores, 532 fichas |
| 2 | **Pareamento** (`POST /painel/api/car/pareamento`) | **não** | a tela só oferece linha da planilha cuja placa **não** está ativa no contrato; estas estão ativas. A rota aceitaria, mas seria usar o pareamento para outra coisa |
| 3 | **preço por termo** (`POST /painel/api/car/termo/{id}/preco`, `car_evento`) | **não** | é degrau de valor de linha que já existe; não cria linha cobrável |
| 4 | **nova carga da planilha** | sim, fora do sistema | ele acrescenta as linhas na planilha e recarrega |

### Proposta (não feita — é rota nova)

Ação **"Entrar na cobrança"** na tela do cliente (Financeiro), por placa ou em lote:

1. **Rota:** `POST /painel/api/car/inventario/entrar` `{cnpj, placa_contrato, valor, competencia_inicio, motivo}` + o Desfazer, como o do pareamento.
2. **Regra:** só placa sustentada no contrato (`ATIVA`/`EM_AVISO_PREVIO`) e sem linha COBRÁVEL; valor obrigatório (nunca 0); motivo obrigatório; grava `carteira_placa` COBRÁVEL (fonte `operador`) + ficha `ENTRA` com autor. Valor sugerido = a coluna "valor proposto" desta lista, editável.
3. **Testes:** entra e aparece na pré-fatura da competência; recusa sem valor, recusa já cobrável, recusa não sustentada; repetir não duplica; Desfazer volta ao estado anterior; e a trava de contagem de rotas do `car_router` ganha +1.

## 3. Dúvidas (por tipo)

**A. Regra**
1. Entram **a partir de qual competência**: a próxima (01/2027) ou retroativo (desde que a planilha parou / desde a ativação)?
2. As **100 CALADA** (carnê terminou e a placa segue na WESO): a mensalidade continua com **o mesmo valor do carnê**?
3. **2 placas de termo EMPRÉSTIMO/TESTE** (CAT0318DLSGB30031 · BLOMIX LOCACOES E SERVICOS LTDA, DPE9565 · DAL'BO ALAMBRADOS E TRANSPORTES - EIRELI): ficam fora?

**B. Valor**
4. **57 placas** levaram o valor **mais comum do cliente**, que tem preços diferentes (M TRANS TRANSPORTE E LOGISTICA LTDA (9), MEGAGEO ENGENHARIA DE FUNDACOES LTDA (4), BRTELECOM COMERCIO E SERVICOS INTEGRADOS LTDA (3), CICERO & CICERA TRANSPORTES EIRELI (3), DIAMANTE COMERCIO DE TINTAS LTDA (3), MOTO HELP ENTREGAS RAPIDAS LTDA (3)…): aceita ou confere uma a uma?
5. **136 sem preço** — o cliente não tem placa cobrável na planilha e o `contrato_item` não tem valor em nenhuma linha. Maiores: COMERCIAL ECOMIX LTDA (28), TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA (23), SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA (18), MAGARIO DISTRIBUIDORA DE FRUTAS LTDA (12), CONDOMINIO VINHAS DA VISTA ALEGRE (10), ALLERE INTERIOR COMERCIO DE DISPOSITIVOS MEDICOS IMPLANTAVEI (7). De onde vem o preço?

**C. Dado**
6. **5 placas** cuja última linha na planilha é de **outro cliente** (transferência sem termo?): PGT6726 → A_L_O TRANSPORTES LTDA, DPE9565 → DAL'BO ALAMBRADOS E TRANSPORTES - EIRELI, SWY4C16 → PARTY TO GO LOCACOES LTDA, TMG9D15 → PARTY TO GO LOCACOES LTDA, PUD7186 → TRANSLUZ TRANSPORTES EIRELI - EPP.

**D. Execução**
7. Aprova a ação "Entrar na cobrança" (§2), ou prefere acrescentar as linhas na planilha e recarregar?

## 4. Por cliente

| cliente | CNPJ | placas | planilha parou | sem linha | sem preço | valor mensal proposto (R$) |
|---|---|---:|---:|---:|---:|---:|
| COMERCIAL ECOMIX LTDA | 15367263000100 | 42 | 14 | 28 | 28 | 1.178,60 |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | 07999837000216 | 37 | 25 | 12 | 12 | 2.096,47 |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | 24572487000145 | 23 | 0 | 23 | 23 | — |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | 05102015000184 | 18 | 0 | 18 | 18 | — |
| CONDOMINIO VINHAS DA VISTA ALEGRE | 54152715000199 | 10 | 0 | 10 | 10 | — |
| M TRANS TRANSPORTE E LOGISTICA LTDA | 26137632000195 | 9 | 0 | 9 |  | 753,94 |
| TRZ COMERCIAL LTDA | 11287456000362 | 8 | 6 | 2 | 2 | 495,36 |
| ALLERE INTERIOR COMERCIO DE DISPOSITIVOS MEDICOS IMPLANTAVEI | 07196307000159 | 7 | 0 | 7 | 7 | — |
| OPERATOR ASSESSORIA E ANALISES AMBIENTAIS LTDA | 00022416000100 | 7 | 0 | 7 | 7 | — |
| SP INTELIGENCIA DIGITAL LTDA | 19652495000161 | 7 | 7 | 0 |  | 577,92 |
| J_L CUSTODIO FLORES LTDA | 30708797000147 | 6 | 6 | 0 |  | 437,48 |
| CIM AUTOMACAO LTDA | 66800798000164 | 5 | 0 | 5 |  | 399,50 |
| DIVERSA DISTRIBUICAO, COMERCIALIZACAO E LOCACAO LTDA | 15812752000124 | 5 | 3 | 2 | 2 | 167,11 |
| ELITE TRANSPORTES EIRELI | 31679653000172 | 5 | 5 | 0 |  | 434,17 |
| PARTY TO GO LOCACOES LTDA | 28257162000552 | 5 | 4 | 1 |  | 364,57 |
| FIRST S_A | 00802235000792 | 4 | 0 | 4 | 4 | — |
| L ORSA MODAS E CONFECCOES LTDA | 46046876000170 | 4 | 0 | 4 | 4 | — |
| MEGAGEO ENGENHARIA DE FUNDACOES LTDA | 11983933000162 | 4 | 0 | 4 |  | 272,47 |
| ADIAESP - Assoc_ dos Distrib_ de Ins_ Agríc_ do Est_ de SP | 06916486000199 | 3 | 0 | 3 |  | 239,70 |
| BRTELECOM COMERCIO E SERVICOS INTEGRADOS LTDA | 07787973000161 | 3 | 0 | 3 |  | 336,46 |
| C M R INDUSTRIA E COMERCIO LTDA | 61558037000124 | 3 | 0 | 3 |  | 209,70 |
| CAVAN ROCBRA INDUSTRIA E COMERCIO DE PRE MOLDADOS DE CONCRET | 12411822000144 | 3 | 3 | 0 |  | 217,11 |
| CICERO & CICERA TRANSPORTES EIRELI | 33384666000140 | 3 | 0 | 3 |  | 261,92 |
| DIAMANTE COMERCIO DE TINTAS LTDA | 59738088000196 | 3 | 0 | 3 |  | 278,97 |
| FAZENDA DA TOCA LTDA | 50163146000126 | 3 | 3 | 0 |  | 288,39 |
| GSV COMERCIO DE ROLAMENTOS E ACESSORIOS INDUSTRIAIS LTDA | 03030534000159 | 3 | 0 | 3 | 3 | — |
| H & M FABRICACAO E DISTRIBUICAO DE PRODUTOS ALIMENTICIOS | 57513467000152 | 3 | 0 | 3 |  | 299,70 |
| MOTO HELP ENTREGAS RAPIDAS LTDA | 07098192000160 | 3 | 0 | 3 |  | 239,70 |
| OXION GASES INDUSTRIAIS SOLDAS E IMPORTADORA LTDA | 61246736000139 | 3 | 3 | 0 |  | 239,70 |
| PROJETO MAIS COMERCIO E SERVICOS LTDA | 22298889000178 | 3 | 3 | 0 |  | 182,58 |
| SANDRA MARA EDWIGES DE OLIVEIRA EIRELI | 13982173000102 | 3 | 3 | 0 |  | 247,68 |
| SANEX SOLUCOES EIRELI | 05350401000195 | 3 | 0 | 3 |  | 243,18 |
| SR III INDUSTRIA E COMERCIO DE LUBRIFICANTES LTDA | 04521158000168 | 3 | 3 | 0 |  | 216,68 |
| THAIS MARUOKA DA SILVA | 36497721835 | 3 | 0 | 3 | 3 | — |
| ANHANGUERA COMÉRCIO DE FERRAMENTAS LTDA | 00565813000129 | 2 | 0 | 2 |  | 119,80 |
| ATECHNE EQUIPAMENTOS E FORNOS INDUSTRIAIS LTDA | 28291122000101 | 2 | 0 | 2 |  | 136,24 |
| A_L_O TRANSPORTES LTDA | 39523545000118 | 2 | 1 | 1 |  | 194,97 |
| BLOMIX LOCACOES E SERVICOS LTDA | 15800008000100 | 2 | 0 | 2 |  | 126,91 |
| CAPITTUR TRANSPORTES RODOVIARIO & LOCACOES DE VEICULOS LTDA | 07618725000197 | 2 | 0 | 2 |  | 119,96 |
| CARGO HANDLING TRANSPORTES EXPRESS LTDA | 27375207000105 | 2 | 0 | 2 |  | 199,80 |
| CODIBAC COMERCIAL DISTRIBUIDORA DE BATERIAS LTDA | 67888255000103 | 2 | 0 | 2 |  | 141,83 |
| COLONIAL COMERCIO DE MASSAS E ASSADOS LTDA | 21768794000108 | 2 | 2 | 0 |  | 171,76 |
| COMERCIAL PRA CAFE LTDA | 06230380000137 | 2 | 0 | 2 |  | 149,23 |
| CONCESSIONARIA DE ILUMINACAO PUBLICA CONECTA CAMPINAS SA | 46976719000163 | 2 | 2 | 0 |  | 1.398,67 |
| ELVINO SOARES DE OLIVEIRA TRANSPORTES LTDA | 55524605000173 | 2 | 2 | 0 |  | 206,70 |
| EMPORIO TESSILE COMERCIO DE TECIDOS E ARTIGOS TEXTEIS LTDA | 37671866000134 | 2 | 0 | 2 |  | 237,29 |
| FCEM MANUTENCOES E COMERCIO EIRELI | 04022124000129 | 2 | 0 | 2 |  | 161,70 |
| MGA - INDUSTRIA MOVELEIRA LTDA | 00265252000142 | 2 | 0 | 2 |  | 196,56 |
| MULTIPLICCA COMERCIO E LOCACAO DE EQUIPAMENTOS PARA IMPRESSA | 07796587000136 | 2 | 0 | 2 |  | 140,37 |
| RENOVERDE MANUTENCOES PARA CONDOMINIOS LTDA | 52960822000118 | 2 | 0 | 2 |  | 158,60 |
| SILVEIRA & LIMA BAR E LANCHONETE LTDA | 27876538000110 | 2 | 0 | 2 | 2 | — |
| 2HM EMPREENDIMENTOS E PARTICIPACOES LTDA | 26388566000126 | 1 | 0 | 1 |  | 81,91 |
| 503 ENGENHARIA LTDA | 23476561000167 | 1 | 0 | 1 |  | 89,90 |
| 51_110_704 NILZA RODRIGUES DOS SANTOS DAL BO | 51110704000158 | 1 | 1 | 0 |  | 82,56 |
| AGROFLORES NACIONAL EIRELI | 28872514000156 | 1 | 0 | 1 |  | 72,23 |
| ALEJANDRO JAVIER CONTRERAS GARCIA | 05989121776 | 1 | 0 | 1 | 1 | — |
| ANDERSON DOS SANTOS | 22105538819 | 1 | 0 | 1 | 1 | — |
| BRINQUEDOS LUGO LTDA | 00028004000188 | 1 | 1 | 0 |  | 62,00 |
| CAMARGUS DISTRIBUIDORA DE ALIMENTOS EIRELI | 02135330000110 | 1 | 0 | 1 |  | 76,07 |
| CAMPCLEAN COMERCIO IMPORTACAO E EXPORTACAO LTDA | 61347761000109 | 1 | 0 | 1 |  | 68,25 |
| DAL'BO ALAMBRADOS E TRANSPORTES - EIRELI | 58851221000153 | 1 | 1 | 0 |  | 82,56 |
| DCBM DATA CENTER BRASIL LTDA | 18392222000162 | 1 | 0 | 1 |  | 94,07 |
| E2 SOLUCOES EM TECNOLOGIA LTDA | 07401893000126 | 1 | 0 | 1 |  | 71,64 |
| EDNA GOMES DA ROCHA | 18072929836 | 1 | 0 | 1 | 1 | — |
| ESTOCAR MOTORS COMERCIO DE VEICULOS LTDA | 39751273000103 | 1 | 0 | 1 | 1 | — |
| EVASOFT INDUSTRIA E COMERCIO LTDA | 05866984000705 | 1 | 0 | 1 |  | 83,45 |
| EXPERT COMERCIO DE PRODUTOS MEDICOS HOSPITALARES LTDA | 12488576000129 | 1 | 0 | 1 |  | 79,90 |
| FISCCO SEGURANCA ELETRONICA LTDA | 32020313000106 | 1 | 0 | 1 |  | 120,90 |
| F_M_T_ INDUSTRIAL LTDA | 20064167000123 | 1 | 1 | 0 |  | 72,23 |
| HR TRANSPORTES | 01212782000195 | 1 | 0 | 1 | 1 | — |
| LC BUSCARIOLLO MONTAGEM ELETRICA | 28086545000181 | 1 | 0 | 1 |  | 89,21 |
| MARCELO ANTONIO VERGUTZ MENON | 93329679115 | 1 | 0 | 1 | 1 | — |
| MINAS PONTO RELOGIOS DE PONTO LTDA | 22289466000191 | 1 | 0 | 1 |  | 76,07 |
| MSTUR TRANSPORTES E SERVICOS LTDA | 21998504000112 | 1 | 0 | 1 |  | 99,90 |
| NEOCA COMERCIO E SERVICOS DE VIDROS E ALUMINIO LTDA | 24744083000191 | 1 | 0 | 1 |  | 94,47 |
| ORBI QUIMICA LTDA | 07704914000182 | 1 | 1 | 0 |  | 92,79 |
| PAULO RICARDO MACHADO MAGALHAES | 06567809167 | 1 | 0 | 1 | 1 | — |
| PONDTEC CONSULTORIA EM LAGOS ORNAMENTAIS LTDA | 08069169000100 | 1 | 0 | 1 |  | 101,09 |
| QUALIPRIME COMERCIO DE ALIMENTOS LTDA - ME | 12005018000165 | 1 | 0 | 1 | 1 | — |
| QUICK SERVICE COMERCIO E MANUTENCAO DE EQUIPAMENTOS LTDA | 29569868000199 | 1 | 0 | 1 |  | 68,12 |
| RAMOS E COSTA COMERCIAL DE BEBIDAS LTDA | 34225568000122 | 1 | 1 | 0 |  | 77,41 |
| Rogério Alves Rocha | 38388772848 | 1 | 0 | 1 | 1 | — |
| SATECH MANUTENCAO INDUSTRIAL LTDA | 34408875000149 | 1 | 0 | 1 |  | 70,73 |
| SERGIO IMPROTA 04384481896 | 28109988000140 | 1 | 1 | 0 |  | 66,05 |
| SMARTPOP INDUSTRIA E COMERCIO LTDA | 27601794000103 | 1 | 0 | 1 |  | 94,85 |
| SWM - COMERCIO E LOCACAO DE IMOVEIS LTDA | 08705383000105 | 1 | 0 | 1 |  | 73,45 |
| TERACOLD REFRIGERACAO LTDA | 59004061000170 | 1 | 0 | 1 |  | 114,04 |
| THIAGO PIRES PENOLAZZI | 30974414840 | 1 | 0 | 1 | 1 | — |
| TRANSLUZ TRANSPORTES EIRELI - EPP | 14530767000137 | 1 | 1 | 0 |  | 86,83 |
| TRZ EXPRESS TRANSPORTES LTDA | 41596078000106 | 1 | 0 | 1 |  | 85,29 |
| VP EQUIPAMENTOS E SERVICOS LTDA | 28758466000170 | 1 | 1 | 0 |  | 72,33 |
| WILLIAN ANDERSON ROCHA DE CAMPOS | 14943251000114 | 1 | 0 | 1 | 1 | — |
| **total** | | **329** | 104 | 225 | 136 | **17.039,74** |

## 5. Placa a placa

"Planilha" = situação, valor e parcela final da(s) linha(s) que a placa tem na planilha. O CSV ao lado (`placas_sem_cobranca_101226.csv`) traz todas as colunas, inclusive o perfil e o modelo na WESO.

| cliente | placa | grupo | termo vigente | ativa no contrato desde | cadastro na WESO | planilha | valor proposto | de onde |
|---|---|---|---|---|---|---|---:|---|
| 2HM EMPREENDIMENTOS E PARTICIPACOES LTDA | 1DW670GXVEC665197 | sem linha | 2207 (aditivo, 28/07/2021) | 28/07/2021 | 16/07/2021 | — | 81,91 | valor único das placas do cliente |
| 503 ENGENHARIA LTDA | EVV9860 | sem linha | 8588 (aditivo, 30/01/2026) | 30/01/2026 | 03/02/2026 | — | 89,90 | valor único das placas do cliente |
| 51_110_704 NILZA RODRIGUES DOS SANTOS DAL BO | DPE9F65 | parou | 3168 (contrato, 22/11/2023) | 22/11/2023 | 14/11/2023 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| ADIAESP - Assoc_ dos Distrib_ de Ins_ Agríc_ do Est_ de SP | FMT7A13 | sem linha | 8804 (aditivo, 06/08/2026) | 06/08/2026 | 31/07/2026 | — | 79,90 | valor único das placas do cliente |
| ADIAESP - Assoc_ dos Distrib_ de Ins_ Agríc_ do Est_ de SP | QSX9B65 | sem linha | 8729 (contrato, 26/05/2026) | 26/05/2026 | 08/05/2026 | — | 79,90 | valor único das placas do cliente |
| ADIAESP - Assoc_ dos Distrib_ de Ins_ Agríc_ do Est_ de SP | TIQ5G17 | sem linha | 8743 (aditivo, 20/06/2026) | 20/06/2026 | 22/05/2026 | — | 79,90 | valor único das placas do cliente |
| AGROFLORES NACIONAL EIRELI | FUP9A72 | sem linha | 8829 (aditivo, 21/08/2026) | 21/08/2026 | 12/08/2026 | — | 72,23 | mais comum do cliente (6 de 8; varia 72,23 a 94,22) |
| ALEJANDRO JAVIER CONTRERAS GARCIA | FYL7I28 | sem linha | 3678 (contrato, 12/12/2024) | 12/12/2024 | 06/12/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| ALLERE INTERIOR COMERCIO DE DISPOSITIVOS MEDICOS IMPLANTAVEI | BWK8D62 | sem linha | 3467 (contrato, 02/07/2024) | 02/07/2024 | 11/08/2020 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| ALLERE INTERIOR COMERCIO DE DISPOSITIVOS MEDICOS IMPLANTAVEI | DZD8J29 | sem linha | 3467 (contrato, 02/07/2024) | 02/07/2024 | 15/09/2020 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| ALLERE INTERIOR COMERCIO DE DISPOSITIVOS MEDICOS IMPLANTAVEI | FMY7B78 | sem linha | 3467 (contrato, 02/07/2024) | 02/07/2024 | 11/08/2020 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| ALLERE INTERIOR COMERCIO DE DISPOSITIVOS MEDICOS IMPLANTAVEI | FOV5E65 | sem linha | 3467 (contrato, 02/07/2024) | 02/07/2024 | 08/05/2023 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| ALLERE INTERIOR COMERCIO DE DISPOSITIVOS MEDICOS IMPLANTAVEI | FYI3C65 | sem linha | 3467 (contrato, 02/07/2024) | 02/07/2024 | 16/09/2020 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| ALLERE INTERIOR COMERCIO DE DISPOSITIVOS MEDICOS IMPLANTAVEI | FYL9B16 | sem linha | 3467 (contrato, 02/07/2024) | 02/07/2024 | 21/07/2022 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| ALLERE INTERIOR COMERCIO DE DISPOSITIVOS MEDICOS IMPLANTAVEI | GBS1I46 | sem linha | 3467 (contrato, 02/07/2024) | 02/07/2024 | 17/09/2021 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| ANDERSON DOS SANTOS | ECZ3F49 | sem linha | 8196 (substituicao, 29/07/2025) | 29/07/2025 | 07/08/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| ANHANGUERA COMÉRCIO DE FERRAMENTAS LTDA | TYM6B36 | sem linha | 8642 (substituicao, 05/03/2026) | 05/03/2026 | 23/04/2026 | — | 59,90 | valor único das placas do cliente |
| ANHANGUERA COMÉRCIO DE FERRAMENTAS LTDA | TYY3H49 | sem linha | 8723 (substituicao, 04/05/2026) | 04/05/2026 | 06/05/2026 | — | 59,90 | valor único das placas do cliente |
| ATECHNE EQUIPAMENTOS E FORNOS INDUSTRIAIS LTDA | GHN4D54 | sem linha | 3553 (aditivo, 09/09/2024) | 09/09/2024 | 06/09/2024 | — | 68,12 | mais comum do cliente (5 de 6; varia 68,12 a 68,12) |
| ATECHNE EQUIPAMENTOS E FORNOS INDUSTRIAIS LTDA | UOV1F50 | sem linha | 8817 (aditivo, 11/08/2026) | 11/08/2026 | 07/08/2026 | — | 68,12 | mais comum do cliente (5 de 6; varia 68,12 a 68,12) |
| A_L_O TRANSPORTES LTDA | GJL2C42 | sem linha | 8457 (aditivo, 11/11/2025) | 11/11/2025 | 06/11/2025 | — | 111,20 | mais comum do cliente (2 de 6; varia 83,76 a 116,26) |
| A_L_O TRANSPORTES LTDA | PGT6726 | parou | 8785 (aditivo, 15/07/2026) | 15/07/2026 | 01/08/2022 | ENCERRADA 83,7699 fim 4 | 83,77 | o que a planilha cobrava desta placa (ENCERRADA) |
| BLOMIX LOCACOES E SERVICOS LTDA | CAT0318DLSGB30031 | sem linha | 2948 (emprestimo_teste, 02/08/2023) | 02/08/2023 | 27/06/2023 | — | 63,46 | mais comum do cliente (10 de 15; varia 63,45 a 70,45) |
| BLOMIX LOCACOES E SERVICOS LTDA | RNF1H30 | sem linha | 3505 (aditivo, 01/08/2024) | 01/08/2024 | 01/08/2024 | — | 63,46 | mais comum do cliente (10 de 15; varia 63,45 a 70,45) |
| BRINQUEDOS LUGO LTDA | FQK1G92 | parou | 2931 (aditivo, 25/04/2023) | 25/04/2023 | 20/04/2023 | CALADA 61,9972 fim 12 | 62,00 | o que a planilha cobrava desta placa (CALADA) |
| BRTELECOM COMERCIO E SERVICOS INTEGRADOS LTDA | FBV6G57 | sem linha | 2055 (substituicao, 03/12/2020) | 03/12/2020 | 27/11/2020 | — | 112,15 | mais comum do cliente (9 de 11; varia 112,15 a 112,15) |
| BRTELECOM COMERCIO E SERVICOS INTEGRADOS LTDA | FCT7D21 | sem linha | 8160 (substituicao, 29/07/2025) | 29/07/2025 | 10/07/2025 | — | 112,15 | mais comum do cliente (9 de 11; varia 112,15 a 112,15) |
| BRTELECOM COMERCIO E SERVICOS INTEGRADOS LTDA | GIM6G32 | sem linha | 8160 (substituicao, 29/07/2025) | 29/07/2025 | 10/07/2025 | — | 112,15 | mais comum do cliente (9 de 11; varia 112,15 a 112,15) |
| C M R INDUSTRIA E COMERCIO LTDA | CUQ8D99 | sem linha | 8733 (aditivo, 19/06/2026) | 19/06/2026 | 22/05/2026 | — | 69,90 | valor único das placas do cliente |
| C M R INDUSTRIA E COMERCIO LTDA | SUM0E79 | sem linha | 7109 (aditivo, 30/04/2024) | 30/04/2024 | 26/04/2024 | — | 69,90 | valor único das placas do cliente |
| C M R INDUSTRIA E COMERCIO LTDA | TLR6J27 | sem linha | 7244 (substituicao, 27/03/2025) | 27/03/2025 | 27/03/2025 | — | 69,90 | valor único das placas do cliente |
| CAMARGUS DISTRIBUIDORA DE ALIMENTOS EIRELI | QWA6H20 | sem linha | 8695 (aditivo, 22/04/2026) | 22/04/2026 | 15/04/2026 | — | 76,07 | mais comum do cliente (9 de 10; varia 76,07 a 81,07) |
| CAMPCLEAN COMERCIO IMPORTACAO E EXPORTACAO LTDA | SVI3B10 | sem linha | 3088 (substituicao, 01/09/2023) | 01/09/2023 | 13/05/2024 | — | 68,25 | valor único das placas do cliente |
| CAPITTUR TRANSPORTES RODOVIARIO & LOCACOES DE VEICULOS LTDA | TDA0A69 | sem linha | 8663 (substituicao, 07/07/2026) | 07/07/2026 | 06/07/2026 | — | 59,98 | mais comum do cliente (36 de 40; varia 59,97 a 59,98) |
| CAPITTUR TRANSPORTES RODOVIARIO & LOCACOES DE VEICULOS LTDA | UFK7C00 | sem linha | 8431 (substituicao, 22/10/2025) | 22/10/2025 | 31/10/2025 | — | 59,98 | mais comum do cliente (36 de 40; varia 59,97 a 59,98) |
| CARGO HANDLING TRANSPORTES EXPRESS LTDA | TON1G00 | sem linha | 8640 (aditivo, 05/03/2026) | 05/03/2026 | 06/03/2026 | — | 99,90 | mais comum do cliente (15 de 18; varia 99,90 a 119,90) |
| CARGO HANDLING TRANSPORTES EXPRESS LTDA | TOO9G27 | sem linha | 8640 (aditivo, 05/03/2026) | 05/03/2026 | 06/03/2026 | — | 99,90 | mais comum do cliente (15 de 18; varia 99,90 a 119,90) |
| CAVAN ROCBRA INDUSTRIA E COMERCIO DE PRE MOLDADOS DE CONCRET | BTH3814 | parou | 2312 (contrato, 18/11/2021) | 18/11/2021 | 23/11/2021 | CALADA 72,3707 fim 12 | 72,37 | o que a planilha cobrava desta placa (CALADA) |
| CAVAN ROCBRA INDUSTRIA E COMERCIO DE PRE MOLDADOS DE CONCRET | ROF3I24 | parou | 2609 (substituicao, 05/05/2022) | 05/05/2022 | 05/05/2022 | CALADA 72,3707 fim 12 | 72,37 | o que a planilha cobrava desta placa (CALADA) |
| CAVAN ROCBRA INDUSTRIA E COMERCIO DE PRE MOLDADOS DE CONCRET | TEE3D78 | parou | 3826 (substituicao, 14/04/2025) | 14/04/2025 | 15/05/2025 | CALADA 72,3707 fim 12 | 72,37 | o que a planilha cobrava desta placa (CALADA) |
| CICERO & CICERA TRANSPORTES EIRELI | RRD1C69 | sem linha | 3519 (aditivo, 09/08/2024) | 09/08/2024 | 14/08/2024 | — | 87,31 | mais comum do cliente (7 de 13; varia 84,90 a 92,40) |
| CICERO & CICERA TRANSPORTES EIRELI | SFV5A45 | sem linha | 3448 (substituicao, 13/06/2024) | 13/06/2024 | 01/07/2024 | — | 87,31 | mais comum do cliente (7 de 13; varia 84,90 a 92,40) |
| CICERO & CICERA TRANSPORTES EIRELI | TOB1I90 | sem linha | 8759 (aditivo, 19/06/2026) | 19/06/2026 | 15/06/2026 | — | 87,31 | mais comum do cliente (7 de 13; varia 84,90 a 92,40) |
| CIM AUTOMACAO LTDA | BRY0F06 | sem linha | 8126 (substituicao, 17/06/2025) | 17/06/2025 | 11/06/2025 | — | 79,90 | valor único das placas do cliente |
| CIM AUTOMACAO LTDA | EUD2095 | sem linha | 8589 (aditivo, 13/02/2026) | 13/02/2026 | 03/02/2026 | — | 79,90 | valor único das placas do cliente |
| CIM AUTOMACAO LTDA | TZI3C17 | sem linha | 8775 (aditivo, 16/07/2026) | 16/07/2026 | 15/07/2026 | — | 79,90 | valor único das placas do cliente |
| CIM AUTOMACAO LTDA | TZI3C43 | sem linha | 8775 (aditivo, 16/07/2026) | 16/07/2026 | 15/07/2026 | — | 79,90 | valor único das placas do cliente |
| CIM AUTOMACAO LTDA | TZS8F59 | sem linha | 8775 (aditivo, 16/07/2026) | 16/07/2026 | 21/07/2026 | — | 79,90 | valor único das placas do cliente |
| CODIBAC COMERCIAL DISTRIBUIDORA DE BATERIAS LTDA | FPM3A74 | sem linha | 8689 (aditivo, 22/04/2026) | 22/04/2026 | 06/04/2026 | — | 70,91 | mais comum do cliente (11 de 12; varia 69,90 a 70,91) |
| CODIBAC COMERCIAL DISTRIBUIDORA DE BATERIAS LTDA | TKB2J75 | sem linha | 8902 (aditivo, ) |  | 28/09/2026 | — | 70,91 | mais comum do cliente (11 de 12; varia 69,90 a 70,91) |
| COLONIAL COMERCIO DE MASSAS E ASSADOS LTDA | EPW0821 | parou | 407 (contrato, ) |  | 13/12/2018 | CALADA 85,93 fim 12 | 85,93 | o que a planilha cobrava desta placa (CALADA) |
| COLONIAL COMERCIO DE MASSAS E ASSADOS LTDA | FEP7002 | parou | 407 (contrato, ) |  | 06/12/2016 | CALADA 85,83 fim 12 | 85,83 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL ECOMIX LTDA | AYZ8373 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | CGR8J25 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | COP7E89 | parou | 8172 (substituicao, 30/07/2025) | 30/07/2025 | 28/07/2025 | CALADA 69,9 fim 12 | 69,90 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL ECOMIX LTDA | CPH0120 | parou | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | CALADA 89,9 fim 12 | 89,90 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL ECOMIX LTDA | CXA5H83 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | DAJ9286 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | DKC7165 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | DPE1480 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | EGK3857 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | EJW6021 | parou | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | CALADA 89,9 fim 12 | 89,90 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL ECOMIX LTDA | EJW6022 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | EVK2302 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | EVK2303 | parou | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | CALADA 89,9 fim 12 | 89,90 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL ECOMIX LTDA | FEU8D97 | parou | 3132 (contrato, 19/10/2023) | 19/10/2023 | 17/10/2023 | CALADA 69,9 fim 12 | 69,90 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL ECOMIX LTDA | FFW9458 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | FRV5654 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | FXN4J64 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | FZH9I19 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | FZM6J93 | parou | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | CALADA 89,9 fim 12 | 89,90 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL ECOMIX LTDA | GAM4F94 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | GBI9D65 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | GEX9A83 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | GGW5864 | parou | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | CALADA 89,9 fim 12 | 89,90 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL ECOMIX LTDA | GJA3460 | parou | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | CALADA 89,9 fim 12 | 89,90 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL ECOMIX LTDA | GVG2A01 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | HBZ4G98 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | HIE5A20 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | IOD5F67 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | LOL7873 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | LPR7226 | parou | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | CALADA 89,9 fim 12 | 89,90 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL ECOMIX LTDA | ONG5B62 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | QBG4J15 | parou | 3132 (contrato, 19/10/2023) | 19/10/2023 | 17/10/2023 | CALADA 69,9 fim 12 | 69,90 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL ECOMIX LTDA | QBH4G05 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | QRD0A53 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | SUB9J29 | parou | 3455 (substituicao, 24/06/2024) | 24/06/2024 | 26/06/2024 | CALADA 69,9 fim 12 | 69,90 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL ECOMIX LTDA | SUS7H11 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | SUV9C85 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | SUZ5C93 | parou | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | CALADA 89,9 fim 12 | 89,90 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL ECOMIX LTDA | SWO5B16 | parou | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | CALADA 89,9 fim 12 | 89,90 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL ECOMIX LTDA | TKM2A39 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | TLL1H50 | sem linha | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| COMERCIAL ECOMIX LTDA | VCEC210BH00024565 | parou | 3752 (aditivo, 05/02/2025) | 05/02/2025 | 10/02/2025 | CALADA 89,9 fim 12 | 89,90 | o que a planilha cobrava desta placa (CALADA) |
| COMERCIAL PRA CAFE LTDA | HNU5437 | sem linha | 874 (aditivo, 23/03/2020) | 23/03/2020 | 13/03/2020 | — | 74,62 | valor único das placas do cliente |
| COMERCIAL PRA CAFE LTDA | PPT5818 | sem linha | 640 (aditivo, 26/09/2019) | 26/09/2019 | 25/09/2019 | — | 74,62 | valor único das placas do cliente |
| CONCESSIONARIA DE ILUMINACAO PUBLICA CONECTA CAMPINAS SA | GIE0D66 | parou | 3700 (contrato, 07/01/2025) | 07/01/2025 | 19/12/2024 | CALADA 699,3336 fim 1 | 699,33 | o que a planilha cobrava desta placa (CALADA) |
| CONCESSIONARIA DE ILUMINACAO PUBLICA CONECTA CAMPINAS SA | SUR8I51 | parou | 3700 (contrato, 07/01/2025) | 07/01/2025 | 19/12/2024 | CALADA 699,3336 fim 1 | 699,33 | o que a planilha cobrava desta placa (CALADA) |
| CONDOMINIO VINHAS DA VISTA ALEGRE | FGY6389 | sem linha | 8493 (aditivo, 26/11/2025) | 26/11/2025 | 18/11/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| CONDOMINIO VINHAS DA VISTA ALEGRE | FWF6C16 | sem linha | 8852 (aditivo, 15/09/2026) | 15/09/2026 | 02/09/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| CONDOMINIO VINHAS DA VISTA ALEGRE | GHL0A32 | sem linha | 8852 (aditivo, 15/09/2026) | 15/09/2026 | 02/09/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| CONDOMINIO VINHAS DA VISTA ALEGRE | QSO5I98 | sem linha | 8506 (substituicao, 28/11/2025) | 28/11/2025 | 01/12/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| CONDOMINIO VINHAS DA VISTA ALEGRE | STO8H71 | sem linha | 8001 (substituicao, 14/04/2025) | 14/04/2025 | 04/04/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| CONDOMINIO VINHAS DA VISTA ALEGRE | STU8D23 | sem linha | 8001 (substituicao, 14/04/2025) | 14/04/2025 | 04/04/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| CONDOMINIO VINHAS DA VISTA ALEGRE | TKP5H17 | sem linha | 3714 (contrato, 17/01/2025) | 17/01/2025 | 20/01/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| CONDOMINIO VINHAS DA VISTA ALEGRE | TLO1H25 | sem linha | 3714 (contrato, 17/01/2025) | 17/01/2025 | 20/01/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| CONDOMINIO VINHAS DA VISTA ALEGRE | UDU9E00 | sem linha | 8493 (aditivo, 26/11/2025) | 26/11/2025 | 18/11/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| CONDOMINIO VINHAS DA VISTA ALEGRE | UFY9H72 | sem linha | 8506 (substituicao, 28/11/2025) | 28/11/2025 | 01/12/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| DAL'BO ALAMBRADOS E TRANSPORTES - EIRELI | DPE9565 | parou | 5090 (emprestimo_teste, 30/09/2021) | 30/09/2021 | 14/11/2023 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| DCBM DATA CENTER BRASIL LTDA | RZLH405 | sem linha | 8846 (aditivo, 15/09/2026) | 15/09/2026 | 20/08/2026 | — | 94,07 | mais comum do cliente (9 de 10; varia 94,07 a 126,25) |
| DIAMANTE COMERCIO DE TINTAS LTDA | EZD8I57 | sem linha | 8543 (substituicao, 18/01/2026) | 18/01/2026 | 09/01/2026 | — | 92,99 | mais comum do cliente (24 de 27; varia 92,99 a 92,99) |
| DIAMANTE COMERCIO DE TINTAS LTDA | GCW9H80 | sem linha | 8824 (aditivo, 11/08/2026) | 11/08/2026 | 06/08/2026 | — | 92,99 | mais comum do cliente (24 de 27; varia 92,99 a 92,99) |
| DIAMANTE COMERCIO DE TINTAS LTDA | UEC4E69 | sem linha | 8218 (substituicao, 20/03/2026) | 20/03/2026 | 13/06/2025 | — | 92,99 | mais comum do cliente (24 de 27; varia 92,99 a 92,99) |
| DIVERSA DISTRIBUICAO, COMERCIALIZACAO E LOCACAO LTDA | FGY3H89 | parou | 2302 (aditivo, 22/10/2021) | 22/10/2021 | 27/10/2021 | CALADA 55,7044 fim 12 | 55,70 | o que a planilha cobrava desta placa (CALADA) |
| DIVERSA DISTRIBUICAO, COMERCIALIZACAO E LOCACAO LTDA | FZO3J08 | parou | 2057 (contrato, 30/12/2020) | 30/12/2020 | 30/11/2020 | CALADA 55,7044 fim 12 | 55,70 | o que a planilha cobrava desta placa (CALADA) |
| DIVERSA DISTRIBUICAO, COMERCIALIZACAO E LOCACAO LTDA | RVN9A85 | parou | 3588 (aditivo, 02/10/2024) | 02/10/2024 | 01/10/2024 | CALADA 55,7044 fim 12 | 55,70 | o que a planilha cobrava desta placa (CALADA) |
| DIVERSA DISTRIBUICAO, COMERCIALIZACAO E LOCACAO LTDA | SMJ1G13 | sem linha | 8915 (aditivo, ) |  | 09/10/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| DIVERSA DISTRIBUICAO, COMERCIALIZACAO E LOCACAO LTDA | TXX8G71 | sem linha | 8915 (aditivo, ) |  | 09/10/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| E2 SOLUCOES EM TECNOLOGIA LTDA | DVJ1D53 | sem linha | 3733 (substituicao, 17/01/2025) | 17/01/2025 | 21/01/2025 | — | 71,64 | valor único das placas do cliente |
| EDNA GOMES DA ROCHA | EAZ6H21 | sem linha | 3311 (contrato, 29/02/2024) | 29/02/2024 | 29/02/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| ELITE TRANSPORTES EIRELI | AMK1256 | parou | 3036 (aditivo, 01/08/2023) | 01/08/2023 | 14/07/2023 | CALADA 86,8347 fim 12 | 86,83 | o que a planilha cobrava desta placa (CALADA) |
| ELITE TRANSPORTES EIRELI | DNT9341 | parou | 378 (contrato, ) |  | 16/11/2018 | CALADA 86,8347 fim 12 | 86,83 | o que a planilha cobrava desta placa (CALADA) |
| ELITE TRANSPORTES EIRELI | DVS5295 | parou | 417 (aditivo, ) |  | 20/02/2019 | CALADA 86,8347 fim 12 | 86,83 | o que a planilha cobrava desta placa (CALADA) |
| ELITE TRANSPORTES EIRELI | EJV8347 | parou | 1060 (aditivo, 25/09/2020) | 25/09/2020 | 14/09/2020 | CALADA 86,8347 fim 12 | 86,83 | o que a planilha cobrava desta placa (CALADA) |
| ELITE TRANSPORTES EIRELI | PUD7B86 | parou | 2101 (aditivo, 26/02/2021) | 26/02/2021 | 23/02/2021 | CALADA 86,8347 fim 12 | 86,83 | o que a planilha cobrava desta placa (CALADA) |
| ELVINO SOARES DE OLIVEIRA TRANSPORTES LTDA | BUS0168 | parou | 8771 (contrato, 07/07/2026) | 07/07/2026 | 10/01/2022 | ENCERRADA 103,3597 fim 7; ENCERRADA 103,35 fim 4 | 103,35 | o que a planilha cobrava desta placa (ENCERRADA) |
| ELVINO SOARES DE OLIVEIRA TRANSPORTES LTDA | KLM3196 | parou | 8771 (contrato, 07/07/2026) | 07/07/2026 | 10/01/2022 | ENCERRADA 103,3597 fim 7; ENCERRADA 103,35 fim 4 | 103,35 | o que a planilha cobrava desta placa (ENCERRADA) |
| EMPORIO TESSILE COMERCIO DE TECIDOS E ARTIGOS TEXTEIS LTDA | OWM8F46 | sem linha | 8731 (aditivo, 24/06/2026) | 24/06/2026 | 14/05/2026 | — | 118,64 | mais comum do cliente (8 de 10; varia 118,64 a 123,71) |
| EMPORIO TESSILE COMERCIO DE TECIDOS E ARTIGOS TEXTEIS LTDA | TJQ3F86 | sem linha | 8614 (aditivo, 05/03/2026) | 05/03/2026 | 03/03/2026 | — | 118,64 | mais comum do cliente (8 de 10; varia 118,64 a 123,71) |
| ESTOCAR MOTORS COMERCIO DE VEICULOS LTDA | GBR5B15 | sem linha | 2442 (contrato, 02/03/2022) | 02/03/2022 | 22/02/2022 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| EVASOFT INDUSTRIA E COMERCIO LTDA | EVA3F81 | sem linha | 8644 (aditivo, 20/03/2026) | 20/03/2026 | 16/03/2026 | — | 83,45 | mais comum do cliente (15 de 22; varia 83,44 a 83,45) |
| EXPERT COMERCIO DE PRODUTOS MEDICOS HOSPITALARES LTDA | UQD7I19 | sem linha | 8845 (aditivo, 15/09/2026) | 15/09/2026 | 17/09/2026 | — | 79,90 | valor único das placas do cliente |
| FAZENDA DA TOCA LTDA | FBI8A36 | parou | 1055 (contrato, ) |  | 30/07/2020 | CALADA 96,13 fim 12 | 96,13 | o que a planilha cobrava desta placa (CALADA) |
| FAZENDA DA TOCA LTDA | GFW9A88 | parou | 2184 (substituicao, 28/06/2021) | 28/06/2021 | 28/07/2020 | CALADA 96,13 fim 12 | 96,13 | o que a planilha cobrava desta placa (CALADA) |
| FAZENDA DA TOCA LTDA | PUW2287 | parou | 8106 (substituicao, 30/05/2025) | 30/05/2025 | 01/07/2025 | CALADA 96,13 fim 12 | 96,13 | o que a planilha cobrava desta placa (CALADA) |
| FCEM MANUTENCOES E COMERCIO EIRELI | FTI8I14 | sem linha | 8116 (aditivo, 17/06/2025) | 17/06/2025 | 04/06/2025 | — | 80,85 | mais comum do cliente (23 de 26; varia 80,85 a 85,84) |
| FCEM MANUTENCOES E COMERCIO EIRELI | FTN0553 | sem linha | 8901 (aditivo, ) |  | 29/09/2026 | — | 80,85 | mais comum do cliente (23 de 26; varia 80,85 a 85,84) |
| FIRST S_A | RLA7J82 | sem linha | 2786 (contrato, 26/10/2022) | 26/10/2022 | 03/11/2022 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| FIRST S_A | RYR4H85 | sem linha | 3104 (substituicao, 15/09/2023) | 15/09/2023 | 14/09/2023 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| FIRST S_A | TCG8D02 | sem linha | 3650 (substituicao, 21/11/2024) | 21/11/2024 | 18/11/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| FIRST S_A | TYN7B33 | sem linha | 8585 (substituicao, 29/01/2026) | 29/01/2026 | 30/01/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| FISCCO SEGURANCA ELETRONICA LTDA | TQD2E45 | sem linha | 8840 (aditivo, 11/09/2026) | 11/09/2026 | 17/08/2026 | — | 120,90 | mais comum do cliente (4 de 5; varia 120,90 a 123,40) |
| F_M_T_ INDUSTRIAL LTDA | QSZ0I97 | parou | 8884 (substituicao, 01/10/2026) | 01/10/2026 | 16/09/2026 | CALADA 72,2267 fim 12 | 72,23 | o que a planilha cobrava desta placa (CALADA) |
| GSV COMERCIO DE ROLAMENTOS E ACESSORIOS INDUSTRIAIS LTDA | SWJ7B73 | sem linha | 8869 (contrato, ) |  | 10/09/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| GSV COMERCIO DE ROLAMENTOS E ACESSORIOS INDUSTRIAIS LTDA | SWT2A52 | sem linha | 8869 (contrato, ) |  | 10/09/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| GSV COMERCIO DE ROLAMENTOS E ACESSORIOS INDUSTRIAIS LTDA | UPZ9F12 | sem linha | 8869 (contrato, ) |  | 10/09/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| H & M FABRICACAO E DISTRIBUICAO DE PRODUTOS ALIMENTICIOS | QSR7J49 | sem linha | 8586 (aditivo, 30/01/2026) | 30/01/2026 | 30/01/2026 | — | 99,90 | valor único das placas do cliente |
| H & M FABRICACAO E DISTRIBUICAO DE PRODUTOS ALIMENTICIOS | SUJ7F36 | sem linha | 8586 (aditivo, 30/01/2026) | 30/01/2026 | 30/01/2026 | — | 99,90 | valor único das placas do cliente |
| H & M FABRICACAO E DISTRIBUICAO DE PRODUTOS ALIMENTICIOS | UFA1A26 | sem linha | 8554 (aditivo, 23/01/2026) | 23/01/2026 | 12/01/2026 | — | 99,90 | valor único das placas do cliente |
| HR TRANSPORTES | DAJ5063 | sem linha | 2051 (contrato, 02/12/2020) | 02/12/2020 | 25/11/2020 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| J_L CUSTODIO FLORES LTDA | DBM6648 | parou | 2007 (aditivo, 03/11/2020) | 03/11/2020 | 22/10/2020 | CALADA 72,9129 fim 12 | 72,91 | o que a planilha cobrava desta placa (CALADA) |
| J_L CUSTODIO FLORES LTDA | DHY0B15 | parou | 999 (contrato, 13/08/2020) | 13/08/2020 | 03/08/2020 | CALADA 72,9129 fim 12 | 72,91 | o que a planilha cobrava desta placa (CALADA) |
| J_L CUSTODIO FLORES LTDA | EIS7085 | parou | 2007 (aditivo, 03/11/2020) | 03/11/2020 | 22/10/2020 | CALADA 72,9129 fim 12 | 72,91 | o que a planilha cobrava desta placa (CALADA) |
| J_L CUSTODIO FLORES LTDA | EZS6135 | parou | 2007 (aditivo, 03/11/2020) | 03/11/2020 | 22/10/2020 | CALADA 72,9129 fim 12 | 72,91 | o que a planilha cobrava desta placa (CALADA) |
| J_L CUSTODIO FLORES LTDA | EZS6485 | parou | 999 (contrato, 13/08/2020) | 13/08/2020 | 03/08/2020 | CALADA 72,9129 fim 12 | 72,91 | o que a planilha cobrava desta placa (CALADA) |
| J_L CUSTODIO FLORES LTDA | NRY6021 | parou | 999 (contrato, 13/08/2020) | 13/08/2020 | 03/08/2020 | CALADA 72,9129 fim 12 | 72,91 | o que a planilha cobrava desta placa (CALADA) |
| L ORSA MODAS E CONFECCOES LTDA | GJE1H95 | sem linha | 3312 (contrato, 01/03/2024) | 01/03/2024 | 05/03/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| L ORSA MODAS E CONFECCOES LTDA | SVI2G27 | sem linha | 3312 (contrato, 01/03/2024) | 01/03/2024 | 05/03/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| L ORSA MODAS E CONFECCOES LTDA | SWB5I31 | sem linha | 3369 (aditivo, 16/04/2024) | 16/04/2024 | 16/04/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| L ORSA MODAS E CONFECCOES LTDA | SWN4I14 | sem linha | 3312 (contrato, 01/03/2024) | 01/03/2024 | 16/04/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| LC BUSCARIOLLO MONTAGEM ELETRICA | QSW7I10 | sem linha | 8643 (aditivo, 20/03/2026) | 20/03/2026 | 12/03/2026 | — | 89,21 | mais comum do cliente (8 de 9; varia 89,21 a 89,21) |
| M TRANS TRANSPORTE E LOGISTICA LTDA | DZB8G23 | sem linha | 8655 (aditivo, 12/04/2026) | 12/04/2026 | 07/04/2026 | — | 83,77 | mais comum do cliente (14 de 33; varia 83,76 a 88,76) |
| M TRANS TRANSPORTE E LOGISTICA LTDA | EMO6299 | sem linha | 8722 (substituicao, 07/05/2026) | 07/05/2026 | 22/05/2026 | — | 83,77 | mais comum do cliente (14 de 33; varia 83,76 a 88,76) |
| M TRANS TRANSPORTE E LOGISTICA LTDA | FDB7E88 | sem linha | 8655 (aditivo, 12/04/2026) | 12/04/2026 | 07/04/2026 | — | 83,77 | mais comum do cliente (14 de 33; varia 83,76 a 88,76) |
| M TRANS TRANSPORTE E LOGISTICA LTDA | FYH5484 | sem linha | 8721 (aditivo, 07/05/2026) | 07/05/2026 | 29/04/2026 | — | 83,77 | mais comum do cliente (14 de 33; varia 83,76 a 88,76) |
| M TRANS TRANSPORTE E LOGISTICA LTDA | HSA0I58 | sem linha | 8655 (aditivo, 12/04/2026) | 12/04/2026 | 07/04/2026 | — | 83,77 | mais comum do cliente (14 de 33; varia 83,76 a 88,76) |
| M TRANS TRANSPORTE E LOGISTICA LTDA | MWS4D74 | sem linha | 8721 (aditivo, 07/05/2026) | 07/05/2026 | 29/04/2026 | — | 83,77 | mais comum do cliente (14 de 33; varia 83,76 a 88,76) |
| M TRANS TRANSPORTE E LOGISTICA LTDA | NYL1G26 | sem linha | 8655 (aditivo, 12/04/2026) | 12/04/2026 | 07/04/2026 | — | 83,77 | mais comum do cliente (14 de 33; varia 83,76 a 88,76) |
| M TRANS TRANSPORTE E LOGISTICA LTDA | OOM4131 | sem linha | 8721 (aditivo, 07/05/2026) | 07/05/2026 | 29/04/2026 | — | 83,77 | mais comum do cliente (14 de 33; varia 83,76 a 88,76) |
| M TRANS TRANSPORTE E LOGISTICA LTDA | RNZ2B40 | sem linha | 8721 (aditivo, 07/05/2026) | 07/05/2026 | 29/04/2026 | — | 83,77 | mais comum do cliente (14 de 33; varia 83,76 a 88,76) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | CAS5454 | parou | 3723 (contrato, 17/01/2025) | 17/01/2025 | 29/01/2025 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | CRW0440 | parou | 2772 (aditivo, 17/10/2022) | 17/10/2022 | 03/11/2016 | CALADA 72,2267 fim 12 | 72,23 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | DKI3A22 | parou | 2989 (aditivo, 22/05/2023) | 22/05/2023 | 05/06/2023 | CALADA 72,2267 fim 12 | 72,23 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | DPE7553 | parou | 3723 (contrato, 17/01/2025) | 17/01/2025 | 29/07/2019 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | DSS3E81 | sem linha | 8637 (aditivo, 05/03/2026) | 05/03/2026 | 05/03/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | EER1318 | parou | 3723 (contrato, 17/01/2025) | 17/01/2025 | 01/03/2017 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | EFO9857 | parou | 3723 (contrato, 17/01/2025) | 17/01/2025 | 28/01/2020 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | EID6445 | parou | 3723 (contrato, 17/01/2025) | 17/01/2025 | 01/03/2017 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | EMW0J91 | sem linha | 3723 (contrato, 17/01/2025) | 17/01/2025 | 20/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | EPQ0909 | parou | 3237 (aditivo, 09/01/2024) | 09/01/2024 | 16/05/2018 | CALADA 72,2267 fim 12 | 72,23 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | EPV4B03 | parou | 8637 (aditivo, 05/03/2026) | 05/03/2026 | 05/03/2026 | CALADA 72,97 fim 12 | 72,97 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | EPX9988 | parou | 833 (aditivo, 04/02/2020) | 04/02/2020 | 28/01/2020 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | ERH0B25 | sem linha | 3723 (contrato, 17/01/2025) | 17/01/2025 | 29/01/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | EVR5537 | sem linha | 3723 (contrato, 17/01/2025) | 17/01/2025 | 01/09/2021 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | EVR6866 | parou | 3723 (contrato, 17/01/2025) | 17/01/2025 | 29/01/2025 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | EWP1979 | parou | 3723 (contrato, 17/01/2025) | 17/01/2025 | 29/01/2025 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | EWV1317 | parou | 3723 (contrato, 17/01/2025) | 17/01/2025 | 29/01/2025 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | FEO6560 | parou | 3723 (contrato, 17/01/2025) | 17/01/2025 | 01/03/2017 | CALADA 72,2267 fim 12 | 72,23 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | FYF4A24 | sem linha | 3744 (substituicao, 05/02/2025) | 05/02/2025 | 29/01/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | FYV7J21 | sem linha | 2626 (aditivo, 27/05/2022) | 27/05/2022 | 26/05/2022 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | GAJ9589 | parou | 3723 (contrato, 17/01/2025) | 17/01/2025 | 08/09/2021 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | GDY3A20 | parou | 8621 (substituicao, 05/03/2026) | 05/03/2026 | 02/03/2026 | CALADA 72,2267 fim 12 | 72,23 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | GFI3G42 | parou | 3723 (contrato, 17/01/2025) | 17/01/2025 | 28/04/2025 | CALADA 72,2267 fim 12 | 72,23 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | GJA6I93 | parou | 3723 (contrato, 17/01/2025) | 17/01/2025 | 15/05/2023 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | QIZ4294 | parou | 3744 (substituicao, 05/02/2025) | 05/02/2025 | 13/02/2025 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | SVJ7H47 | sem linha | 3723 (contrato, 17/01/2025) | 17/01/2025 | 16/05/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | SVS6J23 | sem linha | 3723 (contrato, 17/01/2025) | 17/01/2025 | 09/11/2023 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | SYB6G47 | sem linha | 3661 (aditivo, 27/11/2024) | 27/11/2024 | 26/11/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | TIZ4E48 | parou | 3661 (aditivo, 27/11/2024) | 27/11/2024 | 26/11/2024 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | TJO9I20 | parou | 3731 (aditivo, 31/01/2025) | 31/01/2025 | 21/01/2025 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | TKW3D05 | parou | 3731 (aditivo, 31/01/2025) | 31/01/2025 | 21/01/2025 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | TKX3E22 | sem linha | 3723 (contrato, 17/01/2025) | 17/01/2025 | 02/04/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | UDE1G29 | sem linha | 8636 (aditivo, 20/03/2026) | 20/03/2026 | 09/03/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | UDR5I48 | parou | 8565 (aditivo, 28/01/2026) | 28/01/2026 | 05/02/2026 | CALADA 72,97 fim 12 | 72,97 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | UEF2D06 | parou | 8520 (substituicao, 29/12/2025) | 29/12/2025 | 26/12/2025 | CALADA 90,3092 fim 12 | 90,31 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | UFY3A05 | parou | 8455 (substituicao, 28/10/2025) | 28/10/2025 | 24/10/2025 | CALADA 72,2267 fim 12 | 72,23 | o que a planilha cobrava desta placa (CALADA) |
| MAGARIO DISTRIBUIDORA DE FRUTAS LTDA | UGB3B87 | sem linha | 3723 (contrato, 17/01/2025) | 17/01/2025 | 26/11/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| MARCELO ANTONIO VERGUTZ MENON | ATP2A91 | sem linha | 8547 (substituicao, 30/12/2025) | 30/12/2025 | 08/02/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| MEGAGEO ENGENHARIA DE FUNDACOES LTDA | UDC3C84 | sem linha | 8611 (aditivo, 05/03/2026) | 05/03/2026 | 13/02/2026 | — | 68,12 | mais comum do cliente (13 de 18; varia 68,12 a 78,53) |
| MEGAGEO ENGENHARIA DE FUNDACOES LTDA | UEM9F83 | sem linha | 8708 (aditivo, 27/04/2026) | 27/04/2026 | 17/04/2026 | — | 68,12 | mais comum do cliente (13 de 18; varia 68,12 a 78,53) |
| MEGAGEO ENGENHARIA DE FUNDACOES LTDA | UGC5H67 | sem linha | 8524 (aditivo, 16/12/2025) | 16/12/2025 | 12/12/2025 | — | 68,12 | mais comum do cliente (13 de 18; varia 68,12 a 78,53) |
| MEGAGEO ENGENHARIA DE FUNDACOES LTDA | UGU6E20 | sem linha | 8524 (aditivo, 16/12/2025) | 16/12/2025 | 12/12/2025 | — | 68,12 | mais comum do cliente (13 de 18; varia 68,12 a 78,53) |
| MGA - INDUSTRIA MOVELEIRA LTDA | SUL2C52 | sem linha | 3532 (aditivo, 26/08/2024) | 26/08/2024 | 03/09/2024 | — | 98,28 | mais comum do cliente (16 de 22; varia 88,44 a 98,28) |
| MGA - INDUSTRIA MOVELEIRA LTDA | UEX5E41 | sem linha | 8862 (aditivo, 15/09/2026) | 15/09/2026 | 03/09/2026 | — | 98,28 | mais comum do cliente (16 de 22; varia 88,44 a 98,28) |
| MINAS PONTO RELOGIOS DE PONTO LTDA | HJY5308 | sem linha | 8157 (aditivo, 29/07/2025) | 29/07/2025 | 14/07/2025 | — | 76,07 | mais comum do cliente (4 de 5; varia 76,07 a 76,07) |
| MOTO HELP ENTREGAS RAPIDAS LTDA | ESK1E11 | sem linha | 8881 (aditivo, ) |  | 15/09/2026 | — | 79,90 | mais comum do cliente (62 de 65; varia 79,90 a 84,90) |
| MOTO HELP ENTREGAS RAPIDAS LTDA | ETA3E99 | sem linha | 8897 (aditivo, ) |  | 23/09/2026 | — | 79,90 | mais comum do cliente (62 de 65; varia 79,90 a 84,90) |
| MOTO HELP ENTREGAS RAPIDAS LTDA | TLE2E10 | sem linha | 8882 (aditivo, ) |  | 16/09/2026 | — | 79,90 | mais comum do cliente (62 de 65; varia 79,90 a 84,90) |
| MSTUR TRANSPORTES E SERVICOS LTDA | UDV8D40 | sem linha | 8868 (aditivo, 15/09/2026) | 15/09/2026 | 03/09/2026 | — | 99,90 | valor único das placas do cliente |
| MULTIPLICCA COMERCIO E LOCACAO DE EQUIPAMENTOS PARA IMPRESSA | EPG0334 | sem linha | 3817 (aditivo, 14/04/2025) | 14/04/2025 | 04/04/2025 | — | 70,18 | valor único das placas do cliente |
| MULTIPLICCA COMERCIO E LOCACAO DE EQUIPAMENTOS PARA IMPRESSA | FCP7310 | sem linha | 1005 (substituicao, 21/08/2020) | 21/08/2020 | 02/04/2025 | — | 70,18 | valor único das placas do cliente |
| NEOCA COMERCIO E SERVICOS DE VIDROS E ALUMINIO LTDA | QXG9H83 | sem linha | 8677 (aditivo, 01/04/2026) | 01/04/2026 | 24/02/2026 | — | 94,47 | mais comum do cliente (6 de 8; varia 94,46 a 114,75) |
| OPERATOR ASSESSORIA E ANALISES AMBIENTAIS LTDA | FCR6A58 | sem linha | 2124 (substituicao, 22/03/2021) | 22/03/2021 | 01/04/2021 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| OPERATOR ASSESSORIA E ANALISES AMBIENTAIS LTDA | FFP8A27 | sem linha | 2124 (substituicao, 22/03/2021) | 22/03/2021 | 01/04/2021 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| OPERATOR ASSESSORIA E ANALISES AMBIENTAIS LTDA | FXV1D95 | sem linha | 2286 (contrato, 11/10/2021) | 11/10/2021 | 23/08/2021 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| OPERATOR ASSESSORIA E ANALISES AMBIENTAIS LTDA | GGL8J45 | sem linha | 2698 (aditivo, 09/08/2022) | 09/08/2022 | 02/08/2022 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| OPERATOR ASSESSORIA E ANALISES AMBIENTAIS LTDA | PZY3357 | sem linha | 2286 (contrato, 11/10/2021) | 11/10/2021 | 08/07/2020 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| OPERATOR ASSESSORIA E ANALISES AMBIENTAIS LTDA | QPG9343 | sem linha | 2286 (contrato, 11/10/2021) | 11/10/2021 | 08/07/2020 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| OPERATOR ASSESSORIA E ANALISES AMBIENTAIS LTDA | QQK5466 | sem linha | 2286 (contrato, 11/10/2021) | 11/10/2021 | 02/10/2020 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| ORBI QUIMICA LTDA | FMR6181 | parou | 1037 (aditivo, 01/09/2020) | 01/09/2020 | 25/08/2020 | CALADA 92,7891 fim 12 | 92,79 | o que a planilha cobrava desta placa (CALADA) |
| OXION GASES INDUSTRIAIS SOLDAS E IMPORTADORA LTDA | CTJ0388 | parou | 8471 (contrato, 11/11/2025) | 11/11/2025 | 14/05/2025 | CALADA 79,9 fim 11 | 79,90 | o que a planilha cobrava desta placa (CALADA) |
| OXION GASES INDUSTRIAIS SOLDAS E IMPORTADORA LTDA | DZV9H40 | parou | 8471 (contrato, 11/11/2025) | 11/11/2025 | 10/10/2025 | CALADA 79,9 fim 11 | 79,90 | o que a planilha cobrava desta placa (CALADA) |
| OXION GASES INDUSTRIAIS SOLDAS E IMPORTADORA LTDA | EAM6434 | parou | 8471 (contrato, 11/11/2025) | 11/11/2025 | 14/05/2025 | CALADA 79,9 fim 11 | 79,90 | o que a planilha cobrava desta placa (CALADA) |
| PARTY TO GO LOCACOES LTDA | FEN1C57 | parou | 3328 (aditivo, ) |  | 11/04/2024 | CALADA 72,2267 fim 12 | 72,23 | o que a planilha cobrava desta placa (CALADA) |
| PARTY TO GO LOCACOES LTDA | FNJ3H55 | parou | 2806 (contrato, ) |  | 10/11/2022 | CALADA 72,9129 fim 12 | 72,91 | o que a planilha cobrava desta placa (CALADA) |
| PARTY TO GO LOCACOES LTDA | SWY4C16 | parou | 8746 (aditivo, 06/08/2026) | 06/08/2026 | 05/08/2024 | CALADA 72,4071 fim 12 | 72,41 | o que a planilha cobrava desta placa (CALADA) |
| PARTY TO GO LOCACOES LTDA | TMG7B48 | sem linha | 8032 (aditivo, 29/04/2025) | 29/04/2025 | 22/04/2025 | — | 74,62 | valor único das placas do cliente |
| PARTY TO GO LOCACOES LTDA | TMG9D15 | parou | 8809 (aditivo, 11/08/2026) | 11/08/2026 | 14/04/2025 | ENCERRADA 72,4071 fim 10 | 72,41 | o que a planilha cobrava desta placa (ENCERRADA) |
| PAULO RICARDO MACHADO MAGALHAES | SCK7D62 | sem linha | 3420 (contrato, 23/05/2024) | 23/05/2024 | 04/04/2022 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| PONDTEC CONSULTORIA EM LAGOS ORNAMENTAIS LTDA | YK4745A00R0129419 | sem linha | 8856 (aditivo, 15/09/2026) | 15/09/2026 | 25/08/2026 | — | 101,09 | mais comum do cliente (9 de 10; varia 101,08 a 101,09) |
| PROJETO MAIS COMERCIO E SERVICOS LTDA | QPX0554 | parou | 3166 (contrato, 22/11/2023) | 22/11/2023 | 14/11/2023 | CALADA 60,8605 fim 12 | 60,86 | o que a planilha cobrava desta placa (CALADA) |
| PROJETO MAIS COMERCIO E SERVICOS LTDA | RNC5H49 | parou | 3166 (contrato, 22/11/2023) | 22/11/2023 | 14/11/2023 | CALADA 60,8605 fim 12 | 60,86 | o que a planilha cobrava desta placa (CALADA) |
| PROJETO MAIS COMERCIO E SERVICOS LTDA | RVX2J68 | parou | 3166 (contrato, 22/11/2023) | 22/11/2023 | 14/11/2023 | CALADA 60,8605 fim 12 | 60,86 | o que a planilha cobrava desta placa (CALADA) |
| QUALIPRIME COMERCIO DE ALIMENTOS LTDA - ME | SSS9E56 | sem linha | 3470 (aditivo, 02/07/2024) | 02/07/2024 | 25/06/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| QUICK SERVICE COMERCIO E MANUTENCAO DE EQUIPAMENTOS LTDA | RPD3G50 | sem linha | 8059 (substituicao, 09/05/2025) | 09/05/2025 | 08/05/2025 | — | 68,12 | valor único das placas do cliente |
| RAMOS E COSTA COMERCIAL DE BEBIDAS LTDA | RWD5A83 | parou | 2760 (substituicao, 28/09/2022) | 28/09/2022 | 04/10/2022 | CALADA 77,4138 fim 12 | 77,41 | o que a planilha cobrava desta placa (CALADA) |
| RENOVERDE MANUTENCOES PARA CONDOMINIOS LTDA | TEI6C06 | sem linha | 8865 (aditivo, 15/09/2026) | 15/09/2026 | 10/09/2026 | — | 79,30 | valor único das placas do cliente |
| RENOVERDE MANUTENCOES PARA CONDOMINIOS LTDA | TWZ1D42 | sem linha | 8865 (aditivo, 15/09/2026) | 15/09/2026 | 10/09/2026 | — | 79,30 | valor único das placas do cliente |
| Rogério Alves Rocha | FHO8630 | sem linha | 8487 (contrato, 21/11/2025) | 21/11/2025 | 25/08/2021 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SANDRA MARA EDWIGES DE OLIVEIRA EIRELI | FBT2E72 | parou | 2475 (substituicao, 06/04/2022) | 06/04/2022 | 11/05/2022 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| SANDRA MARA EDWIGES DE OLIVEIRA EIRELI | FNO0I64 | parou | 2325 (contrato, 18/11/2021) | 18/11/2021 | 16/11/2021 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| SANDRA MARA EDWIGES DE OLIVEIRA EIRELI | QMW9F96 | parou | 2325 (contrato, 18/11/2021) | 18/11/2021 | 16/11/2021 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| SANEX SOLUCOES EIRELI | FMU2255 | sem linha | 7096 (aditivo, 25/03/2024) | 25/03/2024 | 08/04/2025 | — | 81,06 | mais comum do cliente (23 de 36; varia 81,06 a 121,74) |
| SANEX SOLUCOES EIRELI | SVL9C39 | sem linha | 8008 (substituicao, 14/04/2025) | 14/04/2025 | 20/05/2025 | — | 81,06 | mais comum do cliente (23 de 36; varia 81,06 a 121,74) |
| SANEX SOLUCOES EIRELI | TKD7D01 | sem linha | 8008 (substituicao, 14/04/2025) | 14/04/2025 | 09/04/2025 | — | 81,06 | mais comum do cliente (23 de 36; varia 81,06 a 121,74) |
| SATECH MANUTENCAO INDUSTRIAL LTDA | SYH6J90 | sem linha | 8118 (aditivo, 17/06/2025) | 17/06/2025 | 04/06/2025 | — | 70,73 | valor único das placas do cliente |
| SERGIO IMPROTA 04384481896 | BAZ8862 | parou | 2050 (contrato, 27/12/2020) | 27/12/2020 | 30/11/2020 | CALADA 66,0476 fim 12 | 66,05 | o que a planilha cobrava desta placa (CALADA) |
| SILVEIRA & LIMA BAR E LANCHONETE LTDA | FOT1877 | sem linha | 8496 (contrato, 26/11/2025) | 26/11/2025 | 27/11/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SILVEIRA & LIMA BAR E LANCHONETE LTDA | QSW6H79 | sem linha | 8730 (substituicao, 26/05/2026) | 26/05/2026 | 20/10/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SMARTPOP INDUSTRIA E COMERCIO LTDA | FGU3I65 | sem linha | 2365 (aditivo, 09/12/2021) | 09/12/2021 | 06/12/2021 | — | 94,85 | mais comum do cliente (1 de 2; varia 94,85 a 99,23) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | EAV3370 | sem linha | 196 (aditivo, ) |  | 24/06/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | EWS7508 | sem linha | 196 (aditivo, ) |  | 19/06/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | FIR4384 | sem linha | 224 (aditivo, ) |  | 10/09/2018 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | FIR4385 | sem linha | 224 (aditivo, ) |  | 10/09/2018 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | FIR4386 | sem linha | 196 (aditivo, ) |  | 19/06/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | FPY1544 | sem linha | 348 (aditivo, ) |  | 26/09/2018 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | FWX4336 | sem linha | 348 (aditivo, ) |  | 26/09/2018 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | GAO7379 | sem linha | 348 (aditivo, ) |  | 26/09/2018 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | GCX4108 | sem linha | 224 (aditivo, ) |  | 10/09/2018 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | GGX2505 | sem linha | 348 (aditivo, ) |  | 26/09/2018 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | GGX5099 | sem linha | 224 (aditivo, ) |  | 10/09/2018 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | GIE7228 | sem linha | 196 (aditivo, ) |  | 24/06/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | GIW1029 | sem linha | 196 (aditivo, ) |  | 19/06/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | TJO5268 | sem linha | 8167 (aditivo, 30/07/2025) | 30/07/2025 | 16/07/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | TKO8C51 | sem linha | 7225 (substituicao, 13/02/2025) | 13/02/2025 | 13/03/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | TLZ1B59 | sem linha | 8076 (substituicao, 28/05/2025) | 28/05/2025 | 22/05/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | UDN3I78 | sem linha | 8508 (substituicao, 03/12/2025) | 03/12/2025 | 10/12/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SOUZA VIVEIROS COMERCIO DE EMBALAGENS LTDA | UDN9I74 | sem linha | 8508 (substituicao, 03/12/2025) | 03/12/2025 | 10/12/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| SP INTELIGENCIA DIGITAL LTDA | DJL1720 | parou | 3359 (substituicao, 16/04/2024) | 16/04/2024 | 23/05/2024 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| SP INTELIGENCIA DIGITAL LTDA | DKH6C47 | parou | 3047 (aditivo, 15/08/2023) | 15/08/2023 | 01/08/2023 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| SP INTELIGENCIA DIGITAL LTDA | DNV4453 | parou | 2800 (contrato, 29/11/2022) | 29/11/2022 | 22/11/2022 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| SP INTELIGENCIA DIGITAL LTDA | EOK8027 | parou | 2800 (contrato, 29/11/2022) | 29/11/2022 | 22/11/2022 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| SP INTELIGENCIA DIGITAL LTDA | FWO3D67 | parou | 3047 (aditivo, 15/08/2023) | 15/08/2023 | 01/08/2023 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| SP INTELIGENCIA DIGITAL LTDA | OFD7C53 | parou | 3047 (aditivo, 15/08/2023) | 15/08/2023 | 12/07/2023 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| SP INTELIGENCIA DIGITAL LTDA | OYO3G94 | parou | 3047 (aditivo, 15/08/2023) | 15/08/2023 | 12/07/2023 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| SR III INDUSTRIA E COMERCIO DE LUBRIFICANTES LTDA | AZK2J63 | parou | 3184 (contrato, 01/12/2023) | 01/12/2023 | 22/11/2023 | CALADA 72,2267 fim 12 | 72,23 | o que a planilha cobrava desta placa (CALADA) |
| SR III INDUSTRIA E COMERCIO DE LUBRIFICANTES LTDA | MVV3F20 | parou | 3274 (aditivo, 07/02/2024) | 07/02/2024 | 30/01/2024 | CALADA 72,2267 fim 12 | 72,23 | o que a planilha cobrava desta placa (CALADA) |
| SR III INDUSTRIA E COMERCIO DE LUBRIFICANTES LTDA | QPF0F09 | parou | 3274 (aditivo, 07/02/2024) | 07/02/2024 | 30/01/2024 | CALADA 72,2267 fim 12 | 72,23 | o que a planilha cobrava desta placa (CALADA) |
| SWM - COMERCIO E LOCACAO DE IMOVEIS LTDA | BAZ4B48 | sem linha | 8509 (aditivo, 29/12/2025) | 29/12/2025 | 04/12/2025 | — | 73,45 | mais comum do cliente (2 de 3; varia 73,45 a 81,05) |
| TERACOLD REFRIGERACAO LTDA | DWG6I40 | sem linha | 8839 (aditivo, 11/09/2026) | 11/09/2026 | 13/08/2026 | — | 114,04 | valor único das placas do cliente |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | KOA3J20 | sem linha | 3756 (contrato, 05/02/2025) | 05/02/2025 | 03/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | KON5F27 | sem linha | 3756 (contrato, 05/02/2025) | 05/02/2025 | 03/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | KPG8986 | sem linha | 3756 (contrato, 05/02/2025) | 05/02/2025 | 03/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | KRJ0A48 | sem linha | 3756 (contrato, 05/02/2025) | 05/02/2025 | 03/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | KRP5I06 | sem linha | 8641 (aditivo, 05/03/2026) | 05/03/2026 | 06/03/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | KWS3J88 | sem linha | 3756 (contrato, 05/02/2025) | 05/02/2025 | 03/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | KXJ4D81 | sem linha | 3756 (contrato, 05/02/2025) | 05/02/2025 | 03/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | KXK3H36 | sem linha | 3756 (contrato, 05/02/2025) | 05/02/2025 | 03/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | KXV3097 | sem linha | 3756 (contrato, 05/02/2025) | 05/02/2025 | 03/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | LMO3F90 | sem linha | 8156 (aditivo, 30/06/2025) | 30/06/2025 | 11/07/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | LST3G76 | sem linha | 8156 (aditivo, 30/06/2025) | 30/06/2025 | 11/07/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | LTX3160 | sem linha | 3756 (contrato, 05/02/2025) | 05/02/2025 | 03/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | ORB8F96 | sem linha | 3756 (contrato, 05/02/2025) | 05/02/2025 | 03/02/2025 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | OVI0A82 | sem linha | 8899 (aditivo, ) |  | 27/10/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | TTB6H57 | sem linha | 8606 (aditivo, 05/03/2026) | 05/03/2026 | 12/02/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | TTP5H82 | sem linha | 8594 (substituicao, 13/02/2026) | 13/02/2026 | 13/02/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | TTP6F84 | sem linha | 8606 (aditivo, 05/03/2026) | 05/03/2026 | 12/02/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | TTQ8C53 | sem linha | 8641 (aditivo, 05/03/2026) | 05/03/2026 | 06/03/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | TTS4F65 | sem linha | 8606 (aditivo, 05/03/2026) | 05/03/2026 | 12/02/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | TTV2C76 | sem linha | 8641 (aditivo, 05/03/2026) | 05/03/2026 | 06/03/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | TUE2C35 | sem linha | 8606 (aditivo, 05/03/2026) | 05/03/2026 | 12/02/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | TUN5F58 | sem linha | 8766 (aditivo, 26/06/2026) | 26/06/2026 | 23/06/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TGS RIO ALUGUEL DE CACAMBAS E RECICLAGEM DE ENTULHO LTDA | TUW3F47 | sem linha | 8641 (aditivo, 05/03/2026) | 05/03/2026 | 06/03/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| THAIS MARUOKA DA SILVA | ESS5127 | sem linha | 8859 (contrato, ) |  | 04/09/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| THAIS MARUOKA DA SILVA | QSS9F30 | sem linha | 8859 (contrato, ) |  | 04/09/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| THAIS MARUOKA DA SILVA | SSL1I95 | sem linha | 8859 (contrato, ) |  | 04/09/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| THIAGO PIRES PENOLAZZI | TJU8J70 | sem linha | 3596 (substituicao, 11/10/2024) | 11/10/2024 | 08/10/2024 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TRANSLUZ TRANSPORTES EIRELI - EPP | PUD7186 | parou | 2101 (aditivo, ) |  | 23/02/2021 | CALADA 86,8347 fim 12 | 86,83 | o que a planilha cobrava desta placa (CALADA) |
| TRZ COMERCIAL LTDA | DMM6659 | parou | 487 (aditivo, ) |  | 27/03/2019 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| TRZ COMERCIAL LTDA | EMU0I04 | parou | 2709 (aditivo, 09/08/2022) | 09/08/2022 | 08/08/2022 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| TRZ COMERCIAL LTDA | FQO2G08 | parou | 2253 (aditivo, 28/09/2021) | 28/09/2021 | 24/09/2021 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| TRZ COMERCIAL LTDA | FWK7414 | parou | 242 (aditivo, ) |  | 16/05/2018 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| TRZ COMERCIAL LTDA | GCA3A82 | parou | 3127 (aditivo, 04/10/2023) | 04/10/2023 | 29/09/2023 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| TRZ COMERCIAL LTDA | GFA2I18 | parou | 3105 (substituicao, 19/09/2023) | 19/09/2023 | 20/09/2023 | CALADA 82,5596 fim 12 | 82,56 | o que a planilha cobrava desta placa (CALADA) |
| TRZ COMERCIAL LTDA | QTQ0E79 | sem linha | 8654 (aditivo, 20/03/2026) | 20/03/2026 | 19/03/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TRZ COMERCIAL LTDA | UOU9G08 | sem linha | 8790 (aditivo, 16/07/2026) | 16/07/2026 | 13/07/2026 | — | — | sem preço (cliente sem placa cobrável na planilha) |
| TRZ EXPRESS TRANSPORTES LTDA | FBR2787 | sem linha | 2681 (contrato, 21/07/2022) | 21/07/2022 | 22/02/2019 | — | 85,29 | mais comum do cliente (19 de 20; varia 85,29 a 106,64) |
| VP EQUIPAMENTOS E SERVICOS LTDA | SEE7G01 | parou | 3698 (substituicao, 07/01/2025) | 07/01/2025 | 10/01/2025 | CALADA 72,33 fim 12 | 72,33 | o que a planilha cobrava desta placa (CALADA) |
| WILLIAN ANDERSON ROCHA DE CAMPOS | DTE5C79 | sem linha | 2747 (contrato, 09/09/2022) | 09/09/2022 | 02/09/2022 | — | — | sem preço (cliente sem placa cobrável na planilha) |
