"""Uma vez: veiculo da base com 'CHASSI...' no lugar da placa vira identificador de chassi (era 'provisorio')."""
import os, sys
sys.path.insert(0, os.path.expanduser("~/fpsl_interno"))
from fpsl_interno import nucleo
c = nucleo.abrir(os.path.expanduser("~/fpsl_interno/dados/fpsl_interno.db"))
n = 0
for vid, ident in c.execute("SELECT id, ident FROM cliente_veiculo WHERE ident_tipo='provisorio' AND ident LIKE 'CHASSI%' AND length(ident) >= 14").fetchall():
    c.execute("UPDATE cliente_veiculo SET ident_tipo='chassi', ident=? WHERE id=?", (ident[6:], vid))
    nucleo.registrar(c, "correcao 14/12 (auditoria)", "IDENTIFICADOR_CORRIGIDO", veiculo_id=vid, de=ident, para=ident[6:], texto="CHASSI escrito no lugar da placa")
    n += 1
c.commit()
print("corrigidos:", n, "|", dict(c.execute("select ident_tipo, count(*) from cliente_veiculo group by 1").fetchall()))
