"""Faixa de teste da OS no banco do FPSL interno. Uso (na VPS, em ~/fpsl_interno):
    ./venv/bin/python deploy/faixa_de_teste.py abrir     -> as próximas OS nascem de 900.001 em diante
    ./venv/bin/python deploy/faixa_de_teste.py fechar    -> apaga SÓ o que o teste criou e volta a numeração para a do Harmonit
"fechar" apaga: as OS de 900.001 em diante com as filhas; as rodadas de "Gerar do termo" abertas depois do "abrir";
e os veículos que essas rodadas criaram (nunca veículo que já existia). Imprime o que apagou.
"""
import os, shutil, sys
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from fpsl_interno import nucleo, ordem
DADOS = os.path.join(RAIZ, "dados")
con = nucleo.abrir(os.path.join(DADOS, "fpsl_interno.db"))
um = lambda s, a=(): con.execute(s, a).fetchone()[0]
if sys.argv[1:] == ["abrir"]:
    con.execute("UPDATE meta SET valor='900000' WHERE chave='os_numero_base'")
    con.execute("INSERT OR REPLACE INTO meta VALUES ('teste_aberto_em', ?)", (nucleo.agora(),))
    con.commit(); print("faixa de teste aberta: próxima OS =", ordem._proximo(con))
elif sys.argv[1:] == ["fechar"]:
    desde = (con.execute("SELECT valor FROM meta WHERE chave='teste_aberto_em'").fetchone() or [None])[0]
    if not desde: print("a faixa de teste não está aberta"); raise SystemExit(1)
    nums = [r[0] for r in con.execute("SELECT numero FROM os WHERE numero > 900000")]
    for t in ("os_item", "os_tecnico", "os_equipamento", "os_anexo", "os_historico"):
        con.execute(f"DELETE FROM {t} WHERE os > 900000")
    con.execute("DELETE FROM os WHERE numero > 900000")
    for n in nums: shutil.rmtree(os.path.join(DADOS, "anexos_os", str(n)), ignore_errors=True)
    cks = [r[0] for r in con.execute("SELECT id FROM checklist_resposta WHERE cast(numero_os AS INTEGER) > 900000")]
    for k in cks:
        con.execute("DELETE FROM checklist_arquivo WHERE resposta_id=?", (k,)); shutil.rmtree(os.path.join(DADOS, "checklist", str(k)), ignore_errors=True)
    con.execute("DELETE FROM checklist_resposta WHERE cast(numero_os AS INTEGER) > 900000"); con.execute("DELETE FROM checklist_link WHERE os > 900000")
    con.execute("DELETE FROM evento WHERE tipo LIKE 'CHECKLIST_%' AND quando >= ?", (desde,))
    lotes = [r[0] for r in con.execute("SELECT lote FROM operacao_lote WHERE criado_em >= ?", (desde,))]
    criados = [r[0] for r in con.execute("SELECT id FROM evento WHERE tipo='VEICULO_CRIADO' AND quando >= ?", (desde,))]
    vids = [r[0] for r in con.execute("SELECT veiculo_id FROM evento WHERE tipo='VEICULO_CRIADO' AND quando >= ?", (desde,))]
    for v in vids: con.execute("DELETE FROM cliente_veiculo WHERE id=? AND NOT EXISTS (SELECT 1 FROM inventario i WHERE i.veiculo_id=cliente_veiculo.id)", (v,))
    con.execute("DELETE FROM evento WHERE tipo='VEICULO_CRIADO' AND quando >= ?", (desde,))
    for l in lotes: con.execute("DELETE FROM operacao_passo WHERE lote=?", (l,)); con.execute("DELETE FROM operacao_lote WHERE lote=?", (l,))
    con.execute("UPDATE meta SET valor=? WHERE chave='os_numero_base'", (str(ordem.NUMERO_BASE_PADRAO),))
    con.execute("DELETE FROM meta WHERE chave='teste_aberto_em'")
    con.commit()
    print(f"apagado do teste: {len(nums)} OS {nums} · {len(cks)} checklist(s) · {len(lotes)} rodada(s) · {len(vids)} veículo(s) criado(s) no teste")
    print("OS restantes:", um("SELECT count(*) FROM os"), "· veículos:", um("SELECT count(*) FROM cliente_veiculo"), "· próxima OS =", ordem._proximo(con))
else:
    print(__doc__); raise SystemExit(2)
