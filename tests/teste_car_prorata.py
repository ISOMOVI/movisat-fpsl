"""FASE 2 — a trava do rateio proporcional. 2026-12-03.

🚨 O QUE O PLANO EXIGE PROVAR, verbatim: *"teste que falha ANTES: contrato com
pro rata ativo, placa que entra no dia 15, e o valor e metade (nao mes cheio).
Contrato sem pro rata: valor inteiro como hoje."*

⚠️ **"METADE" ERA APROXIMACAO DO PLANO, NAO A REGRA.** Com a base que ele
escolheu em 03/12 -- dias corridos do mes real, contando o dia da entrada --
dia 15 num mes de 30 da **16/30 = 53,33%**, e exatamente metade so em
fevereiro (14/28). O teste exige o numero CERTO, nao a aproximacao: aceitar
"metade" deixaria passar uma regra que cobra um dia a menos em toda a base.

🔵 **As quatro decisoes dele de 03/12 que este teste prende:**
  1. dias corridos do mes REAL (nao 30 comercial)
  2. so na ENTRADA (o mes de saida cobra cheio)
  3. aviso previo so vale para a frente
  4. o campo dele manda, o medido fica a vista

🚨 **E O TESTE FALHA ANTES POR CONSTRUCAO.** O bloco [1] e o estado de ontem:
sem ficha nenhuma, a placa que entra dia 15 cobra o mes CHEIO -- e e isso que
📏 acontece hoje com **4.406 dos 4.610** itens com data de inicio (96%), porque
so 204 entram no dia 1.
"""
import pathlib
import sqlite3
import sys
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fpsl_weso.painel import car_motor as motor        # noqa: E402
from fpsl_weso.painel import car_prefatura as pref     # noqa: E402
from fpsl_weso.painel import contratos_tabelas as ct   # noqa: E402

ok, falhas = 0, []


def checar(rotulo, esperado, obtido):
    global ok
    if esperado == obtido:
        ok += 1
        print(f"  OK   {rotulo}")
    else:
        falhas.append(rotulo)
        print(f"  FALHA {rotulo}: esperado {esperado!r}, obtido {obtido!r}")


TMP = pathlib.Path(tempfile.mkdtemp())
DB = TMP / "prorata.db"

CNPJ = "11111111111111"
NUM = "2058"
COMP = "2026-11"      # 30 dias
PLACA = "ABC1D23"
CHEIO = "100,00"


