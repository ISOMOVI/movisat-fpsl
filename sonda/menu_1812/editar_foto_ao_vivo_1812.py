"""18/12 -- a foto da pessoa no MENU LATERAL (e no Inicio) acompanha a troca feita na Minha conta, a foto do
colega no chat interno tenta de novo depois de uma falha, e a rota da foto deixa de ser servida do cache do
navegador sem conferir.

Uso:  python3 editar_foto_ao_vivo_1812.py <raiz do projeto>      (ex.: /home/claude/movizap_painel)
Cada troca e EXATA e o trecho antigo tem de aparecer UMA vez; se qualquer um falhar, NADA e gravado.
Backup de cada arquivo em <arquivo>.bak_2026-12-18_foto antes de gravar.
"""
import pathlib, shutil, sys

RAIZ = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/home/claude/movizap_painel")
F = RAIZ / "frontend" / "src"

WATCH_ANTIGO = """watch(() => [sessao.usuario?.atendenteId, sessao.usuario?.temFoto], async ([id, tem]) => {
  if (minhaFoto.value) URL.revokeObjectURL(minhaFoto.value)
  minhaFoto.value = ''
  if (!id || !tem) return
  try {
    const { pedirBlob } = await import('../api/cliente.js')
    minhaFoto.value = URL.createObjectURL(await pedirBlob(`/api/atendentes/${id}/foto`))"""

WATCH_NOVO = """/* 🆕 18/12, dele: *"no menu lateral ... não está aparecendo a foto"*. Quem subia a foto na
   Minha conta continuava com as iniciais aqui até dar F5: o `temFoto` da sessão só era lido no
   login. A Minha conta agora avisa (`temFoto` + `fotoVersao`) e a versão entra na URL, para o
   navegador não devolver a foto anterior do cache. */
watch(() => [sessao.usuario?.atendenteId, sessao.usuario?.temFoto, sessao.usuario?.fotoVersao], async ([id, tem, versao]) => {
  if (minhaFoto.value) URL.revokeObjectURL(minhaFoto.value)
  minhaFoto.value = ''
  if (!id || !tem) return
  try {
    const { pedirBlob } = await import('../api/cliente.js')
    minhaFoto.value = URL.createObjectURL(await pedirBlob(`/api/atendentes/${id}/foto${versao ? `?v=${versao}` : ''}`))"""

TROCAS = {
    F / "componentes" / "MenuLateral.vue": [(WATCH_ANTIGO, WATCH_NOVO)],
    F / "telas" / "Inicio.vue": [(WATCH_ANTIGO, WATCH_NOVO)],
    # ⚠️ A URL da prévia da própria Minha conta NÃO muda: `telas_novas.teste.js` trava
    # `/api/atendentes/7/foto` exato. A foto nova ali chega fresca pelo `no-cache` da rota (main.py).
    F / "telas" / "MinhaConta.vue": [
        ("""    await carregar()
    versaoFoto.value = Date.now()
    recado.value = 'Foto salva.'""",
         """    await carregar()
    versaoFoto.value = Date.now()
    avisarFotoNaSessao()
    recado.value = 'Foto salva.'"""),
        ("""    await carregar()
    versaoFoto.value = Date.now()
    recado.value = 'Foto removida. Voltou para as suas iniciais.'""",
         """    await carregar()
    versaoFoto.value = Date.now()
    avisarFotoNaSessao()
    recado.value = 'Foto removida. Voltou para as suas iniciais.'"""),
        ("""async function subirFoto (evento) {""",
         """/* 🆕 18/12: o avatar do MENU LATERAL e o do Início leem `sessao.usuario.temFoto`, que só era
   preenchido no login -- subir ou tirar a foto aqui não chegava lá até o F5. */
function avisarFotoNaSessao () {
  if (!sessao.usuario) return
  sessao.usuario.temFoto = !!perfil.value?.tem_foto
  sessao.usuario.fotoVersao = versaoFoto.value
}

async function subirFoto (evento) {"""),
    ],
    F / "telas" / "ChatInterno.vue": [
        ("""const fotos = ref({})
const fotoPedida = new Set()
function fotoDe(id) {
  if (fotos.value[id]) return fotos.value[id]
  if (!fotoPedida.has(id)) {
    fotoPedida.add(id)
    pedirBlob(`/api/atendentes/${id}/foto`)
      .then((b) => { fotos.value = { ...fotos.value, [id]: URL.createObjectURL(b) } })
      .catch(() => {})
  }
  return ''
}""",
         """const fotos = ref({})
const fotoPedida = new Set()
/* 🆕 18/12: uma falha (a foto sendo trocada naquele segundo, rede) prendia o colega nas iniciais
   até o F5: o id ficava em `fotoPedida` para sempre. Agora tenta de novo depois de 30 s. */
const fotoFalhouEm = new Map()
const ESPERA_FOTO_MS = 30000
function fotoDe(id) {
  if (fotos.value[id]) return fotos.value[id]
  const falhou = fotoFalhouEm.get(id)
  if (!fotoPedida.has(id) && !(falhou && Date.now() - falhou < ESPERA_FOTO_MS)) {
    fotoPedida.add(id)
    pedirBlob(`/api/atendentes/${id}/foto`)
      .then((b) => { fotoFalhouEm.delete(id); fotos.value = { ...fotos.value, [id]: URL.createObjectURL(b) } })
      .catch(() => { fotoFalhouEm.set(id, Date.now()) })
      .finally(() => { fotoPedida.delete(id) })
  }
  return ''
}"""),
    ],
    RAIZ / "movizap" / "main.py": [
        ("""    caminho = pathlib.Path(linha["foto"])
    if not caminho.exists():
        raise HTTPException(status_code=404, detail="Arquivo não está no disco.")
    return FileResponse(caminho)""",
         """    caminho = pathlib.Path(linha["foto"])
    if not caminho.exists():
        raise HTTPException(status_code=404, detail="Arquivo não está no disco.")
    # 🆕 18/12: a URL é a mesma quando a pessoa TROCA a foto. Sem `no-cache` o navegador devolvia
    # a anterior do cache por horas (frescor heurístico do Last-Modified); com ele, confere o ETag
    # a cada pedido (304 quando não mudou).
    return FileResponse(caminho, headers={"Cache-Control": "no-cache"})"""),
    ],
}

novos = {}
for arq, trocas in TROCAS.items():
    texto = arq.read_text(encoding="utf-8")
    for antigo, novo in trocas:
        n = texto.count(antigo)
        if n != 1:
            sys.exit(f"ABORTADO, nada gravado: {arq} tem {n} ocorrencia(s) de:\n{antigo[:160]}")
        texto = texto.replace(antigo, novo)
    novos[arq] = texto

for arq, texto in novos.items():
    shutil.copy2(arq, str(arq) + ".bak_2026-12-18_foto")
    arq.write_text(texto, encoding="utf-8")
    print("gravado:", arq)
