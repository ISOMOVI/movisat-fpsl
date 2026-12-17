# 28 — Operações: a aba única que substitui Cadastro de Placas e Gerar OS

> Especificação fechada com o usuário em 2026-08-19, antes de qualquer código.
> Escrita porque acumulamos 11 perfis, 2 renomes, 6 regras mudadas e uma rotina
> com 4 casos em quatro mensagens de conversa — e o que não vira spec vira
> interpretação minha. Foi interpretação minha que produziu três pendências
> inventadas no mesmo dia.

---

## Por que a aba existe

Não é organização. **Hoje o operador sobe o mesmo termo duas vezes**, em duas
telas, e cada uma extrai o PDF por conta própria. Pior: a corrente
**cliente → placa → OS não é imposta em lugar nenhum**. Dá para gerar OS de
placa que não existe na WESO, e o resultado é OS sem equipamento e sem chip —
que é exatamente a forma da OS 16775.

A tela única não é conveniência. É o que torna a ordem obrigatória.

---

## Identidade

| | |
|---|---|
| Código | `OPR_1.1` |
| Título | Operações |
| Rota | `/painel/operacoes` |
| Permissão | `operacoes` (nova, ninguém tem) |
| Menu | **dentro desde 20/08** (decisão sua). Nasceu fora porque estava pela metade |

🚨 **NASCE AO LADO, NÃO POR CIMA.** As duas telas atuais continuam no ar e
intactas. A substituição é a última fase, e só depois de uso real. É o oposto
do que se fez com o interruptor do Cadastro de Placas em 19/08, onde a remoção
veio antes da garantia do que dependia dele.

---

## Clonar × reusar — o critério que decide o desenho

> **Se a regra muda entre a aba velha e a nova, CLONA. Se é infraestrutura sem
> regra, REUSA.**

Compartilhar o que muda obriga a escolher entre quebrar a aba velha e travar a
nova. E as duas velhas vão ser apagadas: o que a nova precisar tem de já morar
nela.

| Recurso | Decisão | Por quê |
|---|---|---|
| `client.py`, `harmonit_client.py` | reusa | fala HTTP com os fornecedores, zero regra |
| `storage.py` | reusa, **tabelas próprias** | o banco é um só; as tabelas da aba nascem com nome próprio |
| `auth.py`, `telas.py`, `abas.py` | reusa | permissão é do painel, não da aba |
| `sidebar.js`, `barra_status.*`, CSS | reusa | é o padrão visual dos quatro painéis |
| `templates_config.py` | **CLONA** | os perfis vão de 9 para 11, com 2 renomes e 6 regras mudadas |
| `equipamentos.py` | **CLONA** | carrega decisão: marcadores, limiares, `liberar_recipiente`, a regra do modelo |
| Montagem de OS | **CLONA** | é o coração das 6 regras que mudaram |
| Cadastro de placa | **CLONA** | ganha a etapa de cliente na frente e a `placa_entrada` |
| `pdf_extractor.py` | **reusa** | 931 linhas e a regra dele NÃO muda: os padrões de documento são os mesmos |

⚠️ **O `pdf_extractor` é a única exceção, e é o risco que fica de pé.** É o
único ponto que a aba nova e as velhas dividem de verdade. Se ele precisar
mudar para a aba nova antes da substituição, a mudança atinge as três telas. A
alternativa era clonar 931 linhas do componente mais testado do projeto
(57 verificações no `teste_regressao_extracao`) — escolha consciente.

### 🚨 O `os_router.py` NÃO pode ser apagado

Ele hospeda as rotas da tela de **Vínculos**, que fica:

```
/painel/api/vinculos                  requer_aba("vinculos")
/painel/api/vinculos/extrair-preview  requer_aba("vinculos")
/painel/api/perfis                    ← vinculos.html também consome
/painel/api/produtos/buscar           ← idem
/painel/api/servicos/buscar           ← idem
```

A limpeza final não é apagar dois arquivos: é **partir o `os_router` em dois**.
O que é de Vínculos fica; o que é de Gerar OS sai. 1.303 linhas hoje.

---

## Os 12 perfis (11 até 23/09)

⚠️ **Os dois renomes existem porque o perfil é definido pelo que a OS FAZ, não
pelo motivo comercial.** Teste de tecnologia faz o mesmo que contrato novo:
placa nova, instalação, comodato, 1 OS por placa. Perfis separados duplicariam
template e ids idênticos. E só ficou possível agora: antes da regra 4, a
financeira de valor zero **escondia os itens**; com eles aparecendo e o
`cobrar` desmarcado, o mesmo perfil serve contrato pago e teste gratuito — quem
separa é o valor, não uma flag.

| # | Perfil | Termo | Etapa 3 | Recipiente | OS operacional | OS financeira |
|---|---|---|---|---|---|---|
| 1 | Contrato novo ou teste de tecnologia | sim | cria | — | 1/placa | 1/termo |
| 2 | Aditivo ou teste upgrade | sim | cria | — | 1/placa | 1/termo |
| 3 | Rescisão | sim | confere | — | 1/placa | 1/termo |
| 4 | Substituição | sim | cria a `placa_entrada` | — | 2/placa | 1/termo, R$ 299,90 marcado |
| 5 | Transferência — novo titular | sim | confere | — | 1 (comodato) | 1 |
| 6 | Transferência — antigo titular | sim | confere | — | 1 agregada, sem flag nenhuma | **não tem** |
| 7 | Upgrade de tecnologia | sim | cria | `-UPGRADE`, **só WESO** | 1/placa | 1/termo |
| 8 | Manutenção no local | não | confere | — | 1/placa | **não tem** |
| 9 | Manutenção com troca | não | cria placa e recipiente | `-MANUT`, **só WESO** | 1/placa | **não tem** |
| 10 | Ressarcimento sem termo | não | confere | — | **1 híbrida/termo** | é a híbrida |
| 11 | Ressarcimento com termo | sim | confere | — | **1 híbrida/termo** | é a híbrida |
| 12 | **NOVO - Termo de transf. de tit.: Rescisão** (23/09) | sim, **leitor próprio** | confere | — | **1/placa**: transfere (7474, sem flag) ou rescinde (regra da `rescisao`) | **só se houver cobrança**, só das placas que rescindem |

🚨 **A ETAPA 3 NÃO É "CADASTRAR" — É "GARANTIR".** Em rescisão, transferência e
ressarcimento as placas já existem: a etapa confere e casa. Em contrato novo
ela cria. Mesma etapa, mesmo desenho, decisão por perfil. Se ela fosse só
"cadastrar", metade dos perfis a pularia e a corrente se quebraria justamente
onde ela serve.

⚠️ **O recipiente `-MANUT` passa a nascer NA TELA** (decisão do usuário,
19/08). Hoje ele nasce pelo setor de configuração minutos antes da OS, e é por
isso que a manutenção lê a WESO ao vivo (16–30s). Criando na tela, ela sabe o
que criou: **a leitura ao vivo do recipiente deixa de ser necessária.**

---

## As quatro etapas

### 1 — Documento

Perfil + PDF. Nos três perfis sem termo (8, 9, 10) não há documento: a etapa
vira entrada manual de cliente e placas.

Mostra o que leu **e o que não leu**: quantos veículos, quantos sem placa
convencional, quantos sem descrição, os itens de contrato, o número do termo.

🚨 **Veículo sem placa reconhecida APARECE, não vira identificador inventado.**
É a regra 13, e ela existe porque `RFD 2447` — placa que não existe na WESO —
nasceu de texto solto no termo 8800.

### 2 — Cliente

Harmonit e WESO lado a lado.

| Situação | Ação |
|---|---|
| Existe nos dois | exibe e segue |
| Só no Harmonit | **cadastra na WESO** (`cnpjcpf` + `razaoSocial` bastam; `situacao` vem `Adimplente` sozinha) e relê |
| Não existe no Harmonit | **para** |

⚠️ Parar é regra, não limitação: o painel nunca cria cliente no Harmonit, e
termo existente implica cliente lá. Ausência ali é sinal de termo ou CNPJ
errado.

### 3 — Placas

Tabela editável Veículo | Placa, com **inversor por linha** — o erro contratual
costuma ser em algumas linhas, não no documento inteiro. Cada linha mostra em
que sistema já existe.

Grava **uma requisição por placa**, Harmonit primeiro, WESO depois, relendo
cada uma. Falhou o Harmonit, **para**: não sobra veículo na WESO sem par.

🚨 **Recipiente só na WESO.** Ele é bancada do setor de configuração, não
veículo do cliente.

🚨 **CONSULTA EXATA, NUNCA A BASE INTEIRA.** Medido: base inteira 15,6s a
timeout de 30s; consulta de uma placa 0,2s. A base inteira só entra acima de
`LIMIAR_PLACA_A_PLACA`, e as barras de busca leem o **cache local**, não a WESO.

### 4 — OS

Vínculos resolvidos, operacional e financeira separadas, mostrando **o que vai
ser gravado** — não o que foi digitado.

🚨 **Seletor de modelo nas linhas sem equipamento na WESO.** Placa criada há
segundos não tem rastreador; sem rastreador não há modelo, e sem modelo não há
material nem chip — a forma da OS 16775, agora por desenho. O operador escolhe
pelo de-para (24 modelos), que entrega o produto do Harmonit e o valor
patrimonial. Não escolheu, fica em branco com aviso: **não se inventa.**

⚠️ **A série continua `NUMERO DE SERIE`** e está certo: ela só existe quando o
técnico instala.

🚨 **DOIS ESTADOS QUE HOJE PRODUZEM O MESMO TEXTO:** "ainda não vinculado,
porque a placa nasceu agora" e "não consegui ler a WESO". O primeiro é normal;
o segundo é o defeito da 16775. A tela sabe em qual está — ela mesma criou a
placa segundos antes — e tem de dizer.

---

## As 14 regras

| # | Regra | Estado |
|---|---|---|
| 1 | Comodato nunca cobra; o valor é patrimonial, não preço | mantém |
| 2 | Tem valor e não é comodato → cobra. Nunca os dois | mantém |
| 3 | Uma financeira por termo, **incluindo rescisão** | 🚨 **MUDA, e reverte decisão de 29/07** — ver abaixo |
| 4 | Financeira lista os itens de cobrança **sempre**; `cobrar` só marcado se valor > 0 | **muda** |
| 5 | Cabeçalho da financeira fixo: situação Financeiro, técnico Karla, prioridade sempre Normal | mantém |
| 6 | Ordem na operacional: Produto/Serviço sem flag → itens alocados → equipamento | mantém |
| 7 | Item de cobrança **não aparece** na de comodato. O `nas_duas` sai | **muda** |
| 8 | Manutenção não flega nada e não gera financeira | mantém |
| 9 | A WESO manda no modelo; sem equipamento, o operador escolhe pelo de-para | **muda** |
| 10 | Transferência novo titular vira **duas** OS: uma operacional de comodato + uma financeira | **muda** |
| 11 | Ressarcimento é **híbrida**: cobrança + oficina, sem comodato | **nova** |
| 12 | Substituição ganha financeira com `substituição em locais diferentes cliente`, R$ 299,90, **marcado** | **nova** |
| 13 | Não se inventa identificador: sem placa, chassi ou série, vai para decisão humana | mantém |
| 14 | "Inativar" = devolver o equipamento ao estoque. **Não se escreve `status_veiculo`** | **nova** |

### 🚨 A regra 3 reverte uma decisão de 29/07, e a razão dela está escrita

Eu afirmei na primeira versão desta spec que "uma financeira por termo,
incluindo rescisão" **já era o comportamento**. Estava errado: olhei
`sem_financeira` e não vi o `financeira_embutida`.

A rescisão **não gera financeira agregada hoje**. O comentário no
`templates_config.py` registra a decisão e o porquê:

> Decisão do usuário 2026-07-29: na RESCISÃO não se cria OS financeira
> separada. O item de cobrança (Taxa de Retirada, aviso prévio) vai em **CADA
> OS de placa**, com a flag `cobrar` preservada — *"é mais seguro assim"*: a
> cobrança fica amarrada ao veículo que a gerou, em vez de num agregado que
> pode ser fechado sem conferir placa a placa.

⚠️ **Trocar para financeira agregada devolve exatamente o risco que essa
decisão evitava.** Pode ser deliberado — a aba nova tem etapa de conferência
que a antiga não tinha, e isso muda a conta. Mas não pode passar por engano.

**Pendente de confirmação do usuário.** Enquanto isso o clone mantém
`financeira_embutida: True` na rescisão, que é o comportamento decidido.

### ⚠️ Duas coisas chamadas "híbrida", e são diferentes

- A que **acabou** (transferência novo titular): *cobrança + comodato* na mesma
  OS. Morreu pela regra 7.
- A que **nasce** (ressarcimento): *cobrança + oficina*. Não tem item de
  comodato nenhum, então não esbarra na regra 7.

São compatíveis. Não são a mesma coisa.

### O `nas_duas` sai limpo

Ele nasceu do caso 8839 / Central 24h em 14/08: fazia um item de cobrança
aparecer também na operacional, com valor zero. Decisão do usuário em 19/08:
**Central só nas OS operacionais.** Com isso cada item pertence a **um lado
só** e o conceito de "item que aparece nos dois" desaparece — não fica órfão.

### Regra 14, e por que ela contraria a sugestão anterior

> **Objetivo** — veículo de cliente encerrado para de rastrear sem perder histórico.
> **Hoje** — igual: devolver o rastreador ao estoque deixa o veículo com
> `rastreador_id: null` — não transmite, não aparece, não some.
> **Por quê** — os 1.958 veículos lidos em 17/08 estão **todos** com
> `status_veiculo = 0`. A WESO não usa esse campo; escrever nele seria nós
> inventarmos o significado, que é a mesma família da placa inventada. E
> `/Veiculos/Excluir` apaga um veículo real.
> **Reavaliar se** — alguém precisar ver "inativo" escrito na tela da WESO. Aí
> o primeiro passo é perguntar à WESO o que valem 1 e 2, não chutar.

---

## A rotina

| Caso | Gatilho | Ação, **nesta ordem** |
|---|---|---|
| Recipiente `-MANUT` / `-UPGRADE` | a cada 6 h | série apareceu na WESO → escreve na OS → devolve ao estoque → **remove** o recipiente |
| Rescisão | oficina "desinstalado" | devolve ao estoque → veículo fica sem rastreador |
| Ressarcimento | oficina na híbrida | devolve ao estoque → veículo fica sem rastreador |
| Substituição | oficina | solta do veículo antigo → confere `Estoque` relendo → **vincula** na `placa_entrada` |

🚨 **DEVOLVER AO ESTOQUE É SEMPRE O PRIMEIRO PASSO.** Excluir o veículo **não**
libera o rastreador — são duas chamadas, e `situacao` é objeto
(`{"descricao": "Estoque"}`), não texto. Medido em 14/08 na Velasco: apagado o
veículo, o rastreador continuou `Instalado` sem veículo nenhum.

🚨 **A SUBSTITUIÇÃO É A ÚNICA QUE VINCULA**, e a WESO **recusa vincular
rastreador já `Instalado`** (409 em HTML). Inverter a ordem prende o
equipamento no veículo errado.

⚠️ **Ela lê a tabela do painel, não o Harmonit.** O varredor de OS já roda a
cada 5 min e guarda a oficina em `os_historico`; a rotina consome dali.

### Os três riscos dela

1. **Precisa de um vínculo OS ↔ recipiente que hoje não existe.** Grava-se, na
   geração, qual OS ficou esperando qual recipiente. Deduzir depois pela
   descrição é frágil e falha em silêncio.
2. **Vai reescrever OS já criada.** Regravar com `id` atualiza em vez de
   duplicar, **mas é save completo**: tem de reler a OS inteira antes de
   gravar, senão apaga o que não mandou.
3. **Precisa de teto de tentativas.** Recipiente cuja série nunca aparece seria
   consultado a cada 6 h para sempre. Depois de N rodadas, vira aviso no
   Registro em vez de continuar tentando calado.

---

## Fora de escopo

🚨 **Equipamento e chip na WESO não são desta tela** (decisão do usuário,
19/08). As 4 etapas mexem em placa, cliente e OS. Criar equipamento, vincular
SIM, gerir estoque — nada disso.

A **rotina** encosta em equipamento, e só nos 4 casos acima. A única coisa na
tela que chega perto é o seletor de modelo da etapa 4, e ele **não escreve na
WESO**: só diz à OS qual produto do Harmonit anexar.

---

## Fases

| Fase | Entrega | Estado |
|---|---|---|
| **F1** | Registro de tela, rota, permissão, esqueleto das 4 etapas, clone dos 11 perfis | ✅ **ENTREGUE** `feb24d6` |
| **F2** | Etapas 1 e 2 — documento e cliente | ✅ **ENTREGUE** `7b21e8b` |
| **F3** | Etapa 3 — placas, com lote retomável | ✅ **ENTREGUE** `df875a0` |
| **F4** | Etapa 4 — OS, com as 14 regras | ✅ **ENTREGUE** |
| **F5** | A rotina, com os 4 casos e teto de tentativas | ✅ **ENTREGUE** |
| **F6** | Histórico de Operações (`HST_4.1`) | ✅ **ENTREGUE** |
| **F7** | Substituição: as duas velhas saem, o `os_router` parte em dois | falta — depende de uso real aprovado |

