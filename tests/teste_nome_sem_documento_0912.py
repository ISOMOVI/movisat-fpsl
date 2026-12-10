"""09/12, dele ("2 sim"): limpar do NOME o documento escrito nele, SÓ quando é
IGUAL ao documento da ficha (prova por valor). A limpeza mora na semeadura do
Cadastro, senão o espelho do Harmonit põe o número de volta na rodada seguinte.
Escrito ANTES do código (M17.1)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fpsl_weso.painel import cadastro_tabelas as t  # noqa: E402


def test_tira_o_documento_igual_ao_da_ficha():
    assert t.nome_sem_documento("Fabiano Araújo 97193054368 ", "97193054368") == "Fabiano Araújo"


def test_tira_o_documento_formatado():
    assert t.nome_sem_documento("ACME LTDA - 12.345.678/0001-90", "12345678000190") == "ACME LTDA"


def test_numero_diferente_fica():
    n = "PRISCILA DOS SANTOS PEREIRA 34185863845"
    assert t.nome_sem_documento(n, "25010691000135") == n


def test_raiz_do_cnpj_do_mei_fica():
    # A raiz de 8 dígitos faz parte da razão social do MEI: não é "o documento".
    n = "34.933.045 MARTONE ALVES SILVINO"
    assert t.nome_sem_documento(n, "34933045000130") == n


def test_nome_que_e_so_o_documento_nao_vira_vazio():
    assert t.nome_sem_documento("97193054368", "97193054368") == "97193054368"


def test_sem_documento_na_ficha_nao_mexe():
    assert t.nome_sem_documento("Fulano 97193054368", "") == "Fulano 97193054368"
