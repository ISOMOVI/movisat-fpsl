"""O formato do valor da carteira, e a soma que o lê. 02/12/2026.

🚨 ESTE TESTE NASCEU DE UM DEFEITO QUE FOI PARA PRODUÇÃO. A célula da planilha
vem do `openpyxl` como **float**, e a primeira versão do importador gravou
`str(v)` -- `'89.9'`, com ponto. O `car_prefatura._centavos` trata ponto como
**separador de milhar**: leu `'89.9'` como `899` e devolveu R$ 899,00. 📏 A
pré-fatura de 12/2026 fechou em **R$ 654.172.070,00** no lugar de R$
141.274,08. Nenhuma suíte viu, porque nenhuma olhava o **formato do texto** que
o importador escreve -- o defeito morava **entre** os dois módulos, e é por isso
que este teste cruza os dois de propósito.

OS CASOS:
1. float vira texto da casa, com vírgula;
2. os 4 decimais sobrevivem (pendência 12, dele: guardar como veio);
3. 🚨 **a ida e volta fecha**: o que o importador escreve, o somador da
   pré-fatura lê com o valor certo em centavos;
4. texto que já está no formato da casa não se mexe;
5. valor não numérico não quebra, e não é silenciado;
6. a `chave()` do importador é idêntica à de `contratos_eventos` -- ela é
   **cópia**, e cópia que divergiu em silêncio já custou 49% × 76% de
   amarração num dia só.

Roda na VPS:  venv/bin/python tests/teste_carteira_importar.py
"""
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from fpsl_weso.painel import carteira_importar as ci          # noqa: E402
from fpsl_weso.painel import car_prefatura as pf              # noqa: E402
from fpsl_weso.painel import contratos_eventos as ce          # noqa: E402

falhas = []


def conferir(nome, cond, detalhe=""):
    print(("  OK  " if cond else " FALHA ") + nome + ((" -- " + detalhe) if detalhe else ""))
    if not cond:
        falhas.append(nome)


# ── 1 e 2. o formato, e os decimais
casos = {89.9: "89,9", 81.9055: "81,9055", 1234.5678: "1234,5678",
         70: "70", "77,22": "77,22", "1.234,56": "1.234,56"}
for entrada, esperado in casos.items():
    r = ci.texto_do_valor(entrada)
    conferir("1. %r vira %r" % (entrada, esperado), r == esperado, repr(r))

conferir("2. valor vazio continua None",
         ci.texto_do_valor(None) is None and ci.texto_do_valor("") is None)

# ── 3. A TRAVA QUE FALTAVA: ida e volta entre os dois módulos
# 🚨 `'89.9'` com ponto daria 89900 centavos. É este número que o defeito
# produzia, e é ele que este caso existe para nunca mais deixar passar.
volta = {89.9: 8990, 81.9055: 8191, 1234.5678: 123457, 70: 7000, "77,22": 7722}
for entrada, centavos in volta.items():
    texto = ci.texto_do_valor(entrada)
    r = pf._centavos(texto)
    conferir("3. %r -> %r -> %s centavos" % (entrada, texto, centavos),
             r == centavos, "deu %r" % r)

conferir("3b. o defeito antigo daria outro numero",
         pf._centavos("89.9") == 89900,
         "ponto como milhar: %r" % pf._centavos("89.9"))

# ── 5. não numérico vai como veio, para a soma poder dizer que não somou
conferir("5. texto nao numerico atravessa sem quebrar",
         ci.texto_do_valor("a combinar") == "a combinar"
         and pf._centavos("a combinar") is None)

# ── 6. a chave é cópia fiel
placas = ["DTP 2571", "FMD 1I59", "ABC1234", "ABC1C34", "chassi: 9BWZZZ377VT004251",
          "(RD) XYZ 9A88", "Cod: 12-34", "", None, "  gjn8689  "]
iguais = all(ci.chave(p) == ce.chave(p) for p in placas)
conferir("6. ci.chave() == contratos_eventos.chave() em %d formas" % len(placas),
         iguais, "" if iguais else
         str([(p, ci.chave(p), ce.chave(p)) for p in placas
              if ci.chave(p) != ce.chave(p)]))

# ── 7. O SAI cai na PRIMEIRA competencia cancelada, nunca na ultima.
# 🚨 Caso real que produziu este teste: GHH 9D61, Micro Cervejaria contrato
# 206. A planilha escreve "CANCELADA em 27/10/2026" nas competencias 10/2026 a
# 02/2027, e o valor e 0 desde 10/2026. Com `max()` a ficha dizia 02/2027 --
# quatro meses depois de a placa parar de cobrar.
linhas = []
for comp, valor, sit in (("2026-09", "117,54", ""),
                         ("2026-10", "0", "CANCELADA em 27/10/2026 - sem cobranca"),
                         ("2026-11", "0", "CANCELADA em 27/10/2026 - sem cobranca"),
                         ("2027-02", "0", "CANCELADA em 27/10/2026 - sem cobranca")):
    linhas.append({"arquivo": "x.xlsx", "cnpj": "10549698000152", "numero": "206",
                   "item": "2", "placa_chave": "GHH9D61", "placa_texto": "GHH 9D61",
                   "placa_tipo": "placa_br", "competencia": comp, "parcela": "7",
                   "vencimento": None, "dia": 5, "valor": valor, "situacao": sit,
                   "cancelada": bool(sit), "nao_gerou": False, "em_branco": False})
m = ci.montar(linhas, "2026-11", {}, {})
sai = [f for f in m["ficha"] if f["acao"] == "SAI"]
conferir("7. o SAI cai na PRIMEIRA competencia cancelada",
         len(sai) == 1 and sai[0]["competencia"] == "2026-10",
         str([(f["acao"], f["competencia"]) for f in m["ficha"]]))

print()
if falhas:
    print("FALHAS: %d -- %s" % (len(falhas), "; ".join(falhas)))
    sys.exit(1)
print("todos os casos passaram")