**Dentro da F4, nesta ordem:** as 6 regras que mudaram (4, 7, 9, 10, 11, 12) ·
o seletor de modelo para placa sem equipamento na WESO · a distinção entre
"ainda não vinculado" e "não consegui ler a WESO" · as duas OS de novo titular ·
a híbrida do ressarcimento.

**Cada fase termina com teste que reprova sem ela.** De F3 em diante, com
dublês: **nenhum teste da aba nova escreve em sistema externo.** Em 17/08 a
própria suíte criou 6 veículos permanentes no Harmonit via
`POST /painel/api/placas/criar` de `127.0.0.1` — não se repete.

---

## 🚨 O que a CONSTRUÇÃO achou, e a spec não previa

Quatro coisas que só apareceram ao codar. Registradas aqui porque cada uma
mudaria a spec se tivesse sido sabida antes.

**1. A substituição não usa `placas`, usa `pares`.** O extrator devolve
`{placa_saida, veiculo_saida, placa_entrada, veiculo_entrada}` — é o único
perfil com dois veículos por linha, porque o equipamento muda de carro. Ler
`placas` nela devolvia LISTA VAZIA: a etapa 1 mostrava **0 veículos num termo
que tem 1**.

**2. A rescisão não traz o documento.** Medido nos dois fixtures (8788 e 8842):
`cnpj` e `cpf` vêm `None`; só o nome vem. E cruzar por nome é proibido — o
mesmo CNPJ é `Velasco Leite Pastelaria ME` no Harmonit e `PASTELARIA VELASCO
LTDA` na WESO. A resposta traz `documento_no_termo` explícito e o operador
informa, com o nome do termo à vista.

**3. 🚨 As duas taxas da substituição já vêm do termo:** `taxa_local_diferente`
**299,90** e `taxa_mesmo_local` **199,90**. A regra 12 manda fixar 299,90 em
código, e **valor de serviço fixado em código apodrece igual a id de tipo** —
foi assim que 7 das 14 OS de manutenção ficaram com `tipo = 55`, que não existe
mais. Talvez a pergunta certa não seja "qual id fixar", e sim "o valor vem do
termo e o operador escolhe mesmo local × local diferente".

**4. `no_menu` + permissão PRÓPRIA nunca tinha existido, e quebrava a tela.**
`do_usuario` exclui `no_menu`, e o `sidebar.js` usava essa MESMA lista para
decidir `temAba` — a aba se julgaria fora do perfil e entraria em loop de
redirecionamento, que é o defeito de 17/08. Enquanto toda tela fora do menu
dividia permissão com uma do menu, as duas perguntas coincidiam por acaso.
Separadas: **`abas` é o que desenhar; `permissoes` é o que se pode abrir.**

⚠️ **E um bug que o teste pegou antes de qualquer uso:** `harmonit_post` estava
sendo chamado sem ter sido importado. Import faltando DENTRO de função não
aparece no `py_compile` nem no import do módulo — só estouraria na primeira
placa cadastrada de verdade.

---

## Achados incidentais da auditoria

- **3 arquivos `.bak` do `os_router`** em `painel/routers/` (13/08). Não são
  importados, mas estão no diretório dos routers.
- **`LIMIAR_LOTE` definido duas vezes** em `equipamentos.py`, linhas 115 e 138,
  com o mesmo valor. Inofensivo hoje; se alguém mudar um, não muda nada.

Ver também: `23_Manutencao.md` · `24_Desempenho_e_Timeout.md` ·
`26_Cadastro_de_Placas.md` · `27_Registro_Telas.md`.


---

## 🚨 O que a construção da F4 achou (2026-08-20)

**1. A alocação por placa roda só sobre os itens que vão na OPERACIONAL.** Eu
aloquei todos os itens resolvidos, e isso faria item de cobrança aparecer nas
duas OS — desfazendo a **regra 7 por outro caminho**, logo depois de ela ter
tirado o `nas_duas`. Não apareceu em teste: apareceu ao ler o ramo de
`gerar_os` do `os_router` antes de escrever o teste. É a regra M6 pagando o
aluguel — "já é assim" se mede.

**2. A regra 4 muda o CORTE, não só a listagem.** Antes, o operacional levava
tudo que não tinha `cobrar` marcado, e um item não-comodato de valor zero caía
lá. Agora o corte é por **natureza**: comodato é da operacional, o resto é do
lado financeiro — listado sempre, com `cobrar` dependendo do valor. Sem isso a
regra 4 seria só cosmética, porque o item de valor zero continuaria do lado
errado.

**3. 🚨 `teste_perfis.py` REPROVAVA DESDE 19/08 E NINGUÉM VIA.** Ele imprimia
`FALHA` e terminava com `asyncio.run(main())`, **sem `sys.exit`** — então quem
mede pelo código de saída via verde. A falha era a contagem de abas
concedíveis, que ficou em 5 quando a própria F1 criou a sexta (`operacoes`).

Duas consequências: o número "838 verificações, ZERO reprovações" de 19/08
estava medido por um placar que não conseguia ficar vermelho nesse arquivo; e
**era o único teste mudo da suíte** — os outros 27 já saíam com o código certo.
Corrigido nos dois pontos. Um teste que reprova e sai 0 é pior que um teste que
não existe, porque dá a garantia sem prestá-la.

**4. O valor da substituição vem do termo, e o serviço continua parado.** A
`financeira_substituicao` aceita o valor que a etapa 1 leu do documento
(`taxa_local_diferente` 299,90, `taxa_mesmo_local` 199,90) e só cai para o
número da regra 12 quando o termo não trouxe. O **id do serviço** continua
`None` e faz a geração PARAR com mensagem: são dois registros com nome idêntico
(`6967` e `54845`) e resolver por nome pegaria um no chute. É a decisão 0.A,
sua, ainda aberta.

### O que a F4 entregou

| Arquivo | O que é |
|---|---|
| `painel/operacoes_os.py` | a montagem, com as 6 regras que mudaram |
| `painel/operacoes_equipamentos.py` | clone de `equipamentos.py` + `chave()` e `serie_que_entra()` |
| `painel/routers/operacoes_router.py` | `/modelos`, `/os/previa` e `/os/gerar` |
| `storage.listar_modelos_produto()` | o de-para inteiro, para o seletor da regra 9 |
| `tests/teste_operacoes_f4.py` | **63 verificações**, com dublês, sem rede |

**Suíte do FPSL: 968 verificações em 28 arquivos, zero reprovações.**

⚠️ **A F4 não tem tela ainda.** As três rotas existem e estão testadas; o
`operacoes.html` continua com a etapa 4 em esqueleto. Ligar a tela é o primeiro
item da F5.


---

## 🚨 A AUDITORIA DA F4 (2026-08-20) — nove decisões vivas que não vieram junto

A primeira passada da F4 implementou as seis regras que MUDARAM e passou nos 63
testes. A auditoria comparou a etapa 4 com a geração que já existe no
`os_router` — que é **a regra que faltou em 17/08: tela nova se compara com a
tela que já existe** — e achou que o clone tinha deixado para trás decisões que
a tela velha carrega. Nenhuma delas apareceria em teste, porque o teste era meu
e media o que eu tinha pensado em testar.

| # | O que faltava | Decisão que ficava desfeita |
|---|---|---|
| 1 | **Tipo e Problema por NOME** contra a lista viva | 14/08 — das 14 OS de manutenção abertas na mão, 7 usam `tipo = 55`, que não existe mais. Eu usava o id do perfil direto |
| 2 | **Conferência do recipiente** | 14/08 — "sem *entrará* plausível, não inventa". Recipiente ausente, ambíguo, de outra rodada ou sem série tem de ser descartado COM AVISO |
| 3 | **Leitura ao vivo só nos perfis sem termo** | 14/08 — eu lia ao vivo em todos, e em DUAS chamadas. Cada uma que não achasse pela consulta exata cai na base inteira (16,65s). Era o caminho de volta para os 43s que quase estouraram o nginx |
| 4 | **No upgrade o recipiente vem do CACHE** | o recipiente nasce junto com o termo; ler ao vivo ali é pagar rede à toa |
| 5 | **`numero_na_descricao`** | 14/08 — a manutenção grava `\| O.S: nnnnn` na própria descrição, igual às 14 abertas à mão |
| 6 | **Fase dupla na geração** | 24/07 — operacionais primeiro, colhendo os números; a financeira depois, citando-os na solução técnica. É o que torna a cobrança conferível placa a placa |
| 7 | **Uma linha de equipamento POR PLACA nas OS agregadas** | 13/08 — o vínculo traz UM item com a quantidade do termo, e todas as placas viravam o mesmo ST310U |
| 8 | **Aviso de cobrança zerada sem motivo** | vale nos dois caminhos; na rescisão a lista financeira é vazia por construção, então checá-la não serve — olha-se o valor dos itens de cobrança |
| 9 | **`problema_id` da tela só vence nos perfis SEM TERMO** | num contrato o problema é ditado pelo documento; eu deixava quem digita trocá-lo em qualquer perfil |

**E uma décima, achada ao corrigir:** aplicar o cabeçalho resolvido a TODAS as
operações sobrescreveria o Problema FINANCEIRO da OS financeira, transformando-a
noutra coisa. A financeira fica de fora, e há teste prendendo isso.

### O que isso ensina, e vale para a F5

**Passar nos meus próprios testes não é evidência de completude.** Os 63 testes
da primeira passada estavam certos — eles mediam as seis regras novas, e as seis
estavam certas. O que faltava era tudo o que a tela velha já sabia e eu não
tinha perguntado. A auditoria não achou bug no que eu escrevi: achou o que eu
**não** escrevi.

Na F5 o mesmo se aplica ao `_liberar_series` e ao varredor de OS: a rotina nova
tem de ser comparada com o que a geração velha já faz ao fim, não desenhada do
zero a partir da tabela da spec.

### Depois da auditoria

**`tests/teste_operacoes_f4.py`: 63 → 88 verificações.** As 25 novas prendem os
quatro motivos de descarte de recipiente (inclusive o caso do acento, que quase
derrubou a manutenção inteira), a resolução de cabeçalho por nome nos três
desfechos (resolve / lista muda / nome sumiu) e o aviso de cobrança sem motivo.

**Suíte do FPSL: 993 verificações em 28 arquivos, zero reprovações.**

⚠️ **`teste_auditoria_placas.py` oscilou uma vez** durante a auditoria e passou
nas quatro rodadas seguintes. Ele fala com o serviço vivo por HTTP
(`httpx` na 8004), então depende de o serviço estar no ar e responsivo — não é
hermético como os da aba nova. Não foi investigado além disso; fica registrado
porque teste que oscila treina a equipe a ignorar o placar.


---

## A F5 (2026-08-20) — a rotina, e o que ela obrigou a decidir

### 🚨 O `status` da oficina: medido, e o que ele NÃO prova

`os_historico` tem só dois valores de `status` (medido em 20/08: **1** com 87
ocorrências, **2** com 99) e o significado não está em nenhum lugar do código.
A investigação de agosto em
`backups/scripts_avulsos_2026-08/testar_hipotese_os.py` identifica os dois —
**2 é desinstalação, 1 é instalação** — e levanta uma hipótese que muda o
desenho desta rotina:

> "o registro de oficina numa OS é uma **INTENÇÃO**. Quem executa (fecha a
> instalação e vira o 'instalado' do rastreador) é a **FINALIZAÇÃO** da OS."

Não há registro de que ela tenha sido confirmada. Se valer, agir só porque a
oficina existe seria agir **antes de o trabalho acontecer** — e esta rotina
mexe em equipamento de cliente.

**Decisão:** a rotina não age sobre o registro. A oficina é o **gatilho para ir
olhar**; quem decide é o estado que ela mesma relê na WESO. Já em `Estoque`,
conclui sem escrever. Ainda `Instalado`, faz e confere relendo. O desenho vale
com a hipótese verdadeira e com ela falsa — que é o único possível enquanto
ninguém mediu.

⏸️ **Fica em aberto para você:** medir se a hipótese vale. Se valer, o gatilho
certo pode ser a OS finalizada, e não a oficina — o que tornaria a rotina mais
cedo ou mais tarde, não mais certa ou errada.

### Os três riscos da rotina, e como ficaram

| Risco da spec | Como ficou |
|---|---|
| Precisa de um vínculo OS ↔ recipiente que não existe | Tabela `operacoes_espera`, gravada **na geração**. Quem sabe é quem gerou; a rotina, 6 h depois, não |
| Vai reescrever OS já criada, e é save completo | Relê a OS inteira, troca só o marcador da série no texto e devolve o payload todo. Confere relendo |
| Precisa de teto de tentativas | `TETO_TENTATIVAS`; `desistiu` sai da fila mas **fica** na tabela com o último erro |

### 🚨 A AUDITORIA DA F5 — a terceira prova tinha ficado para trás

O `_liberar_series` da geração velha exige **três provas** antes de soltar a
série: a OS foi criada, a série está na descrição, e **o equipamento foi mesmo
anexado aos materiais**.

A F5 nasceu cobrindo as duas primeiras e não a terceira. E o caso dela é
justamente o inverso do caso velho: quando o recipiente não estava pronto na
geração, `conferir_recipientes` o descartou, não houve modelo, e **a OS nasceu
sem a linha do equipamento nos materiais**. Completar só a descrição deixaria a
OS parecendo pronta, com a série no texto e sem o equipamento — que é
exatamente o defeito achado auditando o termo 8820.

**Corrigido:** a rotina anexa o equipamento aos materiais antes de liberar, e
confere relendo `ObterMateriaisOrdemServico`. Modelo sem produto no de-para
(TK-100, ST500, NT2x, Concox) **não libera**: vira pendência visível no
Registro em vez de série solta numa OS incompleta.

### Uma distinção que o código faz e o teste prende

**"A OS ainda não foi varrida" não é "não há oficina".** As duas esperam, com
mensagens diferentes. Tratar como a mesma coisa faria a rotina desistir de
trabalho que só não tinha sido lido ainda — a OS pode ter nascido minutos antes
e o varredor ainda não ter chegado nela.

### O que a F5 entregou

| Arquivo | O que é |
|---|---|
| `painel/operacoes_espera.py` | a tabela `operacoes_espera` e a API dela |
| `painel/operacoes_rotina.py` | os quatro casos e o laço de 6 h |
| `main.py` | o laço no lifespan, **depois** do varredor que a alimenta |
| rotas | `/pendencias` e `/rotina/rodar` (a mesma função do laço) |
| `tests/teste_operacoes_f5.py` | 29 verificações — o vínculo |
| `tests/teste_operacoes_f5b.py` | 38 verificações — a rotina |

**Suíte do FPSL: 1.103 verificações em 31 arquivos, zero reprovações.**

⚠️ **A rotina está inerte hoje**, e isso é fato e não suposição: ela só age
sobre pendências criadas pela etapa 4, e a etapa 4 ainda não tem tela. Nenhuma
pendência existe. O laço acorda, encontra a fila vazia e volta a dormir.

⏸️ **`TETO_TENTATIVAS = 28`** (7 dias a cada 6 h) — escolhido para o laço não
ser infinito, **não** por saber que 7 dias é o prazo certo. Teto, limite e filtro
são decisão sua; o teste prende o número de propósito.


---

## A tela da etapa 4, o menu e a F6 (2026-08-20)

### 🚨 Dois defeitos que só apareceram ao LIGAR a tela

**1. As três rotas de apoio exigiam `gerar_os`.** Problemas, prioridades e
busca de serviço vivem no `os_router` com `requer_aba("gerar_os")` — quem tem
só `operacoes` tomaria **403 nas três**. Resolvido pelo que esta spec já
mandava: prefixo próprio. Nasceram sob `/painel/api/operacoes/`, e quando as
telas velhas saírem nenhuma rota da aba muda de endereço.

**2. O `/extrair` não devolvia os itens do CONTRATO.** O campo `itens` dele são
os **veículos** — colisão de nome dentro da própria resposta. Sem os itens do
contrato não há vínculo, sem vínculo não há material, e a OS sairia só com o
serviço do cabeçalho e o ENTREGA OS: **completa na aparência e vazia no
conteúdo**. Agora vai `itens_contrato`, com nome próprio.

Os dois só apareceriam ao usar. O teste que ficou (`teste_tela_operacoes.py`)
lê o fonte da tela e o do router e cruza os dois — a lição de 18/08 aplicada:
**contrato de JSON se testa pelo lado de quem consome**.

### A aba entrou no MENU

Decisão do usuário, 20/08. Ela nasceu `no_menu` com motivo escrito aqui —
estava pela metade — e o motivo caducou quando o fluxo passou a fechar de ponta
a ponta.

⚠️ **A permissão não mudou, e não era ela que escondia.** `pode_acessar`
devolve `True` para owner **sempre**; quem tirava do menu era a flag `no_menu`,
que o `do_usuario` filtra para todo mundo. Conferido: quem tem só `operacoes`
vê só ela; quem não tem, não vê.

Ela é a **primeira** do menu, e isso é coerente: faz numa tela só o que Cadastro
de Placas e Gerar OS fazem em duas, e o login manda para a primeira tela do
perfil.

### 🚨 A F6 NÃO se chama "Registro"

Já existe **`CFG_9.1 Registro de telas` no menu**, e `operacoes_registro.py` é o
registro de lote e passos da própria aba. "Registro" seria a terceira coisa com
o mesmo nome, e a primeira é um item que a pessoa vê.

