"""Nucleo do FPSL interno (novo). 14/12/2026.

O TERMO movimenta tudo: Contratual, OP e Financeiro. Nada do termo se perde.
A chave e 1 VEICULO DO CLIENTE (placa, chassi ou identificador provisorio).

🚨 ISOLADO: este pacote nao importa nem escreve em nada do FPSL atual
(`~/fpsl_weso`), que nao se mexe. Banco proprio, pasta propria.

Modulo puro: recebe a conexao SQLite; nao fala com rede.
"""
import json, re, sqlite3
from datetime import datetime, timezone


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def abrir(caminho: str) -> sqlite3.Connection:
    """Abre (e cria, se preciso) o banco do FPSL interno, em modo WAL."""
    con = sqlite3.connect(caminho, timeout=15, check_same_thread=False)   # uma conexao por pedido; nunca compartilhada
    con.execute("PRAGMA journal_mode=WAL"); con.execute("PRAGMA foreign_keys=ON")
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='termo'").fetchone():
        con.executescript(ESQUEMA)
        con.execute("INSERT INTO meta VALUES ('esquema', '1')"); con.commit()
    from . import amarracao
    amarracao.preparar(con)     # 15/12: colunas do código do inventário (equipamento e linha de contrato)
    # 15/12 (noite): a pendência ganha TIPO. As que já existiam nascem 'divergencia'; quem separa as que são limite do
    # cruzamento é `base_cliente.reclassificar` (deploy/classificar_pendencias.py).
    if "tipo" not in [r[1] for r in con.execute("PRAGMA table_info(pendencia)")]:
        con.execute("ALTER TABLE pendencia ADD COLUMN tipo TEXT NOT NULL DEFAULT 'divergencia'")
    return con


def chave_placa(p) -> str:
    """Placa sem espaco nem hifen, na forma Mercosul (BYC2826 -> BYC2I26), para a antiga e a nova serem a mesma."""
    s = re.sub(r"[^A-Z0-9]", "", str(p or "").upper())
    if re.fullmatch(r"[A-Z]{3}\d{4}", s):
        s = s[:4] + "ABCDEFGHIJ"[int(s[4])] + s[5:]
    return s


