<script setup lang="ts">
import Rules from './Rules.vue'
import LanSettings from './LanSettings.vue'
import { ref, watch, computed } from 'vue'
import {
  HardDrive,
  ShieldCheck,
  FolderSearch,
  FolderInput,
  Database,
  ArrowRight,
  Check,
  Settings,
  FileDown,
  RefreshCw,
} from 'lucide-vue-next'
import {
  api,
  action,
  state as s,
  perform,
  notify,
  launch,
  labels,
  size,
  kinds,
  type Obj,
} from './lib'
defineProps<{ imports: boolean }>()
const totalUsed = ref(0)
const store = ref<Obj>({}),
  report = ref<Obj>({}),
  batches = ref<Obj[]>([]),
  offset = ref(0)
const folder = ref(''),
  series = ref(''),
  kind = ref(''),
  archive = ref(''),
  format = ref('both'),
  images = ref(false),
  filtered = ref(false),
  conditions = ref<Obj>({})
const busy = computed(() => s.job.status === 'running' || s.busy)
const result = computed(() => s.job.result || {})
async function load() {
  store.value = await api('storage')
  if (location.pathname === '/archivio')
    api('occupancy')
      .then((r) => (totalUsed.value = r.size))
      .catch(() => {})
  report.value = await api('analysis?offset=' + offset.value)
  batches.value = await api<Obj[]>('batches')
  if (!archive.value || !store.value.archives.includes(archive.value))
    archive.value = store.value.archives[0] || ''
  conditions.value = Object.fromEntries(
    Object.entries(s.conditions).map(([k, v]) => [
      k,
      (v as string[]).join(', '),
    ]),
  )
}
watch(() => [s.epoch, offset.value], load, { immediate: true })
async function switchTo(profile: string) {
  await perform(async () => {
    await api('action', { action: 'switch', profile })
    location.assign('/')
  })
}
async function rule() {
  const rules = { ...s.rules }
  if (!folder.value) return
  if (kind.value || series.value)
    rules[folder.value] = { kind: kind.value, series: series.value }
  else delete rules[folder.value]
  await action('settings', { values: { rules } })
  await launch('analyze')
}
async function undo(id: string) {
  if (
    confirm(
      'Spostare nel cestino solo le aggiunte ancora provvisorie e mai modificate di questo lotto?',
    )
  ) {
    const r = await action('undoBatch', { batch: id })
    notify(r.count + ' elementi spostati')
  }
}
async function setConditions() {
  const values: Obj = {}
  for (const k in conditions.value)
    values[k] = conditions.value[k]
      .split(',')
      .map((x: string) => x.trim())
      .filter(Boolean)
  await action('settings', { values: { conditions: values } })
  notify('Scale salvate')
}
</script>
<template>
  <div class="eyebrow">Gestione</div>
  <h1>{{ imports ? 'Importazioni' : 'Backup e impostazioni' }}</h1>
  <div
    v-if="
      s.job.status === 'done' &&
      s.job.action !== 'analyze' &&
      s.job.action !== 'import'
    "
    class="notice"
  >
    <b>{{ labels[s.job.action] }} completata</b>
    <p v-if="result.file">{{ store.dest }} / {{ result.file }}</p>
    <p v-if="result.counts">
      {{ result.counts.copies }} record di esemplari ·
      {{ result.counts.occurrences }} occorrenze ·
      {{ result.counts.blobs }} contenuti · Integrità verificata
    </p>
    <p v-if="result.damaged">
      {{ result.checked }} verificati · {{ result.damaged.length }} danneggiati
      · {{ result.orphans }} originali non collegati ·
      {{ result.temporaries }} temporanei
    </p>
    <p v-if="result.damaged?.length">{{ result.damaged.join(', ') }}</p>
    <button v-if="result.profile" @click="switchTo(result.profile)">
      Apri archivio ripristinato
    </button>
  </div>
  <template v-if="imports">
    <section class="panel">
      <div class="row">
        <FolderInput />
        <h2>Cartella sorgente</h2>
        <button
          class="primary push"
          :disabled="busy"
          @click="
            offset = 0;
            launch('analyze')
          "
        >
          <FolderSearch />Analizza cartella
        </button>
      </div>
      <p class="wrap">{{ store.source }} · Sola lettura</p>
      <small
        >Destinazione {{ store.path }} · {{ size(store.free) }} liberi</small
      >
      <p>
        Per cambiare cartella usa Setup.ps1 con il parametro -Source sul PC che
        ospita Teca.
      </p>
      <button
        v-if="s.detached"
        @click="action('settings', { values: { detachedSource: false } })"
      >
        Riassocia questa sorgente al profilo ripristinato
      </button>
    </section>
    <section class="panel" v-if="report.created">
      <div class="row">
        <h2>Anteprima</h2>
        <small>{{ new Date(report.created).toLocaleString('it-IT') }}</small
        ><button
          class="primary push"
          :disabled="busy || !report.total || s.detached"
          @click="launch('import')"
        >
          Importa tutto <ArrowRight />
        </button>
      </div>
      <p>
        {{ report.total }} immagini · {{ size(report.bytes) }} di originali ·
        circa {{ size(report.bytes + report.total * 400000) }} con anteprime ·
        {{ report.folders.length }} cartelle
      </p>
      <div class="stats">
        <span v-for="(n, k) in report.types" :key="k"
          >{{ kinds[k] }} · {{ n }}</span
        >
      </div>
      <p>
        {{ report.missing }} senza numero · {{ report.matches }} con testata e
        numero ricorrenti · {{ report.skipped }} altri file o collegamenti ·
        {{ report.errors.length }} percorsi non accessibili
      </p>
      <div class="notice">
        Ogni percorso nuovo entrerà come elemento separato da verificare. I file
        già acquisiti e invariati verranno saltati.
      </div>
      <details>
        <summary>Cartelle e regole</summary>
        <div v-for="f in report.folders" :key="f.path" class="block">
          <b>{{ f.path }}</b> · {{ f.count }} immagini · {{ size(f.size) }} ·
          {{ f.unresolved }} da classificare
          <small v-for="x in f.examples" :key="x.path" class="wrap"
            >{{ x.path }} → {{ kinds[x.kind] }} {{ x.series }} {{ x.number }} ·
            {{ x.role }}</small
          >
        </div>
        <div class="formgrid">
          <label
            >Prefisso<select
              v-model="folder"
              @change="
                kind = s.rules[folder]?.kind || '';
                series = s.rules[folder]?.series || ''
              "
            >
              <option v-for="f in report.folders" :key="f.path">
                {{ f.path }}
              </option>
            </select></label
          ><label
            >Tipo<select v-model="kind">
              <option value="">Automatico</option>
              <option v-for="(n, k) in kinds" :value="k" :key="k">
                {{ n }}
              </option>
            </select></label
          ><label>Collana<input v-model="series" /></label>
        </div>
        <button @click="rule" :disabled="!folder || busy">
          Salva regola e ricalcola
        </button>
        <p>
          Le regole si applicano ai nuovi inserimenti. Per aggiornare elementi
          esistenti, filtra la cartella e usa Correggi.
        </p>
      </details>
      <Rules />
      <details>
        <summary>Controlla le proposte</summary>
        <div v-for="p in report.items" :key="p.path" class="block wrap">
          <b>{{ p.path }}</b>
          <p>
            {{ kinds[p.kind] }} · {{ p.series }} {{ p.number }} · {{ p.role }}
            {{ p.reference }}
          </p>
          <small>{{ p.warnings.join(' · ') }}</small>
        </div>
        <div class="row">
          <button :disabled="offset === 0" @click="offset -= 50">
            Precedenti</button
          ><button
            :disabled="offset + 50 >= report.total"
            @click="offset += 50"
          >
            Successive
          </button>
        </div>
      </details>
    </section>
    <h2 class="subhead">Lotti</h2>
    <section v-for="b in batches" :key="b.id" class="panel">
      <div class="row">
        <h3>{{ new Date(b.created).toLocaleString('it-IT') }}</h3>
        <router-link
          class="button push"
          :to="{ path: '/esplora', query: { batch: b.id } }"
          >Apri lotto</router-link
        >
      </div>
      <p>
        {{ b.completed }} di {{ b.total }} · {{ b.new }} nuovi ·
        {{ b.version }} nuove versioni · {{ b.unchanged }} invariati ·
        {{ b.failed.length }} errori
      </p>
      <p>
        {{ b.placeholders }} segnaposto · {{ b.repeated }} contenuti ripetuti ·
        {{ b.matches }} possibili abbinamenti · {{ b.skipped }} esclusi ·
        {{ b.errors.length }} non esplorabili
      </p>
      <p v-for="e in b.failed" :key="e.path">{{ e.path }} · {{ e.error }}</p>
      <div class="row">
        <button
          v-if="b.failed.length"
          @click="launch('import', { batch: b.id, retry: true })"
        >
          Riprova errori</button
        ><button
          v-if="b.completed < b.total"
          @click="launch('import', { batch: b.id })"
        >
          Riprendi lotto</button
        ><button @click="undo(b.id)" :disabled="busy">
          Annulla aggiunte non modificate
        </button>
      </div>
    </section>
  </template>
  <template v-else>
    <LanSettings v-if="s.access === 'local'" />
    <div class="panels">
      <section class="panel">
        <div class="row">
          <HardDrive />
          <h2>Archivio locale</h2>
        </div>
        <p>{{ store.path }}</p>
        <p>
          {{ size(store.used) }} di dati da preservare ·
          {{ size(store.free) }} disponibili
        </p>
        <p v-if="totalUsed">
          {{ size(totalUsed) }} totali con anteprime e dati locali
        </p>
        <p>
          {{ s.stats.occurrences }} occorrenze · {{ s.stats.blobs }} originali
          distinti
        </p>
        <label
          >Profilo attivo<select
            :value="s.profile"
            @change="switchTo(($event.target as HTMLSelectElement).value)"
            :disabled="busy"
          >
            <option v-for="p in store.profiles" :key="p">{{ p }}</option>
          </select></label
        >
        <div class="row tools">
          <button @click="launch('check')" :disabled="busy">
            Verifica integrità</button
          ><button @click="launch('regen')" :disabled="busy">
            <RefreshCw />Rigenera anteprime
          </button>
        </div>
      </section>
      <section class="panel">
        <div class="row">
          <ShieldCheck />
          <h2>Backup completo</h2>
        </div>
        <p>{{ store.dest }} · {{ size(store.freeBack) }} liberi</p>
        <p>
          Dimensione prevista circa {{ size(store.used) }}. Un backup sullo
          stesso disco è esposto alla perdita del disco. Per un disco esterno
          usa Setup.ps1 -Backups sul PC.
        </p>
        <button class="primary" :disabled="busy" @click="launch('backup')">
          Crea backup completo
        </button>
        <p v-if="store.verified">
          Ultima verifica ·
          {{ new Date(store.verified.verified).toLocaleString('it-IT')
          }}<br />{{ store.verified.file }}
        </p>
        <p v-else>Nessun backup verificato</p>
      </section>
      <section class="panel">
        <div class="row">
          <Database />
          <h2>Ripristino</h2>
        </div>
        <p>
          Colloca il file ZIP nella cartella dei backup. Il profilo attivo
          resterà intatto.
        </p>
        <label
          >Archivio<select v-model="archive">
            <option v-if="!archive" value="">Nessun backup trovato</option>
            <option v-for="a in store.archives" :key="a">{{ a }}</option>
          </select></label
        >
        <div class="row tools">
          <button
            @click="launch('verify', { file: archive })"
            :disabled="!archive || busy"
          >
            Verifica backup</button
          ><button
            @click="launch('restore', { file: archive })"
            :disabled="!archive || busy"
          >
            Ripristina come nuovo archivio
          </button>
        </div>
      </section>
      <section class="panel">
        <div class="row">
          <FileDown />
          <h2>Esportazione</h2>
        </div>
        <p>
          Per il ripristino integrale usa il backup completo. Gli export
          finiscono nella stessa cartella.
        </p>
        <select aria-label="Formato" v-model="format">
          <option value="both">JSON e CSV per Excel</option>
          <option value="json">JSON</option>
          <option value="csv">CSV</option>
        </select>
        <div class="checks">
          <label
            ><input type="checkbox" v-model="filtered" />Solo ultimi risultati
            filtrati</label
          ><label
            ><input type="checkbox" v-model="images" />Includi immagini</label
          >
        </div>
        <button
          :disabled="busy"
          @click="
            launch('export', {
              fmt: format,
              images,
              filters: filtered ? s.filters : null,
            })
          "
        >
          Esporta dati
        </button>
      </section>
    </div>
    <section class="panel"><Rules aliases /></section>
    <section class="panel">
      <div class="row">
        <Settings />
        <h2>Scale delle condizioni</h2>
      </div>
      <p>Separa le voci con una virgola. Se una tipologia ha solo “Da valutare” o una scala vuota, Teca propone la scala degli albi.</p>
      <div class="formgrid">
        <label v-for="(_, k) in conditions" :key="k"
          >{{ kinds[k] }}<input v-model="conditions[k]"
        /></label>
      </div>
      <button @click="setConditions">Salva scale</button>
    </section>
  </template>
</template>