**`HST_4.1 — Histórico de Operações`**, na família que já existe: Histórico de
OS, Histórico de Placas. ⚠️ `HST_3.1` continua **queimado** (era a Aderência,
apagada em 19/08). Há teste prendendo que nenhum título e nenhum código se
repetem — é o que teria pegado a colisão antes de ela existir.

**Mesma permissão da aba principal**, como `CAD_1.1`/`CAD_1.2` já fazem: quem
opera precisa ver o que operou.

**O que ela mostra, e a ordem importa:** as pendências da rotina vêm PRIMEIRO.
`desistiu` significa que a rotina tentou até o teto e parou — há recipiente
preso ou equipamento que não voltou ao estoque, e ninguém descobre sozinho. Sem
esta tela é linha morta numa tabela que ninguém abre. Abaixo, cada rodada e o
passo a passo dela.

⚠️ **`ignorado` não é pintado de vermelho.** Descartar de propósito é
comportamento certo; pintar de vermelho ensinaria a equipe a ignorar o vermelho.

### Dois achados menores da construção

`listar_lotes` nasceu com `ORDER BY l.id` e **a tabela de lote não tem `id`** —
a chave é o `lote`, texto. E é **uma consulta só**: o resumo sai do próprio SQL,
senão seriam 101 idas ao banco para desenhar 100 linhas.

O banner da aba principal ainda dizia "Em construção (F3)" com a aba completa.

## 🚨 21/08 — A PRIMEIRA RODADA DE USO REAL, E O QUE ELA ACHOU

O usuário abriu a aba e rodou dois termos de verdade. Nenhuma das 1.322
verificações tinha visto nada disso. **Todos os achados vieram do uso, nenhum
de teste meu** — pela quarta vez desde 14/08.

O journal do dia, com o IP real:

```
08:52:42  extrair?perfil=aditivo   200   termo 8800
08:53:10  cliente?documento=...    200
08:53:23  lote                     200
08:56:19  modelos/prioridades      200   <- etapa 4 aberta
08:58:02  os/previa                400   <- "Nenhuma placa foi informada"
09:00:26  os/previa                200   (segunda rodada, termo 8840)
```

Os dois lotes ficaram gravados em `etapa 1`, com **zero passos**.

### 1. A trava de etapas nunca existiu — só o comentário existia

O `irPara(n)` pintava a bolinha de `locked` e trocava o painel. Nada mais. Logo
acima dela, desde a F1:

> Aqui a etapa N só abre com a N-1 concluída.
> **Na F1 nada conclui nada, então a trava está solta de propósito.**

A segunda frase sobreviveu a cinco fases. Foi por ela que o operador foi da
etapa 1 direto para a 4 e a prévia devolveu 400 — **o erro certo, na hora
errada**, depois de todo o trabalho.

🚨 **Por que nenhum teste pegou:** os testes da aba liam o FONTE da tela, e o
fonte estava certo — o comentário descrevia o comportamento. Faltava a linha
que o executa. **Fonte que descreve o comportamento não é o comportamento.**
Agora há `tests/exercitar_operacoes.js`, que roda o script da página num DOM de
mentira e CLICA em Avançar.

### 2. O registro nunca acompanhou o fluxo

`guardar_cliente` foi escrita na F3 e **nunca chamada** — `grep` no projeto
devolvia só a definição. Toda rodada ficava com cliente nulo e `etapa = 1` para
sempre, e o `HST_4.1` lê essas colunas: ele mostrava toda rodada morrendo no
começo. Agora `abrir_lote` recebe os ids do cliente, `marcar_etapa` anda com
`MAX` e `encerrar` fecha quando as OS saem.

### 3. Os três perfis SEM TERMO morriam na etapa 3

A etapa 1 prometia, na própria tela, que *"a entrada digitada entra na F3"*. A
F3 montava `linhasPlacas` **só** a partir de `extraido.itens`: sem PDF a lista
nascia vazia, a tabela renderizava sem corpo e **não havia botão de adicionar
linha em lugar nenhum**. Manutenção no local, manutenção com troca e
ressarcimento sem termo — 3 dos 11 perfis — não completavam.

Decisão do usuário: lista suspensa da base local, **só nesses perfis**, "só de
placas que já existem na base a mais de 24 horas", e "mesmo adicionando mais de
uma". A rota é `/operacoes/placas/do-cliente`, lendo `harmonit_veiculos`.

🚨 **Da base local e não ao vivo porque nenhum dos dois filtra por cliente:**
`ObterVeiculos` ignora `clienteId` e o `Consultar` da WESO ignora `cliente_id`,
devolvendo a base inteira com cara de resposta válida.

### 4. A etapa 2 não deixava trocar o cliente, e ficava em branco

Era só a tabela do cruzamento, que só aparece depois de a resposta voltar — nos
perfis sem termo, nunca. Clonado o bloco do `gerar_os.html`: campo
somente-leitura, botão, modal com 3 caracteres e 400 ms. **A troca volta pelo
mesmo caminho do termo** — grava o documento e refaz o cruzamento, para o
cruzamento continuar sendo por documento.

### 5. A busca de serviço era um `<select>` em que ninguém escolhia

Um `<input>` repovoava um `<select>` a cada tecla: o valor era o que calhasse
de ficar em primeiro, o id nunca aparecia, e a lista mudava sob o dedo. **O id
não é enfeite: dois serviços do Harmonit têm o nome idêntico** (6967 e 54845).
Clonado o modal do Gerar OS.

### 6. "Está tudo torto" — e é medível

| tela | `style="` inline |
|---|---|
| `cadastro_placas.html` | 13 |
| `vinculos.html` | 17 |
| `gerar_os.html` | 26 |
| **`operacoes.html`, antes** | **57** |
| `operacoes.html`, depois | 12, **todos estado** (`display`/`visibility`) |

### 7. O botão que ele não entendeu

*"botão conferir faz o que?"* — chamava `/os/previa`, e era ele que habilitava o
Gerar, sem isso estar escrito. Virou **Ver prévia**, com a dependência à vista.
O outro "Conferir", da etapa 2, virou **Usar este documento**.

---

## Decisões do usuário em 21/08

| # | Decisão | O que muda |
|---|---|---|
| 1 | **Rescisão passa a ter OS operacional E financeira** | implementa a regra 3 e **reverte a decisão de 29/07**. O que mudou de contexto: a aba nova tem etapa de conferência de placa, que a velha não tinha |
| 2 | **Serviço de substituição: id `6967` fixo**, 299,90, `cobrar` marcado, sem pergunta na tela | recusada a alternativa de o operador marcar mesmo local × local diferente com o valor vindo do termo |
| 3 | **Timeout do cliente WESO: 30 s → 60 s** | com barra de progresso passando de 15 s |
| 4 | **Cliente pode ser trocado no painel** | o termo manda, mas não é infalível |
| 5 | **F7 só depois de 100% do painel novo rodando** | e as rodadas de teste terminaram |

🚨 **A GUARDA QUE ACOMPANHA A DECISÃO 2, e não a contradiz.** Id fixo em código
apodrece **em silêncio** — foi assim que 7 das 14 OS de manutenção ficaram com
`tipo = 55`, que não existe mais. `conferir_servico_de_substituicao()` faz o
apodrecimento virar recado em vez de OS errada. Decidir é dele; fazer o
apodrecimento aparecer é trabalho meu.

---

## ✅ O nginx, e a decisão que tinha ficado no papel

🚨 **A DECISÃO DE 14/08 NUNCA TINHA CHEGADO AO SERVIDOR.** Ela registra que o
`proxy_read_timeout` do `location /` foi de 35 s para 180 s. O arquivo no ar era
de **12/08 — anterior à decisão — e estava em 35 s nos DOIS server blocks**.
Enquanto isso o teto de 60 s do cliente WESO não existia na prática: o nginx
cortava antes e devolvia uma **página HTML de 504**, que a tela lê como JSON.

⚠️ **DECISÃO REGISTRADA NÃO É DECISÃO APLICADA.** O doc dizia 180 s por sete
dias e o servidor dizia 35 s. Ninguém tinha lido o arquivo no ar.

**Aplicado em 21/08**, com autorização dele: `location /` a **90 s** nos dois
server blocks. O que **não** mudou, de propósito:

| Rota | Teto | Por quê |
|---|---|---|
| `location /` | **90 s** | acomoda o cliente WESO de 60 s com folga |
| `/painel/api/login` | 35 s | login que demora meio minuto é login quebrado |
| `/weso/onboarding` | 120 s | faz 5-6 chamadas WESO em sequência |

🚨 **A ORDEM É O DESENHO: 60 s no cliente < 90 s no nginx.** O nosso timeout
dispara PRIMEIRO, e o operador recebe erro nosso em JSON, com explicação, em vez
de uma página do nginx que a tela não sabe ler. Invertido, o defeito de 14/08
voltaria.

Conferido relendo o arquivo no ar, e os quatro sites vizinhos continuam
respondendo (`nginx -t` antes do `reload`, backup em `/root/`).

---

## 🚨 A AUDITORIA DE FLUXO (21/08) — o que a suíte não via

Depois de corrigir o que ele apontou usando, ele pediu auditoria de funções,
etapas e fluxos. **Ela achou dois defeitos que impediam trabalho e que 1.411
verificações verdes não pegavam.** O motivo é sempre o mesmo: os testes montam
o `MontarInput` na mão, com os campos certos; **a tela monta a partir de
`linhasPlacas`, e é aí que ela erra.** Teste de backend aprova backend.

### 1. Voltar uma etapa apagava tudo que já tinha sido gravado

`prepararPlacas()` fazia `linhasPlacas = []` e reconstruía do zero — e ela roda
a cada `irPara(3)`. Medido: grava 2 placas nos dois sistemas, volta para a
etapa 2, retorna, e a `situacao` das duas some. O botão trava, a dica manda
gravar de novo, e o operador clicaria em Cadastrar tentando **recriar o que já
existe**: 409 no Harmonit, duplicata na WESO se a escrita der timeout.

E o botão Voltar está ali, convidando.

**Consertado:** só monta se a lista estiver vazia. O que zera é trocar de
perfil ou subir outro termo — os dois casos em que a rodada realmente recomeça.

### 2. A substituição não gerava — 1 dos 11 perfis estava morto

A tela casava a linha de ENTRADA com a de SAÍDA pelo **texto do veículo**:

```js
const par = linhasPlacas.find((x) => x.entrada && x.veiculo === l.veiculo);
```

E na substituição os dois veículos são **diferentes por definição** — o
equipamento muda de carro. Medido no fixture: `FIAT FIORINO 2020/2021` sai,
`FIAT/FIORINO ENDURANCE` entra. O `find` nunca achava, a tela mandava
`placa_entrada: null`, e o servidor barrava com *"a Substituição exige a placa
de entrada"* — **uma placa visível na tela, na etapa 3**. O operador lia um erro
dizendo que falta o que ele está vendo.

Rodei os 11 perfis montando o payload como a tela monta: **10 passavam, só ela
parava.**

**Consertado:** `id` estável por linha, e a de entrada aponta para a de saída
por `origem`. Não é índice: o ⇄ troca campos e o ✕ remove linha do meio, então
qualquer chave posicional quebra junto.

### 3. A retomada existia no servidor e a tela nunca chamou

`GET /lote/{id}` devolve `passos`, `resumo` e `ja_resolvidas` desde a F3. A tela
não chamava nenhum, e o `lote` vivia só numa variável JS — **um F5 no meio de
11 placas perdia a chave**, e a próxima tentativa abria lote novo.

**Consertado:** chave no `localStorage`, barra que **pergunta** ao abrir (nunca
retoma sozinha), `Continuar` restaura o perfil, subir o mesmo termo reusa o
lote, e o que `ja_resolvidas` diz que terminou entra marcado.

⚠️ **O que a retomada não faz, e não adianta fingir:** ela não guarda o PDF. O
operador sobe o mesmo termo de novo, que custa segundos. O caro são os ~4 s por
placa escrevendo em dois sistemas.

### 4. A aba tinha perdido uma trava que a tela velha tem

`gerar_os.html:810` pergunta antes de gravar desde sempre. A aba não perguntava
nada — clicou, gravou. Regressão por omissão, e o teste de comparação com a
tela velha não pegou **porque eu tinha comparado dois widgets, não a tela**.

**Decisão dele, 21/08: as duas escritas confirmam.** Criar placa também, porque
o Harmonit não tem DELETE de veículo. Nos perfis `confere` não há confirmação —
a etapa 3 só lê, e perguntar ali ensinaria a clicar em OK sem ler.

🚨 **E a confirmação introduziu um defeito que o próprio exercício pegou:** a
guarda contava como pendente só `!l.situacao`, e placa que **falhou** tem
`situacao` — então a tela se recusava a tentar de novo justamente a que
precisava. O `ja_resolvidas` do servidor já dizia: *"falhou não entra, a graça é
tentar de novo"*.

---

## O que mudou na cara da tela (21/08)

Pedido dele: *"esses textos informativos são horríveis, não precisa deles"*.

**Saíram 19 blocos de prosa** — o banner de 5 linhas, os 4 subtítulos de etapa,
o resumo do perfil, o `placasInfo`, a ajuda da lista, a nota da prioridade, a
dica da prévia, o parágrafo da espera, a narração do `osInfo`. Ficou **rótulo,
valor e erro**.

⚠️ **E vale registrar POR QUE eu tinha escrito tanto:** o wizard esconde as
outras etapas, então na 4 não se vê mais termo, cliente nem quantas placas. Eu
estava compensando com prosa o contexto que a própria tela tirava. **O conserto
de verdade é a reestruturação em seções colapsáveis**, que fica para depois da
próxima rodada de uso.

Outras decisões dele no mesmo dia:

| O quê | Decisão |
|---|---|
| Largura | **1.200px só nesta aba.** Diverge do padrão dos quatro painéis, conscientemente: é a única com prévia de OS e tabela de placas juntas, e o FPSL é só PC |
| Dica do que falta | **Fica, curta.** Duas ou três palavras. Botão desabilitado sem motivo foi a reclamação do *"botão conferir faz o que?"* |
| Número das OS | Vai **no botão** (`Gerar 3 OS`), não em prosa acima dele. É a última chance de ver que são 3 e deveriam ser 2 |
| Peso dos botões | Três: fantasma navega, sólido escreve, **vermelho grava em produção**. Antes os três eram o mesmo azul |

---

## 🚨 21/08, segunda rodada de uso — e um defeito meu, de horas antes

### O recipiente parecia ir para o Harmonit. Era a minha caixa de diálogo

Ele avançou para a etapa 3 numa manutenção e viu a tela dizendo que ia criar o
`-MANUT` **no Harmonit também**. Perguntou se estava certo.

**Não estava, e ele tem razão: recipiente `-MANUT` e `-UPGRADE` vão SÓ para a
WESO.** É bancada do setor de configuração, não veículo do cliente.

🚨 **E o servidor sempre esteve certo** — para linha de recipiente ele registra
o Harmonit como `ignorado`, com o motivo *"recipiente é bancada, não veículo do
cliente"*. Nada foi criado lá.

Quem mentia era a **confirmação que eu acrescentei horas antes**. Ela contava
todas as linhas pendentes e dizia *"Criar 2 registro(s) no Harmonit e na
WESO"* — numa manutenção com troca são **1 veículo** (nos dois sistemas) e
**1 recipiente** (só na WESO). Medido: `linhas_reais: 1`,
`linhas_recipiente: 1`.

Agora a caixa separa os dois destinos, e o badge da tabela diz
**`bancada · só WESO`** *antes* de gravar — antes ele dizia só `bancada`, que
não diz para onde a linha vai, e o operador só descobria depois, lendo
`harmonit ignorado` na coluna Situação.

⚠️ **A lição: trava que eu acrescento também precisa ser medida.** Eu escrevi a
confirmação para proteger produção e ela passou a afirmar uma coisa falsa sobre
o que ia acontecer.

### Trocar o cliente sai — mas só onde há termo

Decisão dele: *"não vamos usar essa regra de trocar o cliente, pode manter
travado"*.

⚠️ **Não sai inteiro, e a razão é medida.** Nos três perfis SEM TERMO não há
documento de onde tirar o cliente: a busca é a única forma de ter um. Tirar o
botão deles mataria os três de novo — o defeito consertado no mesmo dia. Então:
**com termo o documento manda e o campo é só leitura; sem termo o operador
escolhe.**

Isso fecha de quebra um risco que estava aberto: com a troca livre, dava para
trocar o cliente na etapa 2 de um perfil com termo e a etapa 3 criaria as placas
do documento **sob o cliente escolhido à mão**.

### O ressarcimento: o campo existia e a tela nunca teve

Ele perguntou se 0,01 resolveria o ressarcimento sem termo sair R$ 0,00.

🚨 **EU TINHA RESOLVIDO PELO LADO ERRADO.** Fixei 0,01 no perfil porque parecia
não haver de onde tirar valor. Havia: o `MontarInput` tem `valor_ressarcimento`
desde sempre, e a docstring de `montar_hibrida` diz com todas as letras:

> *"O valor: no perfil COM termo ele vem do documento; no perfil SEM termo **o
> operador digita**."*

**A tela é que nunca teve o campo** — mesmo buraco do `motivo_financeira_zero`,
que o servidor exige e a interface não deixava preencher. O operador lia
*"preencha o motivo antes de gerar"* e não havia onde.

