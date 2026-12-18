# FPSL interno (novo)

Criado em 14/12/2026. **Isolado do FPSL atual (`~/fpsl_weso`), que não se mexe** (o que vem de lá é lido ou copiado, nunca alterado). Pasta, banco, serviço e chave próprios. Quem fala com ele é o MoviZap, pela passagem `/api/fpsl-interno/<caminho>`; ele só escuta em `127.0.0.1:8016`.

## O que tem

| Arquivo | O que é |
|---|---|
| `app.py` | O serviço (FastAPI). Toda rota, menos `/api/saude`, pede a chave em `X-Interno-Key`; quem age vem em `X-Ponte-Usuario`. |
| `fpsl_interno/nucleo.py` | O termo movimenta tudo; a chave é 1 veículo do cliente. Tabelas: `termo`, `termo_linha`, `cliente`, `cliente_veiculo`, `inventario`, `variavel`, `movimento`, `equipamento_instalado`, `pendencia`, `evento`. |
| `fpsl_interno/ordem.py` | A Ordem de Serviço (versão 2): campos da raspagem do hControl, itens com as flags Comodato e Cobrar, técnicos (agendamento), equipamentos, anexos, histórico; finalizar, reabrir, excluir; lista com os filtros, o prazo pelo SLA e as visões. A numeração segue a do Harmonit (`meta.os_numero_base`). |
| `fpsl_interno/dominios.py` | Os cadastros que regulam a OS: Prioridade, Problema, Tipo, Situação e o Status fixo de 18 códigos, com os ids do Harmonit. |
| `fpsl_interno/bases.py` | Bases de apoio CLONADAS (a tela só lê): clientes, técnicos, itens do catálogo, vínculos de item e modelos de rastreador. |
| `fpsl_interno/operacoes/` | A aba Operações do FPSL atual, por dentro: `pdf_extractor`, `operacoes_extracao`, `operacoes_conferencia`, `operacoes_config`, `placas`, `operacoes_os` e `operacoes_retirada` são CÓPIAS sem mudar regra; `storage_interno` e `equipamentos_internos` respondem pela base interna o que lá vinha do banco e da WESO; `rotas.py` são as rotas da guia "Gerar do termo", com a etapa nova "Itens por placa". |
| `fpsl_interno/checklist.py` | O checklist do técnico: as perguntas por TIPO de OS (`checklist_modelo`: padrão, instalação, retirada, entrega de item, substituição, manutenção e os que forem criados), a resposta (com o retrato das perguntas do dia) e o LINK por OS (72 h, morre ao enviar). |
| `fpsl_interno/carga_base.py`, `carregar_base.py` | Carga dos veículos ativos da WESO (planilha), com rastreador e chip. |
| `fpsl_interno/leitor.py` | Extrator antigo dos termos (usado só por `/api/termo/ler` e `/aplicar`, que a tela não usa mais). |

## Rodar e testar

Serviço: `systemctl --user restart fpsl-interno` (unidade de usuário; não precisa de root).

Testes (banco temporário; saem com 1 se falharem):

```
cd ~/fpsl_interno
./venv/bin/python tests/teste_nucleo.py
./venv/bin/python tests/teste_app.py
./venv/bin/python tests/teste_os.py
./venv/bin/python tests/teste_checklist_link.py
./venv/bin/python tests/teste_gerar_do_termo.py          # clona as bases só por leitura; precisa rodar na VPS
cd ~/fpsl_weso && ./venv/bin/python ~/fpsl_interno/tests/teste_operacoes_identica.py   # a cópia da Operações é igual à original? (leva ~10 min)
```

## Rotinas (`deploy/`)

- `backup.py` — cópia datada do banco e dos arquivos em `~/backups/fpsl_interno/` (cron diário 02:40).
- `exportar_catalogo_movizap.py` (com o venv do MoviZap) e `clonar_bases.py` — reclonar clientes, técnicos, itens, vínculos e modelos. É manual: vínculo ou item novo criado no FPSL atual ou no catálogo só aparece aqui depois de reclonar.
- `faixa_de_teste.py abrir | fechar` — para testar escrita no banco de verdade: `abrir` faz as próximas OS nascerem de 900.001; `fechar` apaga só o que o teste criou (OS, checklists, rodadas e veículos do teste) e volta a numeração.
- `olhar_fpsl_atual.py` — nomes de tabela e contagens do FPSL atual, só leitura.

## Sonda de navegador (`sonda/`)

