# FPSL — Cadastros, Contratos e Financeiro

✅ **ENTREGUE EM 08/12/2026.** Os passos 1 a 9 do plano dele (padrão de tela
nos três grupos, Interno com log, Contratos inteiro, Contas a Receber por
cliente, "Recebido" no fechamento e em aberto na Cobrança, telefone no espelho)
estão no ar e documentados em `docs/fpsl/31`, `32` e `35` do FPSL. O mockup foi
apagado. As dúvidas foram respondidas e aplicadas.

➡️ **O que falta: `C:\Users\Lenovo\Proximos_Passos.md`** (arquivo único desde
10/12). A mescla do Cadastro foi feita em 09/12 (`docs/19_Mescla_Cadastro.md`).

Abaixo, só as **regras que seguem valendo** para qualquer mudança futura.

---

## 5. O que continua valendo dos planos anteriores

**As decisões dele de 30/11 e 02/12 que o plano novo não toca:**

| # | decisão |
|---|---|
| D6 · D25 · D26 · D27 | **A planilha é a lei**: o contrato nasce dela, importada **uma vez** para tabela própria (`carteira_*`); a ficha recebe as alterações |
| D29 | **O contrato guarda o valor vigente** e a competência se gera dele (o motor já lê a carteira) |
| D30 | **Nada se cobra por inferência** — só o que está na planilha |
| D23 | **O FPSL não gera título nem boleto**: fechar é assinatura de conferência, e quem cobra é o Harmonit |
| D16 | **A rotina de inadimplência da Cobrança fica DESLIGADA** |
| D10 · D13 | Vencimento por cliente vindo da planilha · primeiro fechamento **12/2026**, competência futura recusada |
| D11 | O adicional ocultado entra como **proposta** que ele confirma, nunca automático |
| D15 · D19 · D28 | Tela nova nasce **só owner** · "Financeiro" é aba de **leitura** · tela nova **é dona dos seus dados** |
| D31 | **O fechamento é dele, na tela** — a entrega é código |
| 03/12 · E1–E4 | Escrita no Harmonit se prova pelo **total da base antes e depois** · a ponte com o MoviZap é **leitura** · permissão é **módulo** (`financeiro` cobre tudo) · pro rata é **opção**, o padrão é mês cheio |

**Pendências antigas que o plano novo precisa reabrir ou matar** (estão nas
dúvidas): as **11 e 13** (o cartão "rateio não fecha" e a divergência de dia —
eram cartões de tela) · **5, 6, 14** (o adicional ocultado) · **17, 18** (a aba
Cobrança e os seus textos) · **22** (as "NÃO GEROU") · **E5–E12** (escopo das
fases de Conciliação, Gastos, Regras de Cobrança, Técnicos, Parceiros, Interno,
ponte nova, resumo do CAR) · ligar a escrita no Harmonit · ligar o pro rata ·
religar o `faturado_sync_ativa` (hoje `false`, pré-requisito da Conciliação) ·
o aviso prévio (a coluna grava e só a pré-fatura lê; os eventos seguem em 90
fixo).

---