Agora os dois campos existem, e **o 0,01 dele fica como padrão**: quem não
digitar nada gera 0,01 em vez de 0,00, que era o que ele queria evitar.

🚨 **E o aviso deixou de ser falso.** Ele olhava só os itens do TERMO, e num
perfil sem termo essa lista é vazia por construção — então disparava mesmo com
a cobrança preenchida. Conferido com controle: **cobrança zerada vinda do termo
continua avisando.**

🚨 **`or` ENGOLE O ZERO, e o padrão novo transformou isso em defeito.**

```python
valor = float(body.valor_ressarcimento or perfil["servico_valor_inicial"] or 0.0)
```

Com o padrão em 0,00 era inofensivo. Com 0,01, `0.0 or 0.01` devolve `0.01` — e
o operador **não conseguiria mais digitar zero**, que é caso legítimo (o ramo
`SEM CUSTO — motivo` existe para ele). Corrigido com `is None`.
**Um padrão nunca pode tornar impossível o valor que ele substitui.**
Achado pelo teste da regra 4, que é onde tinha de ser achado.

---

## A tela reestruturada (21/08) — o wizard vira seções

🚨 **A CAUSA DE EU TER ESCRITO 19 TEXTOS ERA ESTRUTURAL.** No wizard cada etapa
ocupava a tela e as outras sumiam: na etapa 4 não se via mais termo, cliente nem
quantas placas — **as três coisas que decidem se a OS está certa.** Eu
compensava com prosa o contexto que a própria tela tirava. Tirar o texto sem
mexer na estrutura teria deixado a tela mais limpa e ainda sem contexto.

Agora cada etapa resolvida colapsa numa **linha com o valor**:

```
✓  Documento   Aditivo ou teste upgrade · termo 8840
✓  Cliente     Velasco Leite Pastelaria ME · Harmonit #998063 · WESO #13624
✓  Placas      2 de 2
●  Ordens de serviço
   … (aberta)
```

Isso substituiu, de uma vez: o banner de 5 linhas, os quatro subtítulos de
etapa, as bolinhas de progresso e o `placasInfo`. **Sete blocos de texto viraram
estado.**

🚨 **A TRAVA DE ORDEM CONTINUA, e o clique no cabeçalho usa o MESMO `irPara`.**
Não há um segundo caminho de navegação — que é exatamente como a trava ficou
solta da F1 até 21/08: um caminho que alguém esqueceria de proteger. Seção
inalcançável aparece `trancada` e o clique nela não abre.

### A prévia domina

Ela é a razão da aba existir — a última coisa antes de escrever em produção — e
era uma `div` solta no fim de um formulário, com o mesmo peso do campo de
observação. Agora tem moldura e título com o número de OS.

### O aviso vai na OS a que pertence

*"2 aviso(s)"* numa lista no topo não diz **qual** OS está torta.

⚠️ **LIMITE HONESTO, e ele fica registrado:** os avisos são lista de texto, sem
vínculo com a OS. O casamento é pela **placa citada no texto**, e só quando ela
aparece em **exatamente uma** operação. O que não casar continua no bloco geral
— inventar vínculo poria o aviso na OS errada, que é pior que pô-lo em cima.
Amarrar de verdade exigiria o servidor etiquetar cada aviso com a placa.

### Linha gravada não é mais editável

Depois de escrever nos dois sistemas, Veículo e Placa continuavam campos de
texto — a tela sugeria que dava para corrigir o que já tinha sido gravado.
**Campo editável depois da escrita é mentira.** Linha que **falhou** continua
editável, porque ela vai ser tentada de novo.

### Todo erro leva a referência da requisição

Em 21/08 ele viu um erro ao ler um termo e não conseguiu dizer qual — a mensagem
passou e a rodada seguiu. **Pedir "me diga a mensagem exata" põe o diagnóstico
na mão de quem está tentando trabalhar.**

O `req_id` já existia: o middleware gera um por requisição e devolve em
`X-Request-Id`, e a barra de status já mostrava. Faltava a tela lê-lo **quando dá
erro**, que é a única hora em que ele importa. Agora qualquer erro vira
`… (ref a3f1)`, e `journalctl | grep req=a3f1` traz a requisição inteira com
stack. O `/extrair` passou a logar também o nome do arquivo, o perfil e o
tamanho — *"falha ao ler o PDF"* sozinho não diz em qual.

---

## O acabamento visual (21/08) — só nesta aba

Decisão dele: **só a aba Operações.** A sidebar e o resto do padrão visual dos
quatro painéis ficam como estão — mexer lá mudaria MoviZap, MoviServer e Painel
rápido de tabela.

🚨 **TUDO EM CSS, NO `<head>`.** É a lição de 18/08: CSS que muda geometria não
vem por JavaScript. A barra de status injetava `<style>` no `DOMContentLoaded` e
a página saltava a cada troca de aba — regra que chega depois não corrige o
desenho, **remonta**.

| # | O quê | Por quê |
|---|---|---|
| 1 | **Foco visível** (`:focus-visible`, não `:focus`) | O anel só aparece quando o foco veio do teclado. Anel em tudo que se clica polui e ensina a ignorar |
| 2 | **Botões**: raio 8px, borda nos três pesos, transição de 120 ms, **`:active` que afunda** | Sem o afundar, em rede lenta nada confirma que o clique chegou — e o operador clica de novo, que numa escrita duplica |
| 3 | **Campos**: borda reage com a cor do sistema; `readonly` com fundo próprio | Cliente e serviço se **escolhem**. Campo que parece editável convida a digitar |
| 4 | **Elevação**: duas alturas só, cartão e modal | Mais que isso vira gradiente de sombra que ninguém mantém coerente |
| 5 | **Ritmo de 4 em 4** (`--e1`…`--e6`) | Conviviam 12/14/16/20/24/28/32 escolhidos um a um — é isso que faz a tela parecer montada em pedaços mesmo com cada pedaço certo |
| 6 | **Tabelas**: hover na linha, valores à direita com `tabular-nums` | Numa tabela de 11 placas o olho perde a linha entre a placa e a coluna Situação, que é onde está o resultado |
| 7 | **Transição de seção** sem salto | — |
| 8 | **Classes órfãs removidas** | Sobra minha das bolinhas de etapa |

### O que a auditoria do acabamento achou

**1. O cabeçalho de seção não era alcançável por `Tab`.** É `<header onclick>`,
e `div` com clique não entra na ordem de tabulação — **e é a navegação
principal da tela agora**. Irônico: eu tinha acabado de ligar `Esc` e foco
automático nos modais, e a navegação entre etapas continuava exclusiva do mouse.
**Acessibilidade pela metade é o mesmo que nenhuma** — quem depende dela para no
primeiro buraco. Virou `tabindex="0"` + `role="button"` + Enter/Espaço, que é o
contrato que um elemento clicável assume quando não é `<button>`.

**2. Quatro espaços fora da escala.** Corrigidos.

---

## A auditoria de fechamento, e o que ela achou

Sete frentes: os 11 perfis pelo caminho da tela · as rotas que a tela chama e
sob qual permissão · as duas telas velhas de pé · o que mudou hoje se
sustentando junto · referência morta · o contrato tela↔router · geometria por
JavaScript.

**Dois achados:**

1. **Um bloco de estilo inteiro morto no `<head>`** — `.etapa-titulo`,
   `.etapa-sub`, `.em-construcao` e `.step-dot.locked`. Todas perderam o
   consumidor com os 19 textos e as seções.
2. **A checagem de classes órfãs só olhava o `operacoes.css`** e não o estilo
   inline. **CSS morto em outro arquivo não é menos morto — só é mais difícil
   de achar.**

---

## 🚨 A LIÇÃO QUE 21/08 REPETIU CINCO VEZES: trava que mede PALAVRA

Cinco travas minhas, no mesmo dia, reprovaram o certo ou acusaram o inexistente
— todas procurando um **nome** em vez de um **uso**:

| # | A trava | O que ela achou de errado |
|---|---|---|
| 1 | teste de contrato do `/extrair` | exigiu um campo porque o nome aparecia num **comentário meu** |
| 2 | guarda de rótulo de botão | reprovou os dois "Buscar", que estão certos, em etapas diferentes |
| 3 | teste de geometria | reprovou a barra de progresso, cuja largura é **calculada** |
| 4 | guarda do bloco de estilo | bateu no **próprio comentário** que documentava a remoção |
| 5 | checagem de resto morto | acusou `placasInfo` citado num comentário **JavaScript** |

⚠️ **O padrão é sempre o mesmo, e o remédio também:** tirar comentário antes de
varrer, e medir a **ligação** (a chamada, o binding, o atributo) e não a
ocorrência do nome. Está no `M7` desde 19/08 e voltou cinco vezes — porque a
trava é escrita no fim, quando a atenção já foi para o código que ela protege.

---

## 🚨 24/08 — A SEGUNDA RODADA DE USO REAL, E O QUE ELA ACHOU

📌 **Ele rodou manutenção com troca, SEM TERMO, do começo ao fim — e deu
certo.** É o primeiro perfil sem termo exercitado de ponta a ponta por gente,
e junto com ele a rotina da F5 saiu da inércia: a fila tem hoje a pendência do
recipiente da **OS 16793, placa BCN 8I82**, marcada `concluido`. A rotina leu,
agiu e fechou sozinha.

**Três achados vieram do uso. Nenhum de teste meu — quinta vez desde 14/08.**

### 1. A caixa do recipiente ainda induzia ao erro, e o conserto de 21/08 tinha feito metade

O commit `ce56e45` separou os grupos e resolveu a **contagem**. Sobraram duas
mentiras, e as duas são de linguagem:

| O que dizia | Por que era falso |
|---|---|
| *"O Harmonit não tem exclusão de veículo…"*, **sempre** | A frase é fixa. Aparecia inteira numa rodada que **não escreve uma linha** no Harmonit — que é exatamente a manutenção com troca |
| *"**Criar** N veículo(s) no Harmonit e na WESO"* | Nos perfis SEM TERMO a placa saiu da **base do Harmonit** — o `<select>` da etapa 3 é ela. Ela **já existe lá**, e o que a etapa faz é conferir. Quem nasce é o recipiente, e só na WESO |

**Como ficou:** a linha carrega `daBase` (marcada em `adicionarPlaca`, que é
onde a origem se sabe com certeza), cada grupo diz o próprio destino, e o
alerta do Harmonit **só existe quando alguma linha pode nascer lá**.

```
Prosseguir com 2 linha(s)?

1 veículo(s) da base do Harmonit: confere lá e garante na WESO
1 recipiente(s) de bancada: SÓ na WESO — o Harmonit não recebe nada
```

⚠️ **A trava mede o que a frase PROMETE, não a palavra "Harmonit".** Dizer *"o
Harmonit não recebe nada"* é a **correção** do engano; travar na ocorrência do
nome reprovaria justamente o texto certo. É o `M7`. E tem **contrapeso**: no
perfil que cria, o teste exige que o alerta continue de pé — sem ele, a trava
seria satisfeita apagando o aviso de todo lugar, e o aviso existe porque o
Harmonit **não tem DELETE de veículo**.

### 2. A rodada não tinha fim

As OS saíam, o resultado ficava na etapa 4, e começar outra era **recarregar a
página** — ou trocar o tipo de operação, que zera por **efeito colateral**, não
por escolha.

**Como ficou** (pedido dele, ao pé da letra): botão **Concluir** na ponta
direita da linha de ações, escondido até as OS saírem → modal com contagem,
**números das OS** e pendências → **OK** devolve a tela à etapa 1.

O reinício passa pelo `zerarRodada()`, que já era a única função que sabe o que
uma rodada nova precisa esquecer. **Um segundo reset viraria a segunda verdade**
e envelheceria no primeiro campo que alguém acrescentasse à tela.

### 3. As etapas não se destacavam

**Este era o último ajuste antes do MVP em campo**, e ele mesmo disse isso.

A marca da etapa era um glifo de 0,8rem — `●`, `✓`, `○` ou `·` — que não se lê
de relance e **não diz qual etapa é**. A única diferença entre "estou aqui" e
"já passei" era a **cor desse glifo**.

| O quê | Como ficou |
|---|---|
| A marca | **Círculo numerado de 28px**. O número fica à vista o tempo todo; só a etapa concluída o troca pelo `✓` |
| A seção aberta | **Trilho azul à esquerda** e fundo próprio |
| O rodapé | **`Etapa N de 4`**, ao lado do Voltar — não é clicável, de propósito |
| Os dois pintores | Passaram a escrever a marca pela **mesma** `glifoDaEtapa()` |

---

### Decisão: a cor da etapa diz ESTADO, não identidade (24/08)

