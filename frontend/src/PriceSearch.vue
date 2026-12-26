<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ExternalLink, Search, Store } from 'lucide-vue-next'
import { api, edit, money, updateText, type Obj } from './lib'

type Offer = { title: string; url: string; cents: number }
type Report = { checked: string; offers: Offer[] }
const shops = [
  { id: 'antro', name: 'L’Antro dei Fumetti' },
  { id: 'collezionisti', name: 'iCollezionisti' },
  { id: 'fumetteria', name: 'Fumetteria.com' },
]
const props = defineProps<{ item: Obj }>()
const original = String(props.item.data.series || '').trim()
const number = String(props.item.data.number ?? '').trim()
const supported = /^\d{1,8}\s*(bis|ter|[a-z])?$/i.test(number)
const linked = Boolean(props.item.data.gcdSeries || props.item.data.wikidataSeries)
const series = ref(original.replace(/\s*\[[^\]]+\]\s*$/, '').trim() || original)
const verified = ref(false)
const ready = computed(() => series.value.trim() && (linked || verified.value))
const ebay = computed(() => 'https://www.ebay.it/sch/i.html?' +
  new URLSearchParams({ _nkw: series.value.trim() + ' ' + number.replace(/^0+(?=\d)/, '') }))
const reports = ref<Record<string, Report>>({})
const errors = ref<Record<string, string>>({})
const searched = ref(false)
const busy = ref(false)
function clear() {
  searched.value = false
  reports.value = {}
  errors.value = {}
}
watch(series, () => {
  verified.value = false
  clear()
})
async function search() {
  if (!ready.value || !supported || busy.value) return
  clear()
  searched.value = busy.value = true
  try {
    await Promise.all(shops.map(async ({ id }) => {
      try {
        reports.value[id] = await api<Report>('items/' + props.item.id + '/prices', {
          shop: id,
          series: series.value.trim(),
          cardRev: props.item.cardRev,
          verified: verified.value,
        })
      } catch (e: any) {
        errors.value[id] = e.message
      }
    }))
  } finally {
    busy.value = false
  }
}
function draft(source: string, offer: Offer, checked: string) {
  edit('estimate', props.item, { source, checked, cents: offer.cents, url: offer.url })
}
</script>

<template>
  <details class="market">
    <summary><Search /> Cerca prezzi</summary>
    <small v-if="!original || !number">Inserisci collana e numero nella scheda prima di cercare.</small>
    <form v-else @submit.prevent="search">
      <div class="identity">
        <label>Collana da cercare
          <input v-model="series" maxlength="120" :disabled="busy" required />
        </label>
        <strong>N. {{ number }}</strong>
      </div>
      <small v-if="series.trim() !== original">In archivio · {{ original }}. La ricerca non cambia la scheda.</small>
      <label v-if="!linked" class="inline verify">
        <input type="checkbox" v-model="verified" :disabled="busy" @change="clear" />
        Ho verificato la collana e il numero
      </label>
      <small>Ai negozi invii solo collana e numero. Controlla edizione e condizioni prima di usare un prezzo.</small>
      <div class="row controls">
        <button v-if="supported" class="primary" type="submit" :disabled="!ready || busy">
          <Store />{{ busy ? 'Ricerca in corso…' : 'Cerca nei 3 negozi' }}
        </button>
        <small v-else>Per questo numero è disponibile la ricerca manuale.</small>
        <a v-if="ready" :href="ebay" target="_blank" rel="noopener noreferrer nofollow">
          Cerca su eBay <ExternalLink />
        </a>
      </div>
      <small v-if="supported && !searched">{{ shops.map(shop => shop.name).join(' · ') }}</small>
      <small v-if="ready">eBay si apre a parte. Teca non legge i risultati.</small>
      <section v-if="searched" class="results" aria-live="polite">
        <h3>Prezzi richiesti</h3>
        <small>Offerte in euro, spedizione esclusa. Le vendite concluse non sono incluse.</small>
        <small>La tua copia · {{ [item.data.edition || 'Edizione da verificare', item.data.variant, item.data.condition || 'Condizioni da valutare'].filter(Boolean).join(' · ') }}</small>
        <div v-for="shop in shops" :key="shop.id" class="shop">
          <strong>{{ shop.name }}</strong>
          <small v-if="errors[shop.id]" class="rust">{{ errors[shop.id] }}</small>
          <template v-else-if="reports[shop.id]">
            <small>Verificato il {{ updateText(reports[shop.id].checked) }}</small>
            <small v-if="!reports[shop.id].offers.length">Nessuna offerta compatibile trovata.</small>
            <div v-for="offer in reports[shop.id].offers" :key="offer.url" class="offer">
              <a :href="offer.url" target="_blank" rel="noopener noreferrer">
                {{ offer.title }} <ExternalLink />
              </a>
              <div class="row">
                <strong>{{ money(offer.cents) }}</strong>
                <button v-if="item.data.currency === 'EUR'" type="button" class="push"
                  @click="draft(shop.name, offer, reports[shop.id].checked)">
                  Prepara stima
                </button>
                <small v-else>Solo confronto · scheda in {{ item.data.currency }}</small>
              </div>
            </div>
          </template>
          <small v-else>Ricerca in corso…</small>
        </div>
        <small>La stima cambia solo quando salvi. Le ricerche ripetute riutilizzano i risultati per 10 minuti.</small>
      </section>
    </form>
  </details>
</template>

<style scoped>
.market { color: var(--ink); overflow-wrap: anywhere; }
summary svg { margin: 0 4px; }
.identity {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: end;
  gap: 12px;
  margin-bottom: 8px;
}
.identity strong { padding: 8px 0; max-width: 9em; }
.verify { margin: 10px 0; }
.controls { margin: 14px 0 8px; gap: 12px 20px; }
a { font-size: 14px; }
a svg { width: 15px; height: 15px; }
.results { margin-top: 18px; }
.results h3 { margin-bottom: 0; }
.shop {
  border-radius: 8px;
  padding: 12px 14px;
  margin: 9px 0;
  background: var(--sheet);
}
.offer { border-top: 1px solid var(--line); margin-top: 10px; padding-top: 10px; }
.offer .row { margin-top: 8px; }
.offer strong { font-size: 20px; color: var(--pine); }
</style>
