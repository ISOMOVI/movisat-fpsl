# 36 — Estoque (09/12/2026)

O grupo **Estoque** mora no FPSL (dado e regra) e é visto no **MoviZap**
(telas `EST_1.1` a `EST_1.5`), pela passagem `/api/fpsl/estoque/...`, como os
grupos Financeiro, Contratual e Cadastro migrados no mesmo dia.

## Decisões dele (09/12, literais)

| assunto | decisão |
|---|---|
| saldo inicial | *"tenho planilhas que serão importadas futuramente, pode nascer zerados"* |
| compras | *"ambos [FPSL e Harmonit], mas nasce desligada o do harmonit, mas deixe pronto"* |
| correções (produto sem grupo, chip sem plano / ICCID "DUPLIC" / sem ICCID) | *"nasce zerado, depois conciliamos com os tipos das planilhas"* |
| "Rotativo" e "Reutilizáveis" | **estados** do aparelho, não lugares |
| as 5 telas | *"o cabeçalho também deve ser o mesmo padrão dos demais e itens por grid ... lógica de ficha de itens também permanece -- cards no topo com resumo não devem permanecer em nenhuma aba"* |

## O que o Harmonit dá (medido 09/12, só leitura)

- `EstoqueLocal/ObterEstoqueLocais`: 7 locais (Novos 1068, Rotativo 1069,
  Reutilizaveis 107, Equipamentos danificados 489, Estoque sem contabilidade
  72; Parceiro 73 e um cliente 201 inativos).
- `Produto/ObterProdutos`: 117 produtos com `grupoN1Id/N2Id/N3Id` e `grupo`
  (nome do nível mais fundo), tipo, situação, unidade, centro. **Sem saldo.**
- `Rastreador/ObterRastreadores` (POST `{}`): 4.109, com modelo, série, chip,
  placa e `instalado` (2.321 instalados, 1.788 fora de veículo).
- `SIMCard/ObterSIMCards` (POST `{}`): 5.876 (ICCID, linha, `operadoraId`).
- 🚨 **Nenhuma consulta conhecida devolve saldo por local.** O saldo é nosso.

## Código

- Regras e tabelas: `fpsl_weso/painel/estoque.py` (as tabelas nascem no
  primeiro uso, `criar()` idempotente; nada muda nas tabelas existentes).
- Rotas: `fpsl_weso/painel/routers/estoque_router.py`, registrado no `main.py`.
- Laço: `estoque.loop_espelho`, no `lifespan` do `main.py`; rotina
  `estoque_espelho` em `rotinas.LACOS` (1×/dia).
- Teste: `tests/teste_estoque_0912.py` (banco temporário, ponte, Harmonit
  como duplo na borda).

## Tabelas

| tabela | o que guarda |
|---|---|
| `estoque_config` | os interruptores e o carimbo do espelho |
| `estoque_local`, `estoque_produto`, `estoque_rastreador`, `estoque_chip` | o ESPELHO do Harmonit (substituído a cada passada) |
| `estoque_saldo` | o saldo por (item, local, **estado**). **Nasce vazio = zero** |
| `estoque_movimento` | o histórico, **imutável**: todo saldo muda por uma linha daqui (origem `compra` ou `inventario`) |
| `estoque_compra` | compras: fornecedor, item, quantidade, valor **em centavos inteiros**, estado/local de destino, nota, recebimento, séries, envio ao Harmonit, anulação |
| `estoque_inventario` | o cabeçalho de cada contagem física (estado, local, motivo, quem) |

Item = `produto` (id do Harmonit) ou `modelo` (modelo de rastreador).
Estados: `novo`, `rotativo`, `reutilizavel`, `danificado` (os quatro locais do
Harmonit que são estado, em `LOCAL_ESTADO`).

## Interruptores (estado inicial)

