"""E1 (09/12): leitura do registro e o interruptor da devolução ao estoque na
WESO quando a OS de retirada chega a "Atendimento finalizado".
Regra e desenho em `fpsl_weso/painel/retirada_weso.py`."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from fpsl_weso import storage
from fpsl_weso.painel import retirada_weso as rw
from fpsl_weso.painel.auth import requer_aba

router = APIRouter(prefix="/painel/api/retirada-weso", tags=["retirada-weso"])


class Interruptor(BaseModel):
    ativa: bool


async def _ativa() -> bool:
    return (await storage.get_config(rw.FLAG, "0")) in ("1", "true", "sim")


@router.get("")
async def ler(_=Depends(requer_aba("operacoes"))):
    """O interruptor e o que a automação fez (ou simulou), do mais novo ao mais antigo."""
    return {"ativa": await _ativa(), "registro": await rw.registro()}


@router.put("/interruptor")
async def ligar(entrada: Interruptor, _=Depends(requer_aba("config"))):
    """🚨 Nasce DESLIGADO; ligar é decisão dele."""
    await storage.set_config(rw.FLAG, "1" if entrada.ativa else "0")
    return {"ativa": await _ativa()}


@router.post("/rodar-agora")
async def rodar_agora(usuario: dict = Depends(requer_aba("operacoes"))):
    return await rw.rodar(por=usuario.get("login") or "painel")