`previa2.sh subir | derrubar` sobe prévias locais dos builds novos do MoviZap (painel em 5199, página pública em 5198) sem publicar nada. `usuario_sonda.py` cria e apaga o atendente efêmero. `sonda_os2.cjs`, `sonda_nova.cjs`, `sonda_cel.cjs` e `sonda_checklist.cjs` abrem a tela no Chromium, exercitam os gestos e fotografam. `gerar_pdfs.py` gera, sem enviar, os PDFs da OS e do checklist.

## O que não está feito

- Saldo inicial do inventário (a carteira de hoje, por placa) não foi carregado: o inventário só tem o que entrar pela guia daqui para a frente.
- O Financeiro ainda não lê o inventário (lê a planilha, no FPSL atual); a OS nova finalizada com item "cobrar" ainda não cai na variável do mês.
- Não há "desfazer termo": termo aplicado no inventário não volta se as OS forem excluídas.
- Escrita na WESO: o interruptor existe (`operacoes/rotas.py`, `ESCRITA_WESO_LIGADA = False`), a chamada em si não foi portada.
- Não há tela de Vínculos: item do termo sem vínculo trava a geração até o vínculo nascer no FPSL atual e as bases serem reclonadas.
- "Retomar rodada" da Operações não foi trazido.
- A pasta não está no git; a restauração do backup não foi ensaiada.

## Vínculo por código do catálogo (decisão de 14/12, fim da tarde)

🔵 Dele: *"a nova relação de vínculo será por código, independente do nome, a partir do catálogo"*.

Feito: `vinculo_item` e `modelo_produto` ganharam a coluna `codigo` (o código do item no catálogo: `P-`, `S-`, `A-`). `deploy/clonar_bases.py` preenche o código a cada clonagem e imprime o que ficou sem. Retrato de 14/12: 104 vínculos — 62 com código; 34 ocultos de propósito (mensalidades, planos e "sem ...", que não vão à OS e não apontam item); 8 visíveis SEM código, porque os dois itens de origem para onde apontam não estão no catálogo (`45689` BLOQUEIO VEICULAR, 2 nomes; `50700` RASTREADOR TELEMETRIA AVANÇADA, 6 nomes). 24 modelos de rastreador — 23 com código; falta o `XT40-TM` (origem `600267`).

Ainda NÃO feito: a busca do vínculo continua sendo pelo NOME do item no termo (é a regra copiada da Operações); o código é guardado ao lado e é o que a OS grava no item. Trocar a busca para o código depende de o termo trazer o código (ver `Proximos_Passos.md`).

## O termo no inventário (14/12, fim da tarde)

Ao **Gerar as OS**, o mesmo PDF da rodada é aplicado no inventário do cliente (`operacoes/rotas.py`, `aplicar_no_inventario`): veículo que entra, sai ou troca; item mensal, comodato ou teste por placa; cobrança única na variável do mês. A resposta do gerar traz `inventario` (aplicado ou o motivo), e a tela mostra.

- **São dois leitores, de propósito.** O da Operações alimenta a OS; o de contrato (`leitor.py`) alimenta o inventário. Medido em `tests/ensaio_adaptador.py`: o da Operações não traz o que o inventário precisa (o "Adicional mensal" sai sem regra, o item devolvido na rescisão sai como comodato, a substituição não traz item).
- **Conferência entre os dois:** as placas têm de ser as mesmas. Se não forem (placa corrigida à mão na etapa 3, por exemplo), o inventário não muda e a tela diz por quê.
- **A marcação "Itens por placa" vale para os dois lados.** O adicional mensal de um acessório segue a placa do acessório.
- **Cliente:** vale o conferido na etapa 2, não o que o papel escreveu.
- **Nunca derruba a geração das OS** e não aplica o mesmo termo duas vezes.
- Prova: `tests/teste_termo_inventario.py` — nos 11 termos de fixture o inventário deixado pela guia é igual ao do caminho provado (leitor + `nucleo.aplicar_termo`).

## Checklist do técnico por TIPO de OS (14/12, tarde)

As perguntas do checklist são por tipo de OS e editáveis na aba **Perguntas** do Checklist interno (MoviZap, `OPE_3.1`).