| chave | nasce | o que faz |
|---|---|---|
| `espelho_ativo` | **desligado** | o laço diário lê o Harmonit (4-6 chamadas, só leitura). "Atualizar agora" funciona com ele desligado |
| `harmonit_compras_ativo` | **desligado** | ao receber uma compra, cadastra as séries no Harmonit (`/Rastreador/Incluir`, `/SIMCard/CadastrarOuAtualizar`). Desligado, **nada** vai ao Harmonit (provado no teste) |

## Rotas (`/painel/api/estoque`, `requer_aba("estoque")`)

`GET /resumo` · `GET /arvore` · `GET /base?tipo=rastreador|chip&busca=&situacao=` ·
`GET /opcoes` · `GET /saldos?estado=&local_id=` · `GET /movimentos?item_ref=` ·
`GET /relatorios` · `GET|PUT /interruptores` · `POST /espelho/rodar` ·
`GET|POST /compras` · `POST /compras/{id}/receber` · `POST /compras/{id}/anular` ·
`GET|POST /inventarios`.

🚨 `estoque` **não está** no registro de telas do FPSL (as telas são só no
MoviZap, e o FPSL não ganhou página HTML). Por isso a permissão não é
concedível aqui: passam o owner do FPSL e a ponte do MoviZap, que confere a tela
`EST_1.x` de lá. Na matriz `tests/teste_roteadores_painel.py`, as leituras
`/resumo` e `/compras` (só passam depois do restart do `fpsl-weso`).

## Regras

- Compra: quantidade inteira > 0; valor convertido no servidor
  (`cobranca_gastos.centavos_de`); recebida não recebe de novo (409) nem se
  anula (409 -- ajuste pelo Inventário); anulação pede motivo.
- Inventário: o contado é o saldo novo do item naquele estado/local; motivo
  obrigatório; o ajuste (contado − saldo anterior) vira movimento.

## O que falta

1. **Importar as planilhas de saldo** quando ele as mandar (viram um
   Inventário inicial por estado, com motivo "planilha de <data>").
2. Conciliar os tipos das planilhas com os grupos do Harmonit (decisão dele:
   depois).
3. Ligar o espelho diário e, quando ele decidir, o envio das compras ao Harmonit.

---

## 🚨 15/12/2026 — o Inventário e Compras SAÍRAM daqui (ler antes de usar este documento)

🔵 Dele, 15/12: *"o catálogo deve ser movido para esse grupo do estoque ... cadastre os itens no inventário e use o mesmo
código"* · *"toda base de estoque sai daqui"* (do Inventário do MoviZap).

- **`EST_1.3` Inventário** e **`EST_1.2` Compras** não leem mais este estoque: moram no MoviZap (Postgres), migrações 150 e
  151 de lá. O item do estoque é o produto do catálogo (mesmo código); o saldo, os movimentos, a contagem e a compra estão em
  `estoque_item*`, `estoque_contagem` e `estoque_compra` do MoviZap. Doc dono: `movizap_painel/docs/03_Registro_Telas.md`
  (fim) e `02_Modelo_Dados.md`.
- As tabelas `estoque_*` DESTE banco (SQLite) continuam vazias e as rotas `/painel/api/estoque/...` continuam no ar, só
  usadas por `EST_1.1` Resumo, `EST_1.4` Base tecnológica e `EST_1.5` Relatórios — que ele mandou trazer para a base nova
  (15/12: *"sim"*). Quando as três migrarem, este módulo fica sem uso e a decisão de desligá-lo é dele.
- O que continua valendo daqui: a medição do que o Harmonit dá (locais, produtos, rastreadores, chips; **não há saldo por
  local**) e a regra de que "Rotativo" e "Reutilizáveis" são ESTADOS do aparelho.
- A seção "O que falta" acima está superada: a carga inicial foi feita no MoviZap com saldo 1 provisório por item (dele:
  *"todos eles podem nascer com a quantidade 1 para termos validação na tela"*); as planilhas de saldo entram por lá.