ESQUEMA = """
CREATE TABLE termo (                      -- o documento inteiro; nada se perde
  numero INTEGER PRIMARY KEY, tipo TEXT NOT NULL, cliente_chave TEXT NOT NULL,
  cliente_doc TEXT, cliente_nome TEXT, como_achou_cliente TEXT,
  outro_titular_doc TEXT, assinado_em TEXT, vigente_desde TEXT,
  bruto_json TEXT NOT NULL);
CREATE TABLE termo_linha (                -- TODA linha do termo, veiculo ou item
  termo INTEGER NOT NULL REFERENCES termo(numero), seq INTEGER NOT NULL,
  tipo_linha TEXT NOT NULL, natureza TEXT, destino TEXT NOT NULL DEFAULT 'SEM_DESTINO',
  bruto_json TEXT NOT NULL, PRIMARY KEY (termo, seq));
CREATE TABLE cliente_veiculo (            -- A CHAVE: 1 veiculo do cliente
  id INTEGER PRIMARY KEY, cliente_chave TEXT NOT NULL,
  ident_tipo TEXT NOT NULL CHECK (ident_tipo IN ('placa','chassi','serie','provisorio')),
  ident TEXT NOT NULL, descricao TEXT, situacao TEXT NOT NULL DEFAULT 'ATIVO',
  pre_existente INTEGER NOT NULL DEFAULT 0,   -- nasceu de termo anterior ao 8917
  veio_de INTEGER REFERENCES cliente_veiculo(id),  -- substituicao / transferencia
  aberto_por INTEGER, fechado_por INTEGER);
CREATE UNIQUE INDEX um_ativo ON cliente_veiculo(cliente_chave, ident) WHERE situacao='ATIVO';
CREATE TABLE inventario (                 -- o que aquele veiculo tem contratado
  id INTEGER PRIMARY KEY, veiculo_id INTEGER NOT NULL REFERENCES cliente_veiculo(id),
  item TEXT NOT NULL, natureza TEXT NOT NULL CHECK (natureza IN ('MENSAL','COMODATO','TESTE')),
  valor_mensal_cent INTEGER, valor_anterior_cent INTEGER,
  termo_entrada INTEGER NOT NULL, seq_entrada INTEGER NOT NULL,
  termo_saida INTEGER, situacao TEXT NOT NULL DEFAULT 'VIGENTE');
CREATE TABLE variavel (                   -- cobranca unica do mes
  id INTEGER PRIMARY KEY, cliente_chave TEXT NOT NULL, veiculo_id INTEGER,
  termo INTEGER NOT NULL, seq INTEGER NOT NULL, item TEXT NOT NULL,
  quantidade REAL, valor_total_cent INTEGER, isento INTEGER NOT NULL DEFAULT 0);
CREATE TABLE movimento (                  -- o que o termo fez com cada veiculo
  id INTEGER PRIMARY KEY, termo INTEGER NOT NULL, seq INTEGER NOT NULL,
  veiculo_id INTEGER NOT NULL REFERENCES cliente_veiculo(id), acao TEXT NOT NULL,
  UNIQUE (termo, seq, acao));
CREATE TABLE os_pedido (                  -- a OS nasce do termo, sobre o veiculo
  id INTEGER PRIMARY KEY, termo INTEGER NOT NULL, veiculo_id INTEGER, tipo TEXT NOT NULL,
  UNIQUE (termo, veiculo_id, tipo));
CREATE TABLE pendencia (                  -- o que a estrutura recusa ou nao sabe tratar
  id INTEGER PRIMARY KEY, termo INTEGER, seq INTEGER, motivo TEXT NOT NULL,
  resolvida_em TEXT, resolvida_por TEXT,
  tipo TEXT NOT NULL DEFAULT 'divergencia');   -- 'divergencia' (real) | 'limite_do_cruzamento' (a fonte nao permite casar)
CREATE TABLE cliente (                    -- o titular; a chave e o documento (ou NOME: quando o termo nao traz)
  chave TEXT PRIMARY KEY, doc TEXT, razao TEXT, fantasia TEXT, fonte TEXT, criado_em TEXT NOT NULL);
CREATE TABLE equipamento_instalado (      -- o que esta no veiculo HOJE: rastreador e chip
  veiculo_id INTEGER PRIMARY KEY REFERENCES cliente_veiculo(id),
  rastreador_serie TEXT, rastreador_modelo TEXT, perfil TEXT, grupo_eventos TEXT,
  chip_numero TEXT, chip_operadora TEXT, chip_iccid TEXT, apn TEXT,
  fonte TEXT NOT NULL, lido_em TEXT NOT NULL);
CREATE TABLE evento (                     -- todo gesto, com autor e hora
  id INTEGER PRIMARY KEY, quando TEXT NOT NULL, autor TEXT NOT NULL, tipo TEXT NOT NULL,
  termo INTEGER, veiculo_id INTEGER, de TEXT, para TEXT, texto TEXT);
CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT);
"""


def natureza(l):
    tc = (l.get("tipo_cobranca") or "").upper()
    pd = (l.get("papel_detalhe") or "").lower()
    if "não contratado" in pd or tc.startswith("NÃO CONTRATADO"):
        return "NAO_CONTRATADO"
    # 🔵 Dele, 14/12: "o item de central 24hrs vai como produto de cobrança mensal também" -- contratada,
    # a Central entra no inventário da placa como MENSAL, qualquer que seja a palavra da coluna de cobrança.
    if "CENTRAL 24" in (l.get("item_servico") or l.get("equipamento") or "").upper(): return "MENSAL"
    if "emprestado para teste" in pd: return "TESTE"
    if "não será transferido" in pd or "será retirado" in pd or "acessório na rescisão" in pd or "DESATIVAR" in tc:
        return "RETIRA"
    if pd == "mensal" or tc.startswith("MENSAL"): return "MENSAL"
    if "ISENTO" in tc or "CORTESIA" in tc: return "ISENTO"
    if pd in ("cobrança única", "valor da rescisão", "valor do ressarcimento") or "A VISTA" in tc or "AQUISI" in tc:
        return "UNICA"
    if "COMODATO" in tc or "comodato" in pd or "será transferido" in pd or "será instalado" in pd or "será mantido" in pd or tc in ("CONTRATADO",):
        return "COMODATO"
    if "TRANSFERIDO" in tc: return "COMODATO"
    if "NEGOCIA" in tc: return "UNICA"
    return "SEM_REGRA"

