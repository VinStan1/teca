<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Search, Check, ChevronLeft, ArrowRight, BookOpen, ExternalLink, X,
  Undo2, SquarePen, LoaderCircle, AlertCircle, LibraryBig, CheckCheck,
} from 'lucide-vue-next'
import { api, state, fields, media, refresh, dirty, updateText, type Obj } from './lib'

type Source = 'gcd' | 'wikidata'
type Hit = {
  id: string; name: string; country?: string; language?: string; description?: string
  format?: string; publisherId?: string; year?: string; end?: string; issues?: number; rank: number
  publisher?: string; genre?: string; type?: string
}
type ResultSet = { results: Hit[]; more: boolean; count?: number }
type PreviewRow = {
  id: number; title: string; number: string; copies: number; pending: number
  edits: Record<string,[string,string]>; kept: Record<string,string>
}
type Preview = {
  source: string; destination: string; cards: number; copies: number; pending: number
  existing: number; overwrites: number; protected: number; alias: boolean; removedAlias: boolean
  rows: PreviewRow[]; token: string
}
const providers: Source[] = ['gcd', 'wikidata']
const names = { gcd: 'Grand Comics Database', wikidata: 'Wikidata' }
const ids = { gcd: 'gcdSeries', wikidata: 'wikidataSeries' }
const extras = ['publisher','genre','language','format']
const emptyResults = () => ({ results: [] as Hit[], more: false, page: 0, busy: false, error: '', count: 0 })
const found = reactive({ gcd: emptyResults(), wikidata: emptyResults() })
const selected = reactive<Partial<Record<Source,Hit>>>({})
const route = useRoute(), router = useRouter()
const groups = ref<Obj[]>([]), history = ref<Obj | null>(null)
const active = ref<string | null>(typeof route.query.series === 'string' ? route.query.series : null)
const localSearch = ref(''), keyword = ref(''), searched = ref('')
const tab = ref<Source>('gcd'), chosenBusy = ref<Source | ''>(''), notice = ref(''), error = ref('')
const loading = ref(true), busy = ref(false), finished = ref(false)
const overrides = reactive<Record<string,string>>({})
const replace = ref<string[]>([]), excluded = ref<number[]>([]), alias = ref(true), join = ref(false)
const onlyName = ref(false)
const proposal = ref<Preview>(), listFilter = ref(''), page = ref(0)
const size = 25
const current = computed(() => groups.value.find(x => x.series === active.value))
const fold = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim()
const matches = computed(() => groups.value.filter(x => fold(x.series || 'Senza collana').includes(fold(localSearch.value))))
const offered = computed<Record<string,string>>(() => ({
  series: selected.gcd?.name || selected.wikidata?.name || active.value || '',
  publisher: selected.gcd?.publisher || selected.wikidata?.publisher || '',
  language: selected.gcd?.language || selected.wikidata?.language || '',
  genre: selected.wikidata?.genre || '',
  format: selected.gcd?.format || '',
  gcdSeries: selected.gcd?.id || '', wikidataSeries: selected.wikidata?.id || '',
}))
const draft = computed(() => ({...offered.value,...overrides}))
const renamed = computed(() => draft.value.series.trim() !== active.value)
const modified = computed(() => renamed.value || (!onlyName.value && [...extras,'gcdSeries','wikidataSeries'].some(k => draft.value[k]?.trim())))
const rows = computed(() => (proposal.value?.rows || []).filter(r => fold(r.title+' '+r.number).includes(fold(listFilter.value))))
const visible = computed(() => rows.value.slice(page.value*size,(page.value+1)*size))
const picking = computed(() => providers.some(p => found[p].busy))
const inJob = computed(() => state.job.status === 'running')
const url = (provider: Source, id: string) => provider === 'gcd'
  ? 'https://www.comics.org/series/'+encodeURIComponent(id)+'/'
  : 'https://www.wikidata.org/wiki/'+encodeURIComponent(id)
