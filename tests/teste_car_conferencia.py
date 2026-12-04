"""P8 — a trava da conferencia CAR x planilha. 2026-12-03.

🚨 A TRAVA QUE A P8 EXIGE, nas palavras do plano: *"um cliente cuja soma difere
da parcela tem de APARECER NA LISTA, nao passar"*. Entao o teste nao pergunta
se a funcao roda: ele monta um cliente com diferenca e exige ve-lo na lista.

🚨 E O TESTE FALHA ANTES, por construcao (`M17`): o bloco [2] usa um valor em
formato brasileiro (`"77,22"`) e exige a soma COM os centavos. Com `SUM(valor)`
no SQL -- que foi a primeira coisa que eu escrevi -- ele reprova: 📏 o SQLite
le `"77,22"` como **77**, e na competencia 2026-11 isso perdia **R$ 1.036,08**
num total redondo e plausivel.
"""
import pathlib
import sqlite3
import sys
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fpsl_weso.painel import car_conferencia as cf       # noqa: E402
from fpsl_weso.painel import car_prefatura as pref       # noqa: E402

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
DB = TMP / "p8.db"

COMP = "2026-11"
# Os tres clientes do cenario, cada um para um desfecho diferente.
BATE = "11111111111111"       # os dois lados iguais ao centavo
DIFERE = "22222222222222"     # os dois tem valor e nao batem -> TEM DE APARECER
SEM_PRECO = "33333333333333"  # o FPSL tem placa e nao tem preco
SO_PLANILHA = "44444444444444"  # a planilha cobra e o FPSL nao conhece


def semear(conn):
    """A planilha do cenario. So `carteira_executado` -- o outro lado vem do
    motor de verdade, injetado no bloco [1].

    ⚠️ `valor` E TEXTO EM FORMATO BRASILEIRO, como em producao. Semear com
    numero aqui faria o teste passar e a producao errar -- fixture irreal e
    duplo que cobre a regra.
    """
    conn.execute("""
        CREATE TABLE carteira_executado (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cnpj TEXT, numero TEXT, placa_chave TEXT, placa_texto TEXT,
            item TEXT, competencia TEXT, parcela TEXT, vencimento TEXT,
            valor TEXT, situacao_planilha TEXT, futura INTEGER DEFAULT 0,
            importado_em TEXT, por TEXT)""")

    def linha(cnpj, placa, valor, situacao="", comp=COMP, futura=0):
        conn.execute(
            "INSERT INTO carteira_executado (cnpj, numero, placa_chave, "
            "placa_texto, item, competencia, parcela, vencimento, valor, "
            "situacao_planilha, futura, importado_em, por) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (cnpj, "900", placa, placa, "1", comp, "1", "2026-12-10",
             valor, situacao, futura, "2026-12-03", "teste"))

    # ⚠️ `contrato_cliente` ENTRA NA SEMENTE porque `conferir` le os nomes por
    # `car_prefatura.nomes_dos_clientes`. Sem a tabela a funcao estoura, e o
    # erro aparece longe da causa. 🚨 E ela cobre so DOIS dos quatro clientes
    # de proposito: assim o teste prova que a lista mostra o cnpj quando o
    # nome nao existe, em vez de deixar a linha sem identificacao nenhuma.
    conn.execute("CREATE TABLE contrato_cliente (cnpj TEXT PRIMARY KEY, "
                 "nome TEXT, nome_fonte TEXT, atualizado_em TEXT, "
                 "atualizado_por TEXT)")
    for doc, nome in ((SO_PLANILHA, "CLIENTE SO DA PLANILHA"),
                      (BATE, "CLIENTE QUE BATE")):
        conn.execute("INSERT INTO contrato_cliente (cnpj, nome) VALUES (?,?)",
                     (doc, nome))

    # BATE: duas linhas que somam 155,00
    linha(BATE, "AAA1A11", "77,50")
    linha(BATE, "AAA2A22", "77,50")
    # DIFERE: a planilha cobra 231,66 (tres linhas com centavos quebrados)
    linha(DIFERE, "BBB1B11", "77,22")
    linha(DIFERE, "BBB2B22", "77,22")
    linha(DIFERE, "BBB3B33", "77,22")
    # 🚨 E UMA LINHA CANCELADA, que NAO se soma: a planilha diz no texto.
    linha(DIFERE, "BBB9B99", "500,00",
          "CANCELADA em 24/06/2026 - sem cobranca nesta competencia")
    # SEM_PRECO: a planilha cobra, e o FPSL nao tera preco nenhum
    linha(SEM_PRECO, "CCC1C11", "40,00")
    # SO_PLANILHA: so aqui
    linha(SO_PLANILHA, "DDD1D11", "61,97")
    # Outra competencia, para provar que o recorte funciona.
    linha(BATE, "AAA1A11", "999,99", comp="2026-10")
    # Uma competencia futura, para a listagem de competencias.
    linha(BATE, "AAA1A11", "12,34", comp="2027-01", futura=1)