def inteiro(v):
    try: return int(float(str(v).replace(",", ".")))
    except Exception: return None

def cent(v):
    try: return int(v)
    except Exception: return None

class Estrutura:
    def __init__(self, con): self.c = con

    def cliente_do_termo(self, t, linhas):
        doc = (t.get("cliente_doc_digitos") or "").strip()
        if doc and doc.strip("0"): return doc, "documento do termo"
        # distrato sem CNPJ: o cliente se acha pelo VEICULO que ele ja tem na base
        donos = set()
        for l in linhas:
            k = l.get("placa_chave") or l.get("chassi")
            if l["tipo_linha"] == "VEICULO" and k:
                for (ck,) in self.c.execute("SELECT cliente_chave FROM cliente_veiculo WHERE ident=? AND situacao='ATIVO'", (k,)):
                    donos.add(ck)
        if len(donos) == 1: return donos.pop(), "veiculo ja ativo na base"
        return "NOME:" + re.sub(r"\s+", " ", (t.get("cliente_nome") or "?").upper()).strip(), "so o nome (termo sem documento)"

    def veiculo(self, cliente, l, termo, criar_pre=False, veio_de=None, seq=0):
        if l.get("placa_chave"): tipo, ident = "placa", l["placa_chave"]
        elif l.get("chassi"): tipo, ident = "chassi", l["chassi"]
        else: tipo, ident = "provisorio", f"T{termo}-L{l['seq']}"
        r = self.c.execute("SELECT id FROM cliente_veiculo WHERE cliente_chave=? AND ident=? AND situacao='ATIVO'", (cliente, ident)).fetchone()
        if r: return r[0], False
        cur = self.c.execute("INSERT INTO cliente_veiculo (cliente_chave, ident_tipo, ident, descricao, pre_existente, veio_de, aberto_por) VALUES (?,?,?,?,?,?,?)",
                             (cliente, tipo, ident, l.get("veiculo") or "", 1 if criar_pre else 0, veio_de, None if criar_pre else termo))
        return cur.lastrowid, True

    def mov(self, termo, seq, vid, acao):
        self.c.execute("INSERT OR IGNORE INTO movimento (termo, seq, veiculo_id, acao) VALUES (?,?,?,?)", (termo, seq, vid, acao))

    def os(self, termo, vid, tipo):
        self.c.execute("INSERT OR IGNORE INTO os_pedido (termo, veiculo_id, tipo) VALUES (?,?,?)", (termo, vid, tipo))

    def fechar(self, vid, termo):
        self.c.execute("UPDATE cliente_veiculo SET situacao='ENCERRADO', fechado_por=? WHERE id=?", (termo, vid))
        self.c.execute("UPDATE inventario SET situacao='ENCERRADO', termo_saida=? WHERE veiculo_id=? AND situacao='VIGENTE'", (termo, vid))

    def destino(self, termo, seq, d):
        self.c.execute("UPDATE termo_linha SET destino=? WHERE termo=? AND seq=?", (d, termo, seq))

    def aplicar(self, t, linhas, amarracao=None):
        n = int(t["termo"])
        if self.c.execute("SELECT 1 FROM termo WHERE numero=?", (n,)).fetchone():
            return "ja aplicado"                       # idempotente: o numero do termo e a trava
        classe = t["classe"]
        if classe == "OUTRO": classe = "EMPRESTIMO"
        cliente, como = self.cliente_do_termo(t, linhas)
        self.c.execute("INSERT INTO termo VALUES (?,?,?,?,?,?,?,?,?,?)", (n, classe, cliente, t.get("cliente_doc_digitos") or None, t.get("cliente_nome"), como,
                       t.get("outro_titular_doc") or None, t.get("data_assinatura") or None, t.get("data_inicio_vigencia") or None, json.dumps(t, ensure_ascii=False)))
        for l in linhas:
            self.c.execute("INSERT INTO termo_linha (termo, seq, tipo_linha, natureza, bruto_json) VALUES (?,?,?,?,?)",
                           (n, int(l["seq"]), l["tipo_linha"], natureza(l) if l["tipo_linha"] == "ITEM" else None, json.dumps(l, ensure_ascii=False)))
        veics = [l for l in linhas if l["tipo_linha"] == "VEICULO"]
        itens = [l for l in linhas if l["tipo_linha"] == "ITEM"]
        entram, saem, alterados = [], [], []
        # ---- 1. os veiculos ----
        i = 0
        while i < len(veics):
            l = veics[i]; papel = l["papel"]; seq = int(l["seq"])
            if papel == "troca-sai" and i + 1 < len(veics) and veics[i + 1]["papel"] == "troca-entra":
                a, _ = self.veiculo(cliente, l, n, criar_pre=True)
                herdadas = self.c.execute("SELECT item, natureza, valor_mensal_cent, termo_entrada, seq_entrada FROM inventario WHERE veiculo_id=? AND situacao='VIGENTE'", (a,)).fetchall()
                self.fechar(a, n)
                e = veics[i + 1]
                b, _ = self.veiculo(cliente, e, n, veio_de=a)
                # o equipamento e fisico: sai de um veiculo e vai para o outro
                self.c.execute("UPDATE equipamento_instalado SET veiculo_id=? WHERE veiculo_id=? AND NOT EXISTS (SELECT 1 FROM equipamento_instalado WHERE veiculo_id=?)", (b, a, b))
                for h in herdadas:                     # mesma quantidade, mesma cobranca, outro veiculo
                    self.c.execute("INSERT INTO inventario (veiculo_id, item, natureza, valor_mensal_cent, termo_entrada, seq_entrada) VALUES (?,?,?,?,?,?)", (b, *h))
                self.mov(n, seq, a, "TROCA_SAI"); self.mov(n, int(e["seq"]), b, "TROCA_ENTRA")
                self.os(n, b, "troca")
                self.destino(n, seq, "veiculo"); self.destino(n, int(e["seq"]), "veiculo")
                entram.append((b, e, "troca")); i += 2; continue
            if papel == "entra":
                origem = None
                if classe == "TRANSFERENCIA" and (t.get("outro_titular_doc") or "").strip():
                    od = re.sub(r"\D", "", t["outro_titular_doc"])
                    # o veiculo no antigo titular: acha ou abre como pre-existente. O termo do
                    # antigo titular pode chegar antes ou depois; os dois caem no MESMO registro.
                    r = self.c.execute("SELECT id FROM cliente_veiculo WHERE cliente_chave=? AND ident=? ORDER BY id DESC", (od, l.get("placa_chave") or l.get("chassi") or "")).fetchone()
                    origem = r[0] if r else (self.veiculo(od, l, n, criar_pre=True)[0] if od else None)
                vid, novo = self.veiculo(cliente, l, n, veio_de=origem)
                # o veículo que ESTE termo abriu (na etapa Placas do Gerar do termo) não é "já ativo": é o mesmo gesto, em dois tempos
                desta_rodada = self.c.execute("SELECT aberto_por FROM cliente_veiculo WHERE id=?", (vid,)).fetchone()[0] == n
                if not novo and not desta_rodada and classe not in ("ADITIVO",):
                    self.c.execute("INSERT INTO pendencia (termo, seq, motivo) VALUES (?,?,?)", (n, seq, "veiculo ja ativo neste cliente recebeu termo de entrada"))
                self.mov(n, seq, vid, "TRANSFERE_ENTRA" if classe == "TRANSFERENCIA" else ("TESTE_ENTRA" if classe == "EMPRESTIMO" else "ENTRA"))
                self.os(n, vid, "instalacao" if classe != "TRANSFERENCIA" else "transferencia")
                self.destino(n, seq, "veiculo"); entram.append((vid, l, "entra"))
            elif papel == "sai":
                vid, _ = self.veiculo(cliente, l, n, criar_pre=True)
                self.fechar(vid, n)
                self.mov(n, seq, vid, {"TRANSFERENCIA": "TRANSFERE_SAI", "RESSARCIMENTO": "RESSARCE"}.get(classe, "SAI"))
                self.os(n, vid, "retirada" if classe == "RESCISAO" else ("transferencia" if classe == "TRANSFERENCIA" else "financeira"))
                self.destino(n, seq, "veiculo"); saem.append((vid, l))
            elif papel == "altera-valor":
                vid, _ = self.veiculo(cliente, l, n, criar_pre=True)
                self.mov(n, seq, vid, "ALTERA"); self.os(n, vid, "upgrade")
                self.destino(n, seq, "veiculo"); alterados.append((vid, l))
            elif papel == "mantido":
                vid, _ = self.veiculo(cliente, l, n, criar_pre=True)
                self.mov(n, seq, vid, "MANTIDO"); self.destino(n, seq, "veiculo")
            elif classe == "EMPRESTIMO":                # bem emprestado: entra como teste, nao cobra
                vid, _ = self.veiculo(cliente, l, n)
                self.mov(n, seq, vid, "TESTE_ENTRA"); self.os(n, vid, "instalacao")
                self.destino(n, seq, "veiculo"); entram.append((vid, l, "entra"))
            else:
                self.c.execute("INSERT INTO pendencia (termo, seq, motivo) VALUES (?,?,?)", (n, seq, "linha de veiculo sem papel legivel: " + (papel or "vazio")))
                self.destino(n, seq, "pendencia")
            i += 1
        # ---- 2. os itens: o termo nao diz a placa do item; a quantidade diz ----
        alvo = entram or [(v, l, "altera") for v, l in alterados]
        nv = len(veics) if not any(v["papel"].startswith("troca") for v in veics) else len(entram)
        for l in itens:
            seq = int(l["seq"]); nat = natureza(l); q = inteiro(l.get("quantidade"))
            nome = (l.get("item_servico") or l.get("equipamento") or "").strip()
            if nat == "NAO_CONTRATADO": self.destino(n, seq, "so_no_termo"); continue
            if nat == "RETIRA": self.destino(n, seq, "fecha_inventario"); continue      # ja fechado junto com o veiculo
            if nat in ("UNICA", "ISENTO"):
                unico = alvo[0][0] if len(alvo) == 1 else (saem[0][0] if len(saem) == 1 and not alvo else None)
                self.c.execute("INSERT INTO variavel (cliente_chave, veiculo_id, termo, seq, item, quantidade, valor_total_cent, isento) VALUES (?,?,?,?,?,?,?,?)",
                               (cliente, unico, n, seq, nome, q, cent(l.get("valor_total_cent")), 1 if nat == "ISENTO" else 0))
                self.destino(n, seq, "variavel"); continue
            if nat in ("MENSAL", "COMODATO", "TESTE") and not alvo and saem:
                # termo so de saida: o que e cobrado vira variavel do mes; o que e bem
                # descreve o que sai junto com o veiculo (o inventario dele ja foi fechado)
                if nat == "MENSAL":
                    self.c.execute("INSERT INTO variavel (cliente_chave, veiculo_id, termo, seq, item, quantidade, valor_total_cent) VALUES (?,?,?,?,?,?,?)",
                                   (cliente, saem[0][0] if len(saem) == 1 else None, n, seq, nome, q, cent(l.get("valor_total_cent"))))
                    self.destino(n, seq, "variavel")
                else:
                    self.destino(n, seq, "fecha_inventario")
                continue
            if nat in ("MENSAL", "COMODATO", "TESTE"):
                if not alvo:
                    self.c.execute("INSERT INTO pendencia (termo, seq, motivo) VALUES (?,?,?)", (n, seq, f"item {nat} sem veiculo que entra neste termo: {nome}"))
                    self.destino(n, seq, "pendencia"); continue
                alvo_item = alvo
                marcados = (amarracao or {}).get(seq)
                if marcados is not None:               # o operador amarrou o item aos veiculos na tela
                    alvo_item = [x for x in alvo if int(x[1]["seq"]) in marcados]
                    if not alvo_item:
                        self.c.execute("INSERT INTO pendencia (termo, seq, motivo) VALUES (?,?,?)", (n, seq, f"item sem veiculo escolhido na amarracao: {nome}"))
                        self.destino(n, seq, "pendencia"); continue
                elif q is not None and q != len(alvo) and q != nv:
                    self.c.execute("INSERT INTO pendencia (termo, seq, motivo) VALUES (?,?,?)", (n, seq, f"quantidade {q} do item nao bate com {len(alvo)} veiculo(s): {nome}"))
                    self.destino(n, seq, "pendencia"); continue
                for vid, _, modo in alvo_item:
                    ant = None
                    # na troca o veiculo que entra JA herdou o inventario do que saiu: o item que o
                    # termo repete ("sera transferido") nao entra duas vezes
                    if modo == "troca" and self.c.execute("SELECT 1 FROM inventario WHERE veiculo_id=? AND item=? AND situacao='VIGENTE'", (vid, nome)).fetchone():
                        continue
                    if modo == "altera" and nat == "MENSAL":
                        ant = cent(l.get("valor_mensal_anterior_cent"))
                        self.c.execute("UPDATE inventario SET situacao='ENCERRADO', termo_saida=? WHERE veiculo_id=? AND item=? AND situacao='VIGENTE'", (n, vid, nome))
                    self.c.execute("INSERT INTO inventario (veiculo_id, item, natureza, valor_mensal_cent, valor_anterior_cent, termo_entrada, seq_entrada) VALUES (?,?,?,?,?,?,?)",
                                   (vid, nome, "TESTE" if classe == "EMPRESTIMO" else nat, cent(l.get("valor_mensal_cent")), ant, n, seq))
                self.destino(n, seq, "inventario"); continue
            self.c.execute("INSERT INTO pendencia (termo, seq, motivo) VALUES (?,?,?)", (n, seq, "natureza do item sem regra: " + (l.get("tipo_cobranca") or "(vazio)") + " / " + nome))
            self.destino(n, seq, "pendencia")
        return "aplicado"


