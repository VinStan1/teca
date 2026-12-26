<script setup lang="ts">
import { ref, computed, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Upload, Save, X, Star, ImageOff } from 'lucide-vue-next'
import { valuationDraft, bounds, validationError } from './valuation'
import ConditionSelect from './ConditionSelect.vue'
import {
  state as s,
  action,
  api,
  fields,
  kinds,
  registry,
  physical,
  shared,
  dirty,
  notify,
  refresh,
  type Obj,
  type Page,
  params,
  media,
  zoom,
  updateText,
  money,
  range,
  type PriceReference,
  type Photo,
} from './lib'
const route = useRoute(),
  router = useRouter()
const { mode, item } = s.editor
const price: PriceReference | undefined = s.editor.price
const quick = mode === 'estimate'
const updating = mode === 'edit' || quick
const fresh = (kind = 'book') => ({
  kind,
  owned: true,
  currency: 'EUR',
  unit: 'cm',
  weightUnit: 'g',
})
const data = ref<Obj>(
  updating
    ? { ...item.data, paid: String(item.data.paid ?? '').replace('.', ',') }
    : mode === 'edition'
      ? { ...fresh(), ...JSON.parse(item.shared), edition: '', variant: '' }
      : fresh(
          item.kind ||
            (route.path === '/monete' ? 'coin' : route.query.kind || 'book'),
        ),
)
const draft = ref(valuationDraft(data.value))
if (price) {
  const amount = (price.cents / 100).toFixed(2)
  draft.value = valuationDraft({ low: amount, high: amount })
  data.value.stamp = new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Europe/Rome',
  }).format(new Date(price.checked))
  const source = `${price.source} · prezzo richiesto ${money(price.cents)} · ${updateText(price.checked)} · ${price.url}`
  if (!data.value.note?.includes(source))
    data.value.note = [data.value.note, source].filter(Boolean).join(' · ')
}
const limits = computed(() => bounds(draft.value))
const priceError = computed(() => validationError(draft.value))
const wasValued = updating && [item.data.low, item.data.high].some(
  v => v != null && v !== '',
)
const savedPhotos: Photo[] = mode === 'edit'
  ? item.photos.filter((p: Photo) => !p.detached)
  : []
const currentEstimate = updating ? item.history.find((e: Obj) => e.current) : undefined
const files = ref<{ file: File; url: string; failed: boolean }[]>([]),
  keep = ref(false),
  reference = ref(false),
  err = ref(''),
  dupes = ref<Obj[]>([]),
  saving = ref(false)