**Objetivo** — a pessoa saber, sem procurar, em que etapa está e quais já
fecharam.
**Hoje** — igual ao objetivo. Cinza é trancada, azul é aqui, verde é pronta. O
número diz **qual** etapa; a cor diz **como** ela está.
**Por quê** — ele ofereceu uma cor para cada etapa (*"se quiser usar cores para
cada uma delas, pode ser também"*), e a escolha foi minha. A paleta desta tela
**já carrega significado** desde 21/08 — verde aconteceu, azul já estava, âmbar
olhe, vermelho impede — e quatro cores decorativas desfariam isso. É o mesmo
defeito que 21/08 corrigiu, quando o azul significava quatro coisas ao mesmo
tempo e ninguém aprendia.
**Reavaliar se** — ele preferir a cor por etapa. É troca de meia hora: só o
bloco `.secao-marca` do `operacoes.css`.

---

### 🚨 A auditoria de design achou três coisas de 21/08 que nenhuma verificação pegava

Todas do mesmo tipo: **ninguém tinha olhado o CSS inteiro de uma vez.**

1. **`.btn-perigo` com borda de 1px** contra 1.5px dos outros dois pesos — e ele
   fica **ao lado** do *Ver prévia*, no mesmo `.acoes`. Desalinhamento de 1px é
   do tipo que ninguém nomeia e todo mundo sente;
2. **duas opacidades para desabilitado** (`.45` no `.btn`, `.5` no
   `.btn-primary`) — dois cinzas para o mesmo estado;
3. **a tabela de placas ficava na tela depois de zerar a rodada.**
   `linhasPlacas` esvaziava e o HTML dela continuava lá até alguém reabrir a
   etapa 3 — trocar de perfil deixava as placas do perfil anterior à vista, que
   é o **oposto** do que zerar promete.

As três viraram verificação no `teste_acabamento.py`.

---

### 🚨 DOIS TESTES LIAM PRODUÇÃO — e o uso real foi quem os derrubou

`teste_operacoes_f5.py` e `teste_operacoes_f5b.py` limpam **só o próprio lote**
(`DELETE ... WHERE lote = ?`) e afirmavam sobre a fila **inteira**:
`esp.pendentes()` e `esp.resumo()` **não filtram por lote**, e nem devem — eles
são a visão do Registro, que é global de propósito.

**As duas coisas só combinam enquanto a fila real está vazia.** Em 24/08 ela
deixou de estar, porque a rotina concluiu a pendência da OS 16793. **O placar
ficou vermelho porque o sistema fez o que devia.**

🚨 **E o pior não era o placar.** O `pendencia()` do `f5b` fazia
`(await esp.pendentes(caso))[0]` — **a primeira da fila global**. Com uma
pendência **real** do mesmo caso esperando, o teste operaria em cima dela, e o
`concluir()` dele **fecharia trabalho de verdade**. Não era placar errado: era
escrita no lugar errado. Agora é pelo `ident` devolvido no `registrar`.

**Como ficou:** as contagens viraram **delta** (onde só há agregado) ou
**filtro por lote** (onde há linha), e entrou o **teste 8**, que *prova* o
isolamento inserindo uma linha de outro lote e conferindo que ela não aparece.
Correção que ninguém exercita volta no próximo `esp.pendentes` que alguém
escrever.

⚠️ **A linha real não foi apagada.** Ela é histórico da rotina.

**Isto é a decisão de 19/08 pelo avesso** — *"teste não depende de dado que
outro sistema pode apagar"*. Lá o dado sumia; aqui o dado **nasce**, e nasce
porque o produto está funcionando.

### E dois dublês que aprovavam tela quebrada

- o mock de `/os/gerar` mandava só `os_id`, e **a tela lê `numero_ordem`** — o
  router devolve os dois (`operacoes_router.py:985`). O exercício aprovava
  número de OS **vazio** na tabela de resultado;
- o `.modal-bg.open` do mock tinha a lista de modais **fixa em dois nomes**. O
  primeiro modal novo da tela ficaria fora do exercício sem ninguém notar — que
  é o mesmo defeito que o `Esc` evita ao ter **um** ouvinte no documento. Agora
  a lista vem dos ids do próprio HTML.

---

### ⏸️ Um achado menor, na mesa dele

`GET /placas/do-cliente` (`operacoes_router.py:1142`) promete na docstring
devolver `atualizada_em` — *"para a tela poder dizer de quando é o dado"* — e
**não devolve**. A lista da etapa 3 dos perfis sem termo não diz a própria
idade, e ela vem de uma base que sincroniza de 12 em 12 h. Duas saídas:
implementar o campo, ou corrigir a docstring. **Não mexido**: é escopo novo.

---

### Estado

**F1 a F6 no ar. Falta a F7.**

🚨 **A condição da F7 mudou em 21/08 e não é minha:** não é mais "uso real
aprovado", é **100% do painel novo rodando** (decisão dele). Apagar Cadastro de
Placas e Gerar OS antes disso é o erro de 19/08 outra vez, quando o interruptor
foi removido antes da garantia do que dependia dele.

🚨 **O `os_router.py` NÃO pode ser apagado** — ele hospeda as rotas de Vínculos,
que ficam. A F7 é **partir o arquivo em dois**.

**Suíte do FPSL: 1.590 verificações em 40 arquivos de teste, zero reprovações**
(24/08). ⚠️ A contagem soma os **dois formatos de rodapé** que os arquivos usam
(`N verificações` e `N passaram`) — comparar com número antigo só medindo do
mesmo jeito.

---

## 🚨 24/08, segunda metade — o que a rodada de uso continuou achando

### O bloco do cliente estava INVISÍVEL desde a F2, em todos os perfis

Ele apontou na manutenção no local: *"após escolher o cliente, não aparece o
resumo do cliente escolhido"*. Medido, e não era dos perfis sem termo — era de
**todos**.

`conferirCliente` escondia o `#cliente` antes de consultar os dois sistemas e
**ninguém o mostrava de volta**. Ficavam invisíveis as três coisas que moram
ali: a tabela que cruza Harmonit e WESO, o recado da situação, e o botão
**Cadastrar na WESO** — que é a **única** ação da tela para o caso
`falta_na_weso`.

⚠️ **Por que passou:** o campo do topo continuava preenchendo com o nome e o id,
e era o `value` dele que os testes mediam. **Ninguém media a visibilidade do
bloco.** Medição antes do conserto: `none` nos dois perfis; depois, `block`.

### E o bloco do documento aparecia em perfil que não tem termo

Ele diz *"Este termo não traz o CNPJ/CPF"* e existe para a rescisão. A condição
olhava só `documento_no_termo`, que nasce **indefinido** quando não há termo
nenhum. Era o *"está exigindo termo"* do relato. Agora exige também que o perfil
tenha termo, e a linha "No termo" some da tabela nos perfis sem termo.

🚨 **E o dublê de `/perfis` tinha UM perfil sem termo só** (`manutencao_troca`),
por isso a manutenção **no local** nunca tinha sido exercitada. Agora os três
estão no dublê, o exercício roda os três na etapa 2, e há contrato: o conjunto
de `cfg.sem_termo()` tem de bater com a lista do dublê.

### A lista de placas do cliente sai em ordem alfabética

A consulta **já tinha** `ORDER BY placa` — quem conferisse lendo o código diria
que estava certo. O defeito era o **dado**: a base do Harmonit tem placa com
**espaço à esquerda** (`' 280574'`, `' AHQ 7266'`), que ordena antes de qualquer
letra, e **902 das 9.114** sem espaço nenhum (`AAA1234`), que se intercalam com
as que têm.

Agora ordena pela placa normalizada, e o `TRIM` sai também no valor devolvido —
o espaço ia para o `<option>`, para a linha da etapa 3 e para o payload.

---

## 🚨 De onde vem a lista da etapa 3, e por que ela mudou de fonte (24/08)

📁 Detalhe dos dois caches em `caches/README.md`.

A lista dos perfis **sem termo** saía de `harmonit_veiculos`, dentro do banco do
app, e **nada a atualizava** — nenhum cron, nenhum caminho no código.

Medido no dia: Harmonit ao vivo **9.116** × espelho **9.114**. Uma das duas
ausentes, `FWB 0E36`, tinha sido criada **pelo próprio painel três horas antes**.

⚠️ **A regra da operação depende disso sem saber.** Manutenção só acontece em
placa que já está na WESO há pelo menos um dia. A regra é boa, mas só se
sustenta se a base for refeita todo dia: a placa criada hoje não é elegível
hoje; amanhã, quando passa a ser, continuava fora da lista. **Não era a placa
que era nova demais — era o espelho que nunca deixava de ser velho.**

Agora vem de `/home/claude/harmonit_cache/`, cron diário às 04:50, com
`meta.atualizado_em`. O endpoint devolve `atualizado_em` e `origem`; a tela
ainda não os exibe.

### ⏸️ A divergência que ficou, por decisão dele

**A lista vem do Harmonit, e a regra dele diz WESO.** Não dá para inverter: o
`/Veiculos/Consultar` **não devolve cliente nenhum** — no cache são 0 de 1.955
veículos com `cliente_id`, e o limite está documentado no `weso_cache/cache.py`
desde 29/07. Só o Harmonit sabe de quem é cada veículo.

**Decisão dele em 24/08: "deixe como está".** Quem filtra placa que não está na
WESO é o operador. **Não reabrir.**

---

## O cadastro consulta o espelho primeiro (24/08)

`_existe_no_harmonit` baixava a base **inteira** duas vezes por placa. Num lote
de manutenção, em que todas as placas já existem, eram 11 leituras completas.

**Três camadas:**

1. o espelho responde primeiro;
2. rede só quando ele **não** acha — pode ter nascido depois das 04:50;
3. **a releitura depois de gravar continua sempre ao vivo**, por
   `_no_harmonit_ao_vivo`.

🚨 **A camada 1 é segura porque o Harmonit não tem exclusão de veículo.** O
espelho pode estar faltando coisa recente, mas nunca carrega fantasma: *"achei
no espelho" é sempre verdade*; *"não achei"* é o único caso incerto, e é o que
vai à rede.

🚨 **A camada 3 é a que não pode cair**, e é a mais fácil de quebrar numa
refatoração — basta trocar o nome. O espelho é das 04:50: ele diria "não está
lá" para toda placa recém-criada, e a rodada inteira sairia como falha. A trava
mede a **ligação**: põe no espelho justamente a placa que a rede diz existir e
exige que a releitura, ainda assim, vá à rede.

**Medido:** 0,5 ms pelo espelho × 2.548 ms ao vivo. Lote de 11 placas que já
existem: **28,0 s → 0,005 s**.

---

## 🚨 A suíte escreveu numa pendência REAL (24/08)

O `teste_laco` do F5b troca o tratador por um que estoura e chama
`rot.rodar("recipiente")` — que lê a fila **global**, porque é a rotina de
produção. Havia uma pendência real esperando (**OS 16797, placa TESTEIAGO**): o
laço a processou com o tratador explosivo e gravou nela `ultimo_erro = "erro
inesperado: estourei de proposito"`.

**O placar vermelho foi o sintoma; o dano foi a escrita.**

**Terceira variante do mesmo defeito no mesmo dia.** As duas primeiras eram
*leitura* — `resumo()` e `pendentes()` afirmando sobre a fila inteira, e o
`pendencia()[0]` pegando a primeira linha global. Esta é **escrita**, e entrou
por uma porta que os consertos anteriores não cobriam: o próprio laço de
produção, chamado de dentro do teste.

**A regra que faltava:** *função que existe para varrer a fila INTEIRA não pode
ser chamada por teste sem a fila ser dublada.*

Corrigido dublando a **leitura da fila**, não o `rodar` — o que o teste prova é
que o laço não morre quando um tratador estoura, e essa lógica tem de continuar
sendo a de verdade. O contador da pendência real foi devolvido para 1, que é a
tentativa que a rotina fez de verdade.

---

# 🔴 O que as duas OS de 25/08 acharam, e as quatro correções (26/08)

Duas queixas do usuário sobre OS geradas em 25/08. **Causas diferentes**, e só
uma era erro de execução.

## O que se mediu antes de mexer

| Queixa | O que a medição mostrou |
|---|---|
| "a OS 16736 não criou a central na parte OP" | A 16736 é a **financeira do termo 8827** (upgrade, 12/08). O defeito é real e sistemático, mas não é dela: **nenhuma** OS operacional da aba levava a Central. Nas 16803, 16804 e 16810 a Central foi acrescentada **à mão** no Harmonit depois — os ids de material saem fora da sequência do lote (1536630/1536631 contra 1536603-1536614) |
| "o termo 8848 não criou a parte com o valor para cobrança" | A financeira 16805 saiu com **R$ 20,00 de Central** e nada de aviso prévio. Faltaram **R$ 131,74** |

**A causa do 8848, no journal, minuto a minuto:** a prévia às 12:14:39 trouxe
um item pendente; às 12:15:08 a operadora foi para Vínculos; às 12:15:27 gravou
`(90) 30 DIAS DE AVISO PREVIO DE CANCELAMENTO` como **OCULTO**; às 12:15:59
abriu a prévia de novo e às 12:16:05 gerou. **Seis segundos entre ver e
gravar** — e a prévia mostrava a financeira com uma linha só.

O termo escreve `(90) 30 DIAS` porque o modelo traz 90 e a cláusula 3 concedeu
30 ("CONDIÇÃO DE 30 DIAS REALIZADA DE FORMA ESPECIAL"). O vínculo casa por
**texto exato**, então a grafia nova virou pendente; pendente **bloqueia** a
geração, e a única saída rápida da tela é "Ocultar". Oculto era **mudo**:
`NÃO CONTRATADO` sempre virou aviso, oculto não.

⚠️ **A taxa de retirada do 8848 NÃO é defeito.** Vem `R$ 299,00` riscado e
`R$ 0,00*` vigente ("Retirada ficará sob responsabilidade do contratante"), e o
extrator já descarta encargo zerado. Está certo como está.

## A regra da Central, decidida em 26/08

| Coluna do termo | OS operacional | OS financeira |
|---|---|---|
| `CONTRATADO` | entra: valor 0, sem `cobrar`, sem `comodato` | entra: valor 0, sem `cobrar`, sem `comodato` |
| `DESATIVAR` / `DESATIVAR NO SISTEMA` | idem | idem |
| `NÃO POSSUI` / `NÃO CONTRATADO` | não entra | não entra |

Nas palavras dele: *"a central nunca vai ter flag de cobrar ou comodato em
ambas OS, nunca"* — o técnico precisa ver que o veículo tem Central porque é
ele quem desativa, e o financeiro precisa saber que ela existe **para parar de
cobrar**.

🚨 **NÃO É O `nas_duas` DE 14/08 DE VOLTA.** Aquele copiava um item de
**cobrança** para a operacional com valor zero e mantinha a cobrança na
financeira. Este não cobra em lado nenhum.

**Efeito medido:** nas OS de 25/08 a Central somava **R$ 150,00** em cobrança
(16802 R$ 110,00 · 16805 R$ 20,00 · 16811 R$ 10,00 · 16813 R$ 10,00). Passa a
ser zero, **inclusive no contrato novo**, que é venda nova. O usuário viu o
número antes de liberar.

### Por que a regra nasce em `resolver_vinculos`, e não no corte

Aplicar no `separar_itens` teria deixado de fora **quatro** perfis que montam a
OS direto de `resolvidos`: transferência antigo titular, as duas manutenções e
os dois ressarcimentos. E a transferência **novo titular** — que monta a
operacional com `[i for i in resolvidos if i.get("comodato")]` — teria ficado
sem a Central **com placar verde**. Nascendo na origem, os onze perfis herdam.

🚨 **E a regra recusa comodato.** Item de comodato marcado `nas_duas` na tela de
Vínculos perderia a flag e o **valor patrimonial** — a DANFE de comodato sairia
zerada. Achado pelo `teste_operacoes_f4`, cujo dublê marcava o `RASTREADOR`
assim: quando a coluna passou a ser lida, 4 verificações reprovaram. Em
produção `nas_duas` nunca esteve num comodato (`CENTRAL 24 HORAS`, `CENTRAL 24H`
e `BUZZER`).

## As quatro correções

| # | O que faz | Onde |
|---|---|---|
| C1 | Aviso prévio casa por **padrão** (qualquer prazo antes de `DIAS DE AVISO PRÉVIO DE CANCELAMENTO`) e o prazo vai para a **solução técnica**, acima do traço | `operacoes_os.py`, `operacoes_router.py` |
| C2 | Item **oculto** vira aviso na prévia, como `NÃO CONTRATADO` já era | `operacoes_os.py`, `operacoes_router.py` |
| C3 | A regra da Central, e `NÃO POSSUI` tratado como `NÃO CONTRATADO` | `operacoes_os.py` |
| C4 | **Taxa de migração** do Upgrade vira item da financeira | `operacoes_extracao.py` (novo) |

### C1 — o prazo na solução técnica

A aba **nunca** preencheu `solucao_tecnica`: o campo existe no `MontarInput`
desde sempre e todas as OS saíram com `[data] Contexto da extração automática:`
seguido direto do traço. Mesma família do `valor_ressarcimento` de 21/08. Não
foi preciso campo novo nem mexer na tela — o prazo se deriva do nome do item,
que já viaja no corpo da OS.

⚠️ **A descrição original não se perde.** A normalização é só a chave de busca;
se ela sobrescrevesse a descrição, **toda** rescisão passaria a dizer "90 dias",
inclusive as de 30.

### C4 — a taxa de migração, e a armadilha do valor riscado

O layout do Upgrade **não tem tabela de itens** — tem uma linha por veículo com
`VEÍCULOS A MIGRAR`, `DOCUMENTO REFERÊNCIA`, `TAXA DE MIGRAÇÃO` e `NOVO VALOR
MENSAL`. Por isso `itens` sempre voltou vazio e **toda** financeira de upgrade
saiu `SEM CUSTO`: 8820 (16744), 8844 (16776), 8834 (16790) e 8827 (16736).

🚨 **O TOTAL VEM RISCADO EM 2 DOS 3 TERMOS REAIS:**

```
8827   R$ 200,00 (Boleto a vista)                      ->  cobra 200,00
8820   R$ 100,00 / R$ 0,00*  "Negociação especial"     ->  NÃO cobra
8800   R$ 2.200,00 - R$ 0,00 "Condição especial ..."   ->  NÃO cobra
```

Ler o primeiro valor da célula cobraria **R$ 2.300,00** de dois clientes que o
documento isentou. Mesma armadilha da taxa de retirada, mesmo remédio:
`_valor_ativo` pega o **último** valor, e encargo zerado não vira item.

**Detalhes do layout que custaram medição:**

- o rótulo vem `TTOOTTAALL DDAA MMIIGGRRAAÇÇÃÃOO` (negrito sobreposto). O
  desdobramento serve **só** para comparar rótulo e nunca vira dado: o mesmo
  padrão existe em `Franquia mensal` de quatro termos de contrato novo, que
  hoje leem certo;
- a **posição do valor muda**: no 8827 é a 6ª coluna da tabela de veículos; no
  8820 e no 8800, a 2ª de uma tabela própria. Por isso se procura da direita
  para a esquerda, não por índice fixo;
- sem a linha do total, **não se inventa**: nem item, nem soma das linhas por
  veículo. Decisão do usuário — *"por termo é o total do termo, esta escrito"*;
- o `NOVO VALOR MENSAL` não vira item: é mensalidade de contrato.

**O serviço é o `79746`, FIXO em código** (`ITENS_COM_ID_FIXO` em
`operacoes_config.py`). Decisão do usuário: *"pode deixar fixo, o objetivo do
total do valor de migração é justamente esse"*. O catálogo tem um único
candidato (`79746 TAXA DE MIGRAÇÃO [SERVIÇOS]`, conferido ao vivo), então não
houve escolha a levar para ele — ele pediu a lista só se houvesse dúvida.

🚨 **EU TINHA IMPLEMENTADO O CONTRÁRIO, E ELE PEGOU.** A primeira versão
resolvia pelo vínculo, "porque id fixo apodrece em silêncio" — e com isso
devolvia para a mesa dele a criação de um vínculo, que é exatamente o trabalho
que a decisão de fixar existe para evitar. É o `M4` outra vez: a justificativa
era minha, o custo era dele. Corrigido no mesmo dia.

⚠️ **Contorno rotulado, com guarda que É CHAMADA.** Id fixo apodrece mesmo — foi
assim que 7 das 14 OS de manutenção ficaram com `tipo = 55`. Por isso
`conferir_taxa_de_migracao()` roda na preparação da OS, contra a lista viva do
catálogo, e **só** quando o termo trouxe a taxa. Catálogo fora do ar não vira
aviso falso.

**Reavaliar se** — a guarda disparar.

## 🚨 O ajuste é SÓ da aba nova — e isso foi medido, não presumido

O usuário perguntou se estava considerando só a tela nova. **Não estava:** a C4
como proposta editava o `pdf_extractor.py`, que é lido por **três** telas — a
aba, a tela velha de Gerar OS e o Cadastro de Placas. Passou a viver em
`operacoes_extracao.py`, que só a aba importa. Dali o `pdf_extractor` é apenas
**lido** (`_ler_paginas`, `_valor_ativo`).

Custo: o PDF é lido uma segunda vez, **só no perfil upgrade** — 90 ms no 8827,
450 ms no 8800 (o maior). Passar as páginas já lidas exigiria mexer na
assinatura do extrator compartilhado.

⚠️ **Enquanto as telas velhas existirem, o mesmo termo gera OS diferentes
conforme a tela usada.** Gerar OS continua cobrando a Central e ignorando a
taxa de migração. Isso desaparece na F7.

**Intactos, conferido por `git diff`:** `pdf_extractor.py`, `os_router.py`,
`placas_router.py`, `storage.py` e todo o `frontend/`.

## Achado de lado: a guarda do 6967 nunca rodou

`conferir_servico_de_substituicao()` foi escrita em 21/08 para fazer o
apodrecimento do id `6967` **aparecer**. Um `grep` pelos chamadores mostra
apenas `teste_operacoes_f1` e `teste_operacoes_f4`: **nenhuma chamada em
produção**. A guarda existe, é testada, e não protege nada.

⚠️ **A guarda da taxa de migração NÃO repete isso** — `_conferir_ids_fixos()` é
chamada em `_preparar`, e o teste prova a ligação **exercitando** a função com
o catálogo dublado, não com `grep` no fonte (`M7`).

🔴 **Ligar a guarda do 6967 continua pendente.** É item novo, fora do que foi
liberado em 26/08.

## Suíte

**1.623 verificações em 43 arquivos → 1.784 em 46, zero reprovações.** Os três
arquivos novos são `teste_aviso_previo.py`, `teste_central_nas_duas.py` e
`teste_taxa_migracao.py`. Duas fixtures novas: `rescisao_8848.pdf` e
`upgrade_8827.pdf`.

⚠️ **A fixture nova entra na contagem de outros testes.** O
`teste_operacoes_f2` varre `fixtures/*.pdf` com `glob`, e por isso subiu de 77
para 83 sozinho — não é efeito das correções.

🚨 **E placar verde continua não provando que a tela abre.** A prova é o
usuário rodando um termo de cada perfil.

---

# 🔴 A conferência da leitura do termo (2026-08-28)

Ele mandou o termo **8687** (FAZENDA DA TOCA LTDA) acusando erro de placa e
pediu diagnóstico: *"por que esta dando erro de placa"* — e logo depois a
pergunta que mudou o trabalho: *"não é o primeiro que da erro"*.

## O que estava acontecendo

**A placa estava certa.** `FBI 8A36`, veículo `ATEGO 24 2648`, e ela existe nos
dois espelhos:

| Base | Achado |
|---|---|
| WESO | id 29549 · `FBI 8A36` · chassi `9BM958164LB165962` · rastreador 16221 = Suntech ST310, série 007839779, Instalado |
| Harmonit | id 25143 · cliente **162902 — FAZENDA DA TOCA LTDA**, que bate com o CNPJ do termo |

O que entrou na lista de veículos foi a **linha do total**:

```
TTOOTTAALL DDAA MMIIGGRRAAÇÇÃÃOO
```

"TOTAL DA MIGRAÇÃO" com cada letra duplicada — negrito sobreposto no PDF, que
desenha o glifo duas vezes.

🚨 **E o extrator não acha que o total é uma placa.** Ele acha que **aquela
linha é um veículo** — porque nesse layout o rótulo do total mora na coluna dos
veículos — e nela não encontra placa. Dentro da regra dele, está sendo honesto:
*"linha de veículo sem placa reconhecida"*.

⚠️ **O `_ITENS_KEYS` já tem a palavra `TOTAL`.** O filtro certo existe e mesmo
assim não casa, porque compara texto cru e o rótulo chega `TTOOTTAALL`.

## O layout MUDA entre gerações do mesmo perfil

Foi isso que produziu o erro — não uma regressão de código:

| | 8820 e 8800 | 8827 e 8687 |
|---|---|---|
| total | tabela **própria** de 2 colunas | **última linha** da tabela de veículos |
| colunas | 5 | 6 |
| resultado | nunca poluiu | polui |

## 🚨 Duas regras que eu tentei e descartei — não tentar de novo

1. **Geometria `X....X`** (só a 1ª e a última coluna preenchidas). Medi 87
   linhas de veículo em 18 termos, 11 formas distintas: acerta os 2 casos com
   **zero falsos positivos**. Mas é FORMA, não regra — quebra no dia em que o
   rodapé tiver uma coluna a mais ou o total mudar de lugar.
2. **"Linha de veículo preenche outras colunas".** MORREU no teste: os dois
   totais preenchem uma outra coluna (o valor), e há veículo legítimo em
   `cliente_novo.pdf` preenchendo exatamente uma também.

## A regra: o termo declara quantos veículos tem

Todo termo de upgrade carrega a própria conferência, não num campo
"quantidade", mas na **aritmética da taxa**:

| Termo | unitário bruto | total bruto | total ÷ unitário | placas lidas |
|---|---|---|---|---|
| 8820 | R$ 50,00 | R$ 100,00 | **2** | 2 |
| 8827 | R$ 200,00 | R$ 200,00 | **1** | 1 |
| 8800 | R$ 200,00 | R$ 2.200,00 | **11** | 11 |
| 8687 | R$ 200,00 | R$ 200,00 | **1** | 1 |

```
lido == declarado -> a sobra NÃO é veículo. Descarta, contando.
lido <  declarado -> FALTA veículo: a sobra fica, é candidata.
lido >  declarado -> li demais: avisa alto.
não declara       -> não confere e não mexe em nada.
```

**Por que isto resolve e as outras não resolviam:** não olha forma de linha,
não depende de o rótulo vir duplicado, nem de o total estar na última linha,
nem do número de colunas. Se o gerador do termo mudar de layout outra vez, a
conta continua valendo — e foi o gerador mudando de layout que causou o erro.

E ganha o que nenhuma das outras tinha: **detecta veículo que SUMIU**, não só
linha que sobrou. Antes, se uma placa deixasse de ser lida, ninguém saberia.

## 🚨 A mesma célula lida dos dois jeitos, e os dois estão certos

A taxa vem **riscada** nos quatro termos (`R$ 200,00` + `R$ 0,00*`):

- **financeira** → `_valor_ativo` pega o **ÚLTIMO** (R$ 0,00), porque a
  cobrança foi cancelada. Regra existente, correta, **intocada**.
- **contagem** → `valor_bruto` pega o **PRIMEIRO**. `0 ÷ 0` não conta nada.

⚠️ Reusar `_valor_ativo` aqui — que era o caminho óbvio — daria divisão por
zero nos **quatro** termos, e a conferência ficaria morta com placar verde.

## Onde vive, e o que NÃO foi tocado

`fpsl_weso/painel/operacoes_conferencia.py`, chamado em
`operacoes_router.extrair`. O retorno da rota ganhou o campo `conferencia`
(`declarado`, `lidos`, `como`, `descartadas`, `aviso`).

🚨 **`pdf_extractor.py` não mudou uma linha**, por decisão dele em 28/08:
*"não deve ter vínculo com as outras duas, não importa se geraria diferente,
precisa funcionar nesta nova tela"*. Gerar OS, Vínculos e Cadastro de placas
seguem lendo como sempre leram, e a divergência entre telas é **de propósito**.

## Prova

`tests/teste_conferencia_upgrade.py` — **22 verificações**. Somadas às quatro
suítes que tocam extração: **191 verificações, 0 falhas**.

Pela rota de verdade, com os PDFs reais:

| | veículos na tela | sem_placa | conferência |
|---|---|---|---|
| 8687 | 1 | **0** | declarado 1 · lidos 1 · descartadas 1 |
| 8800 | 11 | 0 | declarado 11 · lidos 11 · descartadas 0 |

E nas fixtures: 8827 zerou, 8820 seguiu com 2, os outros 14 termos inalterados,
**nenhuma placa a menos em nenhum** — o teste trava se a conferência tocar na
lista de placas.

⚠️ O teste que mais importa é o do caminho perigoso: **quando falta veículo, a
sobra NÃO some.** Um filtro burro apagaria justamente a linha que pode ser o
veículo perdido.

## 🚨 O QUE EU ERREI NO PROCESSO, E É O QUE MAIS IMPORTA AQUI

Escrevi o módulo, liguei na rota, provei por script chamando a função **e a
rota** — e **não reiniciei o serviço**. Ele testou no painel e o erro continuou.

O `fpsl-weso.service` estava no ar desde **26/08 às 10:25**; os meus arquivos
eram de **28/08 às 14:59**. O painel rodava com código de dois dias antes, e
todas as minhas verificações eram verdade **no meu processo de teste**, sem
tocar no que ele estava usando.

**Regra, e vale para os quatro painéis:** mexeu em código de painel, o ciclo só
fecha com `systemctl --user restart` e conferência do estado. No MoviZap eu
sigo isso todo dia; aqui eu nem tinha olhado que havia serviço a reiniciar.

## O que fica aberto

- **A tela ainda não usa o campo `conferencia`.** Hoje o ganho é o `sem_placa`
  vazio; mostrar *"11 de 11 conferidos"* é passo à parte.
- **Termo de upgrade sem taxa**, se existir, não confere — a sobra continua
  aparecendo. Não achei nenhum nos 18 termos.
- **As 2 linhas de cláusula do `transferencia_novo`** continuam aparecendo. O
  teste que as pegaria é heurística de texto, e uma linha de veículo mal
  quebrada pelo PDF sumiria por ela.

## ✅ Validado por ele em 28/08

*"FPSL correção deu certo"* — testado no painel, com o termo 8687 real, depois
do `systemctl --user restart fpsl-weso` das 15:06.

⚠️ **Só agora é `Validado`.** Antes disso a seção acima dizia "entregue": as 22
verificações e a prova pela rota eram verdade no meu processo de teste, e a
primeira vez que ele testou o erro continuou — porque eu não tinha reiniciado
o serviço.


---

# 🆕 Perfil 12 — o termo novo de transferência (2026-09-23)

## Por que existe

Chegou um modelo novo de termo: **"TERMO DE TRANSF. DE TIT.: RESCISÃO"**
(termos 8873 e 8880, hoje as fixtures `transf_novo_*.pdf`). São três tabelas
de cabeçalho fixo — titulares (antigo/novo + CNPJ) · `Placa | Modelo |
Contrato ATUAL | NOVO CONTRATO` · `Equipamentos e Acessórios | Tipo | Ação`.

🚨 **Lido pelo perfil 6 ele dá ZERO placas** (medido nos dois): o 6 usa o leitor
da Rescisão, que procura tabelas que este documento não tem. A etapa 3
travaria sem dizer por quê.

## As decisões dele (23/09)

| # | Decisão |
|---|---|
| 1 | Perfil **novo**, com o nome acima. O 6 fica, e sai quando não houver mais termo velho — por palavra dele |
| 2 | **O mesmo documento serve os dois lados.** Quando o novo titular assinar, sobe **neste** perfil. Hoje só existe a OS do antigo titular |
| 3 | O novo titular na etapa 2 fica para quando houver o assinado |
| 4 | **1 OS por placa**, não agregada: o modelo é "meio híbrido". O `Contrato ATUAL` é informação interna e **não** vai para a OS |
| 5 | Placa **sem** novo contrato é **rescisão**, e segue a lógica da `rescisao` — com financeira **só se o termo trouxer cobrança** |
| 6 | Itens seguem **sem marcação**, como no antigo titular. Sem vínculo, usa o do ST310U como os demais: **`RASTREADOR 2G` → 20314 criado em 23/09** |

## Como ficou

- **Leitor próprio** em `operacoes_extracao.py` (`ler_termo_transf_novo`), sem
  tocar o `pdf_extractor`. Devolve o mesmo formato do extrator, mais
  `novo_titular` e `novo_contrato` por placa.
- 🚨 **O cliente é o ANTIGO titular pelo CNPJ da TABELA.** O extrator genérico
  pegava o primeiro CNPJ do texto — certo nos dois termos por sorte da ordem (o
  8880 nem tem a linha "CNPJ:" do cabeçalho). E nunca por nome: o 8873 diz
  "CAVAN ROCBRA E COMERCIO…", o Harmonit tem "CAVAN ROCBRA INDUSTRIA E
  COMERCIO… S/A".
- 🚨 **O termo não tem coluna de quantidade.** Cada item é "um por veículo";
  sem isso ele sairia com quantidade 1 e cairia só na **primeira** placa.
- **O `/extrair` recusa o perfil trocado**, nos dois sentidos, dizendo qual é o
  certo. O reconhecimento exige o título **e** a tabela de placas; nenhuma das
  18 fixtures antigas é tomada por ele.
- **Montagem** (`montar_transf_novo`): placa com novo contrato → problema 7474,
  todos os itens sem flag, descrição com `NOVO CONTRATO`; placa sem → lida do
  **próprio** perfil `rescisao` (tipo 57, problema 7502, comodato flegado), com
  `caso_rotina = "rescisao"` para a devolução ao estoque. No híbrido a cobrança
  vai **só** para a financeira das placas que rescindem.
- **Tabela que o leitor não conhece vira aviso vermelho** na etapa 1 — é por
  onde a cobrança da rescisão deve chegar, e o modelo ainda não mostrou como.
- **Vínculos** reconhece o termo novo **pelo documento**, qualquer que seja o
  perfil escolhido lá: a lista daquela tela é a das telas velhas, e pôr o 12
  nela o ofereceria no Gerar OS velho, onde não funciona.
- **`"ativo": False`** num perfil o tira da escolha e só isso (`cfg.ativos`).
  Nenhum perfil está desativado.

## Validado contra o dado real (23/09, prévia, nada gravado)

| | 8873 | 8880 |
|---|---|---|
| Cliente (etapa 2) | Harmonit 262495 · WESO 8707 | Harmonit 275671 · WESO 9299 |
| OS | 2, uma por placa, 7474 | 1, 7474 |
| Série na descrição | 007844689 · 007845024 (ST310) | 007933269 (ST310) |
| Flags | nenhuma | nenhuma |
| Financeira | não | não |
| `pode_gerar` | sim | sim |

Único aviso: `Plano Smart` oculto, que já era assim.

## Prova

`tests/teste_transf_termo_novo.py`, **57 verificações** — leitor, reconhecimento,
montagem (só transferência, híbrido sem e com cobrança), a rota `/extrair` e a
lista de perfis chamadas de verdade, a tela de Vínculos, a pendência da rotina
com dublê no `registrar`, e **a tela dirigida pelo `exercitar_operacoes.js` com
a resposta REAL do router**. Conferido que o exercício da tela **reprova** sem a
linha que leva o `novo_contrato` ao payload (sai `None`).

Suíte na rodada: **52 arquivos, 1.955 verificações OK, 1 falha** — externa:
`teste_extrair_termo` espera o cliente do termo 8800 (REMOVERDE,
31.172.818/0001-15) na WESO, e ele **não existe mais lá**.

## Achados que ficam para ele

1. ~~A aba nunca mandou o `termo_relacionado`~~ — **corrigido no mesmo dia**,
   ver a seção seguinte.
2. **Os `avisos_extracao` nunca eram desenhados** — inclusive os da taxa de
   migração do Upgrade. Passaram a aparecer, em vermelho, na etapa 1.
3. **O caminho híbrido (placa que rescinde) só foi exercitado com dado
   sintético.** Quando chegar o primeiro termo real com rescisão, ele vira
   fixture — e se trouxer cobrança numa tabela, o leitor vai avisar que não a
   conhece, e ela precisa ser ensinada.


---

# 🆕 O contrato do outro lado nas OS de titularidade (2026-09-23)

## O defeito

A aba Operações **nunca enviou** o `termo_relacionado`: as OS dos perfis 5 e 6
saíam sem o `| termo relacionado N` que a tela velha escrevia. No uso real, a
**OS 16799** (antigo titular, termo 8850) e a **16801** (novo titular, termo
8835) são as duas pontas da mesma transferência — as mesmas 11 placas — e
nenhuma cita a outra. Não foram alteradas; ajuste delas é à mão, se ele quiser.

E o lado do **novo titular** não lia o número nem na tela velha: o extrator só
conhece as frases do antigo.

## As decisões dele (23/09)

- **Só** a frase *"transferência de titularidade contrato nº N"* (8771 → 2395).
  *"Já instalado através do contrato nº N"* (8785) **não** é o outro lado: é o
  contrato novo ou aditivo que o novo titular usou para se vincular.
- **O padrão dos demais campos:** o termo traz, a etapa 1 só mostra
  ("Contrato do outro lado: N"); não traz, aviso + campo para digitar — como o
  CNPJ da rescisão. Em branco, a OS sai como sempre saiu. Não bloqueia.
- Os termos antigos continuam funcionando.

## Como ficou

- `operacoes_extracao.relacionado_novo_titular` lê a frase, só no perfil 5, e
  só quando o extrator compartilhado não achou nada.
- `/perfis` ganhou `pede_relacionado` (antigo e novo titular, e só eles).
- A `corpoOS` envia o do termo; o digitado só quando o termo não trouxe, só
  dígitos.

## Prova

- **Foto do `/extrair` antes e depois**, 20 fixtures × 9 perfis com termo =
  **180 leituras: 178 idênticas**; as 2 diferentes são o `termo_relacionado`
  do 8771 no perfil de novo titular (`transferencia_novo.pdf` e
  `cliente_novo2.pdf`, o mesmo termo), de vazio para 2395. Nenhum outro campo,
  perfil ou termo mudou.
- `tests/teste_termo_relacionado.py`, **17 verificações**, incluindo a tela
  dirigida com as respostas REAIS do router. Conferido **numa cópia** da tela
  que o payload vira `None` sem a linha da `corpoOS`.


---

# 🆕 Auditoria "mostrado × real" e as correções (2026-09-23)

## A auditoria (pedido dele, só leitura)

As **131 OS** que o registro da etapa 4 diz ter gerado (24/08 a 23/09), lidas
uma a uma no Harmonit. O que o painel dizia e não era verdade:

| | Achado | Medido |
|---|---|---|
| 1 | Nada impedia gerar o mesmo termo de novo | 8872: 11 OS **duas vezes no mesmo lote** (19:34 e 19:37 UTC, 15/09); 8883: dois lotes em dias seguidos |
| 2 | O Histórico mostrava "criado" para OS apagadas | 13 OS (11 do 8872, 1 do 8883, 1 do 8845) |
| 3 | Verde "N OS criadas" com material recusado, gravado `criado` | frequência não medível: não era gravado |

E o que a equipe faz à mão, **sem ação por decisão dele**: o "O.S: N" na
descrição (a 16936 ganhou o número entre 10:40 e 12:08 de 23/09 e a 16937, do
mesmo termo, não — trabalho uma a uma, fora do painel); comodato marcado à mão
em 5 OS de manutenção (a regra continua: manutenção não marca, não emite NF).
Customização pendente: **valor patrimonial dos 2G no de-para** — a API do
Harmonit não expõe preço de produto (`ObterProduto` sem campo de valor, e o
`valorCusto` dos materiais dá 999,90 para o chip).

## As correções (aprovadas por ele: tabelas Correção e Novo)

| # | O quê | Como |
|---|---|---|
| C1 | Um lote gera UMA vez | `/os/gerar` recusa 409 se o registro já tem OS do lote, ou se o lote está gerando agora (`_gerando`, em memória: o serviço roda 1 worker) |
| N1 | Termo que já gerou noutro lote | A prévia devolve `ja_gerado` (OS que ainda existem, conferidas no Harmonit); a tela mostra número, quando, quem e perfil, e o Gerar só solta com "Sei que já existe e quero gerar de novo". O servidor recusa sem `confirmar_duplicado`. **Apagadas não travam**; não conferidas contam como existentes |
| C2 | Histórico conferindo | `/lote/{lote}?conferir=1` pergunta ao Harmonit; "não encontrada" vira **apagada** (cinza); falha de leitura **não** vira apagada, fica "(não conferida)". A retomada não liga a conferência |
| C3 | Semáforo | O servidor decide `semaforo` por OS: verde, amarelo (material recusado, gravado `criado_incompleto` com os materiais no `erro`), vermelho. A mensagem de cima assume a pior cor; o Histórico pinta o mesmo âmbar |

**Não aprovados, continuam proposta:** A1 (solução técnica na prévia) e A2
(orientar a conferir o Histórico depois de erro ao gerar).

Achado de passagem, corrigido: um comentário SQL do `listar_lotes` tinha a
saída do comando `id` do Windows gravada no lugar de `` `id` `` — heredoc
antigo.

## Prova

`tests/teste_duplicidade_os.py`, **39 verificações**, em **banco temporário**
(`storage.DB_PATH` trocado; conferido que nenhum lote de teste entrou no de
produção). Inclui a aba e o Histórico dirigidos num DOM de mentira
(`exercitar_operacoes.js` com `EXERCITAR_DUP`, `exercitar_historico.js` novo).

Suíte: **54 arquivos, 2.020 verificações OK, 1 falha** — a externa de sempre
(`teste_extrair_termo`, cliente REMOVERDE que não existe mais na WESO). Dois
testes que mediam `reg.encerrar` dentro de `gerar_os` passaram a seguir a
cadeia `gerar_os → _gravar_as_os → reg.encerrar`; a checagem de CSS órfão
passou a olhar as duas páginas que carregam o `operacoes.css`.

## Fechamento (23/09, decisões dele)

- **P1 aplicado — R$ 999,90 nos 2G do de-para**, o valor de comodato que os
  termos trazem (6 ocorrências medidas; 4G segue 1.100,00). Aplicado por
  PRODUTO, não por nome: 5 linhas (`Suntech ST310` e `ST310U` → 20314;
  `ST300` e `ST300HD` → 7006; `ST340` → 7004), uma primeiro e relida, depois
  as outras. Sem valor, de propósito: ST340RB/UR, ST215, ST350, ST940, CRX1,
  J16, RST-Mini, TK-100.
  Efeito: rescisão e substituição 2G saem com comodato **R$ 999,90** (era 0,00,
  DANFE zerada); antigo titular mostra o valor sem flag; manutenção segue 0,00.
  ⚠️ A regra de 14/08 continua: **de-para primeiro, termo só quando o de-para
  não tem**. `teste_upgrade_8820` passou a tirar o esperado do próprio de-para.
- **A1 e A2 arquivados** — *"não são problemas, mas futuramente podem fazer
  sentido"*. O A2 ficou quase todo coberto pelo C1, cuja recusa já manda
  conferir o Histórico.

## 24/09 — Aquisição na retirada não cobra (termos 8893 e 8876)

🔵 Pedido dele, ao ver a cobrança do leitor no 8893: *"quando é 'aquisição'
na verdade, no caso da recisão, é que ele ja comprou e não vai devolver"* — e,
sobre o 8876: *"se tiver que os leitores foram aquisição, não pode cobrar, pois
são do cliente"*.

**O defeito.** `resolver_vinculos` aplicava a regra do CONTRATO em todo
perfil: *"não é comodato e tem valor, cobra"*. Na retirada, AQUISIÇÃO quer
dizer que o cliente já é dono: o LEITOR I-BUTTON (R$ 150,00) saía com `cobrar`
marcado na financeira. A coluna "SERÁ DEVOLVIDO" nem é lida (a extração a
deixa `None`).

**Medido nas 13 financeiras de rescisão geradas pelo FPSL:** 4 com o leitor —
8857 (871856), 8863 (878020), 8893 (894481) com `cobrar` desmarcado à mão no
Harmonit; **8876 (id 891577, OS nº 16929) ainda cobrando 12 × R$ 150,00 =
R$ 1.800,00**, que o termo não tem (total do termo R$ 7.426,68 = aviso
3.838,68 + retirada 3.588,00; os 12 leitores são AQUISIÇÃO / NÃO devolve).

**A regra (decisão 1a dele):** nos perfis de `cfg.PERFIS_RETIRADA` — rescisão,
transferência antigo titular, termo novo de transferência (o lado rescisão do
híbrido lê o perfil `rescisao`) — item AQUISIÇÃO entra na financeira **zerado
e sem cobrar**, como a Central. Zera o VALOR, não só a flag:
`itens_de_cobranca` recalcula o `cobrar` a partir do valor. A prévia avisa:
*"Aquisição do cliente (já é dele, não devolve e não é cobrado)"*.

Fora da regra, de propósito: contrato novo, aditivo, upgrade, substituição e
novo titular (lá aquisição é compra nova) e ressarcimento (existe para cobrar
equipamento).

Teste: `tests/teste_aquisicao_retirada.py` (16 verificações, termo 8893 real).

**OS 16929 corrigida no mesmo dia**, com a palavra dele (*"pode desmarcar"*):
linha 1572000 do LEITOR I-BUTTON com `cobrar` desmarcado via
`SalvarMaterialOrdemServico` passando o `id` DA LINHA (com `id` a rota ALTERA;
com `id: 0` cria outra). Relida: uma linha só, as demais intactas, cobrança de
volta aos R$ 7.426,68 do termo. Estado anterior em
`backups/os_16929_materiais_antes_2026-09-24.json`.


---

## 01/10 — medições sobre a Operações (nada da spec mudou)

Nenhum arquivo da aba Operações foi alterado. Só leitura.

### Uso real

- **Aba Operações:** 109 lotes de 21/08 a 30/09 — Erika 55, Caio 32, admin 22.
  POSTs humanos todo dia no journal (28/09 = 38, 29/09 = 27, 30/09 = 22).
- **Tela `HST_4.1`:** 2 aberturas humanas em 7 dias (journal desde 25/09).
  Critério: suíte chega de `127.0.0.1`; gente chega com IP externo pelo proxy.

### 🚨 33 pendências em `desistiu`, numa tela que quase ninguém abre

`operacoes_espera` em 01/10: 32 `concluido`, 12 `esperando`, **33 `desistiu`**
(rescisão 19, substituição 9, recipiente 4, ressarcimento 1). A docstring do
`GET /historico` diz que `desistiu` *"é o único jeito de alguém saber que um
recipiente ficou preso ou que uma oficina nunca chegou"*. **19 rescisões
desistidas podem ser 19 rastreadores que não voltaram ao estoque.** Pendente de
triagem — só leitura, e nada se mexe aqui sem ele.

### F7 — andando, em duas fases

🔵 Pedido dele em 01/10: *"a aba 'hisotrico de placas' se não tiver uso, pode
propor um expurgo seguro dela // o mesmo para as 'gerar OS' e ' Cadastro de
placas' -- Aba de Operações deve permanecer 100% integra acima de tudo. Se algo
mexer nela, pare e avalie corretamente o caminho a seguir"*.

Uso medido das velhas: **nenhum humano.** Cadastro de Placas tem a última
escrita em 17/08 (18 linhas, admin); Gerar OS nunca recebeu `POST` no journal;
Histórico de Placas só a checagem de 01/10. **Nenhum dos 6 usuários tem
`gerar_os` nem `cadastro_placas` no perfil** — só o owner alcança as três.

🛑 **Ponto de parada achado:** três testes **da Operações** leem as telas
velhas — `teste_tela_clonada.py:32` e `teste_acabamento.py:29` leem
`gerar_os.html`; `teste_aba_ponta_a_ponta.py:190-197` exige `gerar_os.html`,
`cadastro_placas.html` e `os_router.py` com mais de 1.200 linhas. Por isso:

- **X1** (proposta, aguardando autorização): sai menu, rotas de página,
  `placas_router.py`, `weso_lookup.py`, `clientes_router.py` + `cep.py`
  (órfãos), `cadastro_placas_historico.html` e os testes exclusivos. Os dois
  HTML lidos pelos testes da Operações **ficam no disco**, sem porta. Único
  arquivo do conjunto da Operações tocado: `telas.py` (3 entradas saem).
- **X2** (a F7 de fato: partir `os_router`, apagar os dois HTML e
  `equipamentos.py`): encosta nos testes da Operações — **só com avaliação
  dele.**

Verificado: `abas.pode_acessar` devolve `False` para permissão inexistente, sem
erro — as rotas de Vínculos que pedem `("gerar_os", "vinculos")` seguem abrindo
para quem tem `vinculos`.

Detalhe e mapa de dependências: plano da frente, seção "Expurgo".


---

## ✅ 02/10 — Expurgo F7, fase X1 executada (as velhas saem; a Operação intacta)

🔵 Dele: *"vamos aos expurgos penendentes"*. Uso real confirmado antes: **zero**
POST humano nas rotas de escrita das três telas velhas desde 25/09, e **nenhum
dos 6 usuários** tem `gerar_os` ou `cadastro_placas` no perfil.

Rede de segurança antes de apagar: `git tag pre-expurgo-x1-2026-10-02` e
`backups/data_fpsl.db.bak_pre_expurgo_2026-10-02`.

### O que saiu na X1

| Saiu | Era |
|---|---|
| `fpsl_weso/painel/routers/placas_router.py` | API do Cadastro de Placas |
| `fpsl_weso/painel/routers/clientes_router.py` | API de cliente da Gerar OS (órfã: nenhum HTML a chamava) |
| `fpsl_weso/cep.py` | só o `clientes_router` usava |
| `frontend/cadastro_placas_historico.html` | a tela CAD_1.2 |
| `tests/`: `teste_cadastro_placas`, `teste_criar_uma`, `teste_auditoria_placas`, `teste_tela_cadastro_placas` | exclusivos das telas velhas |
| `telas.py`: entradas `CAD_1.1`, `OSG_1.1`, `CAD_1.2` | → `CODIGOS_APOSENTADOS` |
| `main.py`: includes de `placas_router`/`clientes_router`, rota de página do histórico | |

### O que FICOU de propósito (sai só na X2)

- **`gerar_os.html` e `cadastro_placas.html`** no disco, e as rotas de página
  `/painel/gerar-os` e `/painel/cadastro-placas` respondendo 200 — porque os
  **testes-espelho da Operação** (`teste_tela_clonada`, `teste_acabamento`,
  `teste_aba_ponta_a_ponta`) leem esses HTML, e `teste_operacoes_f1` faz GET nas
  páginas esperando 200. Apagá-los agora quebraria a Operação.
- **`os_router.py` inteiro** (as rotas da Gerar OS viraram código morto, mas o
  f1/ponta_a_ponta dependem do arquivo > 1200 linhas até a X2).
- **`equipamentos.py`, `weso_lookup.py`** — ficam órfãos (ninguém importa depois
  que `placas_router` saiu), sem quebrar nada; saem na X2.
- **Tabela `cadastro_placas_log`** e suas funções no `storage.py` — a X2.

### Permissões

`gerar_os` e `cadastro_placas` saíram do catálogo (derivado de `TELAS`). As rotas
do Vínculos que as citavam (`/perfis`, `/servicos/buscar`, `/produtos/buscar`)
passaram a exigir só `vinculos`. Ninguém tinha essas permissões, então nenhuma
conta precisou migrar.

### Testes

- **A Operação intacta:** f1 (57), f2 (96), f4 (116), f5b (38), f6 (41),
  ponta_a_ponta (35), tela_clonada (18), acabamento (28), tela_operacoes (62) —
  todos verdes, **sem edição** (a X1 não tocou nenhum teste da Operação).
- Ajustados (não são da Operação): `teste_roteadores_painel` (67), `teste_perfis`
  (9 telas / 5 abas), `teste_barra_status` (11 páginas), `teste_contrato_sidebar`
  (exceção temporária para os 2 HTML que ficaram), `teste_registro_telas` (39).
- **Suíte inteira: 51 arquivos OK.** Os 2 fora: `teste_disjuntor_harmonit`
  (passou — formato "0 FALHA" maiúsculo), e `teste_extrair_termo`
  (`KeyError: 'termo'`, **pré-existente**, idêntico ao HEAD, não importa nada do
  expurgo).

### X2 — o que falta (toca os testes da Operação, só com o OK dele sobre a lista)

Partir `os_router.py` (fica a metade do Vínculos); apagar `gerar_os.html`,
`cadastro_placas.html`, `equipamentos.py`, `weso_lookup.py`, a tabela
`cadastro_placas_log`; e editar 4 testes da Operação + o `teste_higiene_placas_weso`,
`teste_aviso_weso`, `teste_tela_gerar_os`, `teste_cadastro_log`, `teste_cache_frio`.
Mapa linha a linha levantado em 02/10.


---

## 🆕 13/11 — RESCISÃO NÃO MARCA COMODATO (decisão dele)

🔵 Dele, 13/11: *"os termos de rescisão, a informação de comodato só serve para
informar que aquele item será devolvido. O flag do Harmonit em 'comodato' é
para emitir NF. E não é o caso deste termo, já que é um distrato. (...) É
somente para quando for escrever a OS, para a rescisão. Não marcar o
'comodato' no item. Só."*

**O que mudou, em uma linha:** no perfil `rescisao`, todo item que vinha
`COMODATO` no termo sai com a flag **desmarcada**.

🚨 **E NÃO FOI SÓ DESMARCAR A FLAG — era aí que estava o risco.** O corte entre
OS operacional e financeira é feito **por essa flag** (`separar_itens`), e
`itens_de_cobranca` **recalcula o `cobrar` a partir do valor**. Desmarcar
sozinho jogaria o rastreador de R$ 1.100 no lado financeiro **cobrado** — o
mesmo defeito do LEITOR I-BUTTON corrigido em 24/09, de volta e maior.

**Como ficou:** o item recebe `sem_flag_retirada = True` e continua na **OS
operacional**, com `comodato = False`, `cobrar = False` e **o valor patrimonial
preservado** — o técnico tem de saber o que está retirando. `itens_de_cobranca`
ignora esses itens, como já ignorava os de comodato.

⚠️ **Vale só na rescisão.** Os outros dois perfis de `PERFIS_RETIRADA`
(transferência antigo titular e termo novo) já saíam sem comodato por caminho
próprio, e a `financeira_embutida` da substituição não passa por este corte.
🔴 **A Substituição Retirada fica fora até ele dizer** — perguntado, ele tratou
só da rescisão.

**Provas (13/11):** `tests/teste_aquisicao_retirada.py` trocou de sinal (o
antigo `teste_comodato_intocado` virou `teste_rescisao_sem_comodato`) e agora
exige quatro coisas: sem comodato, sem cobrar, valor de pé, e o item **na
operacional e não na financeira**. 20 verificações OK. Junto:
`teste_operacoes_f4` (116), `teste_perfis` (29), `teste_regressao_extracao`
(57), `teste_manutencao` (68) e `teste_upgrade_8820` (68), todos sem falha.

---

## 🆕 17/11 — NENHUMA OS DE RETIRADA SAI COM COMODATO (uma regra, dois caminhos)

🔵 Dele, 17/11: *"nenhuma OS de retirada pode ter item de comodato flegado"* —
e, delimitado por ele no mesmo dia, em três frases: *"somente na de retirada.
Demais tipos não pode mexer"*, *"Sub retirada não é só retirada"*, *"somente
rescisão"*. Sobre o desenho: *"1 regra só para as duas, evitar lixo"*. Sobre o
passado: *"não devemos corrigir, apenas evitar que nasçam novamente"*.

**Por que ainda havia o que fazer depois de 13/11.** A regra de 13/11 (seção
acima) entrou no `resolver_vinculos`, que trata o item do **termo**. Mas o
rastreador que vai para a OS não é o item do termo: `substituir_rastreador`
troca ele pelo **equipamento que a WESO diz estar na placa**, e esse vem de
`material_do_equipamento`, com `comodato = not sem_flags` — ou seja, `True` na
rescisão. Medido em 17/11, com o de-para resolvido: a OS de rescisão saía com
`RASTREADOR ST310U, comodato=True`. A suíte não via porque
`teste_rescisao_sem_comodato` parava no `resolver_vinculos` e nunca passava pelo
equipamento.

🚨 **E A GERAÇÃO NASCEU DUAS VEZES.** A aba Operações
(`routers/operacoes_router.py`) e a tela **Gerar OS** (`routers/os_router.py`,
`POST /painel/api/gerar-os`, montada no `main.py`) têm **cada uma a sua cópia**
de `resolver_vinculos`, `material_do_equipamento` e `substituir_rastreador`, e
configs separados (`operacoes_config` e `templates_config`), os dois com um
perfil `rescisao` de `tipo_id: 57`. A marca `sem_flag_retirada` existia em **um
arquivo só**, o `operacoes_os.py`: na tela velha **nem o item do contrato**
recebeu a regra de 13/11 — o `_resolver_vinculos` dela não recebe o perfil,
então não tinha como aplicá-la. Medido: naquele caminho a rescisão saía com
**três** itens flegados (CHIP DE DADOS, BLOQUEIO VEICULAR e o equipamento).

**A regra, e ela é uma só:** `painel/operacoes_retirada.py`, com
`TIPO_OS_RETIRADA = 57` e `aplicar(operacoes)`. Mora **fora dos dois caminhos**
de propósito — copiá-la pela terceira vez seria repetir o erro que a escondeu.

🚨 **A CHAVE É O TIPO DA OS, NÃO O PERFIL.** Os dois caminhos têm perfis de
nomes próprios, mas a OS de retirada é o **tipo 57** nos dois, e os dois montam
o mesmo dicionário `{"tipo_id": ..., "materiais": [...]}`. O tipo é a única
pergunta que as duas sabem responder igual — e é a pergunta que a decisão dele
faz. ⚠️ Na tela velha o operador pode trocar o Tipo pelo **nome**, então a
regra é chamada **depois do cabeçalho**, quando o `tipo_id` já é o definitivo.

| Onde | Linha | Por que ali |
|---|---|---|
| `operacoes_router._montar_tudo` | no `return` | é a montagem que *"a prévia e a gravação"* dividem, logo após `_aplicar_cabecalho` |
| `os_router`, no `gerar-os` | após o laço que fecha `tipo_id` | antes da prévia, porque esta tela promete que *"o dry-run mostra o mesmo"* que o real |

🚨 **VALE NA MONTAGEM, E ISSO É OBRIGATÓRIO.** A prévia mostra o selo
`comodato` por material (`frontend/operacoes.html`). Regra aplicada só na
gravação faria a tela afirmar um flag que o Harmonit não recebeu — tela que
mente é defeito.

⚠️ **O QUE A REGRA PODE FAZER, E SÓ:** apagar a flag de comodato de material de
OS tipo 57. Não lê valor, não toca `cobrar`, não remove nem reordena item, não
cria nem apaga OS. **A financeira da rescisão é tipo 2** (`TIPO_CONTRATO_ID`)
nos dois caminhos, e por isso nunca passa por aqui — o corte
operacional × financeira (`separar_itens`) já aconteceu antes do `montar`, então
desmarcar o equipamento não reencaminha item nenhum (ao contrário de 13/11,
onde a ordem era a inversa).

**Fica de fora, por decisão dele:**
1. **Substituição Retirada (tipo 73)** — *"Sub retirada não é só retirada"*: ali
   o equipamento sai de um veículo e entra em outro, não é distrato.
2. **Todos os outros tipos** — contrato (76), upgrade (77), manutenção (1783),
   financeira (2) e a transferência para novo contrato.
3. **As OS já geradas** — *"não devemos corrigir"*. O que já saiu flegado fica.

⚠️ **A WESO NÃO MEXE NO FLAG, e isto foi varrido em 17/11:**
`services/conferencia_oficina.py` não tem nenhum `post` (é leitura pura); a
ponte do MoviZap grava a OS inteira mas mantém `materiais` **fora do corpo da
escrita** (`_LISTAS_DA_OS`), com conferência que grita se uma lista encurtar; o
`_escrever_serie_na_os` da rotina regrava o que acabou de ler; e o único
`comodato: True` da rotina (`_anexar_equipamento`) só roda no caso
`recipiente`, que é instalação com placa de teste e nunca uma rescisão.

**Provas (17/11):** `tests/teste_retirada_sem_comodato.py`, **39 verificações
OK**, e ele prende sete coisas: a trava do tipo nos dois configs (incluindo que
nenhum `tipo_id_retirada` é 57, o que mantém o 73 fora); a montagem de produção
do caminho novo com o **termo 8893 real**; o defeito guardado (sem a regra a
montagem *ainda* flega — teste que não reprova no código de antes não prova
nada); o caminho velho, com o item do contrato; o que a regra não faz; os cinco
tipos que saem idênticos; e a **ordem da chamada no próprio fonte**, mais a
ausência do 57 escrito nos routers — a trava que impede o gêmeo de nascer de
novo. ⚠️ A primeira versão dessa trava olhava também `"comodato": False` e
reprovava: o `os_router` tem **4 ocorrências legítimas e antigas** dele (o
`_material_fixo` e os ramos de transferência, que limpam a flag por caminho
próprio desde 29/07). Era a trava errada, não o código.

**Regressão, tudo sem falha:** `teste_aquisicao_retirada` (20),
`teste_operacoes_f4` (116), `teste_perfis` (29), `teste_regressao_extracao`
(57), `teste_manutencao` (68), `teste_upgrade_8820` (68),
`teste_central_nas_duas` (65). Mais a cadeia de import do `main` (36 rotas) —
`py_compile` não pega import faltando.

✅ **NO AR em 17/11, 09:33**, por autorização dele (*"suba só a da rescisão"*).
O reinício é `systemctl --user restart fpsl-weso` — **unidade de USUÁRIO, não
precisa de `vps-root`**. PID 2285099 → 3852223, arranque limpo no journal e
`/painel/` respondendo.

⚠️ **O `uvicorn` roda sem `--reload`:** código no disco não vale nada até o
reinício, e foi por isso que a correção ficou provada mas inerte entre 09:27 e
09:33.

🔵 **Como conferir em produção:** a regra registra
`retirada: OS tipo 57 saiu SEM comodato em <itens>` no journal
(`journalctl --user -u fpsl-weso`) a cada rescisão gerada — é a prova de que ela
pegou, sem precisar abrir a OS no Harmonit.

⚠️ **A financeira nunca flegou, e isto foi MEDIDO em 17/11** (zero itens nos
dois caminhos): `itens_de_cobranca` descarta todo item com `comodato` ou
`sem_flag_retirada`, e o ENTREGA OS nasce sem flag. 🚨 Mas **tipo 2 não quer
dizer "financeira"**: `TIPO_CONTRATO_ID` é o tipo padrão de quase toda OS do
painel, e a OS **operacional** do novo titular também é tipo 2 -- e essa carrega
comodato de propósito (regra 10, a DANFE de quem assume). Regra que precise
falar de OS financeira usa `eh_financeira`, nunca o tipo. Perguntado se queria
trava para isso, ele disse que não precisa.

**Status:** ✅ No ar e testado — 2026-11-17.


## 09/12/2026 — nenhuma FIN nasce sem OP; toda OP nasce em 16487

**O defeito (termo 8973, 08/12, Claudia):** a OP de comodato das 5 placas falhou
no Harmonit com *"Produto é obrigatório"* e a FIN 17215 nasceu sozinha, com card
no Financeiro e nada na Operação. Causa: `operacoes.html` mandava
`produto_servico_id: 0` quando a busca livre ficava vazia; `MontarInput` aceitava
`int` 0; e `_gravar_as_os` cria a FIN mesmo com todas as OP falhas. Mesmo erro
em 08/09 e 07/10 (sem FIN). Medido: 43 lotes desde 10/11, único descasamento.

**🔵 Decisões dele (09/12), e o que entrou no ar (10:53–11:24):**

| | o quê | onde |
|---|---|---|
| 1 | Serviço do cabeçalho AMARRADO por perfil (`SERVICOS_DO_PERFIL`, o 1º é o padrão; lista medida no histórico). Venda e `manutencao_upgrade` sem lista = só "nunca 0" | `operacoes_config.py` |
| 2 | Recusa (422) ANTES de criar qualquer OS: serviço 0 ou fora da lista do perfil. A prévia mostra o mesmo recado e não deixa gerar | `operacoes_router.gerar_os` / `previa_os` |
| 3 | Toda OP (termo e Venda) nasce em **16487** "Pendente de ação da Movisat" (`SITUACAO_NOVA_ID`, nas DUAS gerações: `operacoes_config` e `templates_config`) | — |
| 4 | Novo titular: checklist em branco | perfil `transferencia_novo_titular` |
| 5 | P4: a Solução Técnica sem os passos `CHECKLIST_*` (o checklist vive no card) | as 2 chamadas de `formatar_solucao_tecnica` |
| 6 | P6: contador N/50 no campo do veículo; acima de 50 a tela não envia e `/placas/uma` recusa antes da WESO | `operacoes.html`, `LIMITE_DESCRICAO_VEICULO` |
| 7 | "Gerar só as OS operacionais" (`so_operacionais`) — só vale para termo JÁ gerado (senão 422: seria OP sem FIN) | o retroativo do 8973 |
| 8 | Substituição mantém **6967** (decisão dele, embora o catálogo o mostre "Inativo" e o 54845 "Ativo") | Reavaliar se o Harmonit recusar |

**Retroativo do 8973 (gesto da operadora):** subir o termo 8973 de novo, perfil
novo titular → a prévia mostra "já gerou 1 OS (17215)" → marcar "Sei que já
existe" **e** "Gerar só as OS operacionais" → gerar. O PDF não fica guardado no
FPSL; por isso não dá para remontar a OP sem o termo.

**P3 (previsão da rescisão = geração + dias concedidos − 1): ENTROU em 09/12 (tarde).**
O campo de gravação é `dataPrevisaoEntrega` (ISO), o mesmo que a ponte já grava
ao criar OS de chamado (`routers/os_ponte.py`); a leitura devolve `dataPrevisao`.

| o quê | como |
|---|---|
| dias concedidos | o ÚLTIMO número da linha de aviso: `(90) 30 DIAS…` = **30** (o modelo traz 90, a cláusula concedeu 30 — caso 8848); `90 DIAS…` = 90 (`operacoes_os.dias_concedidos_do_aviso`) |
| a data | data da geração (America/Sao_Paulo) + dias − 1, às 08:00 (`previsao_da_rescisao`): gerada em 09/12 com 30 dias → `2027-01-07T08:00:00` |
| quem leva | só a OP do tipo da rescisão (57) quando o termo traz aviso; a financeira NÃO; sem aviso no termo nada muda (o Harmonit põe a data de criação, como sempre) |
| onde | `_montar_tudo` (prévia e gravação dividem: a prévia mostra a data) → `_criar_uma_os` manda `dataPrevisaoEntrega` só quando há `data_previsao` |
| prova | `tests/teste_previsao_rescisao_0912.py` (6; 5 falhavam antes) · pytest do FPSL 542/542 · `teste_operacoes_f1` 62 · `teste_duplicidade_os` 39 · `teste_retirada_sem_comodato` 50 · `teste_aviso_previo` 43 · `teste_servico_amarrado_0912` 21 |

⚠️ **A conferência por releitura NÃO existe neste fluxo:** a geração não relê a OS
depois de criar (só a trava de duplicidade lê, e é antes). Não criei chamada extra
ao Harmonit. A prova no ERP fica para a **1ª rescisão real com aviso**: abrir a OS
e ver a previsão.

**Travas:** `tests/teste_servico_amarrado_0912.py` (21, escrito antes do
conserto). Ajustadas por fixture irreal: `teste_duplicidade_os` (aditivo com
6966 → o serviço do perfil) e `teste_transf_termo_novo` (contava 12 perfis fixo;
vermelho desde que Venda/ressarcimentos entraram — script fora do pytest).
Suíte 473/473, scripts da Operação verdes, varredura de sombra 0.


---

## 🆕 09/12/2026 — E1: retirada finalizada devolve o rastreador ao estoque na WESO

🔵 Dele: *"O card estiver na etapa de 'Atendimento Finalizado' - então a oficina
feita de retirada desativa a placa e libera o ID na weso"*.

**O que "desativar a placa" quer dizer aqui é a regra 14 dele (19/08):** inativar =
devolver o equipamento ao estoque. O rastreador vai para `Estoque` e o veículo fica
com `rastreador_id` nulo — não transmite, não aparece, não some. **Não** se escreve
`status_veiculo` e **não** se usa `/Veiculos/Excluir`. O Harmonit não é tocado.

| | |
|---|---|
| gatilho | OS em **15694 "Atendimento finalizado"** com oficina de **desinstalação** (`status == 2`) no `os_historico` |
| caminho | laço de 15 min (`painel/retirada_weso.py`, `loop_retirada`) lendo o cache — pega o card movido no painel e a OS mudada direto no Harmonit; a rota da ponte não foi tocada |
| ação | por placa da oficina de desinstalação: lê a placa ao vivo na WESO; sem rastreador → `sem_rastreador`; já em Estoque → `ja_em_estoque`; senão `/Rastreadores/Atualizar` para `Estoque` **confirmando relendo** → `liberado` ou `erro` |
| linha de base | na 1ª passada, toda OS que JÁ estava finalizada com desinstalação é só anotada (`retirada_weso_base`) e nunca tocada — 15 OS em 09/12 |
| registro | `retirada_weso_registro` (OS, placa, rastreador, ação, detalhe, quem, quando) |
| erro da WESO | não trava card nem OS; volta na passada seguinte, até 5 tentativas |
| leitura | `GET /painel/api/retirada-weso` (interruptor + registro), aba `operacoes` |
| interruptor | **`retirada_weso_ativa`, nasce DESLIGADO** — desligado, só registra `simulada` ("seria devolvido ao estoque") e não chama a WESO |
| ligar | `PUT /painel/api/retirada-weso/interruptor {"ativa": true}` (aba `config`); as simuladas são feitas na passada seguinte |
| rodar já | `POST /painel/api/retirada-weso/rodar-agora` (aba `operacoes`) |

⚠️ **Convive com a rotina de 6 h da Operação** (`operacoes_rotina._caso_devolver`), que
devolve ao estoque as rescisões/ressarcimentos GERADOS pela aba. As duas conferem o
estado relendo antes de escrever: quem chegar depois encontra `Estoque` e não escreve.
A E1 cobre também OS de retirada que não nasceram na aba.

Teste: `tests/teste_retirada_weso_0912.py` (9; duplo na borda da WESO).

## Aviso prévio PAGO × CUMPRIDO na rescisão (16/12/2026)

🔵 Dele, 16/12, a partir do termo 8985 (a Karla viu a OS 17241 com retirada prevista para 15/03/2027 num termo de retirada imediata): *"proponha regra de distinção"* → *"ajuste então"*.

- **Causa:** a regra de 09/12 (P3) empurrava a previsão sempre que o termo trazia a linha "N DIAS DE AVISO PRÉVIO DE CANCELAMENTO". A linha está na tabela nos DOIS casos; quem distingue é a OPÇÃO escrita acima da tabela. Medido nas 22 rescisões 8917–8985: 20 "retirada imediata" (aviso pago), 1 "cumprindo o aviso prévio" (8976), 1 sem aviso.
- **Regra:** `operacoes_os.modo_do_aviso` lê a opção (`imediata` | `cumprindo` | None) do `texto_bruto` no `/extrair`. Só `cumprindo` empurra a previsão (geração + dias − 1, a regra de 09/12). `imediata` nasce com a data de criação. Sem modo (frase não reconhecida, ou as duas no texto), a prévia mostra os dois botões e bloqueia; o `/os/gerar` recusa com 422.
- **Texto na OS:** "Aviso prévio: 90 dias, pago (retirada imediata)" ou "Aviso prévio: 90 dias, cumprindo (retirada a partir de dd/mm/aaaa)". Fora da rescisão o texto de sempre não muda.
- **A tela** (`frontend/operacoes.html`, `blocoDoAviso`): mostra o modo lido do termo e deixa trocar; a escolha vai no corpo como `aviso_modo`.
- **Teste:** `tests/teste_aviso_pago_ou_cumprido_1612.py` (16, reprovam no código anterior), com as frases dos termos reais.
- **Corrigido à mão no Harmonit, com releitura:** OS 17241 — previsão 15/03/2027 → 16/12/2026 11:15:58 e a linha da solução técnica. A 17226 (termo 8976, cumprindo) estava certa e não foi tocada. Das 59 OS de rescisão geradas pela aba desde 30/09, só essas duas tinham previsão empurrada.
- **Não visto:** a prévia nova não foi aberta no navegador com um termo de verdade (a próxima rescisão é a prova). `teste_operacoes_f4` (1) e `teste_operacoes_f6` (2) têm falhas que não tocam esta mudança (situação em que o ressarcimento nasce, títulos de tela, `escapeHtml` no histórico); não foram conferidas no código anterior.
