"""A escrita de volta no Harmonit (E1, bicondicional). 2026-12-03.

🚨 E A PRIMEIRA ESCRITA DO FPSL NAQUELE ERP. Ate hoje o FPSL so lia. O
precedente de 27/07 -- 88 veiculos criados por um `PUT` sem `veiculoId` -- diz
o preco de errar, e ele nao foi um erro de rede: foi um payload incompleto
aceito com HTTP 200.

🔵 DECISAO DELE, 03/12: *"a escrita de volta ja sobe, mas nasce desligada"*.
Convencao do FPSL: nasce desligada, interruptor na tela, e quem liga e quem tem
`config` -- a mesma regua do espelho do faturado e da auditoria da CTR.

🚨 AS QUATRO TRAVAS, e cada uma existe por um motivo medido:

1. **O ALVO E O `harmonit_id`, NUNCA O DOCUMENTO.** 📏 Medido em 03/12:
   `08897417000291` devolve DOIS clientes -- FW DISTRIBUIDORA id 30697 e
   302344. Escrever "pelo CNPJ" escolheria um dos dois por acaso.

2. **O PAYLOAD SE MONTA SOBRE O QUE O ERP TEM HOJE**, nao sobre a ficha do
   FPSL. A ficha nao conhece `ie`, `rg`, `im`, `codigo` nem `situacaoClienteId`;
   mandar sem eles os apagaria, porque campo ausente o ERP trata como vazio e
   nao como "nao mexa". Entao: le o cliente, sobrepoe o que o FPSL sabe,
   manda o conjunto.

3. **A PROVA E O TOTAL DA BASE, NAO O HTTP 200.** Conta antes, conta depois.
   Numa ATUALIZACAO o total tem de ficar igual; se subiu, criou duplicata --
   e e isso que a resposta diz, em vez de "ok".

4. **CRIAR E OUTRO GESTO.** `id: 0` CRIA e `id != 0` atualiza (provado em
   04/09 com SIMCard). Criar exige `criar=True` explicito na chamada: as 51
   fichas que vieram so do contrato nao tem id, e um botao que "sincroniza"
   sem distinguir criaria 51 clientes num clique.

⚠️ NOMES DIFERENTES NOS DOIS SENTIDOS, medido no swagger em 03/12: a LEITURA
devolve `tipoPessoa` e `codigoCliente`; a ESCRITA espera `pessoa` e `codigo`.
Copiar o dicionario de um para o outro perde os dois campos, calado.
"""
import logging

from ..harmonit_client import harmonit_get, harmonit_post

log = logging.getLogger("fpsl.cadastro_harmonit")

# O interruptor. 🚨 NASCE DESLIGADO: ausencia da chave vale `false`.
FLAG = "cadastros_escrita_harmonit"


def ligada(valor) -> bool:
    """Le o interruptor. Qualquer coisa que nao seja `true` vale desligado.

    ⚠️ FALHA FECHADO de propósito: config corrompida, chave sumida ou valor
    inesperado desligam a escrita. O oposto -- ligar no escuro -- e o jeito de
    uma escrita em ERP de terceiro acontecer sem ninguem ter decidido.
    """
    return str(valor).strip().lower() == "true"


async def total_da_base() -> int | None:
    """Quantos clientes ativos o ERP diz ter. A PROVA sai daqui.

    ⚠️ `take=1` de propósito: so interessa o `sumario.contador`. Puxar a base
    inteira para contar seria 10 paginas por escrita.
    ⚠️ Devolve `None` se o contador nao vier -- e `None` NAO e zero: sem a
    contagem nao ha prova, e quem chama tem de dizer isso em vez de afirmar
    que nada mudou.
    """
    r = await harmonit_get("/ObterClientes", {"skip": 0, "take": 1,
                                              "somenteAtivos": "true"})
    sumario = (r or {}).get("sumario") or {}
    valor = sumario.get("contador")
    return int(valor) if isinstance(valor, int) else None


async def ler_por_documento(documento: str) -> list[dict]:
    """Os clientes do ERP com este documento.

    🚨 A ARMADILHA `list` x `dict`, medida em 06/08 e confirmada em 03/12:
    quando ACHA, a rota devolve uma `list`; quando nao acha, devolve um `dict`
    com `data: []` -- e esse dict e **truthy**. `if resposta:` daria verdadeiro
    para "nao existe". Por isso aqui o teste e de TIPO, nao de verdade.
    """
    r = await harmonit_get("/ObterClientePorCpfCnpj", {"CpfCnpj": documento})
    return r if isinstance(r, list) else []