def semear(conn, pro_rata=None, inicio="2026-11-15", numero_na_carteira=NUM):
    """Monta o minimo que `montar` precisa para gerar uma linha.

    ⚠️ `numero_na_carteira` e parametro porque e justamente a PONTE que pode
    quebrar: 📏 o `termo_vigente` da placa casa com um contrato da carteira em
    so **1.310 de 2.815** cobraveis (47%), enquanto o `carteira_placa.numero`
    casa em **1.650 de 1.650** (100%). O bloco [5] usa isto para provar que a
    ponte certa e a da carteira.
    """
    ct.criar(conn)
    conn.execute("""CREATE TABLE IF NOT EXISTS carteira_placa (
        id INTEGER PRIMARY KEY AUTOINCREMENT, cnpj TEXT, numero TEXT,
        placa_chave TEXT, placa_texto TEXT, placa_tipo TEXT, item TEXT,
        valor_vigente TEXT, valor_motivo TEXT, vigente_desde TEXT,
        parcela_fim TEXT, reservado INTEGER, reservado_motivo TEXT,
        situacao TEXT, fonte TEXT, por TEXT, criado_em TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS car_faturado (
        id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT, estado TEXT,
        competencia TEXT, vencimento TEXT, pagamento TEXT, valor TEXT,
        valor_final TEXT, contato_id TEXT, contato TEXT, cnpj TEXT,
        termo_numero TEXT, termo_id INTEGER, numero_os TEXT, numero_venda TEXT,
        parcela TEXT, centro_custo TEXT, categoria TEXT, conta_corrente TEXT,
        nosso_numero TEXT, descricao TEXT, lido_em TEXT, venc_ano_mes TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS car_evento (
        id INTEGER PRIMARY KEY AUTOINCREMENT, cnpj TEXT, termo_id INTEGER,
        placa_chave TEXT, acao TEXT, valor_mensal TEXT, competencia TEXT,
        motivo TEXT, documento TEXT, fonte TEXT, por TEXT, criado_em TEXT,
        corrige_evento_id INTEGER)""")

    # ⚠️ `nome_fonte` e NOT NULL na tabela de verdade -- semear sem ela estoura.
    # Fixture que nao e a tabela de verdade e duplo que cobre a regra.
    conn.execute("INSERT INTO contrato_cliente (cnpj, nome, nome_fonte, "
                 "atualizado_em) VALUES (?,?,'teste','2026-12-03')",
                 (CNPJ, "CLIENTE DO RATEIO"))
    # ⚠️ `origem` e `enviado_em` tambem sao NOT NULL. Medi os obrigatorios com
    # `PRAGMA table_info` em vez de descobrir um por rodada: tres rodadas
    # perdidas foi o que me ensinou a medir primeiro.
    conn.execute("""INSERT INTO contrato_termo
                    (id, cnpj, numero, empresa, tipo, assinado, assinado_em,
                     origem, enviado_em)
                    VALUES (1,?,?,?,'CONTRATO',1,'2026-11-15',
                            'teste','2026-12-03')""",
                 (CNPJ, NUM, "CLIENTE DO RATEIO"))
    # 🚨 O EVENTO `ENTRA` E O QUE FAZ A PLACA EXISTIR. A primeira versao deste
    # cenario semeou so `contrato_placa` e `montar` devolveu **zero clientes**:
    # `contrato_placa` e tabela DERIVADA ("a derivada se refaz; nenhuma regra
    # le `contrato_placa` para decidir", diz o proprio `contratos_tabelas`).
    # Quem decide quais placas sao cobraveis no mes e
    # `contratos_eventos.situacao_das_placas`, a partir dos EVENTOS do termo.
    conn.execute("""INSERT INTO contrato_evento
                    (termo_id, placa_chave, placa_texto, acao, fonte, criado_em)
                    VALUES (1,?,?,'ENTRA','assinado','2026-12-03')""",
                 (PLACA, PLACA))
    # ⚠️ `contrato_placa` entra mesmo sendo derivada, porque a CTR a le para
    # mostrar -- mas nao e ela que faz a cobranca acontecer.
    conn.execute("""INSERT INTO contrato_placa
                    (cnpj, placa_chave, placa_texto, situacao, base,
                     termo_vigente, desde, calculado_em)
                    VALUES (?,?,?,'ATIVA','teste',?, '2026-11-15','2026-12-03')""",
                 (CNPJ, PLACA, PLACA, NUM))
    if inicio is not None:
        conn.execute("""INSERT INTO contrato_item
                        (cnpj, placa_chave, placa_texto, recursos,
                         valor_mensal, inicio, termo_id)
                        VALUES (?,?,?,'rastreador',NULL,?,1)""",
                     (CNPJ, PLACA, PLACA, inicio))
    # O valor vem da CARTEIRA (D29), que e o degrau que tem dado.
    conn.execute("""INSERT INTO carteira_placa
                    (cnpj, numero, placa_chave, placa_texto, item,
                     valor_vigente, situacao, fonte, criado_em)
                    VALUES (?,?,?,?,'1',?,'COBRAVEL','planilha','2026-12-03')""",
                 (CNPJ, numero_na_carteira, PLACA, PLACA, CHEIO))
    if pro_rata is not None:
        conn.execute("""INSERT INTO contrato_ficha
                        (cnpj, numero, pro_rata, criado_em, atualizado_em)
                        VALUES (?,?,?,'2026-12-03','2026-12-03')""",
                     (CNPJ, NUM, 1 if pro_rata else 0))


