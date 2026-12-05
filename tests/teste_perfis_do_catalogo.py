"""O catálogo de perfis das Operações, medido SEM rede e SEM banco. 2026-12-04.

🚨 POR QUE ESTE ARQUIVO EXISTE, e é a lição que o criou. A contagem dos perfis
morava só no `teste_operacoes_f1.py`, que é **script de propósito**: ele fala
HTTP com o serviço vivo para provar a tranca da tela. Por isso o `conftest` não
o coleta -- e por isso a trava `len(PERFIS) == 12` **nunca reprovou nada em
suíte**. Quando os perfis 13 e 14 entraram em 04/12, só rodando o script à mão
alguém saberia.

⚠️ E A SAÍDA ERRADA SERIA TORNAR O SCRIPT COLETÁVEL: aí o `pytest` passaria a
bater HTTP no serviço de produção a cada rodada. O certo é a contagem morar num
teste que não precisa de ninguém -- este.

O que aqui se mede: só o que é dado do catálogo. Nada de rota, nada de tela.
"""
from fpsl_weso.painel import operacoes_config as cfg


def test_sao_catorze_perfis():
    """🆕 04/12: 13 = Manutenção com Upgrade, 14 = Venda."""
    assert len(cfg.PERFIS) == 14, sorted(cfg.PERFIS)


def test_com_termo_e_sem_termo():
    # A Venda tem termo (o comprovante de venda); o Upgrade de tecnologia não,
    # igual à Manutenção com troca de que ele é gêmeo.
    assert (len(cfg.com_termo()), len(cfg.sem_termo())) == (10, 4), (
        sorted(cfg.com_termo()), sorted(cfg.sem_termo()))


def test_tres_perfis_com_recipiente():
    assert sorted(cfg.com_recipiente()) == [
        "manutencao_troca", "manutencao_upgrade", "upgrade"]


def test_etapa_de_placa_so_perfil_que_tem_placa():
    """🚨 Perfil sem placa não declara etapa de placa, e o que tem declara uma
    das três conhecidas. Aceitar `None` para todos afrouxaria os 13."""
    for nome, p in cfg.PERFIS.items():
        assert p.get("label"), nome
        if p.get("sem_placas"):
            assert not p.get("etapa_placas"), nome
        else:
            assert p.get("etapa_placas") in cfg.ETAPA_PLACAS, (
                nome, p.get("etapa_placas"))


def test_upgrade_de_tecnologia_e_gemeo_da_troca():
    """🔵 *"É identico ao 'Manutenção com troca'"*. O teste mede IDÊNTICO:
    as duas únicas diferenças permitidas são as que ele nomeou, mais o sufixo
    do recipiente, que existe para os nomes não colidirem."""
    troca = cfg.PERFIS["manutencao_troca"]
    upg = cfg.PERFIS["manutencao_upgrade"]
    diferentes = {k for k in set(troca) | set(upg)
                  if troca.get(k) != upg.get(k)}
    assert diferentes == {"label", "descricao_template", "placa_teste_sufixo"}, (
        sorted(diferentes))
    assert "MANUTENÇÃO COM UPGRADE" in upg["descricao_template"]
    assert "MANUTENÇÃO COM TROCA" not in upg["descricao_template"]


def test_venda_tem_o_tipo_e_o_problema_da_os_real():
    """📏 Os dois ids saíram da OS 17197, a venda real. 🔵 E o problema é o
    que ELE escolheu em 04/12: ENTREGA MATERIAL, não 'VENDA'."""
    v = cfg.PERFIS["venda"]
    assert v["tipo_id"] == 1784      # "Solicitação do Cliente", não o 1783
    assert v["problema_id"] == 7549  # ENTREGA MATERIAL
    assert v["situacao_id"] == cfg.SITUACAO_NOVA_ID
    # 🚨 Sem produto fixo: ele sai do código do item do termo.
    assert "produto_servico_id" not in v


def test_ressarcimento_nasce_em_pendente_movisat():
    """🔵 04/12: *"a do OP deve ir para 'pendente movisat'"*.

    🚨 A trava é aqui porque o checklist dos 4 itens (migração 128 do MoviZap)
    é chaveado pela situação REAL da OS: voltando para 15746, os itens que ele
    pediu em 03/12 somem da tela sem nenhum erro aparecer.
    """
    assert cfg.SITUACAO_PENDENTE_MOVISAT_ID == 16487
    for nome in ("ressarcimento_sem_termo", "ressarcimento_com_termo"):
        assert cfg.PERFIS[nome]["situacao_id"] == 16487, nome