const num = (n: number, one: string, many: string) => n.toLocaleString('it-IT')+' '+(n===1?one:many)
const books = (n: number) => num(n,'albo','albi')
const copies = (n: number) => num(n,'copia','copie')
let session = 0

async function load() {
  const [list, result] = await Promise.all([api<Obj[]>('series'),api('series/history')])
  groups.value = list
  history.value = result.last
}
load().catch(e => error.value=e.message).finally(() => loading.value=false)
onBeforeUnmount(() => { session++ })

function resetDraft() {
  for (const k in overrides) delete overrides[k]
  for (const p of providers) delete selected[p]
  replace.value = []
  onlyName.value = false
  excluded.value = []
  alias.value = true
  join.value = false
  notice.value = error.value = ''
  dirty.value = false
  proposal.value = undefined
}
function change(name: string | null) {
  if (busy.value || (dirty.value && !confirm('Lasciare la proposta senza applicarla?'))) return
  session++
  resetDraft()
  finished.value = false
  chosenBusy.value = ''
  active.value = name
  keyword.value = searched.value = ''
  tab.value = 'gcd'
  for (const p of providers) found[p] = emptyResults()
  router.replace({path:'/catalogazione',query:name === null ? {} : {series:name}})
  window.scrollTo(0,0)
}
function setField(key: string, value: string) {
  overrides[key] = value
  dirty.value = true
}
function editField(key: string, e: Event) {
  setField(key,(e.target as HTMLInputElement).value)
}
async function fetchPage(provider: Source) {
  const target = found[provider]
  if (target.busy) return
  const page = target.page+1
  target.error = ''
  target.busy = true
  try {
    const data = await api<ResultSet>('series/lookup',{provider,query:searched.value,page})
    const seen = new Set(target.results.map(x=>x.id))
    target.results.push(...data.results.filter(x=>!seen.has(x.id)))
    target.results.sort((a,b)=>a.rank-b.rank)
    target.more = data.more
    target.page = page
    target.count = data.count || 0
  } catch(e:any) { target.error = e.message }
  finally { target.busy = false }
}
async function search() {
  if (keyword.value.trim().length<2 || picking.value || chosenBusy.value) return
  const ticket = ++session
  searched.value = keyword.value.trim()
  notice.value = error.value = ''
  for (const p of providers) found[p] = emptyResults()
  await Promise.all(providers.map(fetchPage))
  if (ticket===session && !found[tab.value].results.length && found[tab.value==='gcd'?'wikidata':'gcd'].results.length)
    tab.value = tab.value==='gcd'?'wikidata':'gcd'
}
async function select(p: Source, hit: Hit) {
  if (chosenBusy.value) return
  const ticket = session
  chosenBusy.value = p
  notice.value = error.value = ''
  let details: Obj = {}
  try {
    if (p==='wikidata') details=await api('series/lookup',{provider:'entity',query:hit.id})
    else if (hit.publisherId) details=await api('series/lookup',{provider:'publisher',query:hit.publisherId})
  } catch(e:any) {
    if (ticket===session) notice.value = 'Ho recuperato solo i dati di base. '+e.message
  } finally {
    if (ticket===session) {
      selected[p] = {...hit,...details}
      dirty.value = true
      chosenBusy.value = ''
    }
  }
}
function plan() {
  const {series, ...values} = draft.value
  return {source:active.value,destination:series.trim(),values:onlyName.value?{}:values,replace:onlyName.value?[]:replace.value,exclude:excluded.value,
    alias:!!(alias.value && active.value && renamed.value && !excluded.value.length)}
}
async function preview(exclude?: number[]) {
  if (busy.value) return
  const was = excluded.value
  if (exclude) excluded.value = exclude
  busy.value = true
  error.value = ''
  try {
    const data = await api<Preview>('series/preview',plan())
    if (!exclude) {
      page.value = 0
      listFilter.value = ''
      join.value = false
      window.scrollTo(0,0)
    }
    proposal.value = data
    dirty.value = true
  } catch(e:any) {
    excluded.value = was
    error.value = e.message
  } finally { busy.value=false }
}
function toggle(id:number) {
  const list = excluded.value
  preview(list.includes(id) ? list.filter(i=>i!==id) : [...list,id])
}
async function apply() {
  if (!proposal.value || busy.value || inJob.value) return
  busy.value = true
  error.value = ''
  try {
    const result = await api('series/apply',{...plan(),token:proposal.value.token,approve:true,join:join.value})
    resetDraft()
    finished.value = true
    active.value = result.destination
    history.value = result
    await Promise.all([refresh(),load()])
    await router.replace({path:'/catalogazione',query:{series:result.destination}})
    window.scrollTo(0,0)
  } catch(e:any) { error.value=e.message }
  finally {busy.value=false}
}
async function undo() {
  if (!history.value || busy.value || inJob.value || !confirm('Annullare l’ultimo aggiornamento della collana e ripristinare i dati precedenti?')) return
  busy.value=true
  error.value=''
  try {
    await api('series/undo',{key:history.value.key})
    dirty.value=false
    finished.value=false
    active.value=null
    localSearch.value=''
    history.value=null
    await Promise.all([refresh(),load()])
    router.replace({path:'/catalogazione'})
    notice.value='Aggiornamento annullato. I dati precedenti sono stati ripristinati.'
    window.scrollTo(0,0)
  } catch(e:any){error.value=e.message}
  finally {busy.value=false}
}
</script>