| O quê | Onde |
|---|---|
| Tipos semeados | Padrão (`checklist-servico`), Instalação, Retirada, Entrega de item, Substituição, Manutenção. A semente só entra onde o tipo não existe: reiniciar não regrava edição nem ressuscita tipo excluído. |
| Listar | `GET /api/checklist/modelos` (com `alterado_em`; não traz excluídos) |
| Ler um tipo | `GET /api/checklist/modelo/{slug}?todos=1` |
| Criar | `POST /api/checklist/modelo` com `titulo` e, opcional, `de` (slug de origem da cópia) ou `em_branco` (só as 4 perguntas do sistema). Sem os dois, copia o padrão. |
| Salvar | `POST /api/checklist/modelo/{slug}` (`titulo`, `ativo`, `campos`) |
| Excluir | `POST /api/checklist/modelo/{slug}/excluir`. É marca (`excluido_em`), não DELETE: respostas e links antigos continuam lendo o tipo. O padrão não se exclui. O nome excluído pode ser criado de novo (a linha é reaproveitada). |
| Qual tipo vale para a OS | `checklist.modelo_da_os`: o tipo ATIVO cujo nome aparece no serviço, no problema ou no tipo da OS; senão o padrão. O operador pode trocar ao gerar o link (`?modelo=`) e ao preencher. |
| Perguntas do sistema | `acompanhante_nome`, `acompanhante_doc`, `assinatura`, `assinatura_tecnico`: não saem, não mudam de tipo, sempre obrigatórias. |
| Retrato | `checklist_resposta.campos_json` guarda as perguntas do dia: editar ou excluir um tipo não muda a leitura do que já foi recebido. |
| Testes | `tests/teste_checklist_modelos.py` |
| Sondas (Chromium) | `sonda/sonda_perguntas_v2.cjs` (cria, edita e exclui o tipo "Zz teste sonda"; depois apagar a linha marcada no banco) |
| Mockups | `mockup/checklist_perguntas.html` (1º desenho, recusado) e `mockup/checklist_perguntas_v2.html` (aprovado) |

## 15/12/2026 — a amarra com o inventário e a base do cliente

| Arquivo | O que é |
|---|---|
| `fpsl_interno/amarracao.py` | Dá o CÓDIGO do inventário (o do catálogo do MoviZap) ao rastreador e ao chip de cada veículo (`equipamento_instalado.rastreador_codigo`, `chip_codigo`) e à linha de contrato (`inventario.codigo`, gravado quando a linha nasce; o reajuste mantém). O que não casa fica sem código. Não confirma transação: quem chama faz o commit (o termo é aplicado dentro de um ponto de salvamento). |
| `fpsl_interno/base_cliente.py` | A base do cliente montada de Termos × WESO × OS × Planilha Lei: uma linha MENSAL por veículo ativo da WESO (item = plano, valor e termo da Planilha Lei), a partir de um termo de BASE de número negativo; o que não casa vira pendência com a última OS. `RD` = segundo rastreador da mesma placa, com linha própria. |
| `deploy/carregar_base_cliente.py <doc> [--executar\|--desfazer]` | Um cliente: sem flag só mostra; `--desfazer` apaga só o que a base criou. |
| `deploy/lote_base.py [--planos\|--executar]` | Todos os clientes com veículo ativo; `--planos` lista os planos da WESO que faltam no catálogo. |
| `deploy/criar_planos_no_catalogo.py` | Roda com o venv do MoviZap; cria os planos como serviço mensal. Depois: `exportar_catalogo_movizap.py` + `clonar_bases.py`. |

Testes novos: `tests/teste_amarracao.py` (11) e `tests/teste_base_cliente.py` (27).
A rota `/api/cliente/{doc}/inventario` devolve o código e o nome do item do rastreador, do chip e de cada linha, e as pendências abertas do cliente.
Estado em 15/12: 1.897 veículos ativos, 1.897 linhas mensais (R$ 128.637,52/mês), 1.732 pendências abertas, nenhum termo de verdade aplicado ainda.
Sempre `deploy/backup.py` antes de gravar em lote.

## 15/12/2026 (noite) — a pendência tem TIPO

🔵 Proposta que ele mandou seguir: separar as pendências que são limite do cruzamento das divergências reais. Nada some; só deixa de misturar.

- `pendencia.tipo`: `divergencia` (padrão) ou `limite_do_cruzamento`. A coluna nasce no esquema e, em banco que já existia, ao abrir (`nucleo.abrir`).
- Regra única (`base_cliente.tipo_da_pendencia`): é limite do cruzamento a pendência "está na WESO e não aparece nos termos" quando o identificador não é placa (chassi, provisório, "a definir") ou quando o cliente não tem placa nenhuma nos termos. Todo o resto é divergência.
- A base nova já nasce com o tipo (`montar`/`carregar`). As que existiam foram classificadas por `deploy/classificar_pendencias.py` (ensaio sem argumento; `--executar` grava; idempotente).
- Medido em produção depois de gravar: 1.732 abertas = 1.546 divergências + 186 limite do cruzamento (50 clientes; 14 deles sem documento na chave).
- Rotas: `GET /api/pendencias` devolve `tipo` em cada item, `por_tipo` com a contagem das duas e aceita `?tipo=`; `GET /api/cliente/{doc}/inventario` devolve `tipo` em cada pendência.
- MoviZap: a aba Inventário do cliente (Gestão de Contratos) mostra dois cartões, "Pendências · N" e "Limite do cruzamento · N"; grupo vazio não desenha.
- Testes: `tests/teste_base_cliente.py` (37) e `tests/teste_app.py` (53); no MoviZap, `frontend/src/pendencia_por_tipo_1512.teste.js` (5).
- Backup antes: `~/backups/fpsl_interno/fpsl_interno_20261215_2046.db`. Cópias: `*.bak_2026-12-15_tipo`.
- Falta: a lista dos 14 clientes sem documento para ele informar; o cartão "Limite do cruzamento" não foi fotografado (a Moto Help, cliente aberto na sonda, só tem divergências).
- ⚠️ `tests/teste_operacoes_identica.py` roda com o venv do FPSL ATUAL (`cd ~/fpsl_weso && ./venv/bin/python ...`); com o venv daqui ele fica preso.

