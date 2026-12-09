"""Varredura: a tela voltou a explicar? 02/12/2026.

🚨 POR QUE ESTA VARREDURA EXISTE. Regra dele, 02/12, depois de ler os meus
mockups: *"ambas tem muito lixo e informação de comentarios e dados que não
pedi"* e *"certificar que os comentarios, explicações e lixos de tela não
atrapalham eles"*. 📏 Medido nos mockups antes da limpeza: **54%** do texto
visível da tela de Cobrança era prosa minha. Promessa não serve: isto mede.

🚨 `M11` — VARREDURA POR LISTA DE TELAS, NÃO POR PADRÃO. A lista abaixo é
nominal e escrita à mão. Varredura por `glob` acha a tela nova e **esquece** de
exigir dela o que exige das outras -- e foi assim que a `HST_3.1` ficou fora.

🚨 O TETO É O QUE A TELA JÁ TINHA, não zero. As telas antigas carregam texto que
foi decidido antes desta regra, e reescrevê-las sem pedido dele seria mexer na
forma -- o erro de 25/11. Então o teto de cada uma é o seu próprio tamanho de
hoje: a varredura **não manda cortar o que existe, ela impede crescer**.

⚠️ O QUE ELA NÃO VÊ: se o texto é útil. Ela conta caracteres de prosa. Texto
curto e inútil passa; texto longo e necessário falha e tem de ser discutido --
e discutir é o ponto.

Roda na VPS:  venv/bin/python tests/conferir_prosa_na_tela.py
Só leitura.
"""
import pathlib
import re
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
FRONT = RAIZ / "frontend"

# ── A lista nominal, com o teto de prosa de cada tela (caracteres).
# Medido em 02/12 com esta mesma varredura. Baixar um teto é sempre bem-vindo;
# subir um exige a palavra dele, e o diff mostra quem subiu.
TETOS = {
    # 🆕 02/12: as duas abas novas nascem com teto ZERO -- elas foram escritas
    # depois da regra dele, então nenhum parágrafo é herança a respeitar.
    "financeiro.html": 0,
    "cobranca.html": 0,
    # 🆕 03/12: as 4 telas do modulo Cadastros. Teto ZERO pelo mesmo motivo das
    # duas acima -- nasceram depois da regra dele, entao nao ha heranca a
    # respeitar. ⚠️ A `cadastros_parceiros.html` chegou a ter um paragrafo
    # explicando por que o FPSL e dono (o Harmonit nao tem rota de fornecedor);
    # a explicacao foi para o `cadastro_tabelas.py`, onde quem programa a le, e
    # a tela ficou com o rotulo. Esta varredura e que pegou.
    "cadastros.html": 0,
    "cadastros_empresas.html": 0,
    "cadastros_parceiros.html": 0,
    "cadastros_interno.html": 0,
    # 🆕 03/12: as 3 telas de leitura de Contratos. Teto ZERO, como as de
    # Cadastros: nasceram depois da regra dele.
    #
    # ⚠️ ELAS TEM TEXTO, E NAO E PROSA DIDATICA: a CTR_2.2 diz quantos eventos
    # ficaram FORA do grafico (3.772 dos 12.132) e por que, e a CTR_2.3 abre
    # dizendo a idade do retrato da auditoria. Frase que da o estado do dado e
    # parte do dado; o que o teto barra e o paragrafo que ENSINA a tela.
    "contratos_resumo.html": 0,
    "contratos_movimentacao.html": 0,
    "contratos_auditoria.html": 0,
    "cadastro_placas.html": 590,
    # 08/12: padrão novo, sem prosa (576 -> 0).
    "conferencia_fechamento.html": 0,
    "config.html": 43,
    # 08/12: padrão novo, sem prosa (407 -> 0).
    "contas_receber.html": 0,
    # 08/12: padrão novo, sem prosa (90 -> 0).
    "contas_receber_gerar.html": 0,
    # 🆕 08/12: a Gestão foi para o padrão novo (sem comentário em tela) -> 0.
    "contratos.html": 0,
    "demandas.html": 0,
    # 08/12: padrão novo, sem prosa (216 -> 0).
    "fechamento_tecnicos.html": 0,
    "gerar_os.html": 0,
    "harmonit_historico.html": 198,
    "login.html": 37,
    "operacoes.html": 0,
    "operacoes_historico.html": 253,
    "os_historico.html": 518,
    "planilha.html": 0,
    "registro_telas.html": 126,
    "usuarios.html": 144,
    "vinculos.html": 249,
}

# Blocos que nasceram depois da regra e por isso têm teto PRÓPRIO, apertado:
# dentro deles nenhum parágrafo passa de 120 caracteres.
BLOCOS_NOVOS = {
    # 08/12: o bloco `cardCarteira` saiu da Gestão e mora no Resumo de Contratos.
    "contratos_resumo.html": [("cardCarteira", 120)],
    "financeiro.html": [("topoCards", 120)],
    "cobranca.html": [("macro1", 120)],
}

MIN_PROSA = 26          # abaixo disto é rótulo, não prosa
ok, falhas, avisos = 0, [], []


def conferir(nome, cond, detalhe=""):
    global ok
    if cond:
        ok += 1
        print("  OK   " + nome + ((" -- " + detalhe) if detalhe else ""))
    else:
        falhas.append(nome)
        print(" FALHA " + nome + ((" -- " + detalhe) if detalhe else ""))


def sem_tags(trecho: str) -> str:
    t = re.sub(r"<[^>]+>", "", trecho)
    return re.sub(r"\s+", " ", t).strip()