# ---------------------------------------------------------------------------
# Gestos fora do termo
# ---------------------------------------------------------------------------
def registrar(con, autor, tipo, termo=None, veiculo_id=None, de=None, para=None, texto=None):
    con.execute("INSERT INTO evento (quando, autor, tipo, termo, veiculo_id, de, para, texto) VALUES (?,?,?,?,?,?,?,?)",
                (agora(), autor, tipo, termo, veiculo_id, de, para, texto))


def previa(termo: dict, linhas: list) -> dict:
    """O que a tela de amarracao mostra ANTES de aplicar: veiculos, itens e a sugestao pela quantidade. Nao escreve nada."""
    classe = "EMPRESTIMO" if termo.get("classe") == "OUTRO" else termo.get("classe")
    veics = [l for l in linhas if l["tipo_linha"] == "VEICULO"]
    entram = [l for l in veics if l.get("papel") in ("entra", "troca-entra", "altera-valor") or classe == "EMPRESTIMO"]
    saem = [l for l in veics if l.get("papel") in ("sai", "troca-sai")]
    vs = [{"seq": int(l["seq"]), "papel": l.get("papel"), "placa": l.get("placa_original") or "", "chassi": l.get("chassi") or "",
           "vaga": bool(l.get("vaga")), "descricao": l.get("veiculo") or "", "recebe_item": l in entram} for l in veics]
    itens = []
    for l in linhas:
        if l["tipo_linha"] != "ITEM": continue
        nat = natureza(l); q = inteiro(l.get("quantidade")); destino, sugeridos, escolher = "", [], False
        if nat == "NAO_CONTRATADO": destino = "so_no_termo"
        elif nat == "RETIRA": destino = "fecha_inventario"
        elif nat in ("UNICA", "ISENTO"): destino = "variavel"
        elif nat in ("MENSAL", "COMODATO", "TESTE"):
            if not entram and saem: destino = "variavel" if nat == "MENSAL" else "fecha_inventario"
            else:
                destino = "inventario"
                if q is None or q == len(entram) or q == len(veics): sugeridos = [int(x["seq"]) for x in entram]
                else: escolher = True
        else: destino = "pendencia"
        itens.append({"seq": int(l["seq"]), "item": (l.get("item_servico") or l.get("equipamento") or "").strip(), "natureza": nat,
                      "quantidade": q, "cobranca": l.get("tipo_cobranca") or "", "valor_mensal_cent": cent(l.get("valor_mensal_cent")),
                      "valor_total_cent": cent(l.get("valor_total_cent")), "destino": destino, "veiculos": sugeridos, "precisa_escolher": escolher})
    return {"termo": int(termo["termo"]), "tipo": classe, "tipo_escrito": termo.get("tipo_escrito"), "cliente_nome": termo.get("cliente_nome"),
            "cliente_doc": termo.get("cliente_doc_digitos") or "", "avisos": termo.get("avisos_extrator") or "", "veiculos": vs, "itens": itens}


