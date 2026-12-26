<script setup lang="ts">
import { computed, ref, reactive, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import {
  Eye, EyeOff, Download, RotateCcw, ArrowUpRight, ArrowRight,
  ChevronLeft, ChevronRight, X, Search, Clock3, CircleHelp,
} from 'lucide-vue-next'
import { api, state, kinds, action, updateText, money } from './lib'
import { estimateLabels } from './valuation'
import {
  grouped, summarize, scenario, stale, inCurrency, amount, interval, hasPrice, lastUpdate,
  exportPrices, type Observation, type Scope, type PriceType, type Dimension,
} from './analytics'

const route = useRoute()
const rows = ref<Observation[]>([])
const ready = ref(false)
const error = ref('')
const now = ref(Date.now())
const initial = () => ({
  scope: 'confirmed' as Scope, kind: '', series: '', currency: '', percent: 50,
  by: 'series' as Dimension, order: 'value', focus: null as string | null,
  type: '' as PriceType | '' | 'old', search: '', sort: 'recent', page: 0, groupPage: 0,
})
const f = reactive(initial())
if (state.lastAnalysis?.profile === state.profile) Object.assign(f, state.lastAnalysis.settings)
state.lastAnalysis = null
const dimensions: Record<Dimension, string> = {
  series: 'Collana', kind: 'Categoria', publisher: 'Editore', condition: 'Condizioni',
}
const categories: Record<string, string> = {
  book: 'Albi', art: 'Tavole originali', coin: 'Numismatica', unknown: 'Da classificare',
}
const label = (key: string) => f.by === 'kind' ? categories[key] || key :
  key || ({ series: 'Senza collana', publisher: 'Senza editore', condition: 'Da valutare' }[f.by])
const formats: [PriceType, string, string][] = [
  ['exact', 'Stime precise', '#214d42'], ['range', 'Fasce complete', '#78a58f'],
  ['partial', 'Fasce incomplete', '#b55b38'], ['missing', 'Senza stima', '#deded4'],
]
const currency = computed(() => f.currency || 'EUR')
const cash = (n: bigint | null, signed = false) => amount(n, currency.value, signed)
const span = (low: bigint, high: bigint) => interval(low, high, currency.value)
const count = (n: number) => n.toLocaleString('it-IT')
const copies = (n: number) => count(n) + (n === 1 ? ' copia' : ' copie')
const pct = (n: number, total: number) => total ? (100 * n / total).toLocaleString('it-IT', { maximumFractionDigits: 1 }) + '%' : '—'
const short = (date: string) => date ? new Date(date).toLocaleDateString('it-IT', {
  day: '2-digit', month: 'short', year: 'numeric', timeZone: 'Europe/Rome',
}) : '—'
const currencies = computed(() => {
  const values = [...new Set(rows.value.filter(hasPrice).map(x => x.currency))].sort()
  return values.length ? values : ['EUR']
})
const inScope = (x: Observation) => (!f.kind || x.kind === f.kind) && (!f.series || x.series === f.series)
const collection = computed(() => rows.value.filter(x =>
  (f.scope === 'all' || x.state === f.scope) && (!f.kind || x.kind === f.kind),
))
const series = computed(() => [...new Set(collection.value.map(x => x.series).filter(Boolean))]
  .sort((a, b) => a.localeCompare(b, 'it', { numeric: true })))
const selected = computed(() => collection.value.filter(x => !f.series || x.series === f.series))
const data = computed(() => selected.value.filter(x => inCurrency(x, currency.value)))
const pending = computed(() => data.value.filter(x => x.state === 'pending').length)
const excluded = computed(() => rows.value.filter(x => x.state === 'pending' &&
  inScope(x) && inCurrency(x, currency.value)).length)
const summary = computed(() => summarize(data.value))
const values = computed(() => scenario(summary.value, f.percent))
const coverage = computed(() => pct(summary.value.valued, summary.value.total))
const ring = computed(() => {
  if (!summary.value.total) return '#deded4'
  let start = 0
  return 'conic-gradient(' + formats.map(([key, , color]) => {
    const end = start + 100 * summary.value.types[key] / summary.value.total
    const part = color + ' ' + start + '% ' + end + '%'
    start = end
    return part
  }).join(',') + ')'
})
const cutoff = computed(() => now.value - 180 * 86400000)
const oldCount = computed(() => data.value.filter(x => stale(x, cutoff.value)).length)
const groups = computed(() => grouped(data.value, f.by))
const ordered = computed(() => {
  const ranks = groups.value.map(g => ({ ...g, value: scenario(g, f.percent).value }))
  return ranks.sort((a, b) => {
    const names = label(a.key).localeCompare(label(b.key), 'it', { numeric: true })
    if (f.order === 'name') return names
    const byCount = b.total - a.total || names
    if (f.order === 'count' || state.hidden) return byCount
    const rank = (v: typeof a) => f.order === 'paid' ? (v.paidCount ? v.paid : -1n) : v.value ?? -1n
    return rank(a) === rank(b) ? byCount : rank(a) > rank(b) ? -1 : 1
  })
})
const groupLimit = 6, limit = 12
const groupRows = computed(() => ordered.value.slice(f.groupPage * groupLimit, (f.groupPage + 1) * groupLimit))
const byCount = computed(() => state.hidden || !summary.value.valued || f.order === 'count')
function width(g: typeof ordered.value[number]) {
  const s = summary.value
  if (f.order === 'paid' && !state.hidden) return s.paid ? 100 * Number(g.paid) / Number(s.paid) : 0
  if (byCount.value) return 100 * g.total / s.total
  return values.value.value ? 100 * Number(g.value || 0n) / Number(values.value.value) : 0
}
const items = computed(() => {
  const query = f.search.trim().toLocaleLowerCase('it')
  return data.value.filter(x =>
    (f.focus === null || x[f.by] === f.focus) &&
    (!f.type || (f.type === 'old' ? stale(x, cutoff.value) : x.estimate_kind === f.type)) &&
    (!query || [x.title, x.code, x.number, x.series].join(' ').toLocaleLowerCase('it').includes(query))
  ).sort((a, b) => {
    if (f.sort === 'title') return a.title.localeCompare(b.title, 'it', { numeric: true }) || a.id - b.id
    if (f.sort === 'highest' && !state.hidden) return (b.high ?? -1) - (a.high ?? -1) || b.id - a.id
    if (f.sort === 'oldest') return (a.estimated || 'z').localeCompare(b.estimated || 'z') || a.id - b.id
    return lastUpdate(b).localeCompare(lastUpdate(a)) || b.id - a.id
  })
})
const page = computed(() => items.value.slice(f.page * limit, (f.page + 1) * limit))
const detail = ref<HTMLElement>()
function showList(key: string | null, type: typeof f.type = '') {
  f.focus = key
  f.type = type
  f.search = ''
  f.page = 0
  nextTick(() => detail.value?.focus({ preventScroll: false }))
}
function resetDetails() {
  f.page = f.groupPage = 0
  f.focus = null
  f.type = ''
  f.search = ''
}
function reset() {
  Object.assign(f, initial())
  chooseCurrency()
}
function chooseCurrency() {
  if (!currencies.value.includes(f.currency)) {
    f.currency = currencies.value.includes('EUR') ? 'EUR' : currencies.value[0]
  }
}
function remember() {
  state.lastAnalysis = { profile: state.profile, settings: { ...f } }
  state.back = route.fullPath
  state.page = page.value.map(x => x.id)
}
function download() {
  if (state.hidden || !items.value.length) return
  const blob = new Blob([exportPrices(items.value, currency.value)], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = 'Teca-prezzi-' + currency.value + '.csv'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 5000)
}

let loadId = 0
async function load() {
  const id = ++loadId
  error.value = ''
  try {
    const incoming = await api<Observation[]>('analytics')
    if (id !== loadId) return
    rows.value = incoming
    now.value = Date.now()
    chooseCurrency()
    if (f.series && !series.value.includes(f.series)) f.series = ''
    ready.value = true
  } catch (e: any) {
    if (id === loadId) error.value = e.message
  }
}
watch(() => state.epoch, load, { immediate: true })
watch(() => [f.kind, f.scope], () => { if (!series.value.includes(f.series)) f.series = '' })
watch(() => [f.scope, f.kind, f.series, f.currency, f.by], resetDetails)
watch(() => [f.order, f.percent], () => { f.groupPage = 0 })
watch(() => [f.search, f.type, f.focus, f.sort], () => { f.page = 0 })
watch(items, list => { if (list.length <= f.page * limit) f.page = 0 })
watch(ordered, list => { if (list.length <= f.groupPage * groupLimit) f.groupPage = 0 })
</script>

<template>
  <div class="analytics">
    <div class="heading row">
      <div>
        <div class="eyebrow">La collezione</div>
        <h1>Analytics</h1>
      </div>
      <button v-if="state.access === 'local'" class="push" @click="action('settings', { values: { hidden: !state.hidden } })">
        <component :is="state.hidden ? Eye : EyeOff" />
        {{ state.hidden ? 'Mostra stime' : 'Nascondi stime' }}
      </button>
    </div>
    <p v-if="error" role="alert">{{ error }} <button @click="load">Riprova</button></p>
    <p v-else-if="!ready" role="status">Calcolo delle stime…</p>
    <template v-else>
      <div class="filters">
        <select v-model="f.scope" aria-label="Stato degli esemplari">
          <option value="confirmed">Solo confermati</option>
          <option value="all">Includi provvisori</option>
          <option value="pending">Da verificare</option>
        </select>
        <select v-model="f.kind" aria-label="Categoria">
          <option value="">Tutte le categorie</option>
          <option v-for="(name, key) in categories" :value="key" :key="key">{{ name }}</option>
        </select>
        <select v-model="f.series" aria-label="Collana" :disabled="!series.length">
          <option value="">Tutte le collane</option>
          <option v-for="name in series" :key="name" :value="name">{{ name }}</option>
        </select>
        <select v-model="f.currency" :disabled="currencies.length === 1" aria-label="Valuta">
          <option v-for="code in currencies" :value="code" :key="code">{{ code }}</option>
        </select>
        <button class="plain" @click="reset" title="Azzera filtri e scenario"><RotateCcw /> Ripristina</button>
      </div>
      <div class="scope">
        <span>{{ copies(data.length) }} in collezione</span>
        <span v-if="pending" class="rust">{{ count(pending) }} da verificare · Possibili doppioni</span>
        <span v-if="selected.length > data.length">Altre valute escluse · {{ copies(selected.length - data.length) }}</span>
        <span v-if="f.scope === 'confirmed' && excluded">Provvisori esclusi · {{ copies(excluded) }}</span>
      </div>
      <div v-if="!data.length" class="blank">
        <h2>Nessuna copia in questa selezione</h2>
        <p v-if="!rows.length">Aggiungi alla collezione il primo esemplare per iniziare.</p>
        <button v-else-if="f.scope === 'confirmed' && excluded" @click="f.scope = 'all'">Includi provvisori</button>
        <button v-else @click="reset">Ripristina filtri</button>
      </div>
      <template v-else>
        <div class="finance" v-if="!state.hidden">
          <section class="valuation">
            <div class="row">
              <h2>Valore stimato</h2>
              <span class="push">{{ summary.valued }} su {{ count(summary.total) }}</span>
            </div>
            <template v-if="summary.valued">
              <output data-test="total">{{ cash(values.value) }}</output>
              <template v-if="summary.low !== summary.high">
                <div class="row slide-info">
                  <span>{{ f.percent === 50 ? 'Punto medio' : f.percent === 0 ? 'Minimo' : f.percent === 100 ? 'Massimo' : 'Posizione nella fascia' }}</span>
                  <span class="push">{{ f.percent }}%</span>
                </div>
                <input type="range" min="0" max="100" step="1" v-model.number="f.percent"
                  aria-label="Posizione nella fascia" :aria-valuetext="f.percent + '% · ' + cash(values.value)" />
                <div class="ends">
                  <button @click="f.percent = 0">Min {{ cash(summary.low) }}</button>
                  <button @click="f.percent = 50" title="Torna al punto medio">50%</button>
                  <button @click="f.percent = 100">Max {{ cash(summary.high) }}</button>
                </div>
              </template>
              <p v-else>Solo stime precise. Il valore minimo e il massimo coincidono.</p>
            </template>
            <template v-else>
              <h3>Nessuna stima disponibile</h3>
              <p>Apri una scheda e usa “Modifica stima” per inserire un importo o completare una fascia.</p>
            </template>
          </section>
          <div class="measures">
            <section>
              <h3>Spesa registrata</h3>
              <strong data-test="spent">{{ cash(summary.paidCount ? summary.paid : null) }}</strong>
              <small>{{ count(summary.paidCount) }} {{ summary.paidCount === 1 ? 'prezzo' : 'prezzi' }} su {{ count(summary.total) }}</small>
            </section>
            <section>
              <h3>Differenza sulla spesa</h3>
              <strong data-test="difference" :class="{ rust: (values.difference ?? 0n) < 0n }">{{ cash(values.difference, true) }}</strong>
              <small>{{ summary.paired ? copies(summary.paired) + ' con entrambi i dati' : 'Nessuna copia confrontabile' }}</small>
            </section>
            <section>
              <h3>Media per copia</h3>
              <strong>{{ cash(values.average) }}</strong>
              <small>{{ copies(summary.valued) }} con stima completa</small>
            </section>
            <section>
              <h3>Ultima stima completa</h3>
              <strong>{{ short(summary.estimated) }}</strong>
              <small>{{ summary.estimated ? updateText(summary.estimated).split(' ').at(-1) + ' · ora italiana' : 'Data non disponibile' }}</small>
            </section>
          </div>
        </div>
        <details v-if="!state.hidden" class="method">
          <summary><CircleHelp /> Come vengono calcolati i valori?</summary>
          <p>Ogni esemplare conta una volta. Si sommano separatamente i minimi e i massimi delle stime correnti complete. Gli importi precisi restano fissi. Il cursore sceglie un punto fra i due totali senza modificare le schede. Il 50% è la media dei due estremi.</p>
          <p>La spesa comprende tutti i prezzi pagati conosciuti, anche pari a zero. La differenza usa solo le copie con entrambi gli importi.
            <template v-if="summary.paired">Per {{ copies(summary.paired) }} la stima di {{ cash(values.matched) }} meno {{ cash(summary.pairedCost) }} di acquisti dà {{ cash(values.difference, true) }}.</template>
          </p>
          <p>Le valute restano separate. Le copie prive di importi rimangono nel conteggio della copertura. L'anzianità di una stima dipende dall'ultima modifica del valore.</p>
        </details>
        <div class="insights">
          <section class="sheet coverage">
            <h2>Copertura stime</h2>
            <div class="ring" :style="{ background: ring }" role="img" :aria-label="coverage + ' con stima completa'">
              <div><strong>{{ coverage }}</strong><small>complete</small></div>
            </div>
            <div class="legend">
              <button v-for="[key, name, color] of formats" :key="key" class="plain" @click="showList(null, key)" :disabled="!summary.types[key]">
                <i :style="{ background: color }"></i>{{ name }} <b class="push">{{ count(summary.types[key]) }}</b>
              </button>
            </div>
            <button class="plain ageing" @click="showList(null, 'old')" :disabled="!oldCount">
              <Clock3 /> Oltre 180 giorni <b class="push">{{ count(oldCount) }}</b>
            </button>
          </section>
          <section class="sheet breakdown">
            <div class="row">
              <h2>Ripartizione</h2>
              <div class="row switches push">
                <select v-model="f.by" aria-label="Raggruppa per">
                  <option v-for="(name, key) in dimensions" :key="key" :value="key">{{ name }}</option>
                </select>
                <select v-model="f.order" aria-label="Ordina gruppi" v-if="!state.hidden">
                  <option value="value">Per valore</option>
                  <option value="count">Per copie</option>
                  <option value="paid">Per spesa</option>
                  <option value="name">Per nome</option>
                </select>
              </div>
            </div>
            <div class="group-line subheads">
              <span>{{ dimensions[f.by] }}</span><span>Stimate / copie</span>
              <template v-if="!state.hidden"><span>Valore</span><span>Spesa</span></template>
            </div>
            <button v-for="g in groupRows" :key="g.key" @click="showList(g.key)" class="group-line plain"
              :aria-label="'Mostra copie · ' + label(g.key)" :class="{ marked: g.key === f.focus }">
              <span class="group-name"><span>{{ label(g.key) }}</span>
                <span class="bar"><i :style="{ width: width(g) + '%' }"></i></span>
              </span>
              <span>{{ count(g.valued) }} / {{ count(g.total) }}</span>
              <template v-if="!state.hidden">
                <span><b>{{ cash(g.value) }}</b>
                  <small v-if="g.high !== g.low">{{ span(g.low, g.high) }}</small>
                </span>
                <span>{{ cash(g.paidCount ? g.paid : null) }}</span>
              </template>
              <ArrowRight />
            </button>
            <div class="row foot">
              <small>Barre in proporzione {{ f.order === 'paid' && !state.hidden ? 'alla spesa' : byCount ? 'alle copie' : 'al valore stimato' }}</small>
              <div class="row push" v-if="ordered.length > groupLimit">
                <button aria-label="Gruppi precedenti" @click="f.groupPage--" :disabled="!f.groupPage"><ChevronLeft /></button>
                {{ f.groupPage + 1 }} / {{ Math.ceil(ordered.length / groupLimit) }}
                <button aria-label="Gruppi successivi" @click="f.groupPage++" :disabled="(f.groupPage + 1) * groupLimit >= ordered.length"><ChevronRight /></button>
              </div>
            </div>
          </section>
        </div>
        <section class="sheet items" ref="detail" tabindex="-1">
          <div class="row">
            <h2>Esemplari</h2><small>{{ copies(items.length) }}</small>
            <button class="push" v-if="!state.hidden" :disabled="!items.length" @click="download"><Download /> Esporta CSV</button>
          </div>
          <div class="row list-filters">
            <div class="search"><Search /><input v-model="f.search" aria-label="Cerca esemplari" placeholder="Titolo, collana o codice" /></div>
            <select v-model="f.type" aria-label="Filtra stime">
              <option value="">Tutte le stime</option>
              <option v-for="[key, name] in formats" :key="key" :value="key">{{ name }}</option>
              <option value="old">Oltre 180 giorni</option>
            </select>
            <select v-model="f.sort" aria-label="Ordina esemplari">
              <option value="recent">Più recenti</option>
              <option value="oldest">Stime meno recenti</option>
              <option value="highest" v-if="!state.hidden">Massimo più alto</option>
              <option value="title">Titolo</option>
            </select>
          </div>
          <button v-if="f.focus !== null" class="chosen chosen-group" @click="f.focus = null">
            {{ label(f.focus) }} <X />
          </button>
          <div class="item-line subheads">
            <span>Esemplare</span><span>Stima</span><span>Prezzo pagato</span>
          </div>
          <router-link v-for="x in page" class="item-line" :key="x.id" :to="'/scheda/' + x.id" @click="remember">
            <span>{{ x.title }}<small>{{ kinds[x.kind] }} · {{ x.code }}{{ x.state === 'pending' ? ' · Da verificare' : '' }}</small></span>
            <span>
              <small class="mobile-label">Stima</small>
              <template v-if="state.hidden || x.estimate_kind === 'missing'">{{ estimateLabels[x.estimate_kind] }}</template>
              <template v-else-if="x.estimate_kind === 'partial'">{{ x.low === null ? 'Max' : 'Min' }} {{ money(x.low ?? x.high, x.currency) }} · incompleta</template>
              <template v-else>{{ span(BigInt(x.low!), BigInt(x.high!)) }}</template>
              <small v-if="x.estimated" :class="{ rust: stale(x, cutoff) }">{{ updateText(x.estimated) }}</small>
            </span>
            <span>
              <small class="mobile-label">Prezzo pagato</small>
              {{ state.hidden ? '•••' : money(x.paid, x.currency) }}
              <small v-if="x.paid !== null">{{ updateText(x.paid_updated || '') }}</small>
            </span>
            <ArrowUpRight />
          </router-link>
          <p v-if="!items.length" class="muted">Nessun esemplare corrisponde ai filtri dell’elenco.</p>
          <div class="row foot">
            <small>I filtri dell’elenco si applicano anche al CSV.</small>
            <div v-if="items.length > limit" class="row push">
              <button @click="f.page--" aria-label="Pagina precedente" :disabled="!f.page"><ChevronLeft /></button>
              {{ f.page + 1 }} / {{ Math.ceil(items.length / limit) }}
              <button @click="f.page++" aria-label="Pagina successiva" :disabled="(f.page + 1) * limit >= items.length"><ChevronRight /></button>
            </div>
          </div>
        </section>
      </template>
    </template>
  </div>
</template>

<style scoped>
.analytics { font-variant-numeric: tabular-nums; max-width: 1540px; margin-inline: auto; }
.filters { display: grid; grid-template-columns: 1fr 1.12fr 1.55fr .55fr auto; gap: 10px; }
.filters select { width: 100%; text-overflow: ellipsis; }
.filters select:disabled { opacity: 1; background: transparent; color: var(--muted); }
.scope { display: flex; flex-wrap: wrap; column-gap: 20px; margin: 12px 0 20px; color: var(--muted); font-size: 13px; }
.scope span:first-child { font-weight: 600; color: var(--ink); }
.blank { padding: 48px 0; }
.blank button { margin-top: 20px; }
.finance, .sheet { border-radius: 14px; border: 1px solid var(--line); background: var(--sheet); }
.finance { display: grid; grid-template-columns: minmax(0, .88fr) minmax(0, 1.12fr); overflow: hidden; }
.valuation { display: flex; flex-direction: column; justify-content: center; padding: 22px 28px; background: var(--pine); color: #fffefa; }
.valuation h2, .sheet h2 { font-size: clamp(24px, 1.95vw, 32px); }
.valuation .row span, .valuation p { font-size: 14px; color: #d7e5df; }
.valuation p { max-width: 43ch; margin-bottom: 5px; }
.valuation h3 { font-family: Georgia, serif; font-weight: normal; font-size: 25px; margin: 18px 0 0; }
.valuation output { font: 400 clamp(36px, 3.8vw, 64px)/1.14 Georgia, serif; margin: 13px 0 22px; letter-spacing: -.035em; }
.valuation input[type=range] { width: 100%; min-height: 22px; cursor: pointer; margin: 4px 0; padding: 0; accent-color: #e7bd87; background: transparent; }
.valuation :focus-visible { outline-color: #ffe4be; }
.ends { display: flex; justify-content: space-between; gap: 8px; }
.ends button { color: #fffefa; background: transparent; border: 0; border-radius: 0; padding: 3px 0; font-size: 13px; min-height: 28px; }
.ends button:hover { text-decoration: underline; }
.measures { display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); padding: 6px; }
.measures section { display: flex; flex-direction: column; justify-content: center; padding: 16px 21px; }
.measures section:nth-child(-n+2) { border-bottom: 1px solid var(--line); }
.measures section:nth-child(odd) { border-right: 1px solid var(--line); }
.measures strong { color: var(--pine); font: 400 clamp(23px, 2.2vw, 36px)/1.22 Georgia,serif; margin: 5px 0; letter-spacing: -.03em; }
.measures strong.rust { color: var(--rust); }
.measures h3 { font-size: 14px; margin: 0; }
.method { font-size: 14px; margin-block: 12px; border: 0; padding: 0; }
.method p { max-width: 90ch; }
.method summary { cursor: pointer; width: fit-content; color: var(--pine); display: flex; align-items: center; gap: 7px; font-size: 13px; }
.method svg { width: 16px; }
.insights { display: grid; gap: 18px; grid-template-columns: minmax(256px, .75fr) minmax(0, 2fr); margin: 22px 0 18px; }
.sheet { padding: 22px; min-width: 0; }
.coverage { display: flex; flex-direction: column; }
.ring { width: 150px; height: 150px; border-radius: 50%; display: grid; place-items: center; margin: 24px auto; }
.ring div { width: 118px; height: 118px; border-radius: 50%; background: var(--sheet); display: grid; text-align: center; align-content: center; }
.ring strong { font: 400 30px Georgia, serif; letter-spacing: -.035em; }
.legend button, .ageing { width: 100%; color: var(--ink); font-weight: 450; padding: 7px 3px; text-align: left; min-height: 34px; }
.coverage button:disabled { opacity: 1; cursor: default; color: var(--muted); background: transparent; }
.legend i { width: 10px; height: 10px; border-radius: 3px; }
.legend { margin: auto 0; }
.ageing { border-top: 1px solid var(--line); color: var(--rust); border-radius: 0; padding-top: 12px; margin-top: 9px; }
.ageing svg { width: 16px; }
.switches select { font-size: 13px; min-height: 34px; padding: 6px 9px; }
.group-line, .item-line { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(0, .82fr) minmax(0, 1.3fr) minmax(0, .9fr) 18px; align-items: center; width: 100%; gap: 12px; font-size: 14px; padding: 14px 0; border-radius: 0; border: none; text-align: right; color: var(--ink); border-bottom: 1px solid var(--line); }
.group-line:not(:has(>span:nth-child(3))) { grid-template-columns: 1fr 110px 18px; }
.group-line span:first-child, .item-line { text-align: left; }
.group-line span, .item-line span { min-width: 0; overflow-wrap: anywhere; }
.group-line > span:not(:first-child) { font-weight: 400; }
.group-line small { font-size: 12px; margin-top: 2px; }
.group-name { display: grid; gap: 7px; }
.bar { height: 5px; background: #e8ebe4; border-radius: 4px; display: block; }
.bar i { display: block; background: #397261; height: 100%; border-radius: inherit; }
.group-line svg, .item-line svg { width: 16px; color: var(--pine); }
.group-line.marked, .item-line:hover, .group-line:hover:not(.subheads) { background: #eef2ea; text-decoration: none; }
.subheads { font-weight: 500; color: var(--muted); margin-top: 14px; font-size: 12px; padding: 10px 0; }
.foot { padding-top: 18px; font-size: 13px; }
.foot button { min-height: 32px; padding: 6px; }
.items { scroll-margin-block-start: calc(var(--head) + 20px); }
.items:focus { outline: none; }
.list-filters { margin: 20px 0 10px; }
.list-filters .search { flex: 1; min-width: min(220px,100%); }
.chosen-group { margin: 6px 0; overflow-wrap: anywhere; }
.item-line { grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr) minmax(0, 1fr) 20px; }
.item-line a { font-weight: 500; }
.item-line small { margin-top: 3px; }
.mobile-label { display: none; }
@media (max-width: 1150px) {
  .filters { grid-template-columns: repeat(3, minmax(0,1fr)) 86px auto; }
  .valuation, .sheet { padding: 18px; }
  .measures section { padding: 15px; }
  .insights { gap: 14px; }
  .switches { margin: 0; }
}
@media (max-width: 1060px) and (min-width: 961px), (max-width: 820px) {
  .filters { grid-template-columns: 1fr 1fr minmax(80px, .5fr); }
  .filters select:nth-child(3) { grid-row: 2; grid-column: span 2; }
  .filters .plain { font-size: 13px; padding-inline: 0; }
  .insights { grid-template-columns: 1fr; }
  .coverage { display: grid; grid-template-columns: 1fr 1fr; gap: 0 20px; }
  .coverage h2 { grid-column: 1 / -1; }
  .ageing { grid-column: 1 / -1; }
  .measures section { padding: 10px; }
  .finance { grid-template-columns: 1fr; }
  .valuation { padding: 20px 24px; }
}
@media (max-width: 600px) {
  .analytics .heading { flex-wrap: nowrap; gap: 4px; }
  .analytics .heading button { font-size: 13px; padding: 8px; gap: 6px; margin-left: auto; }
  .filters { grid-template-columns: repeat(2,minmax(0,1fr)); gap: 7px; }
  .filters select { font-size: 13px; padding-inline: 6px; }
  .scope { gap: 3px 12px; font-size: 12px; }
  .sheet { padding: 15px; }
  .valuation { padding: 16px; }
  .measures h3, .measures small { font-size: 12px; }
  .measures strong { font-size: 22px; }
  .method summary { font-size: 12px; }
  .coverage { grid-template-columns: minmax(0,.66fr) minmax(0,1.34fr); gap: 8px 12px; }
  .ring { margin: auto; width: 100%; height: auto; aspect-ratio: 1; max-width: 145px; }
  .ring div { width: 80%; height: 80%; }
  .ring strong { font-size: clamp(18px, 5vw, 25px); }
  .ring small { font-size: 11px; }
  .legend button { font-size: 13px; padding: 6px 2px; gap: 6px; }
  .switches, .list-filters { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); width: 100%; gap: 7px; }
  .group-line, .group-line:not(:has(>span:nth-child(3))) { grid-template-columns: minmax(0,1.25fr) minmax(0,1fr) 16px; gap: 8px; font-size: 13px; }
  .group-line > span:nth-child(2) { grid-row: 2; text-align: left; color: var(--muted); font-size: 12px; }
  .group-line > span:nth-child(2)::before { content: 'Stime '; }
  .group-line > span:nth-child(4) { grid-area: 2 / 2; color: var(--muted); font-size: 12px; }
  .group-line > span:nth-child(4)::before { content: 'Spesa '; }
  .group-line svg { grid-area: 1 / 3 / span 2; }
  .list-filters .search { grid-column: 1 / -1; width: 100%; }
  .list-filters select { padding: 7px 4px; font-size: 12px; }
  .item-line { grid-template-columns: minmax(0,1fr) minmax(0,1fr) 16px; gap: 7px; align-items: start; }
  .item-line > span:first-child { grid-column: 1 / 3; }
  .item-line svg { grid-area: 1 / 3; }
  .mobile-label { display: block; }
  .item-line small { font-size: 12px; }
  .subheads { display: none; }
}
</style>
