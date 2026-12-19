"""18/12 -- FOTOS: "alterou, muda tudo" + visualizador "igual do WhatsApp, um quadrado com a foto" +
"no chat com outra pessoa, foto ao lado do nome no topo".
Junto vai a frente da Karla (`estado/sessao.js` relendo `/api/telas` a cada 60 s e o teste dela).

Uso:  python3 aplicar_fotos_1812.py <raiz do projeto> <pasta do pacote>
      ex.: python3 aplicar_fotos_1812.py /home/claude/movizap_painel /home/claude/fpsl_interno/sonda/menu_1812/pacote

Regras: cada troca e EXATA e o trecho antigo tem de aparecer UMA vez; arquivo trocado inteiro (sessao.js)
tem de estar com o md5 de quando foi preparado; arquivo NOVO nao pode existir. Se qualquer conferencia
falhar, NADA e gravado. Backup de cada arquivo existente em <arquivo>.bak_2026-12-18_foto2.
"""
import hashlib, pathlib, shutil, sys

RAIZ = pathlib.Path(sys.argv[1])
PAC = pathlib.Path(sys.argv[2])
F = RAIZ / "frontend" / "src"

# ---------------------------------------------------------------- arquivos inteiros
# (destino, origem no pacote, md5 exigido do destino atual ou None = arquivo novo)
INTEIROS = [
    (F / "util" / "fotos.js", PAC / "fotos.js", None),
    (F / "componentes" / "VerFoto.vue", PAC / "VerFoto.vue", None),
    (F / "fotos_ao_vivo_1812.teste.js", PAC / "fotos_ao_vivo_1812.teste.js", None),
    (F / "estado" / "sessao.js", PAC / "sessao.js", "5e486737a64747e4dea5e28ec17c83a8"),     # frente da Karla
    (F / "telas_ao_vivo_1812.teste.js", PAC / "telas_ao_vivo_1812.teste.js", None),          # teste da Karla
]

# ---------------------------------------------------------------- trocas exatas
WATCH_MEU = """const minhaFoto = ref('')
watch(() => [sessao.usuario?.atendenteId, sessao.usuario?.temFoto], async ([id, tem]) => {
  if (minhaFoto.value) URL.revokeObjectURL(minhaFoto.value)
  minhaFoto.value = ''
  if (!id || !tem) return
  try {
    const { pedirBlob } = await import('../api/cliente.js')
    minhaFoto.value = URL.createObjectURL(await pedirBlob(`/api/atendentes/${id}/foto`))
  } catch {
    minhaFoto.value = ''
  }
}, { immediate: true })"""
COMPUTED_MEU = """/* 🆕 18/12, dele: *"alterou, muda tudo"*. A foto vem de `util/fotos.js` (um lugar só): troca
   feita na Minha conta, ou em outra máquina, aparece aqui sem F5. ⚠️ O blob é DE LÁ -- não revogar aqui. */
const minhaFoto = computed(() => fotoDe(sessao.usuario?.atendenteId, sessao.usuario?.temFoto))"""

