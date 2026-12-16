"""O que `operacoes_os.py` pede ao `operacoes_equipamentos` do FPSL atual, respondido pela BASE INTERNA. 14/12/2026.

As funções PURAS (chave, série para a descrição, placa de teste, regra do RB, série que
entra) são transcritas sem mudança do original (`fpsl_weso/painel/operacoes_equipamentos.py`).
As que LIAM a WESO (cache ou rede) leem aqui o `equipamento_instalado` do FPSL interno,
carregado da planilha da WESO -- e por isso nunca esperam rede nem falham por ela.
🚨 "None é NÃO SEI, nunca não tem": a mesma régua do original.
"""
import re, sqlite3

from .. import nucleo

BANCO = None            # o serviço põe o caminho do banco aqui ao subir

MARCADOR_NAO_LOCALIZADO = "série não localizada"
MARCADOR_SERIE_A_PREENCHER = "NUMERO DE SERIE"
MARCADOR_MODELO = "modelo nao localizado"
MODELO_COM_RFID = {
    "SUNTECH ST340": "Suntech ST340RB",
}


def _chave(placa: str) -> str:
    return re.sub(r"\s+", "", str(placa or "")).upper()


def chave(placa: str) -> str:
    return _chave(placa)


def serie_de(seriais: dict, placa: str) -> str:
    """Texto pronto para a descricao da OS."""
    return seriais.get(_chave(placa)) or MARCADOR_NAO_LOCALIZADO


def placa_teste(placa: str, sufixo: str) -> str:
    base = re.sub(r"\s+", "", str(placa or "").upper())
    return f"{base}{sufixo}" if base else ""


def chave_recipiente(placa: str, sufixo: str) -> str:
    base = _chave(placa)
    return f"{base}{_chave(sufixo)}" if base else ""


def tem_leitor_rfid(materiais: list) -> bool:
    return any("RFID" in str(m.get("descricao") or "").upper() for m in materiais or [])


def modelo_efetivo(modelo: str | None, tem_rfid: bool = False) -> str:
    if not modelo:
        return MARCADOR_MODELO
    if tem_rfid:
        alvo = MODELO_COM_RFID.get(modelo.strip().upper())
        if alvo:
            return alvo
    return modelo


def serie_que_entra(perfil: dict, recipientes: dict, placa: str) -> str:
    if not perfil.get("placa_teste_sufixo"):
        return ""
    d = (recipientes or {}).get(_chave(placa)) or {}
    return d.get("serie") or MARCADOR_SERIE_A_PREENCHER


# ------------------- leitura: a base interna no lugar da WESO -------------------
def _da_base(placa: str) -> dict | None:
    """{descricao, modelo, serie} do veículo ATIVO com esta placa, ou None quando não está na base."""
    k = nucleo.chave_placa(placa)
    if not k or not BANCO:
        return None
    con = sqlite3.connect(BANCO, timeout=15)
    try:
        r = con.execute("""SELECT v.descricao, e.rastreador_modelo, e.rastreador_serie FROM cliente_veiculo v LEFT JOIN equipamento_instalado e ON e.veiculo_id=v.id
                           WHERE v.ident=? AND v.situacao='ATIVO' ORDER BY (e.rastreador_serie IS NOT NULL) DESC LIMIT 1""", (k,)).fetchone()
    finally:
        con.close()
    return None if not r else {"descricao": r[0] or None, "modelo": r[1] or None, "serie": r[2] or None}


def descricao_da_placa(placa: str) -> str | None:
    return (_da_base(placa) or {}).get("descricao")


def modelo_da_placa(placa: str) -> str | None:
    return (_da_base(placa) or {}).get("modelo")


async def buscar_seriais(placas: list, falhas: list | None = None) -> dict:
    saida = {}
    for p in placas:
        d = _da_base(p)
        if d and d.get("serie"):
            saida[_chave(p)] = d["serie"]
    return saida


async def dados_das_placas(placas: list, falhas: list | None = None) -> dict:
    saida = {}
    for p in placas:
        d = _da_base(p)
        if d:
            saida[_chave(p)] = d
    return saida


async def completar_do_vivo(placas: list, dados: dict, falhas: list | None = None) -> dict:
    """No original, placa fora do cache ia à WESO ao vivo. Aqui a base é local: completa o que faltar dela."""
    dados = dict(dados or {})
    for p in placas:
        if _chave(p) not in dados:
            d = _da_base(p)
            if d:
                dados[_chave(p)] = d
    return dados
