# Propostas de 10/12 — cliente do Financeiro, geração, catálogo e histórico de operação

Mockups (5 telas, dados reais, só leitura): https://claude.ai/artifact/2dS6R9FcvY3QgcySRwwuPr
1 · Cliente — competência e placas (MOTO HELP) · 2 · Cliente — termos, com voltar (Eletrodata) · 3 · Gerar competência com o cliente aberto (MOTO HELP) · 4 · Catálogo · 5 · Histórico de operação com o termo na linha.
`[N]` e `[VALOR]` nos mockups = número que hoje não existe em tabela nenhuma (não inventei).

## O que a medição achou (10/12, só leitura)
1. `contrato_item` (6.463 linhas): `recursos`, `valor_mensal`, `inicio` e `fim` vazios em TODAS. Não existe inventário com preço; o preço só está na planilha (`carteira_placa.valor_vigente`) e nos eventos (`carteira_ficha`: ENTRA, SAI, RESERVA por competência). O "item" da planilha é só o número da linha.
2. Eletrodata (2 CNPJ): toda placa está em 2 termos, o par MOVISAT/INSTITUTO de mesmo número (41 de 41 e 21 de 21). Sem tratar isso o saldo dobra — é o "700 + 699". E 0 linhas na planilha: por isso "35 sem preço".
3. MOTO HELP: contrato com 54 placas ativas e 14 rescindidas (termo 8711; rescisões 8720, 8810, 8811); planilha com 83 linhas (65 cobráveis a R$ 79,90 / 84,90 em carnê de 8 parcelas, 18 encerradas, 5 sem placa); 10 placas só no contrato e 19 só na planilha; em 11/2026 entraram 2 e saíram 7. O Harmonit fatura "contrato 8711" mensal e a OS 17011 (R$ 120,00).
4. Histórico de operação (`operacoes_lote`, 229): 166 com termo; os passos já guardam a placa por sistema; nenhum guarda valor nem adicional.

## Proposta 1 — Cliente do Financeiro (telas 1 e 2)
1. Competência: o resumo numa linha (saldo líquido pelos termos, entraram, saíram, com "cobrar", valor mensal) e, embaixo, o grid das placas (termo, situação, entrou, saiu, cobrar, flag com quem e quando, valor), com "ocultar inativos", paginação 10/25/50/100/todos nascendo em 10. A divergência vira etiqueta na própria linha ("na planilha, fora do contrato", "linha sem placa").
2. Saldo líquido = placas distintas que entraram pelos termos menos as que saíram pelos termos seguintes, contando o par MOVISAT/INSTITUTO uma vez.
3. Flag "cobrar" por placa, com histórico (ligou/desligou, quem, quando), gravada como evento na `carteira_ficha`.
4. Termos: "Voltar" em toda abertura; o detalhe abre na própria página, com "Voltar aos termos"; a divergência dita na linha; o detalhe mostra placas que entraram, que saíram, saldo e valor.
5. Inventário do cliente = item do catálogo × quantidade × valor × recorrência (depende da proposta 3).
Esforço: grid, resumo e voltar 1–2 dias; flag com histórico 1 dia; inventário depois do catálogo.

## Proposta 2 — Gerar com o cliente aberto (tela 3)
Aba própria do MoviZap. Dois lados: mensalidade por placa e serviços das OS finalizadas, cada um com seleção unitária e "todas", rolando sozinho; "faturar junto" (1 documento) ou "separado"; novo lançamento na hora (item do catálogo, placa opcional, quantidade, valor, recorrência); barra FIXA embaixo com "selecionar tudo", total, "salvar seleção" e "fechar competência". Esforço: 2–3 dias.

## Proposta 3 — Catálogo de produtos e serviços (tela 4)
1. Modelo: `catalogo_item` (código, nome, tipo produto/serviço/adicional, cobrança mensal/única/por unidade, unidade, preço padrão em centavos, id do produto no Harmonit, ativo, quem/quando). Exceção de preço por cliente ou termo fica para a fase 2.
2. Sementes medidas: `painel_modelos_produto` (24 modelos com o produto do Harmonit e o valor patrimonial, ex. XT40 338502, R$ 1.100), `servico_tecnico` (15), `orcamento_item` (preços praticados: instalação simples R$ 100, com bloqueio R$ 130, KM R$ 1/km), `tipos_os` (28), planilha (mensalidade R$ 79,90 / 84,90). `contrato_item.recursos` está vazio: nada a semear dali.
3. Ligação: a linha do contrato aponta para o item do catálogo (a mensalidade) e o adicional de cada termo vira linha própria; orçamento e serviço do técnico passam a ler o catálogo depois.
4. Fases: F1 catálogo, tela e semente (1–2 dias) · F2 ligar o inventário do contrato (2–3 dias, cuidado com os dados) · F3 as outras listas leem do catálogo (aos poucos).

## Proposta 4 — O termo na mesma linha do histórico de operação (tela 5)
Cada operação passa a gravar na própria linha: placas que entram, placas que saem (já deriváveis dos passos), valor por placa, adicionais (itens do catálogo) e data de assinatura — preenchidos na hora da operação, porque o formulário do FPSL já sabe a placa e o termo. E a mesma operação grava ENTRA/SAI na `carteira_ficha`: isso fecha o buraco "os termos novos não entram no contrato desde 08/10". O passado sai das OS e do histórico delas (a descrição traz o termo detalhado).

## Dúvidas (numeradas, por tipo)
**A. Informação que só você tem**
1. Quais adicionais existem por termo (4G, bloqueio, câmera…) e com que valores? Nenhuma tabela guarda isso hoje.
2. O par MOVISAT/INSTITUTO de mesmo número de termo é sempre o mesmo contrato (a placa conta uma vez)?

**D. Decisão**
3. O catálogo mora no MoviZap (o sistema que fica) e o FPSL lê de lá?
4. A flag "cobrar" vale por placa até ser mudada, ou por placa e por competência?
5. "Faturar junto" = 1 documento por cliente com as duas partes, e "separado" = 2 documentos (mensalidade e serviços)?
6. Os 5 mockups estão aprovados para construir, ou o que muda?