def prosa_de(html: str) -> list:
    """Os parágrafos e legendas visíveis, fora de `<script>` e `<style>`."""
    corpo = re.sub(r"<script\b.*?</script>", " ", html, flags=re.S | re.I)
    corpo = re.sub(r"<style\b.*?</style>", " ", corpo, flags=re.S | re.I)
    corpo = re.sub(r"<!--.*?-->", " ", corpo, flags=re.S)
    achados = []
    for m in re.finditer(r"<(p|caption)\b[^>]*>(.*?)</\1>", corpo, re.S | re.I):
        t = sem_tags(m.group(2))
        if len(t) >= MIN_PROSA:
            achados.append(t)
    # 🚨 PONTO CEGO CORRIGIDO NO MESMO DIA: a primeira versão olhava só `<p>` e
    # `<caption>`, e sete telas marcaram **zero** -- não porque não tenham
    # texto, mas porque usam `<div class="sub">`, que é a classe da casa para a
    # descrição da tela. Varredura que mede o seletor em vez do que o operador
    # lê é a mesma doença do `M13`.
    for m in re.finditer(r'<div\b[^>]*class="[^"]*\b(?:sub|nota)\b[^"]*"[^>]*>(.*?)</div>',
                         corpo, re.S | re.I):
        t = sem_tags(m.group(1))
        if len(t) >= MIN_PROSA:
            achados.append(t)
    return achados


if "--provar" in sys.argv:
    # 🚨 A VARREDURA TAMBÉM SE PROVA, e esta é a linha 1 do `M17` aplicada a
    # ela mesma: injeta prosa EM MEMÓRIA (nenhum arquivo é tocado) e exige que
    # a medição estoure o teto. Varredura que nunca falhou é promessa, não
    # trava -- e eu já tentei provar isto por `sed` e o comando não casou,
    # devolvendo verde que não valia nada.
    alvo = FRONT / "contratos.html"
    html = alvo.read_text(encoding="utf-8")
    antes = sum(len(b) for b in prosa_de(html))
    enxerto = ('<p class="sub">' + ("Explicação didática que ninguém pediu. " * 6)
               + "</p>")
    depois = sum(len(b) for b in prosa_de(html.replace(
        '<div id="grade"></div>',
        enxerto + '<div id="grade"></div>')))
    teto = TETOS["contratos.html"]
    print("  contratos.html: %d agora, %d com a prosa injetada, teto %d"
          % (antes, depois, teto))
    pegou = depois > teto
    bloco_pegou = any(
        len(b) > 120 for b in prosa_de(
            html.replace('<div id="grade"></div>',
                         enxerto + '<div id="grade"></div>')
        )[len(prosa_de(html)):])
    print(("  OK   " if pegou else " FALHA ") + "o teto pega prosa nova")
    print(("  OK   " if bloco_pegou else " FALHA ") + "o parágrafo longo é visto")
    raise SystemExit(0 if (pegou and bloco_pegou) else 1)

if "--tetos" in sys.argv:
    # 🚨 O TETO SE MEDE E SE COLA, NUNCA SE CHUTA. A primeira versão deste
    # arquivo trazia tetos do meu palpite -- o dobro do real -- e varredura com
    # teto frouxo passa verde com a tela já cheia de texto.
    for arquivo in sorted(TETOS):
        caminho = FRONT / arquivo
        if caminho.exists():
            total = sum(len(b) for b in prosa_de(caminho.read_text(encoding="utf-8")))
            print('    "%s": %d,' % (arquivo, total))
    raise SystemExit(0)

print("\n[1] o teto de prosa de cada tela")
for arquivo, teto in sorted(TETOS.items()):
    caminho = FRONT / arquivo
    if not caminho.exists():
        avisos.append("%s não existe em disco" % arquivo)
        print("  ....  %s não existe (anotado, não é falha)" % arquivo)
        continue
    html = caminho.read_text(encoding="utf-8")
    blocos = prosa_de(html)
    total = sum(len(b) for b in blocos)
    conferir("%-28s %5d de %5d" % (arquivo, total, teto), total <= teto,
             "" if total <= teto else "passou %d caracteres" % (total - teto))

print("\n[2] os blocos que nasceram depois da regra: nenhum parágrafo longo")
for arquivo, blocos in sorted(BLOCOS_NOVOS.items()):
    html = (FRONT / arquivo).read_text(encoding="utf-8")
    for bloco_id, limite in blocos:
        # 🚨 Recorta pelo id e para no fechamento do card: regex de forma não
        # sabe aninhamento, então o recorte vai do id até o próximo
        # `<div class="card"` ou `</main>`, o que vier primeiro.
        i = html.find('id="%s"' % bloco_id)
        if i < 0:
            conferir("%s · bloco %s existe" % (arquivo, bloco_id), False,
                     "id não encontrado")
            continue
        resto = html[i:]
        fim = min([x for x in (resto.find('<div class="card"', 10),
                               resto.find("</main>")) if x > 0] or [len(resto)])
        longos = [b for b in prosa_de(resto[:fim]) if len(b) > limite]
        conferir("%s · bloco %s sem parágrafo acima de %d" % (arquivo, bloco_id, limite),
                 not longos, "" if not longos else repr(longos[0][:90]))

print("\n" + "=" * 52)
print("%d verificações OK, %d falha(s)" % (ok, len(falhas)))
for a in avisos:
    print("   aviso:", a)
if falhas:
    for f in falhas:
        print("   -", f)
    sys.exit(1)