def aplicar_termo(con, termo: dict, linhas: list, autor: str, amarracao: dict | None = None) -> str:
    """Aplica um termo. Idempotente pelo numero. Devolve 'aplicado' ou 'ja aplicado'."""
    linhas = [dict(l, placa_chave=chave_placa(l.get("placa_chave"))) for l in linhas]   # antiga e Mercosul viram a mesma chave
    amarracao = {int(k): {int(x) for x in v} for k, v in (amarracao or {}).items()} or None
    r = Estrutura(con).aplicar(termo, sorted(linhas, key=lambda x: int(x["seq"])), amarracao)
    if r == "aplicado":
        ch = con.execute("SELECT cliente_chave, cliente_doc, cliente_nome FROM termo WHERE numero=?", (int(termo["termo"]),)).fetchone()
        con.execute("INSERT OR IGNORE INTO cliente (chave, doc, razao, fonte, criado_em) VALUES (?,?,?,?,?)", (ch[0], ch[1], ch[2], "termo", agora()))
    if r == "aplicado":
        registrar(con, autor, "TERMO_APLICADO", termo=int(termo["termo"]), texto=termo.get("classe"))
        # 🔵 15/12, dele: "itens de contrato ganham vínculo de nascimento do inventário, quando chegarem no
        # contrato". A linha nasce com o CÓDIGO do item (pelo vínculo do nome do termo), se houver vínculo.
        if con.execute("SELECT 1 FROM sqlite_master WHERE name='vinculo_item'").fetchone():
            from . import amarracao
            amarracao.amarrar_inventario(con)
    return r