<template>
  <div class="catalogue">
    <router-link class="row backlink" to="/?view=series"><ChevronLeft />Per collana</router-link>
    <h1>{{ proposal ? 'Anteprima modifiche' : 'Catalogazione assistita' }}</h1>
    <p v-if="loading">Caricamento delle collane…</p>
    <div v-if="error" role="alert" class="warning row"><AlertCircle />{{ error }}</div>
    <div v-if="notice && !proposal" class="warning row" role="status">{{ notice }}</div>
    <template v-if="!loading && !proposal && (!current || finished)">
      <section v-if="finished && history" class="paper done">
        <CheckCheck />
        <h2>{{ history.destination }}</h2>
        <p>Modifiche salvate su {{ books(history.cards) }} · {{ copies(history.copies) }}</p>
        <router-link class="button primary" :to="{path:'/fumetti',query:{kind:'book',series:history.destination,sort:'number'}}">
          Apri collana <ArrowRight />
        </router-link>
      </section>
      <section v-if="history" class="row previous">
        <div>
          <small>Ultima modifica assistita · {{ updateText(history.created) }}</small>
          <b>{{ history.source || 'Senza collana' }}</b>
          <template v-if="history.source!==history.destination"> → {{ history.destination }}</template>
          · {{ books(history.cards) }}
        </div>
        <button class="push" @click="undo" :disabled="busy || inJob"><Undo2 />Annulla ultima modifica</button>
      </section>
      <div class="row choose">
        <h2>{{ finished ? 'Continua con un’altra collana' : 'Scegli una collana da correggere' }}</h2>
        <div class="search"><Search /><input v-model="localSearch" aria-label="Cerca tra le tue collane" placeholder="Filtra le tue collane" /></div>
      </div>
      <div class="local-grid">
        <button v-for="group in matches" :key="group.series" class="local-choice" @click="change(group.series)" :disabled="busy">
          <span class="thumbnail"><img v-if="group.photo" :src="media(group.photo)" alt="" loading="lazy" /><BookOpen v-else /></span>
          <span><b>{{ group.series || 'Senza collana' }}</b><small>{{ books(group.cards) }} · {{ copies(group.total) }}</small>
            <small v-if="group.gcd || group.wikidata" class="source-label">{{ [group.gcd && 'GCD',group.wikidata && 'Wikidata'].filter(Boolean).join(' · ') }}</small>
          </span>
          <ArrowRight class="push"/>
        </button>
      </div>
      <p v-if="!matches.length">{{ groups.length ? 'Nessuna collana trovata. Prova con meno parole.' : 'Aggiungi il primo albo alla collezione per iniziare.' }}</p>
    </template>
    <template v-else-if="!loading && current && !proposal">
      <div class="row context">
        <span class="thumbnail"><img v-if="current.photo" :src="media(current.photo)" alt="" /><BookOpen v-else /></span>
        <div>
          <h2>{{ active || 'Senza collana' }}</h2>
          <small>{{ books(current.cards) }} · {{ copies(current.total) }} · {{ num(current.numbers,'numero','numeri') }}</small>
          <div class="row">
            <template v-for="p in providers" :key="p">
              <a v-if="current[p]" class="source-label" :href="url(p,current[p])" target="_blank" rel="noopener noreferrer">
                {{ names[p] }} {{ current[p] }} <ExternalLink />
              </a>
            </template>
          </div>
        </div>
        <button class="push" @click="change(null)" :disabled="busy">Cambia collana</button>
      </div>
      <div class="workbench">
        <section class="paper catalogues">
          <h2>Trova il nome esatto</h2>
          <form @submit.prevent="search">
            <div class="row keyword">
              <label for="keyword">Parole chiave</label>
              <button v-if="active" type="button" class="plain push" @click="keyword=active">Usa nome attuale</button>
            </div>
            <div class="lookup">
              <input id="keyword" v-model="keyword" type="search" placeholder="Es. Dylan Dog" maxlength="100" />
              <button class="primary" :disabled="picking || !!chosenBusy || keyword.trim().length<2">
                <LoaderCircle v-if="picking" class="spin" /><Search v-else />Cerca online
              </button>
            </div>
          </form>
          <small class="privacy">La ricerca invia le parole chiave a Grand Comics Database e Wikidata. La scelta di un risultato richiede i suoi dati pubblici. Foto e schede restano sul PC.</small>
          <div v-if="!searched" class="tip">
            <LibraryBig />
            <h3>Cerca anche con parte del titolo</h3>
            <p>Prova una parola distintiva. Controlla l’anno iniziale e la lingua per distinguere una ristampa dalla serie originale.</p>
            <small>Puoi anche correggere direttamente il nome nella proposta senza collegarti a Internet.</small>
          </div>
          <template v-else>
            <div class="source-tabs">
              <button v-for="p in providers" :key="p" :aria-pressed="tab===p" @click="tab=p">
                {{ p==='gcd' ? 'GCD' : 'Wikidata' }}
                <LoaderCircle v-if="found[p].busy" class="spin" />
                <AlertCircle v-else-if="found[p].error" class="rust" />
                <span v-else>{{ found[p].results.length }}{{ found[p].more ? '+' : '' }}</span>
              </button>
            </div>
            <small class="results-title">{{ names[tab] }} · “{{ searched }}”</small>
            <div v-if="found[tab].error" class="warning">
              {{ found[tab].error }} <button class="plain" @click="fetchPage(tab)">Riprova</button>
            </div>
            <p v-else-if="found[tab].busy && !found[tab].results.length" role="status">Ricerca in corso…</p>
            <p v-else-if="!found[tab].results.length">Nessun risultato. Prova una parola più breve o l’altro catalogo.</p>
            <div v-if="found[tab].results.length" class="results" :key="tab+searched">
              <div v-for="hit in found[tab].results" :key="hit.id" class="hit" :class="{picked:selected[tab]?.id===hit.id}">
                <button class="plain select-hit" :disabled="!!chosenBusy" @click="select(tab,hit)" :aria-pressed="selected[tab]?.id===hit.id">
                  <span><b>{{ hit.name }}</b>
                    <small v-if="tab==='gcd'">{{ [hit.year && (hit.year + (hit.end && hit.end!==hit.year ? '–'+hit.end : '')),hit.country,hit.language,hit.format].filter(Boolean).join(' · ') }}</small>
                    <small v-else>{{ hit.description || 'Tipo da verificare' }} · {{ hit.id }}</small>
                  </span>
                  <Check v-if="selected[tab]?.id===hit.id" class="push"/><ArrowRight v-else class="push"/>
                </button>
                <a :href="url(tab,hit.id)" :aria-label="'Apri la fonte di '+hit.name" target="_blank" rel="noopener noreferrer"><ExternalLink /></a>
              </div>
            </div>
            <button class="more" v-if="found[tab].more && !found[tab].error" @click="fetchPage(tab)" :disabled="found[tab].busy">
              Altri risultati{{ found[tab].count ? ' · '+found[tab].results.length+' di '+found[tab].count : '' }}
            </button>
            <small class="credits">Dati <a href="https://www.comics.org/" target="_blank" rel="noopener noreferrer">Grand Comics Database</a> · <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noopener noreferrer">CC BY-SA 4.0</a> e <a href="https://www.wikidata.org/" target="_blank" rel="noopener noreferrer">Wikidata</a> · CC0. Proposte adattabili.</small>
          </template>
        </section>
        <section class="paper proposal">
          <div class="row">
            <h2>La tua proposta</h2>
            <button v-if="modified || dirty" class="plain push" @click="resetDraft" :disabled="!!chosenBusy || busy">Ripristina</button>
          </div>
          <small class="instructions">Il nome si applica agli albi selezionati. Gli altri campi compilano solo gli spazi vuoti, salvo tua indicazione.</small>
          <small v-if="chosenBusy" role="status"><LoaderCircle class="spin" /> Recupero i dati di {{ names[chosenBusy] }}…</small>
          <template v-for="p in providers" :key="p">
            <div class="selected-source" v-if="selected[p]">
              <div class="row">
                <a :href="url(p,selected[p]!.id)" target="_blank" rel="noopener noreferrer">
                  {{ p==='gcd'?'GCD':'Wikidata' }} · {{ selected[p]!.name }} <ExternalLink />
                </a>
                <button class="plain push" :aria-label="'Rimuovi '+names[p]" @click="delete selected[p]" :disabled="!!chosenBusy"><X /></button>
              </div>
              <small>{{ [selected[p]!.type || selected[p]!.description,selected[p]!.year,selected[p]!.publisher,selected[p]!.country].filter(Boolean).join(' · ') }}</small>
              <small v-if="p==='wikidata' && selected[p]!.rank===2" class="rust">Controlla il tipo di voce prima di procedere.</small>
              <button class="plain use-name" v-if="draft.series!==selected[p]!.name" @click="setField('series',selected[p]!.name)">Usa questo nome</button>
            </div>
          </template>
          <fieldset :disabled="busy || !!chosenBusy">
            <label>Nome corretto della collana
              <input :value="draft.series" @input="editField('series',$event)" maxlength="400" list="knownSeries"/>
            </label>
            <datalist id="knownSeries"><option v-for="x in groups" :key="x.series" :value="x.series"></option></datalist>
            <label v-if="renamed && active && !excluded.length" class="inline opt">
              <input type="checkbox" v-model="alias" />Ricorda il vecchio nome per le prossime importazioni
            </label>
            <label class="inline opt name-only">
              <input type="checkbox" v-model="onlyName" />Solo nome
            </label>
            <small v-if="onlyName">Editore, genere, lingua, formato e collegamenti restano invariati.</small>
            <template v-else>
            <div v-for="key in extras" :key="key" class="meta-field">
              <label :for="'field-'+key">{{ fields[key] }}</label>
              <label class="inline opt" v-if="draft[key]?.trim()"><input v-model="replace" type="checkbox" :value="key" />Sostituisci esistenti</label>
              <input :id="'field-'+key" :value="draft[key]" maxlength="400" @input="editField(key,$event)" placeholder="Lascia invariato" />
            </div>
            <template v-for="p in providers" :key="p">
              <label v-if="selected[p]" class="inline opt">
                <input type="checkbox" v-model="replace" :value="ids[p]" />Sostituisci eventuali collegamenti {{ names[p] }} già presenti
              </label>
            </template>
            </template>
          </fieldset>
          <small v-if="!onlyName && (selected.gcd || selected.wikidata)">I riferimenti alle fonti scelte vengono salvati sugli albi. GCD ha precedenza per il nome e l’editore. Le tue correzioni restano prioritarie.</small>
          <small v-if="excluded.length">{{ books(excluded.length) }} esclusi nell'anteprima.</small>
          <button class="primary review" @click="preview()" :disabled="!modified || !draft.series.trim() || busy || !!chosenBusy || inJob">
            <SquarePen />Controlla modifiche<ArrowRight />
          </button>
        </section>
      </div>
    </template>
    <template v-else-if="proposal">
      <div class="paper">
        <div class="row">
          <h2>{{ proposal.source || 'Senza collana' }}<template v-if="renamed"> → {{ proposal.destination }}</template></h2>
          <button class="push" :disabled="busy" @click="proposal=undefined"><SquarePen />Correggi proposta</button>
        </div>
        <p class="totals"><strong>{{ books(proposal.cards) }}</strong> da aggiornare · {{ copies(proposal.copies) }} di cui {{ proposal.pending }} da verificare</p>
        <small>I prezzi, le immagini, i numeri e lo stato di verifica rimangono invariati. Ogni riga corrisponde a una scheda con tutte le sue copie.</small>
        <div class="row audit">
          <span v-if="proposal.alias">Vecchio nome ricordato per le nuove importazioni</span>
          <span v-if="proposal.removedAlias">Il nome di destinazione smetterà di essere un alias</span>
          <span v-if="proposal.protected">Valori esistenti conservati · {{ proposal.protected }}</span>
          <span v-if="proposal.overwrites" class="rust">Valori esistenti da sostituire · {{ proposal.overwrites }}</span>
          <span v-if="excluded.length">Esclusi · {{ excluded.length }}. Il vecchio nome resta disponibile.</span>
        </div>
        <label v-if="proposal.existing" class="inline warning">
          <input type="checkbox" v-model="join" :disabled="busy"/>
          Raggruppa sotto lo stesso nome di {{ books(proposal.existing) }} già presenti. Le loro schede rimangono separate e invariate.
        </label>
        <p v-if="!proposal.cards" class="rust">Nessuna modifica da applicare. Verifica gli albi selezionati e i campi già compilati.</p>
        <div class="row confirmation">
          <small>Potrai annullare solo l’ultimo aggiornamento assistito.</small>
          <button class="primary push" :disabled="busy || inJob || !proposal.cards || (!!proposal.existing && !join)" @click="apply">
            <Check />Applica a {{ books(proposal.cards) }}
          </button>
        </div>
      </div>
      <div class="row choose">
        <h2>Albi della collana</h2>
        <button v-if="excluded.length" :disabled="busy" @click="preview([])">Includi tutti</button>
        <div class="search"><Search /><input v-model="listFilter" @input="page=0" placeholder="Filtra per numero o titolo" aria-label="Filtra anteprima"/></div>
      </div>
      <small>Il filtro cambia soltanto le righe visibili. Togli la spunta per escludere un albo.</small>
      <div v-for="item in visible" :key="item.id" class="diff" :class="{excluded:excluded.includes(item.id)}">
        <label class="inline">
          <input type="checkbox" :disabled="busy" :checked="!excluded.includes(item.id)" @change="toggle(item.id)" :aria-label="'Includi '+item.title"/>
          <span>{{ item.title }} <small>{{ item.number ? 'N. '+item.number+' · ' : '' }}{{ copies(item.copies) }}</small></span>
        </label>
        <div>
          <template v-if="!excluded.includes(item.id)">
            <div v-for="(change,key) in item.edits" :key="key" class="delta">
              <span>{{ fields[key] }}</span><span class="muted">{{ change[0] || '—' }}</span><ArrowRight /><strong>{{ change[1] }}</strong>
            </div>
            <small v-for="(value,key) in item.kept" :key="key">{{ fields[key] }} conservato · {{ value }}</small>
            <small v-if="!Object.keys(item.edits).length">Nessuna modifica</small>
          </template>
          <small v-else>Escluso</small>
        </div>
      </div>
      <div class="row pager" v-if="rows.length>size">
        <button :disabled="!page" @click="page--">Precedenti</button>
        {{ page+1 }} / {{ Math.ceil(rows.length/size) }}
        <button :disabled="(page+1)*size>=rows.length" @click="page++">Successivi</button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.catalogue { max-width: 1320px; margin-inline: auto; }
