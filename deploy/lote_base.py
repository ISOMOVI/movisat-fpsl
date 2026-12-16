"""A BASE de TODOS os clientes com veículo ativo (o lote, depois do piloto da Moto Help). 15/12/2026.

    cd ~/fpsl_interno && ./venv/bin/python deploy/lote_base.py --planos      (escreve entrada/planos_weso.txt: os planos que faltam no catálogo)
    cd ~/fpsl_interno && ./venv/bin/python deploy/lote_base.py               (ensaio agregado: nada gravado)
    cd ~/fpsl_interno && ./venv/bin/python deploy/lote_base.py --executar    (grava cliente a cliente; quem falha não derruba os outros)
🚨 O FPSL atual é aberto SÓ PARA LEITURA. Cliente que já tem base é pulado.
"""
import os, sqlite3, sys
from collections import Counter
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from fpsl_interno import base_cliente as bc, nucleo

atual = sqlite3.connect("file:" + os.path.expanduser("~/fpsl_weso/data/fpsl.db") + "?mode=ro", uri=True)
con = nucleo.abrir(os.path.join(os.environ.get("FPSL_INTERNO_DADOS", os.path.join(RAIZ, "dados")), "fpsl_interno.db"))
autor = "carga da base (15/12, lote)"
din = lambda c: f"R$ {c / 100:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

if "--planos" in sys.argv:
    tem = {str(n).upper() for (n,) in con.execute("SELECT nome FROM produto WHERE tipo <> 'produto' AND ativo = 1")}
    nomes = sorted({bc.nome_do_plano(p) for (p,) in con.execute(
        "SELECT DISTINCT e.perfil FROM cliente_veiculo v LEFT JOIN equipamento_instalado e ON e.veiculo_id = v.id WHERE v.situacao = 'ATIVO'")})
    faltam = [n for n in nomes if n.upper() not in tem]
    destino = os.path.join(RAIZ, "entrada", "planos_weso.txt")
    open(destino, "w", encoding="utf-8").write("\n".join(faltam) + ("\n" if faltam else ""))
    print("planos na WESO:", len(nomes), "· faltam no catálogo:", len(faltam), "->", destino)
    for n in faltam: print("   ", n)
    sys.exit()

clientes = [r[0] for r in con.execute("SELECT DISTINCT cliente_chave FROM cliente_veiculo WHERE situacao = 'ATIVO' ORDER BY 1")]
executar = "--executar" in sys.argv
tot = Counter(); tipos = Counter(); falhas = []; sem_plano = Counter()
for chave in clientes:
    if bc.ja_carregada(con, chave):
        tot["clientes_ja_com_base"] += 1
        continue
    try:
        p = bc.montar(con, atual, chave)
        for n in p["planos_sem_codigo"]: sem_plano[n] += 1
        if executar:
            r = bc.carregar(con, atual, chave, autor); con.commit()
        tot["clientes"] += 1
        tot["linhas"] += len(p["linhas"])
        tot["linhas_com_valor"] += sum(1 for l in p["linhas"] if l["valor_cent"] is not None)
        tot["mensal_cent"] += sum(l["valor_cent"] or 0 for l in p["linhas"])
        tot["unidades_rd"] += sum(1 for l in p["linhas"] if l["unidade"][1])
        tot["pendencias"] += len(p["pendencias"])
        tot["clientes_sem_pendencia"] += 0 if p["pendencias"] else 1
        for pe in p["pendencias"]:
            m = pe["motivo"]
            tipos["contrato sem veículo indicado" if m.startswith("contrato sem veículo") else
                  "na WESO sem cobrança na Planilha Lei" if "sem cobrança na Planilha Lei" in m and "está na WESO" in m else
                  "na WESO e fora/rescindida nos termos" if "está na WESO e" in m else
                  "cobrando na Planilha Lei e fora da WESO" if "NÃO está na WESO" in m else
                  "ativa nos termos, fora da WESO e da planilha" if "ativa nos termos" in m else
                  "carnê terminado (entrou com o valor)" if "carnê terminado" in m else
                  "mais de uma linha viva na planilha" if "linhas vivas" in m else
                  "mais de um veículo ativo para a mesma unidade" if "veículos ativos na WESO" in m else "outra"] += 1
    except Exception as e:  # noqa: BLE001 -- um cliente que falha não derruba o lote
        con.rollback(); falhas.append((chave, str(e)[:160]))
print("GRAVADO" if executar else "ENSAIO (nada gravado)")
print("clientes:", tot["clientes"], "· já tinham base:", tot["clientes_ja_com_base"], "· sem nenhuma pendência:", tot["clientes_sem_pendencia"], "· falharam:", len(falhas))
print("linhas mensais:", tot["linhas"], "· com valor e termo:", tot["linhas_com_valor"], "· unidades RD:", tot["unidades_rd"], "· mensal", din(tot["mensal_cent"]))
print("pendências:", tot["pendencias"])
for k, v in tipos.most_common(): print(f"   {v:5d}  {k}")
if sem_plano: print("PLANOS SEM CÓDIGO (clientes afetados):", dict(sem_plano))
for c, e in falhas[:25]: print("   FALHOU", c, "|", e)
um = lambda s: con.execute(s).fetchone()[0]
print("no banco: linhas vigentes", um("SELECT count(*) FROM inventario WHERE situacao='VIGENTE'"), "· mensal", din(um("SELECT coalesce(sum(valor_mensal_cent),0) FROM inventario WHERE situacao='VIGENTE' AND natureza='MENSAL'")),
      "· pendências abertas", um("SELECT count(*) FROM pendencia WHERE resolvida_em IS NULL"),
      "· linha sem termo+linha de origem", um("SELECT count(*) FROM inventario i WHERE NOT EXISTS (SELECT 1 FROM termo_linha l WHERE l.termo=i.termo_entrada AND l.seq=i.seq_entrada)"),
      "· veículos ativos sem linha mensal", um("SELECT count(*) FROM cliente_veiculo v WHERE v.situacao='ATIVO' AND NOT EXISTS (SELECT 1 FROM inventario i WHERE i.veiculo_id=v.id AND i.situacao='VIGENTE')"))