## 16/12/2026

- **Link do checklist vale 24 horas** (era 72): decisão dele de 14/12, no ar em 16/12 (`HORAS_DO_LINK` em `fpsl_interno/checklist.py`; `tests/teste_checklist_link.py` confere as 24 h).
- **Rota nova, só leitura:** `GET /api/base/equipamentos` (`bases.equipamentos`): rastreador e chip de cada veículo ATIVO, com placa e o código do inventário. Quem lê é o Estoque do MoviZap (Resumo, Base tecnológica e Relatórios).
- **Link novo reabre a resposta do checklist** (dele, 16/12): `abrir_link` devolve `anterior` quando a OS já tem resposta do mesmo tipo, e `responder_pelo_link` passa a CORRIGIR a mesma resposta (`checklist.corrigir`). Tabela nova `checklist_resposta_versao` (o retrato antes de cada correção) e colunas `checklist_resposta.editado_em`, `edicoes` e `checklist_arquivo.substituido_em` (criadas pelo `preparar` na subida). Arquivo substituído não é apagado; as leituras passam a ignorar o substituído. Cópia do banco de antes: `~/backups/fpsl_interno/fpsl_interno_antes_reabrir_1612.db`.

## 15/12/2026 (noite) — códigos de chip, de modelo e dos itens de contrato (saiu do `Proximos_Passos.md` na limpeza de 16/12; texto como estava lá)

- **Chips e modelos sem código (B13):** cruzamento com o Harmonit chip a chip e série a série (`~/fpsl_interno/deploy/cruzar_com_harmonit.py`, roda com o venv do FPSL atual → `entrada/cruzamento_harmonit.json` → `clonar_bases.py` aplica). Resultado: 1.878/1.878 rastreadores e 1.845/1.878 chips com código ("Genérica" = Eseye só onde o Harmonit não respondeu). Sobram 30 veículos sem chip na planilha e 3 chips VIVO que o Harmonit não conhece. 🚨 O cruzamento é RETRATO: depois de carga nova da planilha da WESO, rodar de novo.
- **Os 34 itens de contrato sem código (B14):** 19 já existiam no catálogo com o mesmo nome (ligados pelo nome na clonagem) e 15 criados (S-172 a S-186, origem `contrato_vinculo`); 104/104 vínculos com código. Scripts `deploy/itens_de_contrato.py` e `criar_itens_de_contrato.py`.

## 17/12/2026

- **Itens novos do catálogo (decisão dele de 14/12, executada em 17/12):** os três itens já existiam desde a carga do Estoque de 15/12: `P-111 XT40_TM` (origem 600267), `P-114 RASTREADOR TELEMETRIA AVANÇADA` (origem 50700, inativo no catálogo) e `P-123 BLOQUEIO VEICULAR` (origem 45689, inativo no catálogo). `S-037 CENTRAL 24 HORAS` passou a cobrança **mensal** no catálogo do MoviZap (só a cobrança mudou). Bases reclonadas: 330 produtos, 104 de 104 vínculos e 24 de 24 modelos com código. Backup antes: `~/backups/fpsl_interno/fpsl_interno_20261217_0909.db`.
- **Checklists do técnico enxugados (dele, 17/12: "faça o 14"):** Retirada 29 → 26 (saíram local de ocultação, foto da fiação e foto da ocultação; "Acessórios" virou "Acessórios retirados" e a foto do ID é do rastreador retirado) · Entrega de item 29 → 7 (visita, foto do item entregue obrigatória, observação e as 4 do sistema; saiu tudo do veículo e da instalação) · Manutenção 29, com o local de ocultação opcional ("se mudou"). Padrão, Instalação e Substituição seguem com as 29. Tudo editável na aba Perguntas. Backup antes: `fpsl_interno_20261217_1024.db`.