.backlink { width: fit-content; font-size: 14px; gap: 4px; margin-bottom: 12px; }
.catalogue h1 { margin-bottom: 21px; }
.catalogue h2 { font-size: clamp(24px, 2.1vw, 32px); }
.catalogue a svg { width: 15px; height: 15px; }
.catalogue .push { margin-left: auto; }
.warning { border-radius: 9px; color: #733719; background: #fae9db; padding: 14px; margin: 14px 0; font-size: 14px; }
.paper { border: 1px solid var(--line); background: var(--sheet); border-radius: 14px; padding: clamp(18px,2vw,28px); min-width: 0; }
.previous, .context { margin: 10px 0 23px; padding-block: 15px; border-block: 1px solid var(--line); gap: 14px; flex-wrap: nowrap; }
.previous { font-size: 14px; }
.previous small { margin-bottom: 3px; }
.previous button, .context button { flex-shrink: 0; }
.thumbnail { width: 48px; height: 66px; background: #ebece5; color: var(--muted); display: grid; place-items: center; flex-shrink: 0; border-radius: 4px; }
.thumbnail img { width: 100%; height: 66px; object-fit: contain; }
.choose { margin: 24px 0 15px; }
.choose .search { margin: 0 0 0 auto; width: min(335px, 100%); background: var(--sheet); }
.local-grid { display: grid; grid-template-columns: repeat(auto-fill,minmax(min(275px,100%),1fr)); gap: 12px; }
.local-choice { text-align: left; padding: 12px; gap: 14px; border-color: var(--line); justify-content: flex-start; }
.local-choice span:nth-child(2) { min-width: 0; overflow-wrap: anywhere; }
.local-choice b { font-size: 16px; }
.local-choice small, .source-label { margin-top: 5px; }
.source-label { font-size: 12px; font-weight: 600; color: var(--pine); }
.workbench { display: grid; grid-template-columns: 1.12fr 1fr; gap: 20px; align-items: start; }
.keyword { margin: 18px 0 6px; }
.keyword button, .proposal .plain { font-size: 13px; padding: 5px; min-height: 30px; }
.lookup { display: grid; grid-template-columns: minmax(0,1fr) auto; gap: 8px; }
.privacy, .instructions { margin: 12px 0 18px; }
.tip { margin-top: 25px; padding: 28px 22px; background: #f3f4ee; color: var(--pine); border-radius: 10px; }
.tip svg { height: 29px; width: 29px; }
.tip p { font-size: 14px; color: var(--ink); }
.source-tabs { display: flex; border-bottom: 1px solid var(--line); margin-top: 20px; }
.source-tabs button { background: transparent; padding: 10px; border: 0; border-radius: 0; border-bottom: 2px solid transparent; }
.source-tabs button[aria-pressed=true] { border-color: var(--pine); color: var(--pine); font-weight: 700; }
.source-tabs button:hover { background: var(--tint); }
.source-tabs span { background: #eceee8; padding: 3px 6px; border-radius: 5px; font-size: 12px; }
.results-title { margin: 16px 0 6px; }
.results { max-height: 410px; overflow-y: auto; scrollbar-color: #b7c1b7 transparent; }
.hit { display: grid; grid-template-columns: minmax(0,1fr) 35px; align-items: center; border-bottom: 1px solid var(--line); }
.hit a { padding: 15px 9px; }
.hit a:hover { color: var(--rust); }
.select-hit { border-radius: 6px; padding: 10px 8px; width: 100%; text-align: left; justify-content: flex-start; }
.select-hit b { display: block; margin-bottom: 4px; font-size: 15px; }
.select-hit small { line-height: 1.45; }
.picked { background: var(--tint); }
.more { width: 100%; margin-top: 12px; }
.credits { margin-top: 18px; font-size: 12px; }
.selected-source { padding: 8px 12px 10px; margin-block: 8px; border-radius: 8px; background: #eaf1eb; font-size: 14px; }
.selected-source small { color: #45554b; }
.selected-source .use-name { padding: 4px 0; text-decoration: underline; }
.proposal fieldset { border: none; padding: 0; margin: 16px 0; min-width: 0; }
.proposal .opt { font-size: 13px; font-weight: 450; margin: 8px 0; gap: 7px; color: #44524b; }
.proposal input[type='checkbox'] { width: 16px; height: 16px; }
.proposal .name-only { padding-top: 12px; margin-top: 15px; border-top: 1px solid var(--line); font-weight: 600; }
.meta-field { display: grid; grid-template-columns: 1fr auto; gap: 6px; margin: 16px 0; align-items: center; }
.meta-field .opt { margin: 0; }
.meta-field input:not([type='checkbox']) { grid-column: 1 / -1; width: 100%; }
.review { width: 100%; margin: 15px 0 0; min-height: 45px; }
.review svg:last-child { margin-left: auto; }
.done { text-align: center; margin-bottom: 20px; }
.done > svg { width: 38px; height: 38px; color: var(--pine); margin-bottom: 8px; }
.done .button { margin-top: 8px; }
.audit { gap: 8px 20px; color: var(--pine); font-size: 14px; margin-top: 12px; }
.confirmation { margin-top: 18px; padding-top: 16px; border-top: 1px solid var(--line); }
.diff { display: grid; grid-template-columns: minmax(175px, .7fr) minmax(0,2fr); gap: 18px; padding: 18px 4px; border-bottom: 1px solid var(--line); }
.diff label { align-items: flex-start; }
.diff label input { margin-top: 2px; }
.excluded { color: var(--muted); }
.delta { display: grid; grid-template-columns: 1.05fr 1.15fr 18px 1.65fr; gap: 12px; align-items: center; font-size: 14px; padding-bottom: 5px; }
.delta strong { color: var(--pine); }
.delta svg { width: 15px; }
.pager { justify-content: center; margin-top: 20px; }
@media (max-width: 1100px) and (min-width:961px), (max-width: 850px) {
  .workbench { grid-template-columns: minmax(0,1fr); gap: 15px; }
  .results { max-height: 300px; }
  .tip { padding: 16px; }
  .tip svg { display: none; }
}
@media (max-width: 620px) {
  .paper { padding: 15px; }
  .lookup button { padding: 6px 9px; gap: 5px; font-size: 13px; }
  .lookup svg { width: 16px; }
  .catalogue .context, .previous { flex-wrap: wrap; }
  .context > div { max-width: calc(100% - 65px); }
  .context button, .previous button { width: 100%; }
  .diff { grid-template-columns: minmax(0,1fr); gap: 10px; }
  .delta { grid-template-columns: minmax(0,1fr) 14px minmax(0,1.3fr); gap: 3px 8px; margin-bottom: 5px; }
  .delta > span:first-child { grid-column: 1 / -1; }
  .confirmation button { width: 100%; }
  .proposal .opt { font-size: 12px; }
}
</style>
