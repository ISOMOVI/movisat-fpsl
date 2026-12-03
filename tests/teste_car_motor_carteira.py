"""O degrau da CARTEIRA na precedência do valor (D29, 02/12).

Fixtures à mão, nenhum banco: é o que o motor ser puro compra -- e este teste
não pode ser o primeiro a quebrar isso.

🚨 OS CASOS QUE ESTE TESTE EXISTE PARA FECHAR:
1. **A carteira ganha do `car_evento`.** Pela D29 o valor vigente mora no
   contrato, e é dele que o fechamento puxa. Se o `PRECO` ganhasse, a carga da
   planilha seria decorativa.
2. **A exceção do mês ganha da carteira.** Negociação lançada por gente para
   aquele mês continua sendo a palavra final -- é a regra de 28/10, e a D29 não
   a revogou.
3. 🚨 **`'0,00'` da carteira é VALOR, não ausência.** `if valor_carteira:`
   trataria zero como "não sabemos" e cairia para o degrau de baixo, cobrando
   de quem foi isentado. É "nulo nunca é zero" pelo avesso.
4. **O valor atravessa inteiro.** `'81,9055'` sai `'81,9055'`: arredondar aqui
   derrubaria 774 conciliações que hoje fecham exatas contra o hControl
   (pendência 12, medida em 02/12).
5. **Sem carteira, nada muda.** Os quatro caminhos antigos continuam idênticos
   -- o degrau novo é acréscimo, não reforma.
6. **O motor continua sem I/O.**

🚨 ESTE TESTE FALHA ANTES DO CONSERTO, e é essa a sua razão de existir
(`M17` linha 1): contra o `car_motor` de 30/11 o parâmetro `valor_carteira` não
existe e a chamada morre em `TypeError`.

Roda na VPS:  venv/bin/python tests/teste_car_motor_carteira.py
Roda local:   python -I teste_car_motor_carteira.py <caminho/para/car_motor.py>
"""
import importlib.util
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent

if len(sys.argv) > 1:                       # modo local: carrega por caminho
    _spec = importlib.util.spec_from_file_location("car_motor", sys.argv[1])
    m = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(m)
else:                                       # modo VPS: como os outros testes
    sys.path.insert(0, str(RAIZ))
    from fpsl_weso.painel import car_motor as m                  # noqa: E402

COMP = "2026-12"
PLACA = "SPD5H90"

# Um `PRECO` vivo do contrato inteiro, para a carteira ter de ganhar de algo.
PRECO_EVENTO = [{"id": 1, "acao": m.PRECO, "valor_mensal": "70,00",
                 "competencia": "2026-01", "placa_chave": None,
                 "fonte": "termo", "motivo": None}]
EXCECAO_EVENTO = [{"id": 2, "acao": m.EXCECAO, "valor_mensal": "10,00",
                   "competencia": COMP, "placa_chave": None,
                   "fonte": "operador", "motivo": "cortesia de dezembro"}]

falhas = []


def conferir(nome, cond, detalhe=""):
    print(("  OK  " if cond else " FALHA ") + nome + ((" -- " + detalhe) if detalhe else ""))
    if not cond:
        falhas.append(nome)


# ── 1. a carteira ganha do car_evento
r = m.valor_da_placa(PRECO_EVENTO, COMP, PLACA, valor_carteira="81,9055")
conferir("1. a carteira ganha do PRECO do car_evento",
         r["valor"] == "81,9055" and r["fonte"] == "carteira", repr(r))

# ── 2. a exceção do mês ganha da carteira
r = m.valor_da_placa(EXCECAO_EVENTO, COMP, PLACA, valor_carteira="81,9055")
conferir("2. a excecao do mes ganha da carteira",
         r["valor"] == "10,00" and r["fonte"] == "excecao", repr(r))

# ── 3. '0,00' da carteira é valor, não ausência
r = m.valor_da_placa(PRECO_EVENTO, COMP, PLACA, valor_carteira="0,00")
conferir("3. '0,00' da carteira e VALOR, nao ausencia",
         r["valor"] == "0,00" and r["fonte"] == "carteira", repr(r))

# ── 4. o valor atravessa inteiro, com os 4 decimais
r = m.valor_da_placa([], COMP, PLACA, valor_carteira="1.234,5678")
conferir("4. o valor atravessa inteiro (4 decimais)",
         r["valor"] == "1.234,5678", repr(r))

# ── 5. sem carteira, os quatro caminhos antigos continuam idênticos
r = m.valor_da_placa(PRECO_EVENTO, COMP, PLACA)
conferir("5a. sem carteira: o PRECO do car_evento continua valendo",
         r["valor"] == "70,00" and r["fonte"].startswith("preco_"), repr(r))

r = m.valor_da_placa(EXCECAO_EVENTO, COMP, PLACA)
conferir("5b. sem carteira: a excecao continua ganhando",
         r["valor"] == "10,00" and r["fonte"] == "excecao", repr(r))

r = m.valor_da_placa([], COMP, PLACA, valor_do_item="99,90")
conferir("5c. sem carteira: o contrato_item continua sendo o ultimo recurso",
         r["valor"] == "99,90" and r["fonte"] == "contrato_item", repr(r))

r = m.valor_da_placa([], COMP, PLACA)
conferir("5d. sem nada: valor None COM motivo, e nunca zero",
         r["valor"] is None and bool(r["motivo"]), repr(r))

# ── 6. o motor continua sem I/O
# 🚨 POR ESTRUTURA, NÃO POR TEXTO. A primeira versão deste caso media com
# `"import sqlite3" not in fonte` e acusou o motor LIMPO: a frase está no
# docstring dele, avisando para não importar. Grep por forma acha o aviso e
# chama de defeito -- `feedback_grep_por_forma_nao_acha_lista_exata`. O que se
# mede é o `import` de verdade, lido na árvore sintática.
import ast                                                       # noqa: E402

arvore = ast.parse(pathlib.Path(m.__file__).read_text(encoding="utf-8"))
importados = set()
for no in ast.walk(arvore):
    if isinstance(no, ast.Import):
        importados.update(a.name.split(".")[0] for a in no.names)
    elif isinstance(no, ast.ImportFrom) and no.module:
        importados.add(no.module.split(".")[0])
chamadas = {n.func.id for n in ast.walk(arvore)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
proibidos = importados & {"sqlite3", "os", "pathlib", "requests", "httpx", "io"}
conferir("6. o motor continua sem I/O (medido na arvore, nao no texto)",
         not proibidos and "open" not in chamadas,
         "importa %s; chama open=%s" % (sorted(importados), "open" in chamadas))

print()
if falhas:
    print("FALHAS: %d -- %s" % (len(falhas), "; ".join(falhas)))
    sys.exit(1)
print("todos os %d casos passaram" % 9)
