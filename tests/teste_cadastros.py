"""O modulo CADASTROS (`CAD_2.1` a `CAD_2.4`). 03/12/2026.

Estrutura pedida por ele em 03/12. Plano: `Desktop\\FinCont_Estrutura_0312.md`,
FASE 5.

🚨 O QUE ESTE TESTE GUARDA, e cada item e uma coisa que ja deu errado antes
neste projeto ou que da errado calada:

1. **A tranca e do modulo.** As 4 telas dividem `cadastros`: quem tem, abre as
   quatro; quem tem outra coisa leva **403** nas quatro. A E3 e por MODULO.
2. **O documento se casa por DIGITO, nunca por texto.** O espelho do Harmonit
   guarda `12.345.678/0001-99` e o `contrato_cliente` guarda limpo. Comparar
   como texto nao casaria NENHUM dos 731, e o erro seria mudo -- a tela diria
   "sem contrato" para a base inteira.
3. **Semear nao atropela quem editou a mao.** Ficha com `fonte='manual'` fica
   como esta. Semear por cima apagaria a correcao de quem corrigiu.
4. **Semear e idempotente.** A segunda passada nao duplica nem recria.
5. **O que ficou fora do teto se conta.** Lista cortada em silencio mente
   sobre o tamanho da base.
6. **A ficha mostra as TRES fontes lado a lado**, sem fundir: fundir escolheria
   sozinho qual delas ganha, e essa escolha e a decisao que a escrita
   bicondicional (E1) ainda espera dele.
7. **Nenhuma rota escreve no Harmonit.** A E1 esta decidida e nao esta no ar;
   o teste varre o fonte do router atras de `harmonit_post`/`harmonit_put`.

🔵 Nao fala com a rede: o `/espelho/atualizar` e o unico que falaria, e ele nao
e exercitado aqui -- `teste_roteadores_painel` prende a tranca dele.

Roda na VPS:  venv/bin/python tests/teste_cadastros.py
"""
import pathlib
import sqlite3
import sys
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

TMP = tempfile.mkdtemp(prefix="cadastros_")
DB = str(pathlib.Path(TMP) / "fpsl_teste.db")

from fpsl_weso import storage                                        # noqa: E402

# 🚨 `Path`, NAO TEXTO. `storage._connect` faz `DB_PATH.parent.mkdir(...)`, e
# com uma string isso estoura `AttributeError` DENTRO da rota -- que vira 500
# com `KeyError` na asserção, bem longe da causa. Os testes vizinhos poem uma
# string aqui e nunca percebem porque nao chamam `storage.get_config`; este
# chama, porque o interruptor da escrita mora em `config`.
storage.DB_PATH = pathlib.Path(DB)

from fpsl_weso.painel import cadastro_tabelas as ct                  # noqa: E402

ok, falhas = 0, []


def checar(nome, esperado, obtido):
    global ok
    if esperado == obtido:
        ok += 1
        print(f"  OK   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome}: esperado {esperado!r}, obtido {obtido!r}")


# 🚨 O ESPELHO GUARDA FORMATADO E O CONTRATO GUARDA LIMPO -- e de proposito que
# a semente reproduz os dois jeitos: e isso que o item 2 mede.
CNPJ_FORMATADO = "12.345.678/0001-99"
CNPJ_LIMPO = "12345678000199"
CNPJ_SO_CONTRATO = "98765432000111"