def definir_placa(con, veiculo_id: int, placa: str, autor: str) -> None:
    """A vaga 'a definir' ganhou placa: o MESMO veiculo troca o identificador provisorio pela placa."""
    v = con.execute("SELECT cliente_chave, ident_tipo, ident, situacao FROM cliente_veiculo WHERE id=?", (veiculo_id,)).fetchone()
    if not v: raise ValueError("veiculo nao existe")
    if v[1] != "provisorio": raise ValueError("este veiculo ja tem identificador definitivo: " + v[2])
    k = chave_placa(placa)
    if not k: raise ValueError("placa vazia")
    if con.execute("SELECT 1 FROM cliente_veiculo WHERE cliente_chave=? AND ident=? AND situacao='ATIVO'", (v[0], k)).fetchone():
        raise ValueError("este cliente ja tem um veiculo ativo com a placa " + k)
    con.execute("UPDATE cliente_veiculo SET ident_tipo='placa', ident=? WHERE id=?", (k, veiculo_id))
    registrar(con, autor, "PLACA_DEFINIDA", veiculo_id=veiculo_id, de=v[2], para=k)


def reajustar(con, veiculo_id: int, item: str, novo_valor_cent: int, autor: str, motivo: str) -> None:
    """Mudanca de valor que NAO vem de termo (reajuste). Fecha a linha mensal e abre outra, guardando o valor anterior."""
    if not (motivo or "").strip(): raise ValueError("reajuste pede motivo")
    l = con.execute("SELECT id, valor_mensal_cent, termo_entrada, seq_entrada FROM inventario WHERE veiculo_id=? AND item=? AND natureza='MENSAL' AND situacao='VIGENTE'", (veiculo_id, item)).fetchone()
    if not l: raise ValueError("nao ha linha mensal vigente deste item neste veiculo")
    con.execute("UPDATE inventario SET situacao='ENCERRADO' WHERE id=?", (l[0],))
    con.execute("INSERT INTO inventario (veiculo_id, item, natureza, valor_mensal_cent, valor_anterior_cent, termo_entrada, seq_entrada, codigo) VALUES (?,?,?,?,?,?,?, (SELECT codigo FROM inventario WHERE id=?))",
                (veiculo_id, item, "MENSAL", int(novo_valor_cent), l[1], l[2], l[3], l[0]))   # 15/12: o reajuste mantém o código de nascimento
    registrar(con, autor, "REAJUSTE", veiculo_id=veiculo_id, de=str(l[1]), para=str(int(novo_valor_cent)), texto=item + " | " + motivo)


def resolver_pendencia(con, pendencia_id: int, autor: str) -> None:
    con.execute("UPDATE pendencia SET resolvida_em=?, resolvida_por=? WHERE id=? AND resolvida_em IS NULL", (agora(), autor, pendencia_id))