def telefone_do_contato(ct: dict | None) -> str | None:
    """🆕 08/12: o telefone do contato principal do Harmonit, formatado
    `(ddd) numero` -- o telefone fixo, ou o celular quando não há fixo.
    🔵 É o "Responsável" das grades: *"é o contato principal do contato cliente
    harmonit"* (a API não tem o NOME do contato, só telefone e e-mail)."""
    ct = ct or {}
    for f in (ct.get("telefone"), ct.get("celular")):
        if isinstance(f, dict) and f.get("phone"):
            return f"({f['ddd']}) {f['phone']}" if f.get("ddd") else str(f["phone"])
    return None


def ficha_do_erp(c: dict) -> dict:
    """O cliente do ERP no formato da FICHA -- o caminho inverso do
    `montar_payload`, lendo os mesmos campos dele.

    🔵 08/12, dele: *"valide se o nova entidade bate com os do harmonit se
    possivel - via API"*. A "Nova entidade" confere o documento ANTES de criar e,
    se o Harmonit ja o tem, parte dos dados de la em vez de nascer duplicada.

    ⚠️ Mesmos nomes que o `montar_payload` le (`enderecoPrincipal.endereco`,
    `contatoPrincipal.telefone/celular` no formato `{ddd, ddi, phone}`): se um
    dia um lado mudar, o outro tem de mudar junto.
    """
    end = c.get("enderecoPrincipal") or {}
    ct = c.get("contatoPrincipal") or {}

    def fone(f):
        if not isinstance(f, dict) or not f.get("phone"):
            return None
        return f"({f['ddd']}) {f['phone']}" if f.get("ddd") else str(f["phone"])

    return {
        "harmonit_id": c.get("id"),
        "cnpj": _so_digitos(c.get("cnpJ_CPF")),
        "tipo_pessoa": c.get("tipoPessoa"),
        "razao": c.get("nome"),
        "fantasia": c.get("nomeFantasia"),
        "situacao": c.get("situacaoClienteDesc"),
        "cep": _so_digitos(end.get("cep")) or None,
        "endereco": end.get("endereco"),
        "numero": end.get("numero"),
        "bairro": end.get("bairro"),
        "cidade": end.get("cidade"),
        "uf": end.get("uf"),
        "email": ct.get("email"),
        "telefone": fone(ct.get("telefone")) or fone(ct.get("celular")),
    }


def _fone(bruto) -> dict:
    """`{ddd, ddi, phone}` como eles mandam. Nunca `None` no lugar do objeto.

    ⚠️ Mandar `null` onde eles mandam `{ddd:null, ddi:"55", phone:null}` nao e
    a mesma coisa: o primeiro pode apagar o contato inteiro.
    """
    if isinstance(bruto, dict):
        return {"ddd": bruto.get("ddd"), "ddi": bruto.get("ddi") or "55",
                "phone": bruto.get("phone")}
    return {"ddd": None, "ddi": "55", "phone": None}


def _so_digitos(v) -> str:
    return "".join(c for c in str(v or "") if c.isdigit())


