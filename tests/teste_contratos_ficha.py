"""FASE 2 — a ficha contratual. 2026-12-03.

🔵 **Decisao 4 dele, 03/12: "o campo dele manda, o medido fica a vista."** Cada
campo da ficha vem com o numero medido na base ao lado, e o medido nunca e
gravado nem usado como padrao. O exemplo que motivou: 📏 **726 dos 800**
contratos tem `dias_distintos = 3` na carteira -- as parcelas do mesmo contrato
vencem em dias diferentes. Esconder isso faria o `dia_pagamento` da ficha
parecer a verdade.
"""
import pathlib
import sqlite3
import sys
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fpsl_weso.painel import contratos_ficha as fi      # noqa: E402
from fpsl_weso.painel import contratos_tabelas as ct    # noqa: E402

ok, falhas = 0, []


def checar(rotulo, esperado, obtido):
    global ok
    if esperado == obtido:
        ok += 1
        print(f"  OK   {rotulo}")
    else:
        falhas.append(rotulo)
        print(f"  FALHA {rotulo}: esperado {esperado!r}, obtido {obtido!r}")


CNPJ, NUM = "11111111111111", "2058"
DB = pathlib.Path(tempfile.mkdtemp()) / "f.db"
conn = sqlite3.connect(DB)
ct.criar(conn)
conn.execute("""CREATE TABLE carteira_contrato (
    cnpj TEXT, numero TEXT, termo_id INTEGER, dia_vencimento INTEGER,
    dias_distintos INTEGER, situacao TEXT, vigente_desde TEXT, fonte TEXT,
    por TEXT, criado_em TEXT)""")
conn.execute("""CREATE TABLE carteira_placa (
    id INTEGER PRIMARY KEY AUTOINCREMENT, cnpj TEXT, numero TEXT,
    placa_chave TEXT, situacao TEXT)""")
conn.execute("""INSERT INTO carteira_contrato
    (cnpj, numero, dia_vencimento, dias_distintos, situacao, vigente_desde)
    VALUES (?,?,10,3,'ATIVO','2021-03-01')""", (CNPJ, NUM))
for chave, cobravel in (("AAA1A11", 1), ("BBB2B22", 1), ("CCC3C33", 0)):
    conn.execute("""INSERT INTO carteira_placa
        (cnpj, numero, placa_chave, situacao) VALUES (?,?,?,?)""",
                 (CNPJ, NUM, chave, "COBRAVEL" if cobravel else "CALADA"))
# So UMA das duas cobraveis tem data de inicio.
conn.execute("""INSERT INTO contrato_item
    (cnpj, placa_chave, placa_texto, inicio) VALUES (?,?,?,'2026-11-15')""",
             (CNPJ, "AAA1A11", "AAA1A11"))
conn.commit()

print("[1] contrato sem ficha devolve o PADRAO, nao 404")
# ⚠️ 📏 Hoje sao 0 fichas em 800 contratos: nao existir e o estado NORMAL.
# Erro aqui obrigaria a tela a tratar o normal como falha.
d = fi.ler(conn, CNPJ, NUM)
checar("gravada = False", False, d["ficha"]["gravada"])
checar("pro rata nasce DESLIGADO", False, d["ficha"]["pro_rata"])
checar("a base e a que ele escolheu", "dias_do_mes",
       d["ficha"]["pro_rata_base"])
checar("aviso previo nasce NULO", None, d["ficha"]["aviso_previo_dias"])

print("\n[2] 🔵 O MEDIDO FICA A VISTA, ao lado do campo dele")
m = d["medido"]
checar("o dia de vencimento da PLANILHA", 10, m["dia_vencimento"])
# 🚨 E o aviso de que esse dia nao e unico. 📏 726 dos 800 contratos da base
# tem 3 dias distintos: mostrar so o 10 faria a tela afirmar o que nao e.
checar("e quantos dias distintos ha", 3, m["dias_distintos"])
checar("marcado como NAO confiavel", False, m["dia_vencimento_confiavel"])
checar("placas cobraveis", 2, m["placas_cobraveis"])
# 📏 534 das 2.815 cobraveis da base nao tem data de inicio: sem data nao ha
# rateio, e a ficha diz quantas sao DESTE contrato.
checar("com data de inicio", 1, m["placas_com_data_de_inicio"])
checar("e sem data", 1, m["placas_sem_data_de_inicio"])
checar("o padrao de aviso previo do sistema", 90, m["aviso_previo_padrao"])

print("\n[3] 🚨 A TELA DIZ O QUE AINDA NAO ESTA LIGADO")
# Omitir isso seria a tela prometendo efeito que nao tem: os tres campos
# gravam e nenhum calculo os le.
checar("pro rata esta em uso", True, d["em_uso"]["pro_rata"])
checar("aviso previo NAO esta", False, d["em_uso"]["aviso_previo_dias"])
checar("forma de pagamento NAO esta", False, d["em_uso"]["forma_pagamento"])
checar("dia de pagamento NAO esta", False, d["em_uso"]["dia_pagamento"])
checar("e o motivo esta escrito", True,
       "90 dias" in d["nao_em_uso_explica"])