const blocks = computed(() =>
  [
    {
      title: 'Scheda di catalogo',
      keys: registry[data.value.kind] + ' ' + shared,
    },
    { title: 'Esemplare fisico', keys: physical.split(' ').filter(k => k !== 'condition').join(' ') },
  ].filter((b, i) => !quick && (i === 0 ? mode !== 'copy' : !reference.value)),
)
function add(a: FileList | null) {
  if (!a?.length || reference.value || saving.value) return
  for (const file of Array.from(a)) {
    files.value.push({ file, url: URL.createObjectURL(file), failed: false })
  }
  dirty.value = true
}
function removeFile(index: number) {
  const [entry] = files.value.splice(index, 1)
  if (entry) URL.revokeObjectURL(entry.url)
}
function clearFiles() {
  for (const entry of files.value) URL.revokeObjectURL(entry.url)
  files.value = []
}
onBeforeUnmount(clearFiles)
function input(e: Event) {
  const picker = e.target as HTMLInputElement
  add(picker.files)
  picker.value = ''
}
function formInput(event: Event) {
  if ((event.target as HTMLInputElement).type === 'file') return
  dirty.value = true
  err.value = ''
  dupes.value = []
}
async function submit(
  next = false,
  force = false,
  existing?: Obj,
  photos = false,
) {
  if (saving.value) return
  err.value = ''
  saving.value = true
  try {
    if (!reference.value && priceError.value) throw Error(priceError.value)
    if (wasValued && !limits.value.low && !limits.value.high &&
      !confirm('Rimuovere la stima corrente? I valori precedenti resteranno nello storico.')) return
    const v: Obj = { ...data.value, ...limits.value }
    if (!force && mode === 'new' && v.series && v.number) {
      const page = await api<Page>(
        'items?' +
          params({
            kind: 'book',
            series: v.series,
            number: v.number,
            limit: 4,
          }),
      )
      if (page.items.length) {
        dupes.value = page.items
        return
      }
    }
    let result: Obj
    if (photos && existing) result = existing
    else
      result = await action('save', {
        data: v,
        reference: reference.value,
        ...(updating
          ? { id: item.id, rev: item.rev, cardRev: item.cardRev }
          : mode === 'copy'
            ? { card: item.card }
            : mode === 'edition'
              ? { editionOf: item.card }
              : existing
                ? { card: existing.card }
                : {}),
      })
    dirty.value = false
    if (files.value.length && result.id) {
      const body = new FormData()
      files.value.forEach(({ file }) => body.append('files', file))
      try {
        await api('upload/' + result.id, body)
        await refresh()
      } catch (e: any) {
        s.modal = ''
        await router.push('/scheda/' + result.id)
        notify('Scheda salvata. ' + e.message)
        return
      }
    }
    notify(quick ? 'Valutazione salvata' : 'Scheda salvata')
    if (next) {
      const o: Obj = fresh(v.kind)
      if (keep.value)
        for (const k of [
          'series',
          'cycle',
          'publisher',
          'authors',
          'language',
          'unit',
          'location',
          'tags',
        ])
          o[k] = v[k]
      data.value = o
      draft.value = valuationDraft({})
      clearFiles()
      dupes.value = []
      document.querySelector('.dialog')?.scrollTo(0, 0)
    } else {
      s.modal = ''
      if (result.id) await router.push('/scheda/' + result.id)
    }
  } catch (e: any) {
    err.value = e.message
  } finally {
    saving.value = false
  }
}
</script>
<template>
  <div class="eyebrow" :class="{ 'quick-valuation': quick }">{{ quick ? 'Valore e acquisto · ' + item.code : 'Catalogazione' }}</div>
  <h2>
    {{
      quick ? item.title : mode === 'copy'
        ? 'Aggiungi copia'
        : mode === 'edit'
          ? 'Modifica scheda'
          : mode === 'edition'
            ? 'Nuova edizione'
            : 'Aggiungi alla collezione'
    }}
  </h2>
  <p v-if="mode === 'copy'">
    {{ item.title }} · Dati editoriali condivisi, esemplare indipendente.
  </p>
  <p v-if="mode === 'edit' && item.siblings.length > 1">
    I dati di catalogo sono condivisi fra {{ item.siblings.length }} copie.
    Le condizioni riguardano solo questo esemplare.
  </p>
  <form
    @submit.prevent="submit()"
    @input="formInput"
    @drop.prevent="!quick && add($event.dataTransfer?.files || null)"
    @dragover.prevent
  >
    <div v-if="!quick" class="row edit-basics">
      <label v-if="mode !== 'copy'"
        >Tipologia<select v-model="data.kind">
          <option v-for="(n, k) in kinds" :key="k" :value="k">{{ n }}</option>
        </select></label
      >
      <label v-if="!reference">Condizioni
        <ConditionSelect :kind="data.kind" v-model="data.condition" />
      </label>
      <label class="inline" v-if="mode === 'new' && data.kind === 'book'"
        ><input v-model="reference" type="checkbox" />Solo riferimento
        bibliografico</label
      >
    </div>
    <section v-if="!quick && !reference" class="block editor-gallery">
      <div class="row">
        <h3>Immagini dell’esemplare</h3>
        <small v-if="mode === 'edit'">{{ savedPhotos.length }} già salvate</small>
        <label class="button push add-photos">
          <Upload />Aggiungi immagini
          <input type="file" accept="image/*" multiple aria-label="Scegli immagini" @change="input" />
        </label>
      </div>
      <div v-if="savedPhotos.length" class="edit-strip" aria-label="Immagini salvate">
        <button type="button" class="edit-photo" v-for="(photo, index) in savedPhotos"
          :key="photo.id" :title="photo.name" @click="zoom(savedPhotos, index)">
          <img v-if="photo.status === 'ok'" :src="media(photo.id)" :alt="photo.name" loading="lazy" />
          <ImageOff v-else />
          <small><Star v-if="photo.cover" aria-label="Copertina" />{{ photo.role }}</small>
        </button>
      </div>
      <template v-if="files.length">
        <strong class="pending-label">Da aggiungere · {{ files.length }}</strong>
        <div class="edit-strip" aria-label="Immagini da salvare">
          <div class="edit-photo pending-photo" v-for="(entry, index) in files" :key="entry.url">
            <img v-if="!entry.failed" :src="entry.url" :alt="entry.file.name" @error="entry.failed = true" />
            <ImageOff v-else />
            <small :title="entry.file.name">{{ entry.file.name }}</small>
            <button type="button" class="remove-file" :aria-label="'Rimuovi dalla selezione ' + entry.file.name"
              @click="removeFile(index)" :disabled="saving"><X /></button>
          </div>
        </div>
      </template>
      <small>Trascina qui altre foto o selezionale dal PC. Verranno aggiunte al salvataggio.</small>
    </section>
    <section v-for="block in blocks" :key="block.title" class="block">
      <h3>{{ block.title }}</h3>
      <div class="formgrid">
        <label v-for="key in block.keys.split(' ')" :key="key"
          >{{ key === 'date' && data.kind === 'coin' ? 'Data' : fields[key] }}
          <textarea
            v-if="['description', 'notes', 'privateNotes'].includes(key)"
            v-model="data[key]"
            rows="2"
          ></textarea>
          <input
            v-else
            v-model="data[key]"
            :list="'suggest-' + key"
            :placeholder="
              ['made', 'date', 'acquired', 'stamp'].includes(key)
                ? 'AAAA, AAAA-MM o AAAA-MM-GG'
                : key === 'authors'
                  ? 'Nome (ruolo), …'
                  : key === 'ownership'
                    ? 'Posseduto'
                    : ''
            "
            :inputmode="
              ['low', 'high', 'paid'].includes(key) ? 'decimal' : 'text'
            "
          />
          <datalist :id="'suggest-' + key" v-if="s.facets[key]">
            <option v-for="x in s.facets[key]" :key="x" :value="x" />
          </datalist>
        </label>
      </div>
    </section>
    <section v-if="!reference" class="block valuation">
      <h3>Valore stimato dell’esemplare</h3>
      <div v-if="price" class="notice">
        <strong>Bozza da verificare</strong>
        <p>{{ price.source }} chiede {{ money(price.cents) }}. Controlla edizione e condizioni e modifica la stima prima di salvare.</p>
        <small v-if="currentEstimate">Stima attuale · {{ range(currentEstimate) }}</small>
      </div>
      <small v-if="currentEstimate && currentEstimate.estimate_kind !== 'missing'">
        Ultimo aggiornamento · {{ updateText(currentEstimate.created) }}
      </small>
      <div class="valuation-modes" role="radiogroup" aria-label="Tipo di stima">
        <label class="inline" :class="{ chosen: draft.mode === 'exact' }">
          <input type="radio" name="estimate" v-model="draft.mode" value="exact" />
          Stima precisa
        </label>
        <label class="inline" :class="{ chosen: draft.mode === 'range' }">
          <input type="radio" name="estimate" v-model="draft.mode" value="range" />
          Fascia di valore
        </label>
      </div>
      <div class="amounts">
        <label v-if="draft.mode === 'exact'">Importo stimato
          <input v-model="draft.amount" placeholder="Es. 25,00" inputmode="decimal" />
        </label>
        <template v-else>
          <label>Stima minima
            <input v-model="draft.low" placeholder="Es. 20,00" inputmode="decimal" />
          </label>
          <label>Stima massima
            <input v-model="draft.high" placeholder="Es. 30,00" inputmode="decimal" />
          </label>
        </template>
        <label class="currency">Valuta
          <input v-model.trim="data.currency" maxlength="3" placeholder="EUR" />
        </label>
      </div>
      <small v-if="priceError" role="alert" class="rust">{{ priceError }}</small>
      <small v-else-if="Boolean(limits.low) !== Boolean(limits.high)" class="rust">
        Manca {{ limits.low ? 'il massimo' : 'il minimo' }}. La fascia incompleta resta esclusa dal totale.
      </small>
      <small v-else-if="draft.mode === 'range' && limits.low && Number(limits.low.replace(',', '.')) === Number(limits.high.replace(',', '.'))">
        Gli estremi coincidono. Teca salverà una stima precisa.
      </small>
      <small v-else-if="item.state === 'pending'">
        La stima entrerà nel totale quando confermerai l’esemplare.
      </small>
      <small v-else-if="!limits.low">Lascia vuoto se il valore è sconosciuto. Lo zero è un valore valido.</small>
      <div class="formgrid">
        <label>Data di riferimento<input v-model="data.stamp" placeholder="Automatica al salvataggio" /></label>
        <label>Fonte o nota<input v-model="data.note" placeholder="Facoltativa" /></label>
      </div>
      <small>Data e ora dell’ultima modifica del valore vengono registrate automaticamente.</small>
      <div class="block">
        <h3>Acquisto</h3>
        <small v-if="updating && item.paid_updated">Prezzo aggiornato il {{ updateText(item.paid_updated) }}</small>
        <div class="formgrid">
          <label>Prezzo pagato<input v-model="data.paid" inputmode="decimal" placeholder="Facoltativo" /></label>
          <label>Data di acquisto<input v-model="data.acquired" placeholder="AAAA, AAAA-MM o AAAA-MM-GG" /></label>
        </div>
      </div>
    </section>
    <template v-if="!quick && !reference"
      ><div class="row checks">
        <label
          ><input type="checkbox" v-model="data.owned" />In collezione</label
        ><label
          ><input type="checkbox" v-model="data.favorite" />Preferito</label
        >
      </div>
    </template>
    <div v-if="dupes.length" class="notice">
      <b>Possibile corrispondenza</b>
      <div v-for="x in dupes" :key="x.id" class="row">
        {{ x.title }} · {{ x.code
        }}<button type="button" @click="submit(false, true, x)">
          Aggiungi copia</button
        ><button
          type="button"
          v-if="files.length"
          @click="submit(false, true, x, true)"
        >
          Aggiungi foto
        </button>
      </div>
      <button type="button" @click="submit(false, true)">Nuova scheda</button>
    </div>
    <footer>
      <div class="error" v-if="err && err !== priceError">{{ err }}</div>
      <div class="row">
        <template v-if="mode === 'new'"
          ><label class="inline"
            ><input type="checkbox" v-model="keep" />Mantieni dati comuni</label
          ><button type="button" @click="submit(true)" :disabled="saving">
            Salva e aggiungi successivo
          </button></template
        ><button class="primary push" :disabled="saving"><Save />Salva</button>
      </div>
    </footer>
  </form>
