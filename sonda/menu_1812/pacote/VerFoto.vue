<script setup>
/* ============================================================================
   🆕 18/12 — o visualizador da foto do atendente. Dele: *"habilite visualizar
   a foto do perfil quando clicar no ícone"* e *"igual do WhatsApp mesmo, um
   quadrado com a foto"*: fundo escuro, o nome em cima e a foto num QUADRADO
   (1:1, `object-fit: cover`, sem recorte em círculo). Fecha no X, no Esc e no
   clique fora. Montado UMA vez na casca (`App.vue`); quem abre é
   `abrirFoto(id, nome)` de `util/fotos.js`, que não abre nada para quem não
   tem foto.
   ⚠️ Classes próprias (`verfoto__*`): o estilo é escopado, e copiar
   `.modal__*` de outra tela daria marcação sem forma.
   ============================================================================ */
import { computed, onMounted, onUnmounted } from 'vue'
import { fotos, fotoDe, fecharFoto } from '../util/fotos.js'

const aberta = computed(() => fotos.aberta)
const url = computed(() => (aberta.value ? fotoDe(aberta.value.id, true) : ''))

function tecla(e) { if (e.key === 'Escape' && fotos.aberta) fecharFoto() }
onMounted(() => document.addEventListener('keydown', tecla))
onUnmounted(() => document.removeEventListener('keydown', tecla))
</script>

<template>
  <div v-if="aberta && url" class="verfoto__fundo" role="dialog" aria-modal="true"
       :aria-label="`Foto de ${aberta.nome || ''}`" @click.self="fecharFoto">
    <div class="verfoto__caixa">
      <div class="verfoto__topo">
        <strong class="verfoto__nome">{{ aberta.nome }}</strong>
        <button type="button" class="verfoto__fechar" aria-label="Fechar a foto" @click="fecharFoto">
          <i class="bi bi-x-lg" aria-hidden="true"></i>
        </button>
      </div>
      <img class="verfoto__img" :src="url" :alt="`Foto de ${aberta.nome || ''}`" />
    </div>
  </div>
</template>

<style scoped>
.verfoto__fundo {
  position: fixed; inset: 0; z-index: calc(var(--z-modal, 50) + 40);
  background: rgba(0, 0, 0, .82);
  display: flex; align-items: center; justify-content: center;
  padding: var(--e-4);
}
.verfoto__caixa { display: flex; flex-direction: column; gap: var(--e-2); width: min(78vmin, 560px); }
.verfoto__topo { display: flex; align-items: center; gap: var(--e-2); color: #fff; }
.verfoto__nome {
  flex: 1 1 auto; min-width: 0; font-size: var(--txt-lg); font-weight: var(--peso-forte);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.verfoto__fechar {
  flex: none; width: 40px; height: 40px; border: 0; border-radius: var(--r-full);
  background: rgba(255, 255, 255, .14); color: #fff; font-size: 18px; cursor: pointer;
  display: inline-flex; align-items: center; justify-content: center;
}
.verfoto__fechar:hover { background: rgba(255, 255, 255, .26); }
.verfoto__fechar:focus-visible { outline: 2px solid #fff; outline-offset: 2px; }
.verfoto__img {
  display: block; width: 100%; aspect-ratio: 1 / 1; object-fit: cover;
  border-radius: var(--r-sm, 4px); background: #111; box-shadow: 0 10px 40px rgba(0, 0, 0, .5);
}
</style>