print("\n[4] gravar devolve o estado RELIDO, nao o eco")
# 🚨 Devolver o que recebi provaria so que a rota foi chamada. `ok` sem
# releitura ja custou uma escrita perdida.
r = fi.gravar(conn, CNPJ, NUM, {"pro_rata": True, "dia_pagamento": 5,
                                "forma_pagamento": "boleto"}, "iago")
checar("pro rata ligado", True, r["ficha"]["pro_rata"])
checar("dia de pagamento", 5, r["ficha"]["dia_pagamento"])
checar("forma", "boleto", r["ficha"]["forma_pagamento"])
checar("gravada = True", True, r["ficha"]["gravada"])
checar("e quem gravou fica", "iago", r["ficha"]["atualizado_por"])
# E o banco mudou de verdade, lido por fora.
checar("o banco tem a linha", 1, conn.execute(
    "SELECT COUNT(*) FROM contrato_ficha WHERE pro_rata = 1").fetchone()[0])
# ⚠️ O medido NAO foi gravado: o `dia_vencimento` 10 da planilha continua la e
# o `dia_pagamento` dele e 5. Sao duas coisas, e a ficha nao mistura.
checar("e o dia da planilha nao foi tocado", 10,
       conn.execute("SELECT dia_vencimento FROM carteira_contrato"
                    ).fetchone()[0])

print("\n[5] campo AUSENTE mantem, campo VAZIO apaga")
# A tela manda o formulario inteiro; sem essa distincao nao haveria como
# limpar um `dia_pagamento` ja gravado.
r = fi.gravar(conn, CNPJ, NUM, {"forma_pagamento": "pix"}, "iago")
checar("o ausente ficou", 5, r["ficha"]["dia_pagamento"])
checar("e o enviado mudou", "pix", r["ficha"]["forma_pagamento"])
r = fi.gravar(conn, CNPJ, NUM, {"dia_pagamento": ""}, "iago")
checar("o vazio apagou", None, r["ficha"]["dia_pagamento"])
# ⚠️ Vazio vira None, nunca string vazia: `''` apareceria na tela como se algo
# tivesse sido preenchido.
r = fi.gravar(conn, CNPJ, NUM, {"forma_pagamento": "   "}, "iago")
checar("texto em branco vira nulo", None, r["ficha"]["forma_pagamento"])

print("\n[6] 🚨 RECUSA EM VEZ DE ADIVINHAR, e cada recusa diz o motivo")
for corpo, pedaco in (
        ({"pro_rata_base": "30_comercial"}, "30_comercial"),
        ({"dia_pagamento": 32}, "1..31"),
        ({"dia_pagamento": 0}, "1..31"),
        ({"aviso_previo_dias": 400}, "1..365"),
        ({"aviso_previo_dias": "tres meses"}, "nao e numero inteiro")):
    try:
        fi.validar(corpo)
        falhas.append(f"aceitou {corpo}")
        print(f"  FALHA aceitou {corpo}")
    except ValueError as e:
        if pedaco in str(e):
            ok += 1
            print(f"  OK   recusou {corpo} dizendo {pedaco!r}")
        else:
            falhas.append(f"motivo de {corpo}")
            print(f"  FALHA o motivo de {corpo} nao cita {pedaco!r}: {e}")

# 🚨 `30_comercial` era a OUTRA opcao do quadro e ele NAO a escolheu. Por isso
# ela nao existe no codigo -- e gravar uma base que o motor nao conhece faria o
# rateio devolver o valor CHEIO calado, com a ficha dizendo que esta ligado.
checar("so existe a base que ele escolheu", ["dias_do_mes"],
       sorted(fi.BASES))

print("\n[7] o Resumo pode DIZER quantos contratos rateiam")
lig = fi.ligados(conn)
checar("um contrato com pro rata", 1, lig["com_pro_rata"])
checar("de 1 na carteira", 1, lig["contratos_na_carteira"])
checar("e a lista nomeia qual", [{"cnpj": CNPJ, "numero": NUM}],
       lig["lista"])

print("\n[8] contrato que nao esta na carteira: o medido diz")
# ⚠️ A ficha dele nao teria efeito na geracao, porque a geracao resolve a placa
# pelo `carteira_placa.numero`. A ROTA recusa; aqui a leitura so informa.
m2 = fi.medido(conn, CNPJ, "9999")
checar("na_carteira = False", False, m2["na_carteira"])
checar("sem placa cobravel", 0, m2["placas_cobraveis"])

print("\n" + "=" * 52)
print(f"{ok} verificacoes OK, {len(falhas)} falha(s)")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