</template>
<style scoped>
.editor-gallery { padding-bottom: 5px; }
.editor-gallery .row { margin-bottom: 10px; }
.add-photos { position: relative; overflow: hidden; min-height: 42px; }
.add-photos:focus-within { outline: 3px solid #a85830; outline-offset: 3px; }
.add-photos input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  cursor: pointer;
  opacity: 0;
}
.edit-strip {
  display: flex;
  gap: 12px;
  overflow: auto;
  padding: 5px 4px 12px;
}
.edit-photo {
  display: grid;
  flex: none;
  grid-template-rows: 106px auto;
  align-items: center;
  justify-items: center;
  gap: 6px;
  width: 104px;
  padding: 7px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--paper);
  cursor: zoom-in;
}
.edit-photo img { width: 88px; height: 106px; object-fit: contain; }
.edit-photo small { width: 88px; text-align: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.edit-photo small svg { width: 14px; height: 14px; margin-right: 4px; color: var(--pine); fill: var(--pine); }
.pending-label { display: block; margin: 8px 0; color: var(--pine); font-size: 14px; }
.pending-photo { position: relative; cursor: default; background: var(--tint); border-color: #9cb4a7; }
.remove-file { position: absolute; top: 3px; right: 3px; padding: 4px; width: 32px; min-height: 32px; }
</style>