with sqlite3.connect(DB) as conn:
    semear(conn)

print("[1] o lado do FPSL vem do MOTOR DE VERDADE, e aqui ele e injetado")
# 🚨 `conferir` CHAMA `car_prefatura.montar()`, que e o que a CAR_1.2 usa.
# Montar a pre-fatura de verdade exigiria semear termos, placas, eventos e
# carteira -- o que este teste faria mal e o `teste_car_motor_carteira` ja faz
# bem. Aqui o motor e substituido por um duplo NA BORDA (`feedback_duplo_se
# _poe_na_borda`): o duplo devolve a forma exata que `montar` devolve, e tudo
# o que se testa depois e a comparacao, que e o assunto da P8.
PREFATURA = {
    "competencia": COMP,
    "clientes": [
        {"cnpj": BATE, "nome": "CLIENTE QUE BATE", "contratos": [
            {"linhas": [{"valor": "77,50"}, {"valor": "77,50"}]}]},
        {"cnpj": DIFERE, "nome": "CLIENTE QUE DIFERE", "contratos": [
            # 📏 O FPSL so sabe precificar UMA das tres placas.
            {"linhas": [{"valor": "77,22"}, {"valor": None}, {"valor": None}]}]},
        {"cnpj": SEM_PRECO, "nome": "CLIENTE SEM PRECO", "contratos": [
            # 🚨 PLACAS SEM PRECO NENHUM. Este e o caso dos 268 de producao.
            {"linhas": [{"valor": None}, {"valor": ""}]}]},
    ],
}
_montar_de_verdade = pref.montar
pref.montar = lambda conn, competencia, cnpj=None, **kw: (
    PREFATURA if not cnpj else
    {"competencia": competencia,
     "clientes": [c for c in PREFATURA["clientes"] if c["cnpj"] == cnpj]})
checar("o duplo devolve a forma de `montar`", True,
       isinstance(pref.montar(None, COMP).get("clientes"), list))

with sqlite3.connect(DB) as conn:
    r = cf.conferir(conn, COMP)

print("\n[2] a soma do lado da planilha NAO PERDE OS CENTAVOS")
# 🚨 O TESTE QUE FALHA ANTES. `"77,22"` x 3 = 231,66. Com `SUM(valor)` no SQL
# daria 231 -- e 231 e um numero plausivel, que ninguem conferiria.
with sqlite3.connect(DB) as conn:
    p = cf.planilha_do_mes(conn, COMP)
    cru = conn.execute("SELECT SUM(valor) FROM carteira_executado "
                       "WHERE competencia = ? AND cnpj = ?",
                       (COMP, DIFERE)).fetchone()[0]