def uma_linha(db):
    with sqlite3.connect(db) as conn:
        p = pref.montar(conn, COMP)
    clientes = p["clientes"]
    if not clientes or not clientes[0]["contratos"]:
        return None, p
    return clientes[0]["contratos"][0]["linhas"][0], p


print("[1] 🚨 O ESTADO DE ONTEM: sem ficha, entra dia 15 e cobra MES CHEIO")
# 📏 E isto que acontece hoje com 4.406 dos 4.610 itens com data (96%).
DB1 = TMP / "a.db"
with sqlite3.connect(DB1) as conn:
    semear(conn, pro_rata=None)
l, p = uma_linha(DB1)
checar("gerou a linha da placa", PLACA, l["placa"])
checar("e o valor e o CHEIO", CHEIO, l["valor"])
checar("sem rateio", False, l["rateado"])
checar("e o total do mes tambem", CHEIO, p["totais"]["total"])
# 🚨 E `entrou_no_mes` NAO SERVE PARA O RATEIO -- esta asserção existe para
# prender essa diferenca, porque eu supus o contrario e ela me corrigiu.
#
# `entrou_no_mes` sai de `cobraveis_do_mes`, que compara a situacao da placa no
# primeiro e no ultimo dia do mes: ela responde *"a placa mudou de estado
# dentro do mes?"*. Com o evento `ENTRA` aplicado, a placa ja conta como
# cobravel no dia 1, e o campo da **False** mesmo com o item comecando dia 15.
#
# O rateio pergunta outra coisa: *"a partir de que DIA ela cobra?"* -- e a
# resposta e `contrato_item.inicio`, que e o que o rateio le. Usar
# `entrou_no_mes` como gatilho deixaria de ratear justamente este caso.
checar("`entrou_no_mes` NAO e o gatilho do rateio", False, l["entrou_no_mes"])

print("\n[2] com a ficha DESLIGADA, nada muda (o padrao e mes cheio)")
DB2 = TMP / "b.db"
with sqlite3.connect(DB2) as conn:
    semear(conn, pro_rata=False)
l, _ = uma_linha(DB2)
checar("o valor continua cheio", CHEIO, l["valor"])
checar("sem rateio", False, l["rateado"])

print("\n[3] 🚨 A TRAVA DA FASE 2: ficha LIGADA, entra dia 15, valor fracionado")
DB3 = TMP / "c.db"
with sqlite3.connect(DB3) as conn:
    semear(conn, pro_rata=True)
l, p = uma_linha(DB3)
# ⚠️ 16/30 = 53,33, nao 50,00. O dia da entrada CONTA: 15,16,...,30 sao 16
# dias. "Metade" era a aproximacao do plano; 15/30 cobraria um dia de menos.
checar("o valor saiu rateado", "53,33", l["valor"])
checar("rateado=True", True, l["rateado"])
checar("16 dias", 16, l["rateio_dias"])
checar("de 30", 30, l["rateio_dias_no_mes"])
checar("e o motivo diz o dia", "entrou no dia 15: 16 de 30 dias",
       l["rateio_motivo"])
# 🚨 O CHEIO FICA A VISTA. Fracionar sem mostrar o cheio esconde a conta de
# quem confere -- e quem confere e a P8, que compara com a planilha.
checar("o valor cheio continua na linha", CHEIO, l["valor_cheio"])
# 🚨 E O TOTAL SOMA O RATEADO, que e o ponto: `_somar` le `valor`.
checar("o total do mes usa o valor rateado", "53,33", p["totais"]["total"])

print("\n[4] o mes real importa: o MESMO dia 15 da tres valores")
# 🔵 Decisao dele: dias corridos do mes REAL. 30 comercial daria 16,67 sempre.
for comp, esperado, dias, no_mes in (("2026-11", "53,33", 16, 30),
                                     ("2026-01", "54,84", 17, 31),
                                     ("2026-02", "50,00", 14, 28)):
    r = pref.ratear(CHEIO, comp, f"{comp}-15")
    checar(f"{comp}: {dias}/{no_mes} = {esperado}", (esperado, dias, no_mes),
           (r["valor"], r["dias"], r["dias_no_mes"]))