def montar_payload(atual: dict | None, ficha: dict, criar: bool) -> dict:
    """O corpo COMPLETO de `POST /Cliente/CadastrarOuAtualizar`.

    `atual` e o cliente como o ERP o tem hoje (ou `None`, ao criar); `ficha` e
    o registro do FPSL. O que o FPSL sabe sobrepoe; o que ele nao sabe fica
    como esta no ERP.

    🚨 `id` E O QUE DECIDE CRIAR x ATUALIZAR. `0` cria. Nao ha caminho para
    `id` ausente: ausente o ERP leria como 0 e criaria.
    """
    atual = atual or {}
    end = atual.get("enderecoPrincipal") or {}
    ct = atual.get("contatoPrincipal") or {}

    def escolher(do_fpsl, do_erp):
        """O do FPSL quando ele tem algo; senao o do ERP.

        ⚠️ TEXTO VAZIO NAO E ESCOLHA. Campo que a pessoa deixou em branco na
        tela nao deve apagar o que o ERP tem -- apagar e um gesto, e um gesto
        se faz de propósito, nao por omissao.
        """
        v = (do_fpsl or "").strip() if isinstance(do_fpsl, str) else do_fpsl
        return v if v else do_erp

    # ⚠️ `pessoa` e `codigo` sao os nomes da ESCRITA; a leitura chama os mesmos
    # campos de `tipoPessoa` e `codigoCliente`.
    pessoa = ficha.get("tipo_pessoa") or atual.get("tipoPessoa") or 1

    return {
        "id": 0 if criar else int(atual.get("id") or ficha.get("harmonit_id") or 0),
        "cnpj_cpf": _so_digitos(ficha.get("cnpj") or atual.get("cnpJ_CPF")),
        "pessoa": int(pessoa),
        "rg": atual.get("rg"),
        "im": atual.get("im"),
        "ie": atual.get("ie"),
        "nome": escolher(ficha.get("razao"), atual.get("nome")),
        "nomeFantasia": escolher(ficha.get("fantasia"), atual.get("nomeFantasia")),
        "codigo": atual.get("codigoCliente"),
        "situacaoClienteId": atual.get("situacaoClienteId"),
        "dataCadastro": atual.get("dataCadastro"),
        "enderecoPrincipal": {
            "cep": _so_digitos(escolher(ficha.get("cep"), end.get("cep"))) or None,
            "codigoIBGE": end.get("codigoIBGE"),
            "endereco": escolher(ficha.get("endereco"), end.get("endereco")),
            "numero": escolher(ficha.get("numero"), end.get("numero")),
            "bairro": escolher(ficha.get("bairro"), end.get("bairro")),
            "complemento": end.get("complemento"),
            "cidade": escolher(ficha.get("cidade"), end.get("cidade")),
            "uf": escolher(ficha.get("uf"), end.get("uf")),
            "cidadeEstrangeiroId": end.get("cidadeEstrangeiroId"),
        },
        "contatoPrincipal": {
            "email": escolher(ficha.get("email"), ct.get("email")),
            "telefone": _fone(ct.get("telefone")),
            "telefone2": _fone(ct.get("telefone2")),
            "celular": _fone(ct.get("celular")),
        },
    }


def julgar(criar: bool, antes: int | None, depois: int | None) -> dict:
    """O veredito, a partir do TOTAL DA BASE -- nunca do codigo HTTP.

    🚨 ESTA FUNCAO E O CORACAO DA TRAVA, e por isso ela e pura: da para
    exercitar os quatro casos sem tocar no ERP de ninguem.
    """
    if antes is None or depois is None:
        return {"veredito": "sem prova",
                "explica": "o ERP nao devolveu o contador: nao da para "
                           "afirmar o que a escrita fez"}
    delta = depois - antes
    if criar:
        if delta == 1:
            return {"veredito": "criou", "explica": "a base cresceu em 1, como se esperava"}
        if delta == 0:
            return {"veredito": "nao criou",
                    "explica": "a base nao cresceu: o ERP respondeu, mas nao "
                               "ha cliente novo"}
        return {"veredito": "suspeito",
                "explica": f"a base cresceu {delta} numa criacao de um so"}
    if delta == 0:
        return {"veredito": "atualizou", "explica": "a base nao cresceu, como se esperava"}
    return {"veredito": "DUPLICOU",
            "explica": f"a base cresceu {delta} numa ATUALIZACAO: o ERP criou "
                       f"cliente em vez de atualizar"}


async def enviar(ficha: dict, criar: bool = False) -> dict:
    """Manda a ficha ao Harmonit e devolve o que REALMENTE aconteceu.

    Nao decide nada sobre permissao nem sobre o interruptor: quem chama e o
    router, e e la que essas duas trancas moram.
    """
    documento = _so_digitos(ficha.get("cnpj"))
    alvo = ficha.get("harmonit_id")

    atual = None
    if not criar:
        # 🚨 PELO ID, NAO PELO DOCUMENTO: um documento pode ter dois clientes.
        for c in await ler_por_documento(documento):
            if int(c.get("id") or 0) == int(alvo or 0):
                atual = c
                break
        if atual is None:
            return {"ok": False, "veredito": "alvo nao encontrado",
                    "explica": f"o ERP nao tem cliente {alvo} com o documento "
                               f"{documento}; nada foi enviado",
                    "antes": None, "depois": None, "enviado": None}

    corpo = montar_payload(atual, ficha, criar)
    antes = await total_da_base()
    resposta = await harmonit_post("/Cliente/CadastrarOuAtualizar", corpo)
    depois = await total_da_base()
    j = julgar(criar, antes, depois)

    log.info("CADASTROS: envio %s doc=%s alvo=%s -> %s (%s -> %s)",
             "criar" if criar else "atualizar", documento, alvo,
             j["veredito"], antes, depois)
    return {"ok": j["veredito"] in ("criou", "atualizou"),
            "antes": antes, "depois": depois,
            "resposta": resposta, "enviado": corpo, **j}
