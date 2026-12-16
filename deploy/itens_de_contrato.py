"""Os nomes de item de contrato (`vinculo_item`) que ainda não têm código do catálogo. 16/12/2026.

    cd ~/fpsl_interno && ./venv/bin/python deploy/itens_de_contrato.py            (lista e grava entrada/itens_contrato_sem_codigo.txt)
🔵 Dele, 15/12, sobre os 34 sem código: "crie como fez dos demais, na mesma lógica".
Primeiro casa pelo NOME com o que o catálogo já tem (sem acento, sem caixa, sem espaço dobrado): só o que não casar vai para o
arquivo, uma linha `tipo|cobranca|nome`, para `criar_itens_de_contrato.py` (venv do MoviZap) criar. Só leitura no banco.
"""
import os, sqlite3, sys, unicodedata
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)


def chave(s) -> str:
    s = "".join(c for c in unicodedata.normalize("NFD", str(s or "")) if unicodedata.category(c) != "Mn")
    return " ".join(s.upper().split())


def classificar(nome: str) -> tuple:
    """(tipo, cobrança) pelo nome. Só o que o nome DIZ; o resto fica com a cobrança a definir."""
    k = chave(nome)
    if k.startswith(("ADICIONAL", "MENSALIDADE")):
        return "adicional", "mensal"
    if k.startswith(("PLANO", "PACOTE")):
        return "servico", "mensal"
    if k.startswith("INSTALACAO"):
        return "servico", "unica"
    return "servico", ""


if __name__ == "__main__":
    con = sqlite3.connect("file:" + os.path.join(RAIZ, "dados", "fpsl_interno.db") + "?mode=ro", uri=True)
    cat = {}
    for codigo, nome, tipo in con.execute("SELECT codigo, nome, tipo FROM produto WHERE ativo = 1 ORDER BY (tipo = 'produto'), codigo"):
        cat.setdefault(chave(nome), (codigo, tipo))
    sem = [r[0] for r in con.execute("SELECT DISTINCT nome_contrato FROM vinculo_item WHERE codigo IS NULL ORDER BY 1")]
    casam, criar = [], []
    for n in sem:
        (casam if chave(n) in cat else criar).append(n)
    print("vínculos sem código:", len(sem), "· já existem no catálogo pelo nome:", len(casam), "· a criar:", len(criar))
    for n in casam:
        print("   existe:", cat[chave(n)][0], "|", n)
    destino = os.path.join(RAIZ, "entrada", "itens_contrato_sem_codigo.txt")
    with open(destino, "w", encoding="utf-8") as f:
        for n in criar:
            t, c = classificar(n)
            f.write(f"{t}|{c}|{n}\n")
            print(f"   criar: {t} · {c or 'cobrança a definir'} | {n}")
    print("gravado:", destino)
