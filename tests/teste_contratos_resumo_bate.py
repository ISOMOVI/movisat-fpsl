"""FASE 9 — a prova que o plano exige: *"os numeros batem com as telas filhas"*.

🔴 **EU MARQUEI A FASE 9 COMO ENTREGUE SEM RODAR A PROVA DELA.** O plano escreve
o criterio em uma linha e eu documentei a entrega com as provas que eu mesmo
escolhi (rotas 200, suites verdes), que sao outras.

🔴 **E A PRIMEIRA VERSAO DESTA PROVA ERRAVA DE TRES JEITOS**, todos meus:
  1. leu `mov["meses"]` -- a chave e **`por_mes`** --, achou lista vazia e
     acusou a tela de dizer 12.132 contra 3.772;
  2. comparou o dict `termos` inteiro com o inteiro 4.599, quando
     `termos["total"]` bate;
  3. 🚨 **e teve DOIS VERDES FALSOS**: comparou `r["achados"]` com
     `aud["total_achados"]` e **nenhuma das duas chaves existe**. `None ==
     None` passou. Verde falso e pior que vermelho falso -- o vermelho eu fui
     investigar, o verde eu teria publicado.

**A licao:** asserção sobre chave que nao existe **passa**. Prova de
concordancia entre telas tem de conferir, antes, que os dois lados **tem** o
campo -- e por isso cada bloco aqui comeca por `em()`.
"""
import pathlib
import sqlite3
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fpsl_weso.painel import contratos_visao as cv  # noqa: E402

DB = RAIZ / "data" / "fpsl.db"
conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)

ok, falhas = 0, []


def checar(rot, esperado, obtido):
    global ok
    if esperado == obtido:
        ok += 1
        print(f"  OK   {rot}: {obtido}")
    else:
        falhas.append(rot)
        print(f"  FALHA {rot}: esperado {esperado!r}, obtido {obtido!r}")


def em(d, *caminho):
    """O valor, ou `ValueError` se a chave nao existir.

    🚨 **EXISTE PARA MATAR O VERDE FALSO.** `d.get("x")` devolve `None` para
    campo que nunca houve, e `None == None` passa. Aqui, campo ausente e
    FALHA explicita.
    """
    atual = d
    for c in caminho:
        if not isinstance(atual, dict) or c not in atual:
            raise ValueError(f"a chave {'.'.join(caminho)} nao existe")
        atual = atual[c]
    return atual


def conferir(rot, esperado, d, *caminho):
    try:
        checar(rot, esperado, em(d, *caminho))
    except ValueError as e:
        falhas.append(rot)
        print(f"  FALHA {rot}: {e}")


r = cv.resumo(conn)
mov = cv.movimentacao(conn, None, None, None, None)
aud = cv.auditoria_por_cliente(conn, 300)

print("[1] o Resumo x a base crua")
for rot, caminho, sql in (
        ("clientes", ("clientes",), "SELECT COUNT(*) FROM contrato_cliente"),
        ("termos", ("termos", "total"), "SELECT COUNT(*) FROM contrato_termo"),
        ("eventos", ("eventos",), "SELECT COUNT(*) FROM contrato_evento"),
        ("placas no papel", ("placas_no_papel", "total"),
         "SELECT COUNT(*) FROM contrato_placa"),
        ("contratos na carteira", ("contratos_na_carteira", "total"),
         "SELECT COUNT(*) FROM carteira_contrato"),
        ("placas na carteira", ("placas_na_carteira", "total"),
         "SELECT COUNT(*) FROM carteira_placa"),
        ("lancamentos da carteira", ("lancamentos_carteira",),
         "SELECT COUNT(*) FROM carteira_ficha")):
    conferir(rot, conn.execute(sql).fetchone()[0], r, *caminho)

print("\n[2] 🚨 O Resumo x a MOVIMENTACAO: o grafico nao perde evento")
# 📏 12.132 eventos, dos quais 3.772 (31%) sem data de termo. O grafico mostra
# 8.360 e DIZ os 3.772 que ficaram fora -- somados, tem de dar os 12.132 do
# Resumo. Se o `fora_do_grafico` fosse esquecido, a Movimentacao mostraria um
# terco a menos e pareceria um grafico normal.
por_mes = em(mov, "por_mes")
chave_n = next((k for k in (por_mes[0] if por_mes else {})
                if isinstance(por_mes[0][k], int)), None)
no_grafico = sum(m.get(chave_n) or 0 for m in por_mes)
print(f"       meses no grafico: {len(por_mes)} · campo contado: {chave_n!r}")
conferir("o Resumo conta todos os eventos",
         no_grafico + em(mov, "fora_do_grafico"), r, "eventos")
checar("e os de fora sao os sem data de termo",
       conn.execute("""SELECT COUNT(*) FROM contrato_evento e
                         LEFT JOIN contrato_termo t ON t.id = e.termo_id
                        WHERE t.assinado_em IS NULL OR t.assinado_em = ''"""
                    ).fetchone()[0],
       em(mov, "fora_do_grafico"))
# ⚠️ E o motivo de estarem fora e DITO, nao deduzido por quem olha.
checar("e a tela diz por que ficaram fora", True,
       bool(em(mov, "por_que_fora")))

print("\n[3] 🚨 O Resumo x a AUDITORIA: a mesma varredura nos dois")
# Dois cartoes que citassem varreduras diferentes seriam duas verdades na
# mesma tela -- e a data e o que diz de quando o numero e.
conferir("a data da varredura e a mesma", em(aud, "rodada_em"),
         r, "auditoria", "rodada_em")
conferir("e os clientes com achado batem", em(aud, "clientes_com_achado"),
         r, "auditoria", "clientes_com_achado")

print("\n[4] 🚨 TODA LISTA CARREGA A ORIGEM, e o teto se diz")
for rot, d in (("movimentacao", mov), ("auditoria", aud)):
    try:
        checar(f"{rot}: diz o teto", True, em(d, "teto") > 0)
        checar(f"{rot}: diz quantas mostra", True, em(d, "mostrando") >= 0)
    except ValueError as e:
        falhas.append(rot)
        print(f"  FALHA {rot}: {e}")
# 📏 398 clientes com achado e teto de 300: 98 ficam fora, e a tela diz.
conferir("auditoria: diz quantos ficaram fora do teto",
         em(aud, "clientes_com_achado") - em(aud, "mostrando"),
         aud, "fora_do_teto")
# 🚨 As duas contagens de placa vem de tabelas DIFERENTES e a tela nomeia cada
# uma: 6.812 no papel x 2.138 na carteira. Sem o rotulo de origem, pareceriam
# duas medidas da mesma coisa, uma delas errada.
for caminho in (("placas_no_papel", "de"), ("placas_na_carteira", "de"),
                ("contratos_na_carteira", "de")):
    try:
        checar(f"{caminho[0]} carrega a origem", True,
               bool(em(r, *caminho)))
    except ValueError as e:
        falhas.append(caminho[0])
        print(f"  FALHA {caminho[0]}: {e}")

print("\n[5] e o `em()` realmente falha em chave que nao existe")
# 🚨 A trava da propria trava. Sem isto, esta suite poderia voltar a ficar
# verde por comparar `None` com `None`, que foi o defeito de hoje.
try:
    em(r, "achados_que_nunca_existiram")
    falhas.append("em() deixou passar chave inexistente")
    print("  FALHA em() deixou passar chave inexistente")
except ValueError:
    ok += 1
    print("  OK   em() recusa chave inexistente")

print("\n" + "=" * 52)
print(f"{ok} verificacoes OK, {len(falhas)} falha(s)")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