def semear():
    with sqlite3.connect(DB) as conn:
        ct.criar(conn)
        ct.migrar(conn)
        # ⚠️ `config` ENTRA NA SEMENTE porque o interruptor da escrita mora
        # nela. Sem a tabela, `storage.get_config` estoura e a rota responde
        # 500 -- foi o que aconteceu na primeira rodada deste bloco. 🚨 E ela
        # nasce VAZIA de propósito: o caso que mais importa e "a chave nao
        # existe", que tem de valer DESLIGADO.
        # ⚠️ AS TRES COLUNAS, como em producao: `set_config` grava
        # `atualizado_em`, e uma tabela com duas colunas da 500 no PUT do
        # interruptor -- erro de FIXTURE que parece erro de rota. Fixture que
        # nao e a tabela de verdade e duplo que cobre a regra.
        conn.execute("""CREATE TABLE IF NOT EXISTS config
                        (chave TEXT PRIMARY KEY, valor TEXT, atualizado_em TEXT)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS contrato_cliente (
            cnpj TEXT PRIMARY KEY, nome TEXT NOT NULL, nome_fonte TEXT NOT NULL,
            atualizado_em TEXT NOT NULL, atualizado_por TEXT)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS harmonit_clientes (
            id INTEGER PRIMARY KEY, nome TEXT, nome_fantasia TEXT,
            codigo_cliente TEXT, situacao_desc TEXT, situacao_id INTEGER,
            cnpj_cpf TEXT, tipo_pessoa INTEGER, ativo INTEGER, bloqueado INTEGER,
            cep TEXT, endereco TEXT, numero TEXT, bairro TEXT, cidade TEXT,
            uf TEXT, email TEXT, importado_em TEXT NOT NULL)""")
        conn.execute("""INSERT INTO harmonit_clientes
            (id, nome, nome_fantasia, situacao_desc, cnpj_cpf, tipo_pessoa,
             ativo, cidade, uf, email, importado_em)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (4242, "zz Empresa do Espelho", "Espelho", "Ativo", CNPJ_FORMATADO,
             1, 1, "Sao Paulo", "SP", "espelho@exemplo.test", "2026-12-03T10:00:00"))
        for cnpj, nome in ((CNPJ_LIMPO, "zz Empresa do Contrato"),
                           (CNPJ_SO_CONTRATO, "zz So no Contrato")):
            conn.execute("""INSERT OR REPLACE INTO contrato_cliente
                (cnpj, nome, nome_fonte, atualizado_em) VALUES (?,?,?,?)""",
                (cnpj, nome, "carga", "2026-12-03"))
        conn.execute("""CREATE TABLE IF NOT EXISTS painel_usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT, login TEXT, senha_hash TEXT,
            admin INTEGER DEFAULT 0, ativo INTEGER DEFAULT 1, criado_em TEXT,
            abas TEXT NOT NULL DEFAULT '[]', owner INTEGER DEFAULT 0,
            email TEXT, google_sub TEXT)""")
        conn.execute("""INSERT INTO painel_usuarios
            (login, senha_hash, ativo, owner, abas, criado_em)
            VALUES ('zz_dono','x',1,1,'[]','2026-12-03')""")
        conn.execute("""INSERT INTO painel_usuarios
            (login, senha_hash, ativo, owner, abas, criado_em)
            VALUES ('zz_magro','x',1,0,'["operacoes","receita"]','2026-12-03')""")


semear()

from fastapi.testclient import TestClient                            # noqa: E402
import main as app_main                                              # noqa: E402
from fpsl_weso.painel import auth as _auth                           # noqa: E402

cliente = TestClient(app_main.app)
PREFIXO = "/painel/api/cadastros"


def como(abas):
    app_main.app.dependency_overrides[_auth.get_usuario_painel] = lambda: {
        "id": 1, "login": "zz_teste", "email": "zz@movisat.com.br",
        "owner": False, "abas": list(abas)}


print("\n[1] a tranca e do MODULO: `cadastros` abre as quatro")
como(["cadastros"])
for caminho in ("/resumo", "/empresas", "/parceiros", "/interno"):
    checar(f"{caminho} responde 200", 200, cliente.get(PREFIXO + caminho).status_code)

print("\n[2] e quem nao tem `cadastros` leva 403 nas quatro")
# ⚠️ `operacoes` e a permissao que 7 das 9 contas tem; `financeiro` e a do
# dinheiro. Nenhuma das duas pode abrir cadastro -- se abrisse, a E3 teria
# dado o cadastro inteiro de carona.
for aba in ("operacoes", "financeiro"):
    como([aba])
    for caminho in ("/resumo", "/empresas", "/parceiros", "/interno"):
        checar(f"`{aba}` leva 403 em {caminho}", 403,
               cliente.get(PREFIXO + caminho).status_code)

print("\n[3] semear: o documento se casa por DIGITO, nao por texto")
como(["cadastros"])
r = cliente.post(PREFIXO + "/empresas/semear")
checar("semear responde 200", 200, r.status_code)
d = r.json()
# 🚨 O ESPELHO TRAZ UM CNPJ FORMATADO E O CONTRATO O MESMO, LIMPO. Se o casamento
# fosse por texto, sairiam DUAS fichas do mesmo cliente.
checar("1 ficha veio do espelho", 1, d["criadas"]["harmonit"])
checar("e so 1 veio do contrato (a outra ja existia pelo espelho)",
       1, d["criadas"]["contrato"])
checar("total de fichas: 2, nao 3", 2, d["resumo"]["empresas"]["total"])

r = cliente.get(PREFIXO + f"/empresas/{CNPJ_LIMPO}")
checar("a ficha do cliente duplo abre", 200, r.status_code)
f = r.json()
checar("e ela tem o id do Harmonit", 4242, f["harmonit_id"])

print("\n[4] a ficha mostra as TRES fontes lado a lado, sem fundir")
checar("o que o contrato diz vem separado", "zz Empresa do Contrato",
       (f.get("no_contrato") or {}).get("nome"))
checar("o que o Harmonit diz vem separado", "zz Empresa do Espelho",
       (f.get("no_harmonit") or {}).get("nome"))
# 🚨 A ficha do FPSL ficou com o nome do ESPELHO (foi ele quem a criou), e o do
# contrato continua visivel ao lado. Fundir os dois escolheria sozinho qual
# ganha -- e essa escolha e a decisao que a E1 ainda espera dele.
checar("e a ficha do FPSL diz de onde veio", "harmonit", f["fonte"])

print("\n[5] editar a mao marca a ficha, e semear NAO a atropela")
r = cliente.post(PREFIXO + "/empresas", json={
    "cnpj": CNPJ_FORMATADO, "razao": "zz Nome Corrigido A Mao",
    "cidade": "Santos", "uf": "SP"})
checar("gravou", 200, r.status_code)
checar("a ficha passou a dizer que foi digitada aqui", "manual", r.json()["fonte"])
checar("e o nome e o que a pessoa escreveu", "zz Nome Corrigido A Mao",
       r.json()["razao"])

r2 = cliente.post(PREFIXO + "/empresas/semear").json()
checar("semear preservou 1 ficha manual", 1, r2["preservadas_manuais"])
depois = cliente.get(PREFIXO + f"/empresas/{CNPJ_LIMPO}").json()
checar("e o nome corrigido continua la", "zz Nome Corrigido A Mao", depois["razao"])

print("\n[6] semear e idempotente")
checar("a 2a passada nao criou do espelho", 0, r2["criadas"]["harmonit"])
checar("nem do contrato", 0, r2["criadas"]["contrato"])
checar("e o total continua 2", 2, r2["resumo"]["empresas"]["total"])

print("\n[7] o resumo conta por fonte e acusa quem o contrato tem e a ficha nao")
res = cliente.get(PREFIXO + "/resumo").json()
checar("por fonte soma o total", res["empresas"]["total"],
       sum(res["empresas"]["por_fonte"].values()))
checar("nenhum cliente do contrato ficou sem ficha", 0, res["empresas"]["sem_ficha"])
checar("o espelho diz quantas linhas tem", 1, res["espelho"]["linhas"])

print("\n[8] parceiros: o FPSL e dono, e o documento repetido e recusado")
r = cliente.post(PREFIXO + "/parceiros",
                 json={"razao": "zz Fornecedor", "cnpj": "11.222.333/0001-44",
                       "tipo": "fornecedor"})
checar("cadastrou", 200, r.status_code)
checar("e ele aparece na lista", 1, r.json()["lista"]["total"])
r = cliente.post(PREFIXO + "/parceiros",
                 json={"razao": "zz Outro", "cnpj": "11222333000144"})
# 🚨 O MESMO DOCUMENTO EM DOIS FORMATOS E O MESMO DOCUMENTO. Sem a limpeza, os
# dois entrariam e a base teria o fornecedor duas vezes, com nomes diferentes.
checar("o mesmo documento noutro formato e recusado", 409, r.status_code)
checar("e a recusa diz qual documento", True,
       "11222333000144" in r.json().get("detail", ""))
# ⚠️ Parceiro SEM documento entra: exigir documento deixaria de fora a pessoa
# fisica que chega sem CPF, e o indice unico e PARCIAL por isso.
r = cliente.post(PREFIXO + "/parceiros", json={"razao": "zz Sem Documento"})
checar("parceiro sem documento entra", 200, r.status_code)
r = cliente.post(PREFIXO + "/parceiros", json={"razao": "zz Sem Documento 2"})
checar("e um segundo sem documento tambem", 200, r.status_code)

print("\n[9] sem razao social nao se cadastra nada")
checar("empresa sem razao e recusada", 400,
       cliente.post(PREFIXO + "/empresas", json={"cnpj": "1"}).status_code)
checar("empresa sem documento e recusada", 400,
       cliente.post(PREFIXO + "/empresas", json={"razao": "zz"}).status_code)
checar("parceiro sem razao e recusado", 400,
       cliente.post(PREFIXO + "/parceiros", json={"cnpj": "1"}).status_code)

print("\n[10] interno: mostra, e NAO mexe")
d = cliente.get(PREFIXO + "/interno").json()
checar("lista as 2 contas semeadas", 2, d["total"])
dono = next(p for p in d["pessoas"] if p["owner"])
checar("o owner vem marcado", True, dono["owner"])
magro = next(p for p in d["pessoas"] if not p["owner"])
# 🚨 `receita` MORREU NA E3, e a conta antiga ainda a guarda na coluna `abas`.
# A tela ACUSA em vez de descartar calada -- descartar e o certo em
# `normalizar`, mas numa tela de inventario seria esconder o que ha para
# arrumar.
checar("permissao gravada que nao existe mais vem marcada",
       [("operacoes", True), ("receita", False)],
       [(x["id"], x["conhecida"]) for x in magro["permissoes"]])
# 🆕 03/12, dele: *"a tela de interno deve ser baseada no Movizap -- ajuste e
# cruze os dados"*. A tela cruza conta de painel com atendente, PELO E-MAIL.
#
# 🚨 A CHAVE FOI MEDIDA, nao escolhida: 📏 nas 9 contas do painel contra os 11
# atendentes, e-mail casa **9 de 9** e login casa **7 de 9** (`admin` do FPSL e
# `owner` no MoviZap; `Karla` e `financeiro`). Esta asserção prende a chave,
# porque trocar para login perderia essas duas pessoas em silencio.
checar("o cruzamento e pelo e-mail", "email", d["movizap"]["cruzar_por"])
# ⚠️ Ponte caida nao estoura e nao mente: `ligada: False` COM motivo. O teste
# nao exige a ponte de pe -- exige que o estado dela seja dito.
checar("o estado da ponte vem dito", True,
       isinstance(d["movizap"]["ligada"], bool)
       and (d["movizap"]["ligada"] or bool(d["movizap"]["motivo"])))
checar("cada pessoa carrega o par do MoviZap (ou None)", True,
       all("movizap" in p for p in d["pessoas"]))
checar("e os achados dizem QUEM", True,
       all(a.get("quem") and a.get("detalhe") for a in d["achados"]))

# 🚨 OS QUATRO DESENCONTROS, provados com dado MONTADO AQUI.
#
# 🔴 A primeira versao desta trava exigia que houvesse um "e-mail repetido" nos
# achados -- e ele existe na base de PRODUCAO (`Caio` e `Thiago` no mesmo
# `thiago@movisat.com.br`), nao na fixture. Verde dependia do banco de
# producao: no dia em que ele consertasse o cadastro, a suite ficaria vermelha
# **por causa do conserto**. Teste nao mede producao.
from fpsl_weso.painel import movizap_ponte as mzp  # noqa: E402

_mz = {"ligada": True, "atendentes": [
    {"id": 1, "login": "owner", "nome": "Iago", "email": "a@x.com",
     "ativo": True, "times": [], "jornada_faixas": 5},
    {"id": 2, "login": "Relison", "nome": "Relison", "email": "r@x.com",
     "ativo": True, "times": [], "jornada_faixas": 5},
    {"id": 3, "login": "Fabio", "nome": "Fabio", "email": "f@x.com",
     "ativo": False, "times": [], "jornada_faixas": 0},
]}
_pessoas = [
    {"login": "admin", "email": "A@X.com", "ativo": True},   # casa, caixa alta
    {"login": "dup1", "email": "d@x.com", "ativo": True},    # e-mail repetido
    {"login": "dup2", "email": "d@x.com", "ativo": True},
    {"login": "sem", "email": None, "ativo": True},          # sem e-mail
    {"login": "fab", "email": "f@x.com", "ativo": True},     # estado diferente
]
_c = mzp.cruzar([dict(p) for p in _pessoas], _mz)
_tipos = {}
for _a in _c["achados"]:
    _tipos.setdefault(_a["tipo"], []).append(_a["quem"])

# ⚠️ O e-mail casa IGNORANDO CAIXA: `A@X.com` no painel e `a@x.com` no MoviZap
# sao a mesma pessoa, e o MoviZap ja trata login assim (`lower(login)` unico).
checar("casa ignorando a caixa do e-mail", "owner",
       (_c["pessoas"][0]["movizap"] or {}).get("login"))
checar("e-mail repetido acusa as DUAS contas", ["dup1", "dup2"],
       sorted(_tipos.get("e-mail repetido", [])))
checar("conta sem e-mail e nomeada", ["sem"], _tipos.get("sem e-mail"))
checar("conta sem atendente e nomeada", True,
       "dup1" in _tipos.get("sem atendente", []))
# 🚨 ATIVO DE UM LADO E INATIVO DO OUTRO e o caso que da ou tira acesso sem
# ninguem perceber, e passava calado enquanto as duas listas viviam em telas
# separadas.
checar("estado diferente e nomeado", ["fab"], _tipos.get("estado diferente"))
# 🚨 E QUEM SO EXISTE NO MOVIZAP APARECE. A tela nasceu do lado do FPSL; sem
# isto, pessoa que atende e nao tem conta de painel ficaria de fora da lista
# que existe justamente para achar isso.
checar("so no MoviZap entra na lista", ["Relison"],
       [a["login"] for a in _c["so_no_movizap"]])
checar("e e nomeado nos achados", ["Relison"], _tipos.get("só no MoviZap"))
# ⚠️ Nenhuma rota de escrita de conta neste router: criar conta e conceder
# permissao continuam na CFG_2.1, guardadas por `get_owner_painel`. Rota aqui
# daria a quem tem `cadastros` o poder de conceder permissao a si mesmo.
_rotas = {r.path for r in app_main.app.routes if hasattr(r, "path")}
checar("nao ha rota de escrita de usuario no modulo", [],
       [p for p in _rotas if p.startswith(PREFIXO) and "usuario" in p])

print("\n[11] a escrita no Harmonit: nasce DESLIGADA e so uma porta a liga")
# 🔵 Decisao dele, 03/12: *"a escrita de volta ja sobe, mas nasce desligada"*.
# 🚨 AUSENCIA DE CHAVE E DESLIGADO. Banco novo nao tem a linha em `config`, e
# e exatamente ai que uma escrita em ERP de terceiro nao pode "assumir" que
# esta liberada. Falha fechado.
from fpsl_weso.painel import cadastro_harmonit as harm                # noqa: E402
checar("chave ausente = desligada", False, harm.ligada(None))
checar("texto vazio = desligada", False, harm.ligada(""))
checar("lixo = desligada", False, harm.ligada("talvez"))
checar("`true` liga", True, harm.ligada("true"))
checar("`TRUE` tambem", True, harm.ligada("TRUE"))

como(["cadastros"])
checar("a tela ve o interruptor", 200, cliente.get(PREFIXO + "/interruptor").status_code)
checar("e ele nasce desligado", False,
       cliente.get(PREFIXO + "/interruptor").json()["ligada"])
# 🚨 LER E DE QUEM TEM `cadastros`, MUDAR E DE QUEM TEM `config` -- a mesma
# regua do interruptor do espelho do faturado e da auditoria da CTR. Quem
# opera cadastro nao precisa ligar escrita em ERP de outra empresa.
checar("quem tem so `cadastros` NAO liga", 403,
       cliente.put(PREFIXO + "/interruptor", json={"ligada": True}).status_code)
# ⚠️ E com a escrita desligada, enviar e recusado com a CAUSA -- nao com 500
# nem com silencio.
r = cliente.post(PREFIXO + f"/empresas/{CNPJ_LIMPO}/enviar")
checar("enviar com a escrita desligada da 409", 409, r.status_code)
checar("e a recusa diz que esta desligada", True,
       "desligada" in r.json().get("detail", ""))

print("\n[11a] o veredito sai do TOTAL DA BASE, nunca do HTTP 200")
# 🚨 O CORACAO DA TRAVA, e e funcao pura de propósito: da para exercitar os
# quatro desfechos sem tocar na base de ninguem. Em 27/07 um `PUT` com 200
# criou 88 veiculos -- o codigo de resposta nao distingue criar de atualizar,
# o tamanho da base distingue.
checar("atualizacao que nao mexeu no total: atualizou",
       "atualizou", harm.julgar(False, 960, 960)["veredito"])
checar("ATUALIZACAO QUE FEZ A BASE CRESCER: DUPLICOU",
       "DUPLICOU", harm.julgar(False, 960, 961)["veredito"])
checar("criacao que somou 1: criou", "criou", harm.julgar(True, 960, 961)["veredito"])
checar("criacao que nao somou: nao criou",
       "nao criou", harm.julgar(True, 960, 960)["veredito"])
checar("criacao que somou 3: suspeito",
       "suspeito", harm.julgar(True, 960, 963)["veredito"])
# ⚠️ SEM CONTADOR NAO HA PROVA, e `None` nao e zero: dizer "atualizou" sem a
# contagem seria afirmar o que nao se mediu.
checar("sem contador antes: sem prova", "sem prova", harm.julgar(False, None, 960)["veredito"])
checar("sem contador depois: sem prova", "sem prova", harm.julgar(False, 960, None)["veredito"])

print("\n[11b] o payload se monta sobre o que o ERP TEM, nao sobre a ficha")
# 🚨 A FICHA DO FPSL NAO CONHECE `ie`, `rg`, `im`, `codigo` NEM
# `situacaoClienteId`. Mandar sem eles os apagaria: campo ausente o ERP trata
# como vazio, nao como "nao mexa". Este e o 27/07 em outra roupa.
_no_erp = {
    "id": 30697, "nome": "FW DISTRIBUIDORA LTDA", "nomeFantasia": "FURACAO",
    "codigoCliente": "1371100", "situacaoClienteId": 331, "tipoPessoa": 1,
    "rg": "", "im": "143195-1", "ie": "244753530118",
    "dataCadastro": "2017-11-16T00:00:00",
    "enderecoPrincipal": {"cep": "13051110", "codigoIBGE": "3509502",
                          "endereco": "Rua Altino Arantes", "numero": "1250",
                          "bairro": "Jd. do Lago II", "complemento": None,
                          "cidade": "Campinas", "uf": "SP",
                          "cidadeEstrangeiroId": None},
    "contatoPrincipal": {"email": "sac@furacao.com.br",
                         "telefone": {"ddd": "19", "ddi": "55", "phone": "21013000"},
                         "telefone2": {"ddd": None, "ddi": "55", "phone": None},
                         "celular": {"ddd": None, "ddi": "55", "phone": None}},
}
_ficha = {"cnpj": "08897417000291", "harmonit_id": 30697, "tipo_pessoa": 1,
          "razao": "FW DISTRIBUIDORA LTDA", "fantasia": "FURACAO NOVO",
          "cidade": "", "uf": "", "email": None, "cep": None,
          "endereco": None, "numero": None, "bairro": None}
_p = harm.montar_payload(_no_erp, _ficha, criar=False)
checar("o `ie` do ERP sobrevive", "244753530118", _p["ie"])
checar("o `im` tambem", "143195-1", _p["im"])
checar("e o `codigo` -- que na ESCRITA nao se chama `codigoCliente`",
       "1371100", _p["codigo"])
checar("a situacao nao e zerada", 331, _p["situacaoClienteId"])
checar("o que o FPSL mudou vai", "FURACAO NOVO", _p["nomeFantasia"])
# 🚨 CAMPO EM BRANCO NAO APAGA. A pessoa deixar a cidade vazia na tela nao e
# o gesto de limpar a cidade no ERP -- apagar se faz de propósito.
checar("cidade vazia na ficha NAO apaga a do ERP", "Campinas", _p["enderecoPrincipal"]["cidade"])
checar("email nulo na ficha NAO apaga o do ERP",
       "sac@furacao.com.br", _p["contatoPrincipal"]["email"])
# ⚠️ O telefone e objeto `{ddd, ddi, phone}`; mandar `null` no lugar poderia
# apagar o contato inteiro.
checar("o telefone vai como objeto, nao nulo",
       {"ddd": "19", "ddi": "55", "phone": "21013000"},
       _p["contatoPrincipal"]["telefone"])
checar("e o celular vazio tambem vai como objeto",
       {"ddd": None, "ddi": "55", "phone": None}, _p["contatoPrincipal"]["celular"])
# 🚨 `id` E O QUE DECIDE CRIAR x ATUALIZAR, e nunca fica ausente.
checar("atualizar manda o id do ERP", 30697, _p["id"])
checar("criar manda id 0", 0, harm.montar_payload(None, _ficha, criar=True)["id"])
checar("`pessoa` e o nome do campo na escrita", 1, _p["pessoa"])
checar("o documento vai so com digito", "08897417000291", _p["cnpj_cpf"])

print("\n[11c] a porta de envio recusa o que seria acidente")
# 📏 51 das 961 fichas de producao nao tem `harmonit_id` (vieram so do
# contrato). Enviar uma delas como ATUALIZACAO criaria cliente novo, calado --
# a forma de 03/12 do acidente de 27/07.
_sem_id = cliente.get(PREFIXO + f"/empresas/{CNPJ_SO_CONTRATO}").json()
checar("a ficha so-do-contrato nao tem id do Harmonit", None, _sem_id["harmonit_id"])
# ⚠️ A trava do interruptor responde ANTES: com a escrita desligada tudo e 409
# por isso. Liga-se via `config` para medir as outras recusas.
como(["cadastros", "config"])
checar("quem tem `config` liga", 200,
       cliente.put(PREFIXO + "/interruptor", json={"ligada": True}).status_code)
r = cliente.post(PREFIXO + f"/empresas/{CNPJ_SO_CONTRATO}/enviar")
checar("ficha sem id recusa atualizar (criaria)", 409, r.status_code)
checar("e a recusa ensina o caminho", True, "criar" in r.json().get("detail", ""))
r = cliente.post(PREFIXO + f"/empresas/{CNPJ_LIMPO}/enviar", json={"criar": True})
checar("ficha COM id recusa criar (duplicaria)", 409, r.status_code)
checar("e a recusa diz o id que ja existe", True, "4242" in r.json().get("detail", ""))
checar("ficha que nao existe da 404", 404,
       cliente.post(PREFIXO + "/empresas/11222333000181/enviar").status_code)
# Desliga de volta: o estado em que a frente nasce e o estado em que ela fica.
cliente.put(PREFIXO + "/interruptor", json={"ligada": False})
checar("e desliga de volta", False,
       cliente.get(PREFIXO + "/interruptor").json()["ligada"])
como(["cadastros"])

print("\n[11d] todo envio deixa linha, e o historico abre")
checar("o historico responde", 200,
       cliente.get(PREFIXO + f"/empresas/{CNPJ_LIMPO}/envios").status_code)
# ⚠️ Vazio porque nenhum envio chegou a sair -- as recusas acontecem ANTES de
# falar com o ERP, de propósito: recusa que ja gastou a chamada e recusa tarde.
checar("e esta vazio: nenhuma recusa chegou a falar com o ERP", 0,
       len(cliente.get(PREFIXO + f"/empresas/{CNPJ_LIMPO}/envios").json()["envios"]))

print("\n[11e] o router nao fala com o ERP por fora da regra")
# 🚨 A CHAMADA MORA NUM LUGAR SO. Se amanha alguem puser um `harmonit_post`
# direto no router, ele escapa do interruptor, da prova pelo total e do
# registro em `cadastro_envio` -- os tres de uma vez.
_fonte = (RAIZ / "fpsl_weso" / "painel" / "routers" / "cadastros_router.py").read_text("utf-8")
for _proibido in ("harmonit_post(", "harmonit_put(", "harmonit_delete("):
    checar(f"o router nao chama {_proibido}", 0, _fonte.count(_proibido))
# ⚠️ CONTA A CHAMADA, NAO O NOME: `harmonit_get` aparece tambem no `import`, e
# a primeira versao desta asserção reprovou por contar a mencao.
checar("o router so le o ERP numa chamada", 1, _fonte.count("harmonit_get("))
_regra = (RAIZ / "fpsl_weso" / "painel" / "cadastro_harmonit.py").read_text("utf-8")
checar("e a escrita acontece num lugar so", 1, _regra.count("harmonit_post("))

print("\n[11b] documento que nao e documento nao vira chave")
# 🚨 ACHADO NA PRIMEIRA SEMEADURA REAL (03/12), e era defeito calado meu.
# 📏 Dos 960 clientes do Harmonit, **8 compartilham `00000000000000`**: CEASA
# CAMPINAS, AUDITEC, FACCO JUNIOR, AGILIS GROUP, THYSSEN KRUPP, MUNDO DO SOM,
# ITAU EMPRESAS e IMA INFORMATICA. Tratando zero como chave, as 8 viravam UMA
# ficha, a ultima ganhava o nome e as outras 7 sumiam -- sem erro, sem log, e
# a tela ainda diria que o cadastro estava completo.
checar("CNPJ valido serve", True, ct.documento_serve("12.345.678/0001-99"))
checar("CPF valido serve", True, ct.documento_serve("761.667.668-58"))
checar("tudo zero NAO serve", False, ct.documento_serve("00000000000000"))
checar("tudo um NAO serve", False, ct.documento_serve("11111111111"))
checar("tamanho errado NAO serve", False, ct.documento_serve("1234"))
checar("vazio NAO serve", False, ct.documento_serve(""))
checar("nulo NAO serve", False, ct.documento_serve(None))

with sqlite3.connect(DB) as _c:
    for _i, _n in ((5551, "zz Empresa Zero A"), (5552, "zz Empresa Zero B")):
        _c.execute("""INSERT INTO harmonit_clientes
            (id, nome, cnpj_cpf, ativo, importado_em) VALUES (?,?,?,?,?)""",
            (_i, _n, "00000000000000", 1, "2026-12-03T10:00:00"))
_antes = cliente.get(PREFIXO + "/resumo").json()["empresas"]["total"]
_r = cliente.post(PREFIXO + "/empresas/semear").json()
checar("as duas com zero NAO viraram ficha", 0, _r["criadas"]["harmonit"])
checar("e sao contadas como sem documento", 2, _r["sem_documento"]["harmonit"])
checar("o total de fichas nao mexeu", _antes, _r["resumo"]["empresas"]["total"])
checar("e o resumo diz quantas do espelho ficaram de fora", 2,
       _r["resumo"]["espelho"]["sem_documento"])
# ⚠️ E a tela tambem nao deixa digitar zero como documento.
checar("a ficha manual recusa documento tudo zero", 400,
       cliente.post(PREFIXO + "/empresas",
                    json={"cnpj": "00000000000000", "razao": "zz"}).status_code)

print("\n[12] o teto da lista se diz, nao se esconde")
lista = cliente.get(PREFIXO + "/empresas").json()
checar("a lista diz o teto", True, lista["teto"] > 0)
checar("e diz quantas ficaram fora", 0, lista["fora_do_teto"])
checar("mostrando bate com as linhas", len(lista["linhas"]), lista["mostrando"])

print("\n[13] a busca acha por nome e por documento")
checar("por nome", 1, cliente.get(PREFIXO + "/empresas?busca=Corrigido").json()["total"])
checar("por documento, com pontuacao", 1,
       cliente.get(PREFIXO + f"/empresas?busca={CNPJ_FORMATADO}").json()["total"])
checar("filtro por fonte", 1,
       cliente.get(PREFIXO + "/empresas?fonte=manual").json()["total"])
checar("documento que nao existe nao acha nada", 0,
       cliente.get(PREFIXO + "/empresas?busca=00000000000000").json()["total"])

print("\n[14] ficha que nao existe da 404, nao ficha vazia")
checar("404", 404, cliente.get(PREFIXO + "/empresas/00000000000000").status_code)

print("\n[15] 08/12: `todos=1` devolve a base inteira para o grid paginar na tela")
# 🔵 Dele: *"filtros de quantidade de visualizacao 10, 25, 50, 100, todos.
# nasce em 10"*. O grid pagina no navegador; sem `todos`, o teto segue valendo.
_tudo = cliente.get(PREFIXO + "/empresas?todos=1").json()
checar("todos=1: mostrando = total", _tudo["total"], _tudo["mostrando"])
checar("todos=1: nada fora do teto", 0, _tudo["fora_do_teto"])
checar("cada linha diz se tem contrato", True,
       all("tem_contrato" in l and isinstance(l["tem_contrato"], bool) for l in _tudo["linhas"]))
checar("e quando foi cadastrada", True, all("criado_em" in l for l in _tudo["linhas"]))
checar("sem o parametro o teto continua", True,
       cliente.get(PREFIXO + "/empresas").json()["teto"] > 0)

print("\n[16] 08/12: a Nova entidade confere o documento no Harmonit antes de criar")
# 🔵 Dele: *"valide se o nova entidade bate com os do harmonit se possivel -
# via API"*. O ERP e dublê: nenhuma chamada sai para o Harmonit de verdade.
from fastapi import HTTPException                                   # noqa: E402
_erp_real = harm.ler_por_documento
_chamadas = []

def _erp_com(resposta):
    async def _falso(doc):
        _chamadas.append(doc)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta
    return _falso

_cliente_erp = {"id": 777001, "cnpJ_CPF": "12.345.678/0001-99", "tipoPessoa": 2,
                "nome": "ZZ RAZAO DO ERP LTDA", "nomeFantasia": "ZZ Fantasia",
                "situacaoClienteDesc": "Ativo",
                "enderecoPrincipal": {"cep": "13010-000", "endereco": "Rua Zz", "numero": "10",
                                      "bairro": "Centro", "cidade": "Campinas", "uf": "SP"},
                "contatoPrincipal": {"email": "zz@exemplo.com",
                                     "telefone": {"ddd": "19", "ddi": "55", "phone": "33334444"},
                                     "celular": {"ddd": None, "ddi": "55", "phone": None}}}
try:
    harm.ler_por_documento = _erp_com([_cliente_erp])
    checar("documento invalido e 422", 422,
           cliente.get(PREFIXO + "/empresas/conferir/1234").status_code)
    checar("tudo zero e 422 (o defeito de 03/12)", 422,
           cliente.get(PREFIXO + "/empresas/conferir/00000000000000").status_code)
    checar("e as recusas nao falaram com o ERP", [], _chamadas)
    # ⚠️ Barra no documento vira caminho: a tela manda so digitos.
    _r = cliente.get(PREFIXO + "/empresas/conferir/12345678000199")
    checar("conferir responde 200", 200, _r.status_code)
    _j = _r.json()
    checar("o documento volta limpo", "12345678000199", _j["documento"])
    checar("acha no Harmonit", 1, len(_j["no_harmonit"]))
    _f = _j["no_harmonit"][0]
    checar("razao vem do `nome`", "ZZ RAZAO DO ERP LTDA", _f["razao"])
    checar("fantasia vem do `nomeFantasia`", "ZZ Fantasia", _f["fantasia"])
    checar("o id do ERP vem junto", 777001, _f["harmonit_id"])
    checar("o endereco vem do `enderecoPrincipal`", ("13010000", "Campinas", "SP"),
           (_f["cep"], _f["cidade"], _f["uf"]))
    checar("o telefone sai formatado", "(19) 33334444", _f["telefone"])
    checar("o documento do ERP sai limpo", "12345678000199", _f["cnpj"])
    checar("ficha que ja existe no FPSL e dita", True,
           cliente.get(PREFIXO + f"/empresas/conferir/{CNPJ_LIMPO}").json()["ja_cadastrado"])
    # A ficha nova que parte do Harmonit nasce vinculada -- com o id QUE O
    # SERVIDOR LEU, nao com um id mandado pela tela.
    # ⚠️ Documento NOVO: o 12345678000199 ja e a ficha que este teste criou no
    # comeco, e um POST nela e ATUALIZACAO -- que corretamente nao mexe no vinculo.
    _n = cliente.post(PREFIXO + "/empresas", json={
        "cnpj": "11444777000161", "razao": "ZZ RAZAO DO ERP LTDA",
        "vincular_harmonit": True, "harmonit_id": 1})
    checar("nova ficha vinculada: 200", 200, _n.status_code)
    checar("o id e o do ERP, nao o da tela", 777001, _n.json()["harmonit_id"])
    checar("e a fonte diz Harmonit", "harmonit", _n.json()["fonte"])
    harm.ler_por_documento = _erp_com([_cliente_erp, dict(_cliente_erp, id=777002)])
    _n2 = cliente.post(PREFIXO + "/empresas", json={
        "cnpj": "11222333000181", "razao": "ZZ DOIS NO ERP", "vincular_harmonit": True})
    checar("dois no ERP com o mesmo documento: nao vincula", None, _n2.json()["harmonit_id"])
    checar("e nasce digitada", "manual", _n2.json()["fonte"])
    harm.ler_por_documento = _erp_com([])
    _j = cliente.get(PREFIXO + "/empresas/conferir/12345678000199").json()
    checar("nao achar no ERP e lista vazia, nao erro", [], _j["no_harmonit"])
    harm.ler_por_documento = _erp_com(HTTPException(502, "pool esgotado"))
    checar("ERP fora do ar e 502 com a frase", 502,
           cliente.get(PREFIXO + "/empresas/conferir/12345678000199").status_code)
finally:
    harm.ler_por_documento = _erp_real

print("\n[16b] o telefone do contato principal vem do espelho (08/12)")
# 🔵 "Responsável" = contato principal do Harmonit; o espelho antigo nao tinha
# `telefone`. Espelho novo traz -> a ficha ganha; espelho sem -> nao apaga.
como(["cadastros"])
with sqlite3.connect(DB) as _c:
    if "telefone" not in {r[1] for r in _c.execute("PRAGMA table_info(harmonit_clientes)")}:
        _c.execute("ALTER TABLE harmonit_clientes ADD COLUMN telefone TEXT")
    _c.execute("""INSERT OR REPLACE INTO harmonit_clientes
        (id, nome, nome_fantasia, situacao_desc, cnpj_cpf, tipo_pessoa, ativo,
         cidade, uf, email, importado_em, telefone)
        VALUES (4343,'zz Com Telefone','ZZ TEL','Ativo','45.997.418/0001-53',1,1,
                'Recife','PE','tel@exemplo.test','2026-12-08T10:00:00','(81) 33334444')""")
cliente.post(PREFIXO + "/empresas/semear")
checar("a ficha nova nasce com o telefone do espelho", "(81) 33334444",
       cliente.get(PREFIXO + "/empresas/45997418000153").json().get("telefone"))
with sqlite3.connect(DB) as _c:
    _c.execute("UPDATE harmonit_clientes SET telefone = NULL WHERE id = 4343")
cliente.post(PREFIXO + "/empresas/semear")
checar("espelho sem telefone NAO apaga o da ficha", "(81) 33334444",
       cliente.get(PREFIXO + "/empresas/45997418000153").json().get("telefone"))
from fpsl_weso.painel import cadastro_harmonit as _h  # noqa: E402
checar("o formatador usa o fixo, e o celular quando nao ha fixo",
       ["(11) 40028922", "(21) 999990000", None],
       [_h.telefone_do_contato({"telefone": {"ddd": "11", "phone": "40028922"}}),
        _h.telefone_do_contato({"celular": {"ddd": "21", "phone": "999990000"}}),
        _h.telefone_do_contato({})])

print("\n[17] a ficha interna (08/12): grava controle, NAO concede acesso")
como(["cadastros"])
checar("ficha sem e-mail e 422", 422,
       cliente.get(PREFIXO + "/interno/ficha", params={"email": "sem-arroba"}).status_code)
_f = cliente.get(PREFIXO + "/interno/ficha", params={"email": "ZZ.Pessoa@X.test"}).json()
checar("ficha que nao existe volta so com a chave, em minuscula", {"email": "zz.pessoa@x.test"}, _f)
_g = cliente.post(PREFIXO + "/interno/ficha", json={
    "email": "ZZ.Pessoa@X.test", "setor": "Suporte", "sistemas": "MoviZap\nFPSL",
    "emails": "zz.outro@x.test", "observacao": "zz"})
checar("gravar a ficha: 200", 200, _g.status_code)
checar("o autor sai do token", "zz_teste", _g.json()["atualizado_por"])
_f = cliente.get(PREFIXO + "/interno/ficha", params={"email": "zz.pessoa@x.test"}).json()
checar("a ficha volta com o que se gravou", ("Suporte", "MoviZap\nFPSL"),(_f["setor"], _f["sistemas"]))
cliente.post(PREFIXO + "/interno/ficha", json={"email": "zz.pessoa@x.test", "setor": "Financeiro"})
_f = cliente.get(PREFIXO + "/interno/ficha", params={"email": "zz.pessoa@x.test"}).json()
checar("gravar de novo atualiza, nao duplica", "Financeiro", _f["setor"])
with sqlite3.connect(DB) as _c:
    checar("uma linha so por e-mail", 1, _c.execute(
        "SELECT count(*) FROM cadastro_interno WHERE email='zz.pessoa@x.test'").fetchone()[0])
    # 🚨 a ficha NAO toca nas permissoes: as `abas` das contas seguem iguais
    checar("as permissoes das contas nao mudaram", ['[]', '["operacoes","receita"]'],
           [r[0] for r in _c.execute("SELECT abas FROM painel_usuarios ORDER BY id")])
como(["operacoes"])
checar("sem `cadastros`, gravar a ficha e 403", 403,
       cliente.post(PREFIXO + "/interno/ficha", json={"email": "zz.pessoa@x.test"}).status_code)
checar("e ler os acessos tambem", 403, cliente.get(PREFIXO + "/interno/acessos/1").status_code)
como(["cadastros"])
# os acessos vem do MoviZap pela ponte: aqui a ponte e TROCADA (teste nao fala com a rede)
_ac_real = mzp.acessos
try:
    mzp.acessos = lambda i, d: {"ligada": True, "dias": [{"dia": "2026-12-08", "entrada": "08:01",
                                "saida": "18:10", "logins": 2, "ip": None}],
                                "microsip": None, "motivo": None, "_pedido": [i, d]}
    _a = cliente.get(PREFIXO + "/interno/acessos/7", params={"dias": 15}).json()
    checar("os acessos repassam id e dias", [7, 15], _a["_pedido"])
    checar("pedir mais de 90 dias e 422", 422,
           cliente.get(PREFIXO + "/interno/acessos/7", params={"dias": 91}).status_code)
finally:
    mzp.acessos = _ac_real

print(f"\n{'='*52}\n{ok} verificacoes OK, {len(falhas)} falha(s)")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
