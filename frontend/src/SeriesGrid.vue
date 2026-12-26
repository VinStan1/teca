<script setup lang="ts">
import { computed, ref } from 'vue'
import { BookOpen, BookOpenCheck, Search, X } from 'lucide-vue-next'
import { api, media, notify, state, type Obj } from './lib'

const props = defineProps<{ series: Obj[] }>()
const search = ref('')
const normalize = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim()
const visible = computed(() => {
  const term = normalize(search.value)
  return props.series.filter(a => normalize(a.series || 'Senza collana').includes(term))
})
function remember(series: string) {
  if (!series || state.job.status === 'running') return
  state.last = series
  if (state.access === 'local') api('action', { action: 'settings', values: { last: series } }).catch(e => notify(e.message))
}
</script>

<template>
  <div class="row series-tools">
    <div class="search">
      <Search />
      <input v-model="search" aria-label="Filtra collane" placeholder="Filtra collane" />
      <button v-if="search" class="plain" aria-label="Cancella filtro" @click="search = ''"><X /></button>
    </div>
    <small>{{ visible.length }} {{ visible.length === 1 ? 'collana' : 'collane' }}</small>
    <router-link v-if="series.length && state.access !== 'read'" class="button primary push"
      :to="{path:'/catalogazione', query:visible.length===1 ? {series:visible[0].series} : {}}">
      <BookOpenCheck />Catalogazione assistita
    </router-link>
  </div>
  <div class="grid series-grid">
    <router-link
      v-for="a in visible"
      :key="a.series"
      :to="{
        path: '/fumetti',
        query: { kind: 'book', sort: 'number', ...(a.series ? { series: a.series } : { no_series: '1' }) },
      }"
      @click="remember(a.series)"
      class="series-tile"
    >
      <div class="frame">
        <img v-if="a.photo" :src="media(a.photo)" loading="lazy"
          :alt="(a.series || 'Senza collana') + (a.cover_number ? ' n. ' + a.cover_number : '')" />
        <BookOpen v-else />
      </div>
      <h3>{{ a.series || 'Senza collana' }}</h3>
      <small>
        {{ a.numbers }} {{ a.numbers === 1 ? 'numero' : 'numeri' }} ·
        {{ a.total }} {{ a.total === 1 ? 'elemento' : 'elementi' }}
      </small>
      <small v-if="a.total > a.cards || a.missing">
        <span v-if="a.total > a.cards">{{ a.total - a.cards }} {{ a.total - a.cards === 1 ? 'copia extra' : 'copie extra' }}</span>
        <span v-if="a.total > a.cards && a.missing"> · </span>
        <span v-if="a.missing">{{ a.missing }} senza numero</span>
      </small>
    </router-link>
  </div>
  <div v-if="!visible.length" class="empty">
    <BookOpen />
    <h2>{{ search ? 'Nessuna collana trovata' : 'Ancora nessun albo' }}</h2>
    <button v-if="search" @click="search = ''">Mostra tutte</button>
      <router-link v-else-if="state.access === 'local'" to="/importa">Importa scansioni</router-link>
  </div>
</template>

<style scoped>
.series-tools { margin: 20px 0 25px; }
.series-tools .search { width: min(390px, 100%); background: var(--sheet); }
.series-tile { min-width: 0; color: var(--ink); }
.series-tile:hover { text-decoration: none; color: var(--pine); }
.series-tile:hover .frame { background: #e2e4dc; border-color: #748779; }
.series-tile h3 { margin: 10px 0 3px; line-height: 1.3; }
</style>