TROCAS = {
    F / "App.vue": [
        ("""import AvisosDeEvento from './componentes/AvisosDeEvento.vue'""",
         """import AvisosDeEvento from './componentes/AvisosDeEvento.vue'
import VerFoto from './componentes/VerFoto.vue'"""),
        ("""    <AvisosDeEvento />
  </div>""",
         """    <AvisosDeEvento />
    <!-- 🆕 18/12, dele: clicar na foto de alguém abre a foto grande, "igual do WhatsApp". -->
    <VerFoto />
  </div>"""),
    ],
    # O menu: só a fonte da foto muda. ⚠️ O clique no avatar CONTINUA abrindo a Minha conta (atalho dele
    # de 09/12): o visualizador não entra aqui sem decisão dele.
    F / "componentes" / "MenuLateral.vue": [
        ("""import { iniciais, corDaInicial } from '../util/avatar.js'""",
         """import { iniciais, corDaInicial } from '../util/avatar.js'
import { fotoDe } from '../util/fotos.js'"""),
        (WATCH_MEU, COMPUTED_MEU),
    ],
    F / "telas" / "Inicio.vue": [
        ("""import { repetirVisivel } from '../util/visivel.js'""",
         """import { repetirVisivel } from '../util/visivel.js'
import { fotoDe, abrirFoto } from '../util/fotos.js'"""),
        (WATCH_MEU, COMPUTED_MEU),
        ("""  if (relogio) relogio()
  if (minhaFoto.value) URL.revokeObjectURL(minhaFoto.value)
})""",
         """  if (relogio) relogio()
})"""),
        ("""            <img v-if="minhaFoto" :src="minhaFoto" alt="" class="inicio__avatar-foto" />""",
         """            <img v-if="minhaFoto" :src="minhaFoto" alt="" class="inicio__avatar-foto" title="Ver foto"
                 @click="abrirFoto(sessao.usuario?.atendenteId, sessao.usuario?.nome, sessao.usuario?.temFoto)" />"""),
        (""".inicio__avatar-foto { width: 100%; height: 100%; border-radius: var(--r-full); object-fit: cover; }""",
         """.inicio__avatar-foto { width: 100%; height: 100%; border-radius: var(--r-full); object-fit: cover; cursor: zoom-in; }"""),
    ],
    F / "telas" / "MinhaConta.vue": [
        ("""import TemaDesenho from '../componentes/TemaDesenho.vue'""",
         """import TemaDesenho from '../componentes/TemaDesenho.vue'
import { fotos, urlFoto, minhaFotoMudou, abrirFoto } from '../util/fotos.js'"""),
        # a prévia relê quando a versão no servidor muda (outra máquina) e pede pela URL com versão
        ("""watch(() => [perfil.value?.id, perfil.value?.tem_foto, versaoFoto.value], async ([id, tem]) => {""",
         """watch(() => [perfil.value?.id, perfil.value?.tem_foto, versaoFoto.value,
             fotos.versoes?.[perfil.value?.id]], async ([id, tem]) => {"""),
        ("""    fotoBlob.value = URL.createObjectURL(await pedirBlob(`/api/atendentes/${id}/foto`))""",
         """    fotoBlob.value = URL.createObjectURL(await pedirBlob(urlFoto(id)))"""),
        ("""async function subirFoto (evento) {""",
         """/* 🆕 18/12, dele: *"alterou, muda tudo"*. Subir ou tirar a foto aqui muda na hora o menu, o
   Início e o chat desta página (`util/fotos.js` relê as versões); nos colegas, em até 60 s. */
async function avisarFotoNaSessao () {
  if (sessao.usuario) sessao.usuario.temFoto = !!perfil.value?.tem_foto
  await minhaFotoMudou(perfil.value?.id, !!perfil.value?.tem_foto)
}

async function subirFoto (evento) {"""),
        ("""    await carregar()
    versaoFoto.value = Date.now()
    recado.value = 'Foto salva.'""",
         """    await carregar()
    versaoFoto.value = Date.now()
    await avisarFotoNaSessao()
    recado.value = 'Foto salva.'"""),
        ("""    await carregar()
    versaoFoto.value = Date.now()
    recado.value = 'Foto removida. Voltou para as suas iniciais.'""",
         """    await carregar()
    versaoFoto.value = Date.now()
    await avisarFotoNaSessao()
    recado.value = 'Foto removida. Voltou para as suas iniciais.'"""),
        ("""              :src="fotoBlob"
              :alt="`Foto de ${perfil.nome}`"
            />""",
         """              :src="fotoBlob"
              :alt="`Foto de ${perfil.nome}`"
              title="Ver foto"
              style="cursor: zoom-in"
              @click="abrirFoto(perfil.id, perfil.nome, true)"
            />"""),
    ],
    F / "telas" / "ChatInterno.vue": [
        ("""import { corDaInicial, iniciais } from '../util/avatar.js'""",
         """import { corDaInicial, iniciais } from '../util/avatar.js'
import { fotoDe, abrirFoto } from '../util/fotos.js'"""),
        ("""/* 🆕 09/12: a foto do colega vem COM o token (`pedirBlob` → object URL), uma
   vez por pessoa. `<img src="/api/atendentes/N/foto">` direto voltava 401: o
   navegador não manda o Authorization em `src`. */
const fotos = ref({})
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
         """/* 🆕 09/12: a foto do colega vem COM o token (`pedirBlob` → object URL).
   🆕 18/12, dele: *"alterou, muda tudo"* -- a foto agora vem de `util/fotos.js`: o colega
   que troca a foto aparece com a nova aqui em até 60 s, sem F5; quem tira volta às iniciais. */"""),
        ("""                <img v-if="sl.com_tem_foto && sl.com_id && fotoDe(sl.com_id)" class="ci__avatar-foto"
                     :src="fotoDe(sl.com_id)" :alt="sl.com || ''" />""",
         """                <img v-if="sl.com_id && fotoDe(sl.com_id, sl.com_tem_foto)" class="ci__avatar-foto"
                     :src="fotoDe(sl.com_id, sl.com_tem_foto)" :alt="sl.com || ''" />"""),
        # "Começar conversa": até aqui só iniciais
        ("""              <span class="ci__avatar" :style="{ background: corDaInicial(c.nome) }"
                    aria-hidden="true">
                {{ iniciais(c.nome) }}
""",
         """              <span class="ci__avatar" :style="{ background: corDaInicial(c.nome) }"
                    aria-hidden="true">
                <img v-if="fotoDe(c.id)" class="ci__avatar-foto" :src="fotoDe(c.id)" :alt="c.nome || ''" />
                <template v-else>{{ iniciais(c.nome) }}</template>
"""),
        # O TOPO da conversa direta: o avatar da pessoa ao lado do nome (dele: "foto ao lado do nome no
        # topo"). Com foto, clicar abre o visualizador; sem foto, as iniciais (sem clique).
        # Grupo e Anotações não têm uma pessoa só: ficam como estavam.
        # ⚠️ O clique na LISTA continua abrindo a conversa (não foi roubado).
        ("""            <!-- 🆕 17/12: no celular o nome e a frase ficam um sobre o outro
                 (`ci__quem`); no computador o grupo não existe para o layout. -->
            <span class="ci__quem">""",
         """            <!-- 🆕 18/12, dele: *"no chat com outra pessoa, foto ao lado do nome no topo"*; e clicar
                 nela abre a foto grande (*"igual do WhatsApp"*). Grupo e Anotações: sem avatar. -->
            <span v-if="!ehGrupo && sala.com_id" class="ci__cab-avatar"
                  :style="{ background: corDaInicial(sala.com || '') }">
              <button v-if="fotoDe(sala.com_id, sala.com_tem_foto)" type="button" class="ci__cab-foto"
                      :title="`Ver a foto de ${sala.com || ''}`" :aria-label="`Ver a foto de ${sala.com || ''}`"
                      @click="abrirFoto(sala.com_id, sala.com, sala.com_tem_foto)">
                <img :src="fotoDe(sala.com_id, sala.com_tem_foto)" alt="" />
              </button>
              <template v-else>{{ iniciais(sala.com || '') }}</template>
            </span>
            <!-- 🆕 17/12: no celular o nome e a frase ficam um sobre o outro
                 (`ci__quem`); no computador o grupo não existe para o layout. -->
            <span class="ci__quem">"""),
        (""".ci__avatar :deep(.tema-desenho--enfeite) { z-index: var(--z-conteudo); }""",
         """.ci__avatar :deep(.tema-desenho--enfeite) { z-index: var(--z-conteudo); }
/* 🆕 18/12: o avatar do colega no TOPO da conversa direta (foto clicável ou iniciais). */
.ci__cab-avatar {
  flex: none; width: 36px; height: 36px; border-radius: var(--r-full); overflow: hidden;
  display: inline-flex; align-items: center; justify-content: center;
  color: #fff; font-size: var(--txt-xs); font-weight: var(--peso-forte); user-select: none;
}
.ci__cab-foto {
  display: block; width: 100%; height: 100%; padding: 0; border: 0;
  background: transparent; cursor: zoom-in;
}
.ci__cab-foto img { display: block; width: 100%; height: 100%; object-fit: cover; }
.ci__cab-foto:focus-visible { outline: 2px solid var(--menu-texto-forte); outline-offset: -2px; }"""),
    ],
    # Cadastro > Atendentes: era `<img src="/api/...">` direto -- volta 401 (sem o token). Agora pelo util.
    F / "telas" / "Atendentes.vue": [
        ("""import { corDaInicial, iniciais } from '../util/avatar.js'""",
         """import { corDaInicial, iniciais } from '../util/avatar.js'
import { fotoDe, abrirFoto } from '../util/fotos.js'"""),
        ("""                    <img v-if="a.tem_foto" :src="`/api/atendentes/${a.id}/foto`" alt="" />""",
         """                    <img v-if="fotoDe(a.id, a.tem_foto)" :src="fotoDe(a.id, a.tem_foto)" alt="" title="Ver foto"
                         style="cursor: zoom-in" @click.stop="abrirFoto(a.id, a.nome, a.tem_foto)" />"""),
        ("""          <img v-if="editando.tem_foto" :src="`/api/atendentes/${editando.id}/foto`" alt="" />""",
         """          <img v-if="editando.id && fotoDe(editando.id, editando.tem_foto)" :src="fotoDe(editando.id, editando.tem_foto)"
               alt="" title="Ver foto" style="cursor: zoom-in"
               @click.stop="abrirFoto(editando.id, editando.nome, editando.tem_foto)" />"""),
    ],
    F / "telas" / "cadastro" / "Interno.vue": [
        ("""import { api as apiMz } from '../../api/cliente.js'""",
         """import { api as apiMz } from '../../api/cliente.js'
import { fotoDe, abrirFoto } from '../../util/fotos.js'"""),
        ("""const fotoUrl = ref('')
watch(() => pessoa.value?.mz?.id, async (id) => {
  if (fotoUrl.value) URL.revokeObjectURL(fotoUrl.value)
  fotoUrl.value = ''
  if (!id) return
  try {
    const { pedirBlob } = await import('../../api/cliente.js')
    fotoUrl.value = URL.createObjectURL(await pedirBlob(`/api/atendentes/${id}/foto`))
  } catch {
    fotoUrl.value = ''
  }
})""",
         """/* 🆕 18/12: pelo `util/fotos.js` (um lugar só) -- troca de foto aparece aqui também. */
const fotoUrl = computed(() => fotoDe(pessoa.value?.mz?.id, true))"""),
        ("""            <img v-if="fotoUrl" :src="fotoUrl" class="cadint__foto" :alt="`Foto de ${pessoa.nome || ''}`" />""",
         """            <img v-if="fotoUrl" :src="fotoUrl" class="cadint__foto" :alt="`Foto de ${pessoa.nome || ''}`"
                 title="Ver foto" style="cursor: zoom-in" @click="abrirFoto(pessoa.mz.id, pessoa.nome, true)" />"""),
    ],
    RAIZ / "movizap" / "main.py": [
        ("""    caminho = pathlib.Path(linha["foto"])
    if not caminho.exists():
        raise HTTPException(status_code=404, detail="Arquivo não está no disco.")
    return FileResponse(caminho)
""",
         """    caminho = pathlib.Path(linha["foto"])
    if not caminho.exists():
        raise HTTPException(status_code=404, detail="Arquivo não está no disco.")
    # 🆕 18/12: a URL é a mesma quando a pessoa TROCA a foto. Sem `no-cache` o navegador devolvia
    # a anterior do cache por horas (frescor heurístico do Last-Modified); com ele, confere o ETag.
    return FileResponse(caminho, headers={"Cache-Control": "no-cache"})


@app.get("/api/fotos/atendentes")
def versoes_das_fotos(usuario: dict = Depends(auth.get_usuario)):
    \"\"\"🆕 18/12, dele: *"alterou, muda tudo"*. A VERSÃO da foto de cada atendente (o instante,
    em ms, em que o arquivo foi gravado); quem não tem foto não aparece. As telas releem isto a
    cada 60 s (`frontend/src/util/fotos.js`) e buscam de novo só a foto que mudou.

    ⚠️ Fora de `/api/atendentes/...` de propósito: `GET /api/atendentes/{atendente_id}` vem
    antes no registro e tomaria "fotos" por id (422). Sem `requer_tela`, como a própria foto:
    ela existe para ser vista pelos colegas.
    \"\"\"
    versoes = {}
    for l in banco.varios("SELECT id, foto FROM atendente WHERE foto IS NOT NULL"):
        try:
            versoes[str(l["id"])] = pathlib.Path(l["foto"]).stat().st_mtime_ns // 1_000_000
        except OSError:
            pass
    return {"versoes": versoes}
"""),
    ],
}

def md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest()

novos, erros = {}, []
for destino, origem, exigido in INTEIROS:
    if not origem.exists():
        erros.append(f"falta no pacote: {origem}")
    elif exigido is None and destino.exists():
        erros.append(f"arquivo novo ja existe: {destino}")
    elif exigido is not None and (not destino.exists() or md5(destino) != exigido):
        erros.append(f"{destino} mudou desde o preparo (md5 {md5(destino) if destino.exists() else '-'} != {exigido})")
    else:
        novos[destino] = origem.read_text(encoding="utf-8")
for arq, trocas in TROCAS.items():
    texto = arq.read_text(encoding="utf-8")
    for antigo, novo in trocas:
        n = texto.count(antigo)
        if n != 1:
            erros.append(f"{arq}: {n} ocorrencia(s) de: {antigo[:120]!r}")
            continue
        texto = texto.replace(antigo, novo)
    novos[arq] = texto
if erros:
    sys.exit("ABORTADO, nada gravado:\n  " + "\n  ".join(erros))
for arq, texto in novos.items():
    if arq.exists():
        shutil.copy2(arq, str(arq) + ".bak_2026-12-18_foto2")
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(texto, encoding="utf-8")
    print("gravado:", arq)
