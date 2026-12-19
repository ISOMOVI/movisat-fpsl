"""SO LEITURA: fotos de atendentes no disco e perfis de cores gravados (18/12, frente do menu)."""
import os, sys
sys.path.insert(0, "/home/claude/movizap_painel")
from movizap import banco
banco.abrir()
for r in banco.varios("SELECT id, foto FROM atendente WHERE foto IS NOT NULL AND ativo ORDER BY id"):
    ex = os.path.exists(r["foto"])
    print("foto", r["id"], ex, os.path.getsize(r["foto"]) if ex else -1, r["foto"][-50:])
for r in banco.varios("SELECT atendente_id, chave, valor, atualizado_em FROM preferencia_atendente WHERE chave IN ('cores','aparencia') ORDER BY atendente_id"):
    print("pref", r["atendente_id"], r["chave"], r["valor"], r["atualizado_em"])
