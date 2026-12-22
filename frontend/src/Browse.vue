<script setup lang="ts">
import Rules from './Rules.vue'
import SeriesGrid from './SeriesGrid.vue'
import ConditionSelect from './ConditionSelect.vue'
import { estimateLabels } from './valuation'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  SlidersHorizontal,
  Grid2X2,
  List,
  BookCopy,
  BookOpenCheck,
  Images,
  Heart,
  ChevronLeft,
  ChevronRight,
  Check,
  Layers,
  X,
  CheckCheck,
  Trash2,
  Undo2,
  Pencil,
  Copy,
} from 'lucide-vue-next'
import {
  api,
  state as s,
  params,
  media,
  action,
  notify,
  perform,
  edit,
  fields,
  kinds,
  range,
  updateText,
  type Obj,
  type Item,
  type Page,
} from './lib'
defineProps<{ name: string }>()
const route = useRoute(),
  router = useRouter()
const results = ref<Page>({ items: [], total: 0 }),
  series = ref<Obj[]>([]),
  show = ref(false),
  loading = ref(false)
const q = computed<Obj>(() => route.query)
const path = computed(() => route.path)
const bin = computed(() => path.value === '/cestino')
const limit = 48
const offset = computed(() => Number(q.value.start) || 0)
const list = computed(() => q.value.view === 'list')
const grouping = computed(() => q.value.view === 'series')
const filters = computed(() => {
  const f: Obj = { ...q.value }
  delete f.view
  delete f.dense
  delete f.start
  if (path.value === '/fumetti') f.kind = f.kind || 'comics'
  if (path.value === '/monete') f.kind = 'coin'
  if (path.value === '/verifica') f.state = 'pending'
  if (path.value === '/preferiti') f.favorite = 1
  if (bin.value) f.state = 'trash'
  return f
})
const flags: Obj = {
  multiple: 'Copie plurime',
  empty: 'Senza immagini',
  favorite: 'Preferiti',
  uncertain: 'Ambiguità',
  missing: 'Metadati mancanti',
  identical: 'Foto identiche',
  matches: 'Stesso numero',
  owned: 'In collezione',
}
const columns: Obj = {
  series: 'Collana',
  folder: 'Cartella',
  cycle: 'Serie',
  publisher: 'Editore',
  genre: 'Genere',
  condition: 'Condizioni',
  batch: 'Lotto',
}
const active = computed(() =>
  Object.keys(q.value).filter(
    (k) => !['start', 'dense', 'sort', 'view'].includes(k),
  ),
)
const names: Obj = {
  ...fields,
  ...flags,
  ...columns,
  q: 'Ricerca',
  state: 'Verifica',
  min: 'Min €',
  max: 'Max €',
  estimate_kind: 'Valutazione',
  no_series: 'Senza collana',
  year: 'Anno',
  aggregate: 'Per scheda',
}
let generation = 0,
  last = -1
