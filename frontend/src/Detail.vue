<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { useRouter } from 'vue-router'
import { estimateLabels } from './valuation'
import ConditionSelect from './ConditionSelect.vue'
import PriceSearch from './PriceSearch.vue'
import {
  ChevronLeft,
  ChevronRight,
  ArrowLeft,
  Heart,
  Maximize2,
  Star,
  Images,
  Upload,
  Download,
  Pencil,
  Copy,
  Trash2,
  Undo2,
  ArrowRight,
  Plus,
  Check,
  Link2,
  X,
} from 'lucide-vue-next'
import {
  api,
  state as s,
  action,
  perform,
  notify,
  media,
  refresh,
  range,
  fields,
  kinds,
  roles,
  edit,
  zoom,
  dateText,
  updateText,
  money,
  type Obj,
  type Photo,
} from './lib'
const props = defineProps<{ id: number }>(),
  router = useRouter()
const x = ref<Obj>(),
  index = ref(0),
  refs = ref<Obj[]>([]),
  target = ref(0),
  newTitle = ref(''),
  ids = ref<number[]>([]),
  moveTarget = ref(0),
  history = ref<Obj>(),
  matches = ref<Obj[]>([])
const photos = computed<Photo[]>(
  () => x.value?.photos.filter((f: Photo) => !f.detached) || [],
)
const p = computed(() => photos.value[index.value] || photos.value[0])
const live = computed(() => s.access !== 'read' && ['pending', 'confirmed'].includes(x.value?.state))
const costs = computed(() => x.value?.history.find((e: Obj) => e.current))
function back() {
  if (window.history.state?.back === s.back) router.back()
  else router.push(s.back)
}
const position = computed(() => s.page.indexOf(props.id))
const display = computed(() =>
  Object.entries(x.value?.data || {}).filter(
    ([k, v]) =>
      v !== '' &&
      v != null &&
      !(live.value && k === 'condition') &&
      ![
        'kind',
        'title',
        'favorite',
        'owned',
        'currency',
        'low',
        'high',
        'stamp',
        'note',
        'paid',
        'unit',
        'weightUnit',
      ].includes(k),
  ),
)
function format(k: string, v: any) {
  return ['date', 'acquired', 'made'].includes(k)
    ? dateText(v)
    : ['width', 'height', 'diameter', 'thickness'].includes(k)
      ? v + ' ' + (x.value?.data.unit || '')
      : k === 'weight'
        ? v + ' ' + (x.value?.data.weightUnit || '')
        : v
}
async function load() {
  const item = await api('items/' + props.id)
  x.value = item
  index.value = Math.max(
    0,
    photos.value.findIndex((p) => p.cover),
  )
  matches.value = item.matches || []
}
watch(() => s.epoch, load, { immediate: true })
function go(i: number) {
  router.push('/scheda/' + i)
}
async function operation(op: string) {
  if (op === 'trash' && !confirm('Spostare solo questo esemplare nel cestino?'))
    return
  await perform(async () => {
    await action(op, { ids: [props.id] })
    notify('Aggiornato')
    if (op === 'trash' || op === 'restore') router.push(s.back)
  })
}
async function gallery(values: Obj = {}) {
  const i = index.value
  await perform(async () => {
    const a = await action('gallery', {
      id: props.id,
      rev: x.value?.rev,
      ...values,
    })
    ids.value = []
    await load()
    index.value = Math.max(0, Math.min(i, photos.value.length - 1))
    if (a.id !== props.id) go(a.id)
    else notify('Galleria aggiornata')
  })
}
function move(by: number) {
  const a = [...photos.value]
  a.splice(index.value + by, 0, a.splice(index.value, 1)[0])
  index.value += by
  gallery({ photos: a })
}
async function upload(e: Event) {
  const body = new FormData()
  for (const f of Array.from((e.target as HTMLInputElement).files || []))
    body.append('files', f)
  await perform(async () => {
    await api('upload/' + props.id, body)
    await refresh()
    notify('Immagini aggiunte')
  })
}
async function link() {
  if (!target.value && !newTitle.value.trim()) return
  await action('link', {
    card: x.value?.card,
    target: target.value,
    title: newTitle.value,
  })
  target.value = 0
  newTitle.value = ''
  refs.value = []
}
async function past(id: number) {
  history.value = { ...(await api('events/' + id)), id }
}
async function undo(keep: boolean) {
  await perform(async () => {
    await action('undo', { event: history.value?.id, keep })
    history.value = undefined
    notify('Gruppo annullato')
  })
}
function compare(other: number, mode: string) {
  s.selected = [props.id, other]
  s.comparison = mode
  s.modal = 'compare'
}
</script>
<template>
  <template v-if="x">
    <div class="row heading">
      <button class="plain" @click="back"><ArrowLeft />Torna all’elenco</button>
      <div class="push row">
        <button
          aria-label="Precedente"
          :disabled="position < 1"
          @click="go(s.page[position - 1])"
        >
          <ChevronLeft /></button
        ><button
          aria-label="Successivo"
          :disabled="position < 0 || position >= s.page.length - 1"
          @click="go(s.page[position + 1])"
        >
          <ChevronRight />
        </button>
      </div>
    </div>
    <div class="detail">
      <div>
        <div class="heroimage">
          <img
            v-if="p?.status === 'ok'"
            :src="media(p.id, 'large')"
            @click="zoom(photos, index)"
            :alt="p.name"
          />
          <div v-else class="placeholder">
            <Images />{{
              p ? 'Originale non decodificabile' : 'Ancora senza immagini'
            }}
          </div>
          <button
            v-if="p?.status === 'ok'"
            @click="zoom(photos, index)"
            aria-label="Ingrandisci"
          >
            <Maximize2 />
          </button>
        </div>
        <div class="thumbs">
          <button
            v-for="(photo, i) in photos"
            :key="photo.id"
            :class="{ chosen: i === index }"
            @click="index = i"
          >
            <img
              v-if="photo.status === 'ok'"
              :src="media(photo.id)"
              :alt="photo.name"
            /><Images v-else /><Star v-if="photo.cover" />
          </button>
        </div>
        <template v-if="p"
          ><div class="row">
            <small class="wrap"
              >{{ p.path }} · {{ p.format }} {{ p.width }} × {{ p.height }}
              {{ p.pages > 1 ? ' · ' + p.pages + ' pagine' : '' }}</small
            ><a
              class="button push"
              :href="media(p.id, 'file')"
              aria-label="Scarica originale"
              ><Download
            /></a>
          </div>
          <div v-if="live" class="row tools">
            <select
              aria-label="Ruolo"
              v-model="p.role"
              @change="gallery({ photos })"
            >
              <option v-for="v in roles" :key="v">{{ v }}</option></select
            ><button
              @click="gallery({ cover: p.id })"
              :class="{ chosen: p.cover }"
            >
              <Star />Copertina</button
            ><button
              :disabled="index === 0"
              @click="move(-1)"
              aria-label="Sposta prima"
            >
              <ArrowLeft /></button
            ><button
              :disabled="index === photos.length - 1"
              @click="move(1)"
              aria-label="Sposta dopo"
            >
              <ArrowRight />
            </button>
          </div>
          <details v-if="live">
            <summary>Organizza immagini</summary>
            <label
              >Didascalia<input
                v-model="p.caption"
                @change="gallery({ photos })"
            /></label>
            <div class="checks">
              <label v-for="a in photos" :key="a.id"
                ><input type="checkbox" v-model="ids" :value="a.id" />{{
                  a.name
                }}</label
              >
            </div>
            <div class="row">
              <button
                :disabled="!ids.length"
                @click="gallery({ ids, split: true })"
              >
                Separa immagini</button
              ><button
                @click="
                  p.detached = 1;
                  gallery({ photos: [p] })
                "
              >
                Distacca foto attuale
              </button>
            </div>
            <label
              >Codice numerico della scheda di destinazione (ID esemplare)<input
                type="number"
                v-model="moveTarget" /></label
            ><button
              :disabled="!ids.length || !moveTarget"
              @click="gallery({ ids, target: moveTarget })"
            >
              Sposta selezionate
            </button>
          </details>
          <details v-if="p.proposal.version">
            <summary>Origine e regole di lettura</summary>
            <small
              >Importazione del {{ dateText(p.created) }} · Regole v{{
                p.proposal.version
              }}</small
            >
            <p v-for="w in p.proposal.warnings" :key="w" class="rust">
              {{ w }}
            </p>
            <div v-for="(a, k) in p.proposal.evidence" :key="k" class="block">
              {{ fields[k] || k }} · {{ p.proposal[k] }}<br /><small
                >{{ a.fragment }} · {{ a.rule }} · affidabilità
                {{ a.confidence }}</small
              >
            </div>
          </details></template
        >
        <button
          v-for="a in x.photos.filter((z: Photo) => live && z.detached)"
          :key="a.id"
          @click="
            a.detached = 0;
            gallery({ photos: [a] })
          "
        >
          Recupera {{ a.name }}
        </button>
        <label class="button tools" v-if="live"
          ><Upload />Aggiungi immagini<input
            type="file"
            accept="image/*"
            multiple
            hidden
            @change="upload"
        /></label>
      </div>
      <section>
        <div class="eyebrow">
          {{ kinds[x.kind] }} · {{ x.code }} · ID {{ x.id }}
        </div>
        <h1>{{ x.title }}</h1>
        <div v-if="x.state === 'pending'" class="notice row">
          Da verificare<button v-if="live" class="push" @click="operation('confirm')">
            <Check />Conferma oggetto
          </button>
        </div>
        <div class="row tools" v-if="live">
          <button class="primary" @click="edit('edit', x)">
            <Pencil />Modifica</button
          ><button @click="edit('copy', x)"><Copy />Aggiungi copia</button
          ><button v-if="x.kind === 'book'" @click="edit('edition', x)">
            <Plus />Nuova edizione
          </button>
          <button
            aria-label="Preferito"
            @click="
              action('save', {
                id: x.id,
                rev: x.rev,
                cardRev: x.cardRev,
                data: { favorite: !x.favorite },
              })
            "
            :class="{ chosen: x.favorite }"
          >
            <Heart /></button
          ><button aria-label="Cestino" @click="operation('trash')">
            <Trash2 />
          </button>
        </div>
        <button v-if="s.access !== 'read' && x.state === 'trash'" @click="operation('restore')">
          Ripristina dal cestino
        </button>
        <div class="row tools" v-if="x.siblings.length > 1">
          <b>{{ x.siblings.length }} copie</b
          ><button
            v-for="a in x.siblings"
            :key="a.id"
            @click="go(a.id)"
            :class="{ chosen: a.id === id }"
          >
            {{ JSON.parse(a.info).label || a.code }}</button
          ><button v-if="live"
            @click="
              s.selected = x.siblings.map((a: Obj) => a.id);
              s.comparison = 'copies';
              s.modal = 'compare'
            "
          >
            Confronta
          </button>
        </div>
        <div class="row condition-row" v-if="live">
          <label class="inline">Condizioni
            <ConditionSelect :kind="x.kind" :record="x" :model-value="x.data.condition" />
          </label>
          <small>Solo questa copia · Salvataggio automatico</small>
        </div>
        <div class="valuebox" v-if="!s.hidden">
          <div class="row">
            <small>{{ costs ? estimateLabels[costs.estimate_kind] : 'Stima corrente' }}</small>
            <button v-if="live" class="push" @click="edit('estimate', x)">
              <Pencil />{{ costs ? 'Modifica stima' : 'Aggiungi stima' }}
            </button>
          </div>
          <h2>{{ costs ? range(costs) : 'Nessuna stima disponibile' }}</h2>
          <small v-if="costs && costs.estimate_kind !== 'missing'" class="valuation-time">
            Ultimo aggiornamento
            <time :datetime="costs.created">{{ updateText(costs.created) }}</time>
          </small>
          <small v-if="costs?.estimate_kind === 'partial'"
            >Manca {{ costs.low === null ? 'il minimo' : 'il massimo' }} ·
            esclusa dal totale</small
          >
          <small v-else-if="costs && costs.estimate_kind !== 'missing' && x.state === 'pending'">
            Conferma l’esemplare per includerlo nel totale.
          </small>
          <p v-if="x.data.paid !== '' && x.data.paid != null">
            Prezzo pagato
            {{ money(Number(x.data.paid) * 100, x.data.currency) }}
            <small v-if="x.paid_updated">Prezzo aggiornato il
              <time :datetime="x.paid_updated">{{ updateText(x.paid_updated) }}</time>
            </small>
          </p>
          <details v-if="x.history.length">
            <summary>Storico stime</summary>
            <p v-for="v in x.history" :key="v.id">
              <strong>{{ range(v) }}</strong> · {{ updateText(v.created) }}
              <small v-if="v.stamp">Data di riferimento · {{ dateText(v.stamp) }}</small>
              <small v-if="v.note">{{ v.note }}</small>
            </p>
          </details>
          <PriceSearch
            v-if="live && x.kind === 'book' && x.owned && x.state === 'confirmed'"
            :key="[x.card, x.cardRev].join('-')"
            :item="x"
          />
        </div>
        <dl>
          <template v-for="[k, v] in display" :key="k"
            ><dt>{{ fields[k] || k }}</dt>
              <dd>
                <a v-if="k==='gcdSeries'" :href="'https://www.comics.org/series/'+encodeURIComponent(String(v))+'/'" target="_blank" rel="noopener noreferrer">Grand Comics Database · {{ v }}</a>
                <a v-else-if="k==='wikidataSeries'" :href="'https://www.wikidata.org/wiki/'+encodeURIComponent(String(v))" target="_blank" rel="noopener noreferrer">Wikidata · {{ v }}</a>
                <template v-else>{{ format(k, v) }}</template>
              </dd></template
          >
          <dt>Possesso</dt>
          <dd>{{ x.owned ? 'In collezione' : 'Non posseduto' }}</dd>
        </dl>
        <details v-if="live && matches.length" open>
          <summary>Possibili abbinamenti</summary>
          <button class="plain" @click="operation('ignore')">
            Ignora proposte
          </button>
          <div v-for="a in matches.slice(0, 10)" :key="a.id" class="row block">
            <img
              v-if="a.photo && a.status === 'ok'"
              class="mini"
              :src="media(a.photo)"
              alt=""
            /><span>{{ a.reason }} · {{ a.role }} · {{ a.code }}</span
            ><button @click="compare(a.id, 'group')">Raggruppa</button
            ><button v-if="x.kind === 'book'" @click="compare(a.id, 'copies')">
              Copie diverse
            </button>
          </div>
        </details>
        <details v-if="x.kind !== 'coin' && (live || x.related.length)" :open="x.related.length > 0">
          <summary>Collegamenti bibliografici</summary>
          <div v-for="a in x.related" :key="a.id" class="row block">
            <router-link v-if="a.item" :to="'/scheda/' + a.item">{{
              a.title
            }}</router-link
            ><span v-else>{{ a.title }} · Riferimento</span
            ><button v-if="live"
              @click="action('unlink', { card: x.card, target: a.id })"
              aria-label="Scollega"
            >
              <X />
            </button>
          </div>
          <template v-if="live">
          <button
            v-if="!refs.length"
            @click="api<Obj[]>('references').then((v) => (refs = v))"
          >
            <Link2 />Scegli una scheda
          </button>
          <label v-else
            >Scheda collegata<select v-model="target">
              <option :value="0">Nuovo riferimento</option>
              <option
                v-for="a in refs.filter((a) => a.id !== x?.card)"
                :value="a.id"
                :key="a.id"
              >
                {{ a.title }} · {{ kinds[a.kind] }} #{{ a.id }}
              </option>
            </select></label
          >
          <label v-if="!target"
            >Albo non posseduto<input
              v-model="newTitle"
              placeholder="Testata e numero" /></label
          ><button @click="link" :disabled="!newTitle && !target">
            Collega
          </button>
          </template>
        </details>
        <details v-if="x.events.length" open>
          <summary>Storico e raggruppamenti</summary>
          <div v-for="e in x.events" :key="e.id" class="block">
            <small
              >{{ dateText(e.created) }} ·
              {{
                e.action === 'copies'
                  ? 'Copie della stessa edizione'
                  : 'Raggruppamento'
              }}
              {{ e.undone ? 'annullato' : '' }}</small
            >
            <div class="row">
              <button @click="past(e.id)">
                {{
                  e.undone || e.action !== 'group'
                    ? 'Vedi storico'
                    : 'Annulla raggruppamento'
                }}
              </button>
            </div>
            <div v-if="history?.id === e.id">
              <details v-for="b in history?.before" :key="b.code">
                <summary>{{ b.code }} · {{ b.photos.length }} foto</summary>
                <div v-for="(v, k) in b.data" :key="k">
                  <small
                    v-if="
                      v &&
                      (!s.hidden ||
                        !['low', 'high', 'paid', 'note', 'currency'].includes(
                          String(k),
                        ))
                    "
                    >{{ fields[k] }} · {{ v }}</small
                  >
                </div>
                <p v-for="h in s.hidden ? [] : b.history" :key="h.id">
                  {{ range(h) }} {{ h.note }}
                </p>
              </details>
              <template v-if="live && !e.undone && e.action === 'group'"
                ><p>
                  Le immagini torneranno agli esemplari di origine. Scegli come
                  trattare le modifiche successive del principale.
                </p>
                <div class="row">
                  <button @click="undo(true)">
                    Conserva dati attuali e separa</button
                  ><button @click="undo(false)">
                    Ripristina dati precedenti e separa
                  </button>
                </div></template
              >
            </div>
          </div>
        </details>
      </section>
    </div>
  </template>
</template>