print("\n[5] 🚨 A PONTE E A CARTEIRA, NAO O `termo_vigente`")
# 📏 Medido em 03/12: pelo `termo_vigente` a ponte casaria 1.310 de 2.815
# cobraveis (47%); pelo `carteira_placa.numero`, 1.650 de 1.650 (100%). Aqui a
# carteira aponta OUTRO numero de contrato: a ficha do 2058 nao deve pegar.
DB5 = TMP / "d.db"
with sqlite3.connect(DB5) as conn:
    semear(conn, pro_rata=True, numero_na_carteira="9999")
l, _ = uma_linha(DB5)
checar("placa de outro contrato na carteira NAO rateia", False, l["rateado"])
checar("e o valor sai cheio", CHEIO, l["valor"])

print("\n[6] 🚨 SEM DATA DE INICIO NAO SE RATEIA, e a linha DIZ")
# 📏 534 das 2.815 placas cobraveis nao tem data de inicio no termo. Cobrar
# cheio calado seria o certo por acidente; cobrar cheio dizendo e o certo.
DB6 = TMP / "e.db"
with sqlite3.connect(DB6) as conn:
    semear(conn, pro_rata=True, inicio=None)
l, _ = uma_linha(DB6)
checar("nao rateou", False, l["rateado"])
checar("valor cheio", CHEIO, l["valor"])
checar("e o motivo esta na linha", True,
       "nao tem data de inicio" in (l["rateio_motivo"] or ""))

print("\n[7] 🚨 DUAS DATAS DISTINTAS NO MESMO MES: RECUSA, nao escolha")
# 📏 Sao 5 placas na base (3 cobraveis hoje), ex. FQX2H97 com 2025-08-12 e
# 2025-08-27. A mais cedo cobra mais dias, a mais tarde menos: as duas sao
# decisao de dinheiro, e nao e minha.
DB7 = TMP / "f.db"
with sqlite3.connect(DB7) as conn:
    semear(conn, pro_rata=True, inicio="2026-11-12")
    conn.execute("""INSERT INTO contrato_item
                    (cnpj, placa_chave, placa_texto, recursos,
                     valor_mensal, inicio, termo_id)
                    VALUES (?,?,?,'rastreador',NULL,'2026-11-27',1)""",
                 (CNPJ, PLACA, PLACA))
l, _ = uma_linha(DB7)
checar("nao rateou", False, l["rateado"])
checar("valor cheio", CHEIO, l["valor"])
checar("e o motivo nomeia as duas datas", True,
       "2026-11-12" in (l["rateio_motivo"] or "")
       and "2026-11-27" in (l["rateio_motivo"] or ""))

print("\n[7b] a MESMA data repetida NAO e ambiguidade")
# 📏 384 das 389 'colisoes' que eu medi eram a mesma data em dois itens. Tratar
# isso como ambiguidade recusaria o rateio de 384 placas sem motivo.
DB7B = TMP / "g.db"
with sqlite3.connect(DB7B) as conn:
    semear(conn, pro_rata=True, inicio="2026-11-15")
    conn.execute("""INSERT INTO contrato_item
                    (cnpj, placa_chave, placa_texto, recursos,
                     valor_mensal, inicio, termo_id)
                    VALUES (?,?,?,'rastreador',NULL,'2026-11-15',1)""",
                 (CNPJ, PLACA, PLACA))
l, _ = uma_linha(DB7B)
checar("rateou normalmente", True, l["rateado"])
checar("com o mesmo valor", "53,33", l["valor"])

print("\n[8] reentrada: pega a data DO MES, nunca a primeira da lista")
# 📏 152 placas tem inicio em meses distintos. Pegar `min(datas)` rateria um
# mes antigo em cima da competencia de hoje.
DB8 = TMP / "h.db"
with sqlite3.connect(DB8) as conn:
    semear(conn, pro_rata=True, inicio="2021-03-07")
    conn.execute("""INSERT INTO contrato_item
                    (cnpj, placa_chave, placa_texto, recursos,
                     valor_mensal, inicio, termo_id)
                    VALUES (?,?,?,'rastreador',NULL,'2026-11-20',1)""",
                 (CNPJ, PLACA, PLACA))