checar("tres linhas de 77,22 somam 231,66", 23166, p[DIFERE]["centavos"])
# 🚨 O SQL CRU ERRA DUAS VEZES NA MESMA LINHA, e isto e o defeito exibido:
# `SUM(valor)` le `"77,22"` como **77** (perde os centavos) E soma a linha
# CANCELADA de 500,00 (que a planilha diz nao cobrar). 77+77+77+500 = **731**,
# contra os R$ 231,66 corretos. Nenhum erro, nenhum aviso: um numero inteiro,
# plausivel, tres vezes maior.
checar("e o SQL cru erra duas vezes: centavos e cancelada", 731.0, cru)
# ⚠️ A linha CANCELADA de 500,00 nao entrou -- se entrasse, a soma seria 73166.
checar("a linha CANCELADA fica fora da soma", 1, p[DIFERE]["canceladas"])
checar("e sao 3 linhas somadas, nao 4", 3, p[DIFERE]["linhas"])

print("\n[3] 🚨 A TRAVA DA P8: quem difere APARECE na lista")
docs = [x["cnpj"] for x in r["linhas"]]
checar("o cliente que difere esta na lista", True, DIFERE in docs)
checar("o cliente que BATE nao esta", False, BATE in docs)
checar("e ele foi contado como igual", 1, r["iguais"])
_dif = next(x for x in r["linhas"] if x["cnpj"] == DIFERE)
# FPSL: uma placa de 77,22 = 7722. Planilha: 23166. Diferenca: -15444.
checar("o valor gerado", "77,22", _dif["gerado"])
checar("o valor da planilha", "231,66", _dif["planilha"])
checar("a diferenca, com sinal", "-154,44", _dif["diferenca"])
checar("e em palavra: quem cobra mais", "planilha cobra mais", _dif["lado"])
checar("o desfecho e divergencia de valor", "divergem", _dif["desfecho"])
checar("acima do corte de R$ 2,05", True, _dif["acima_do_corte"])

print("\n[4] 🚨 PLACA SEM PRECO NAO E PRECO ZERO")
# 📏 Achado ao rodar a P8 em producao: iniciando a soma em zero, **268 dos
# 478** clientes de 2026-11 apareciam com `0,00`. Zero afirma "nao cobra
# nada"; nulo diz "nao sabemos". Acusar 268 clientes de divergencia de
# dinheiro que nao existe esconde o defeito que existe: falta o preco.
_sp = next(x for x in r["linhas"] if x["cnpj"] == SEM_PRECO)
checar("o gerado e NULO, nao '0,00'", None, _sp["gerado"])
checar("o desfecho tem nome proprio", "fpsl_sem_preco", _sp["desfecho"])
checar("e a lista diz quantas placas estao sem preco", 2, _sp["placas_sem_preco"])
checar("sem diferenca calculavel", None, _sp["diferenca"])
checar("entao nao conta para o corte", False, _sp["acima_do_corte"])

print("\n[5] os cinco desfechos, cada um com o seu nome")
checar("1 divergencia de valor", 1, r["desfechos"]["divergem"])
checar("1 sem preco no FPSL", 1, r["desfechos"]["fpsl_sem_preco"])
checar("1 so na planilha", 1, r["desfechos"]["so_na_planilha"])
checar("0 so no FPSL", 0, r["desfechos"]["so_no_fpsl"])
checar("todo desfecho tem explicacao", True,
       all(k in r["o_que_cada_um_e"] for k in r["desfechos"]))

print("\n[6] a UNIAO dos dois lados, nunca a interseccao")
# 🚨 Cliente que so um lado conhece e o achado mais grave. Um `for` sobre um
# lado so o perderia, calado.
checar("o cliente que so a planilha tem aparece", True, SO_PLANILHA in docs)
_so = next(x for x in r["linhas"] if x["cnpj"] == SO_PLANILHA)
checar("com o gerado nulo", None, _so["gerado"])
checar("e o valor da planilha", "61,97", _so["planilha"])
# ⚠️ O NOME VEM DE `contrato_cliente` quando o FPSL nao gera nada para ele:
# sem esse recurso a linha ficaria so com o cnpj, e cnpj nao se le.
checar("e o nome sai do contrato", "CLIENTE SO DA PLANILHA", _so["cliente"])
# 🚨 E quando nao ha nome em lugar nenhum, a linha nao fica em branco -- ela
# fica com o que existe. Aqui o nome vem da pre-fatura.
checar("quem o FPSL gera usa o nome da pre-fatura",
       "CLIENTE QUE DIFERE", _dif["cliente"])