function set(values: Obj, replace = false) {
  const query: Obj = { ...q.value, start: undefined, ...values }
  for (const k in query) if (!query[k]) delete query[k]
  router[replace ? 'replace' : 'push']({ path: path.value, query })
}
function value(e: Event) {
  return (e.target as HTMLInputElement).value
}
function label(k: string, v: string) {
  if (k === 'no_series') return ''
  if (k === 'estimate_kind') return estimateLabels[v]
  if (k === 'folder') return s.facets.folder[Number(v) - 1]
  if (k === 'kind') return kinds[v]
  if (k === 'batch') return v.slice(0, 7)
  return ({ pending: 'Da verificare', confirmed: 'Confermati' } as Obj)[v] || v
}
async function load() {
  const gen = ++generation
  loading.value = true
  try {
    if (grouping.value) {
      series.value = await api<Obj[]>('series')
      return
    }
    let f = { ...filters.value }
    if (f.folder) f.folder = s.facets.folder[Number(f.folder) - 1]
    s.filters = f
    const data = await api<Page>(
      'items?' + params({ ...f, start: offset.value, limit }),
    )
    if (gen !== generation) return
    results.value = data
    s.page = data.items.map((x) => x.id)
    if (!data.items.length && offset.value && data.total)
      set({ start: 0 }, true)
  } finally {
    loading.value = false
  }
}
watch(() => [route.fullPath, s.epoch], load, { immediate: true })
function open(x: Item) {
  s.back = route.fullPath
  router.push('/scheda/' + x.id)
}
function toggle(x: Item, i: number, e: MouseEvent) {
  if (q.value.aggregate && x.siblings > 1) {
    notify('Passa ai singoli esemplari per scegliere le copie.')
    set({ aggregate: '' })
    return
  }
  const a = new Set<number>(s.selected)
  if (e.shiftKey && last >= 0)
    results.value.items
      .slice(Math.min(last, i), Math.max(last, i) + 1)
      .forEach((o) => a.add(o.id))
  else if (a.has(x.id)) a.delete(x.id)
  else a.add(x.id)
  s.selected = [...a]
  last = i
}
async function all(full: boolean) {
  const ids = full
    ? await api<number[]>('items?' + params({ ...s.filters, ids: 1 }))
    : s.page
  s.selected = [...new Set([...s.selected, ...ids])]
}
async function bulk(op: string, text: string) {
  if (!confirm(text + ' ' + s.selected.length + ' elementi?')) return
  await perform(async () => {
    await action(op, { ids: s.selected })
    s.selected = []
    notify('Operazione completata')
  })
}
function compare(mode: string) {
  s.comparison = mode
  s.modal = 'compare'
}
</script>
<template>
  <div class="row heading">
    <div>
      <div class="eyebrow">{{ q.series ? name : 'Biblioteca' }}</div>
      <h1>{{ q.no_series ? 'Senza collana' : q.series || name }}</h1>
    </div>
    <div class="push row">
      <router-link
        v-if="!bin && (q.series || q.no_series) && path !== '/monete'"
        class="button primary"
        :to="{path: '/catalogazione', query: { series: String(q.series || '') }}"
      ><BookOpenCheck />Cataloga collana</router-link>
      <button
        v-if="path === '/fumetti'"
        @click="
          grouping ? set({ view: '' }) : router.push('/fumetti?view=series')
        "
        :class="{ chosen: grouping }"
      >
        <BookCopy />{{ grouping ? 'Elementi' : 'Collane' }}</button
      ><span class="muted">{{
        grouping
          ? series.length + ' collane'
          : results.total.toLocaleString('it-IT') +
            (q.aggregate ? ' schede' : ' elementi')
      }}</span>
    </div>
  </div>
  <template v-if="grouping"
    ><div class="panel"><Rules aliases /></div>
    <SeriesGrid :series="series" /></template
  >
  <template v-else>
    <div class="tabs" v-if="path === '/fumetti'">
      <button
        v-for="(label, k) in {
          '': 'Tutti',
          book: 'Albi',
          art: 'Tavole originali',
          unknown: 'Da classificare',
        }"
        :key="k"
        :class="{ current: (q.kind || '') === k }"
        @click="set({ kind: k, series: '', no_series: '' })"
      >
        {{ label }}
      </button>
    </div>
    <div class="row toolbar">
      <button @click="show = !show" :class="{ chosen: show }">
        <SlidersHorizontal />Filtri {{ active.length || '' }}
      </button>
      <select
        aria-label="Ordina"
        :value="q.sort || 'number'"
        @change="set({ sort: value($event) })"
      >
        <option value="number">Collana e numero</option>
        <option value="recent">Più recenti</option>
        <option value="title">Titolo</option>
        <option value="file">File originale</option>
        <option value="value">Stima</option>
        <option value="code">Inventario</option>
        <option value="old">Ordine d’ingresso</option>
      </select>
      <button @click="set({ aggregate: q.aggregate ? '' : '1' })">
        <Layers />{{ q.aggregate ? 'Per scheda' : 'Singoli elementi' }}
      </button>
      <button
        v-if="!q.aggregate"
        @click="all(false)"
        class="plain"
        :disabled="!results.total"
      >
        Seleziona pagina
      </button>
      <div class="push row switches">
        <button
          class="plain"
          :class="{ chosen: !list }"
          aria-label="Galleria"
          @click="set({ view: '' })"
        >
          <Grid2X2 /></button
        ><button
          class="plain"
          aria-label="Tabella"
          :class="{ chosen: list }"
          @click="set({ view: 'list' })"
        >
          <List /></button
        ><button
          class="plain"
          v-if="!list"
          @click="set({ dense: q.dense ? '' : '1' })"
        >
          {{ q.dense ? 'Ampia' : 'Compatta' }}
        </button>
      </div>
    </div>
    <div v-if="show" class="panel">
      <div class="formgrid">
        <label v-if="!['/fumetti', '/monete'].includes(path)"
          >Tipologia<select
            :value="q.kind || ''"
            @change="set({ kind: value($event) })"
          >
            <option value="">Tutte</option>
            <option v-for="(n, k) in kinds" :key="k" :value="k">{{ n }}</option>
          </select></label
        >
        <label v-for="(title, k) in columns" :key="k"
          >{{ title
          }}<select :value="q[k] || ''" @change="set({ [k]: value($event), ...(k === 'series' ? { no_series: '' } : {}) })">
            <option value="">Tutti</option>
            <option
              v-for="(x, i) in k === 'batch' ? s.facets.batches : s.facets[k]"
              :value="k === 'batch' ? x.id : k === 'folder' ? Number(i) + 1 : x"
              :key="String(i)"
            >
              {{
                k === 'batch' ? new Date(x.created).toLocaleString('it-IT') : x
              }}
            </option>
          </select></label
        >
        <label v-for="k in ['year', 'number', 'min', 'max']" :key="k"
          >{{ names[k]
          }}<input :value="q[k]" @change="set({ [k]: value($event) })"
        /></label>
        <label>Tipo di stima
          <select :value="q.estimate_kind || ''" @change="set({ estimate_kind: value($event) })">
            <option value="">Tutti</option>
            <option v-for="(n, k) in estimateLabels" :key="k" :value="k">{{ n }}</option>
          </select>
        </label>
        <label v-if="!bin && path !== '/verifica'"
          >Stato<select
            :value="q.state || ''"
            @change="set({ state: value($event) })"
          >
            <option value="">Tutti</option>
            <option value="confirmed">Confermati</option>
            <option value="pending">Da verificare</option>
          </select></label
        >
      </div>
      <div class="row checks">
        <label v-for="(title, k) in flags" :key="k"
          ><input
            type="checkbox"
            :checked="!!q[k]"
            @change="set({ [k]: q[k] ? '' : '1' })"
          />{{ title }}</label
        >
      </div>
    </div>
    <div v-if="active.length" class="row chips">
      <button v-for="k in active" :key="k" @click="set({ [k]: '' })">
        {{ names[k] }}
        {{
          q[k] === '1' && (flags[k] || k === 'aggregate') ? '' : label(k, q[k])
        }}<X /></button
      ><button class="plain" @click="router.push(path)">Azzera filtri</button>
    </div>
    <div v-if="!results.total && !loading" class="empty">
      <Images />
      <h2>{{ active.length ? 'Nessun risultato' : 'Nessun elemento' }}</h2>
      <p v-if="active.length">Prova a rimuovere un filtro.</p>
      <button v-else-if="!bin" @click="edit()">Aggiungi alla collezione</button>
    </div>
    <div
      :class="[
        'grid',
        { tableview: list, dense: q.dense, artgrid: q.kind === 'art' },
      ]"
      :aria-busy="loading"
    >
      <div v-if="list" class="tablehead">
        <span></span><span></span
        ><button class="plain" @click="set({ sort: 'title' })">Titolo</button
        ><button class="plain" @click="set({ sort: 'code' })">Codice</button
        ><span>Condizioni</span
        ><button class="plain" @click="set({ sort: 'value' })">Stima</button>
      </div>
      <article
        v-for="(x, i) in results.items"
        :key="x.id"
        :class="{ picked: s.selected.includes(x.id) }"
        tabindex="0"
        @click="open(x)"
        @keydown.enter="open(x)"
      >
        <button
          role="checkbox"
          :aria-checked="s.selected.includes(x.id)"
          class="tick"
          :aria-label="'Seleziona ' + x.code"
          @click.stop="toggle(x, i, $event)"
        >
          <Check v-if="s.selected.includes(x.id)" />
        </button>
        <div class="frame" :class="x.kind">
          <img
            v-if="x.photo && x.status === 'ok'"
            :src="media(x.photo)"
            :alt="x.title"
            loading="lazy"
          />
          <div v-else class="placeholder">
            <Images />{{ x.photo ? 'Illeggibile' : 'Senza immagini' }}
          </div>
          <span class="counter" v-if="x.images > 1"
            ><Images />{{ x.images }}</span
          ><Heart v-if="x.favorite" class="heart" />
        </div>
        <div class="caption">
          <h3 :title="x.title">
            {{ x.series || x.title }}
            <b v-if="x.series && x.number">N. {{ x.number }}</b>
          </h3>
          <small v-if="x.series && x.title !== x.series + ' ' + x.number">{{
            x.title
          }}</small>
          <div class="tiny">
            <span :class="{ rust: x.state === 'pending' }">{{
              x.state === 'pending' ? 'Da verificare' : kinds[x.kind]
            }}</span
            ><span v-if="x.siblings > 1"> · {{ x.siblings }} copie</span
            ><span v-if="x.twins > 1"> · Foto identica</span
            ><span v-if="x.role && x.role !== 'altro'"> · {{ x.role }}</span>
          </div>
        </div>
        <template v-if="list"
          ><span>{{ x.code }}</span
          ><span class="condition-cell">
            <ConditionSelect
              v-if="!bin && !(q.aggregate && x.siblings > 1)"
              :kind="x.kind" :model-value="x.condition" :record="x"
              :label="'Condizioni ' + x.code"
            />
            <template v-else>{{ q.aggregate && x.siblings > 1 ? 'Più copie' : x.condition || 'Da valutare' }}</template>
          </span
          ><span>{{ s.hidden ? '•••' : range(x) }}
            <small v-if="!s.hidden && x.estimate_updated && x.estimate_kind !== 'missing'">
              {{ updateText(x.estimate_updated) }}
            </small>
          </span></template
        >
      </article>
    </div>
    <div class="row pager" v-if="results.total > limit">
      <button
        aria-label="Pagina precedente"
        :disabled="!offset"
        @click="set({ start: Math.max(0, offset - limit) })"
      >
        <ChevronLeft /></button
      >{{ Math.floor(offset / limit) + 1 }} /
      {{ Math.ceil(results.total / limit)
      }}<button
        aria-label="Pagina successiva"
        :disabled="offset + limit >= results.total"
        @click="set({ start: offset + limit })"
      >
        <ChevronRight />
      </button>
    </div>
  </template>
  <div class="selection row" v-if="s.selected.length">
    <b>{{ s.selected.length }} selezionati</b
    ><button @click="all(true)" v-if="!grouping && !q.aggregate">
      Tutti i {{ results.total }} risultati
    </button>
    <button v-if="bin" @click="bulk('restore', 'Ripristinare')">
      <Undo2 />Ripristina
    </button>
    <template v-else
      ><button
        v-if="s.selected.length > 1"
        class="primary"
        @click="compare('group')"
      >
        <Layers />Raggruppa</button
      ><button v-if="s.selected.length > 1" @click="compare('copies')">
        <Copy />Stesso albo, copie diverse</button
      ><button @click="compare('edit')"><Pencil />Correggi</button
      ><button
        v-if="path === '/verifica'"
        @click="bulk('ignore', 'Ignorare le proposte per')"
      >
        Ignora</button
      ><button @click="bulk('confirm', 'Confermare come oggetti indipendenti')">
        <CheckCheck />Conferma</button
      ><button
        aria-label="Sposta nel cestino"
        @click="bulk('trash', 'Spostare nel cestino')"
      >
        <Trash2 /></button
    ></template>
    <button aria-label="Deseleziona" @click="s.selected = []"><X /></button>
  </div>
</template>