l, _ = uma_linha(DB8)
checar("rateou pela data de NOVEMBRO", 11, l["rateio_dias"])
checar("valor de 11/30", "36,67", l["valor"])

print("\n[9] placa que ja estava la cobra o mes CHEIO, mesmo com pro rata")
# ⚠️ O caso normal de qualquer placa antiga. Se "antes da competencia" virasse
# rateio, toda placa da base cobraria fracao todo mes.
DB9 = TMP / "i.db"
with sqlite3.connect(DB9) as conn:
    semear(conn, pro_rata=True, inicio="2021-03-07")
l, _ = uma_linha(DB9)
checar("nao rateou", False, l["rateado"])
checar("valor cheio", CHEIO, l["valor"])

print("\n[10] a aritmetica de calendario ficou no motor, e e pura")
# 🚨 `teste_car_motor` mede por AST que o motor importa so calendar, re e
# datetime. O `ratear` (dinheiro) mora no `car_prefatura`, junto do
# `_centavos`. Esta asserção prende a divisao, para a proxima versao nao
# devolver o import ao motor.
import ast                                                      # noqa: E402
modulos = set()
for no in ast.walk(ast.parse(
        (RAIZ / "fpsl_weso" / "painel" / "car_motor.py").read_text("utf-8"))):
    if isinstance(no, ast.Import):
        modulos |= {a.name.split(".")[0] for a in no.names}
    elif isinstance(no, ast.ImportFrom):
        modulos.add((no.module or "").split(".")[0])
checar("o motor segue puro", {"calendar", "re", "datetime"}, modulos)
checar("o calendario esta no motor", True, hasattr(motor, "dias_cobrados"))
checar("e o dinheiro no prefatura", True, hasattr(pref, "ratear"))
checar("o motor NAO tem ratear", False, hasattr(motor, "ratear"))

print("\n[11] base desconhecida recusa, em vez de adivinhar")
# 🔵 `30 comercial` era a outra opcao do quadro e ele NAO a escolheu. Entao ela
# nao existe no codigo -- e pedir por ela devolve o valor CHEIO com motivo, nao
# um rateio por uma base que ninguem decidiu.
r = pref.ratear(CHEIO, COMP, "2026-11-15", base="30_comercial")
checar("valor cheio", CHEIO, r["valor"])
checar("sem rateio", False, r["rateado"])
checar("e o motivo nomeia a base", True, "30_comercial" in r["motivo"])

print("\n[12] a ficha e por CONTRATO, nao por termo")
# ⚠️ 📏 4.599 termos para 800 contratos: aditivo e substituicao tem numero
# proprio. A chave primaria prende isso.
with sqlite3.connect(TMP / "j.db") as conn:
    ct.criar(conn)
    chave = [r[1] for r in conn.execute("PRAGMA table_info(contrato_ficha)")
             if r[5]]
    checar("a chave e (cnpj, numero)", ["cnpj", "numero"], chave)
    colunas = {r[1] for r in conn.execute("PRAGMA table_info(contrato_ficha)")}
    for campo in ("pro_rata", "pro_rata_base", "aviso_previo_dias",
                  "forma_pagamento", "dia_pagamento"):
        checar(f"tem a coluna {campo}", True, campo in colunas)
    # 🔵 Decisao 4 dele: o campo dele manda, o MEDIDO fica a vista. Entao o
    # `dia_pagamento` da ficha NAO substitui o `dia_vencimento` da carteira --
    # 📏 726 dos 800 contratos tem `dias_distintos = 3`, e esse fato tem de
    # continuar visivel.
    checar("e nao mexe no `dia_vencimento` da carteira", True,
           "dia_vencimento" not in colunas)

print("\n" + "=" * 52)
print(f"{ok} verificacoes OK, {len(falhas)} falha(s)")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
