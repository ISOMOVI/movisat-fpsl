"""Carrega a base de partida (veiculos ativos da WESO, com rastreador e chip) no banco do FPSL interno.
Uso: python3 carregar_base.py <planilha.xls> <clientes_fontes.json> <banco.db> <autor>
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fpsl_interno import nucleo, carga_base

planilha, clientes, banco, autor = sys.argv[1:5]
con = nucleo.abrir(banco)
linhas = carga_base.ler_planilha(planilha)
r = carga_base.carregar(con, linhas, carga_base.mapa_de_clientes(clientes), autor, "weso:" + os.path.basename(planilha))
um = lambda s: con.execute(s).fetchone()[0]
print("linhas na planilha:", len(linhas)); print("resultado:", r)
print("clientes:", um("select count(*) from cliente"), "| com documento:", um("select count(*) from cliente where doc is not null"))
print("veiculos ativos:", um("select count(*) from cliente_veiculo where situacao='ATIVO'"), dict(con.execute("select ident_tipo, count(*) from cliente_veiculo group by 1").fetchall()))
print("com rastreador:", um("select count(*) from equipamento_instalado where rastreador_serie is not null"), "| com chip:", um("select count(*) from equipamento_instalado where chip_iccid is not null"))
print("eventos:", um("select count(*) from evento"))