print("\n[7] a ORDEM poe o dinheiro primeiro")
# ⚠️ Na primeira versao os `None` subiam ao topo (ordenados por `inf`) e
# enterravam a maior divergencia real atras das linhas sem numero: lista certa,
# ordem que esconde.
checar("a 1a linha tem diferenca calculada", True, bool(r["linhas"][0]["diferenca"]))
checar("e e o cliente que difere", DIFERE, r["linhas"][0]["cnpj"])

print("\n[8] os totais somam so o que tem valor")
# ⚠️ O TOTAL CONTA QUEM BATE, e a lista nao. 155,00 (BATE) + 77,22 (DIFERE) =
# 232,22. A primeira versao desta asserção esperava 77,22 -- eu olhei a lista
# de divergencias e escrevi o total como se ele fosse a soma dela. Sao duas
# perguntas: o total diz quanto o FPSL cobraria no mes, a lista diz onde ele
# discorda da planilha.
checar("total gerado (inclui quem bate)", "232,22", r["totais"]["gerado"])
# 155,00 + 231,66 + 40,00 + 61,97 = 488,63
checar("total da planilha", "488,63", r["totais"]["planilha"])
checar("a diferenca dos totais", "-256,41", r["totais"]["diferenca"])

print("\n[9] o recorte por competencia e por cliente")
# ⚠️ A linha de 999,99 esta em 2026-10: se o recorte falhasse, ela entraria.
checar("a competencia da resposta", COMP, r["competencia"])
with sqlite3.connect(DB) as conn:
    um = cf.conferir(conn, COMP, cnpj=DIFERE)
checar("filtrar por cliente devolve so ele", [DIFERE],
       [x["cnpj"] for x in um["linhas"]])
checar("e o cnpj volta na resposta", DIFERE, um["cnpj"])

print("\n[10] o teto se diz, nao se esconde")
with sqlite3.connect(DB) as conn:
    curto = cf.conferir(conn, COMP, teto=1)
checar("mostra 1", 1, curto["mostrando"])
checar("diz o teto", 1, curto["teto"])
checar("e diz quantas ficaram fora", 2, curto["fora_do_teto"])
checar("mas a contagem total nao muda", 3, curto["divergencias"])

print("\n[11] as competencias, com as futuras marcadas")
with sqlite3.connect(DB) as conn:
    comps = cf.competencias(conn)["linhas"]
_por_comp = {x["competencia"]: x for x in comps}
checar("as 3 competencias semeadas", ["2027-01", "2026-11", "2026-10"],
       [x["competencia"] for x in comps])
checar("2027-01 e inteiramente futura", 1, _por_comp["2027-01"]["futuras"])
checar("e 2026-11 nao tem linha futura", 0, _por_comp["2026-11"]["futuras"])

print("\n[12] a tela sabe o que esta conferencia NAO confere")
# 🚨 `M12` por omissao: a conferencia de 02/12 que achou 1.538 divergencias
# comparou a planilha CONSIGO MESMA (soma das linhas x `hControl`), e o
# `hControl` nao foi guardado na importacao. Sao perguntas diferentes, e quem
# olha a tela precisa saber qual das duas esta vendo.
checar("a resposta declara o limite", True, "hControl" in r["nao_confere"])

pref.montar = _montar_de_verdade
print("\n" + "=" * 52)
print(f"{ok} verificacoes OK, {len(falhas)} falha(s)")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
