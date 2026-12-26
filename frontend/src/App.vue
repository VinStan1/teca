<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  BookOpen,
  LibraryBig,
  ChartNoAxesCombined,
  BookOpenCheck,
  Coins,
  Search,
  Plus,
  FolderInput,
  PanelsTopLeft,
  Trash2,
  Archive,
  Heart,
  BookCopy,
  CheckCheck,
  ChevronRight,
  Menu,
  X,
  Eye,
  EyeOff,
  ArrowRight,
  LoaderCircle,
  LogOut,
  Images,
  Check,
} from 'lucide-vue-next'
import {
  api,
  state as s,
  refresh,
  action,
  edit,
  notify,
  range,
  params,
  media,
  close,
  dirty,
  labels,
  launch,
  type Obj,
  type Page,
  type Item,
} from './lib'
import Browse from './Browse.vue'
import ItemCaption from './ItemCaption.vue'
import SeriesGrid from './SeriesGrid.vue'
import Analytics from './Analytics.vue'
import Cataloguing from './Cataloguing.vue'
import Detail from './Detail.vue'
import Editor from './Editor.vue'
import Compare from './Compare.vue'
import ArchiveView from './ArchiveView.vue'
import Viewer from './Viewer.vue'
const r = useRoute(),
  router = useRouter()
const path = computed(() => r.path),
  q = ref(''),
  search = ref<HTMLInputElement>(),
  nav = ref(false)
const navs = [
  ['/', 'Collezione', PanelsTopLeft],
  ['/fumetti', 'Fumetti', BookOpen],
  ['/monete', 'Numismatica', Coins],
  ['/esplora', 'Esplora', LibraryBig],
  ['/preferiti', 'Preferiti', Heart],
  ['/analytics', 'Analytics', ChartNoAxesCombined],
  ['/verifica', 'Da verificare', CheckCheck],
  ['/catalogazione', 'Cataloga collane', BookOpenCheck],
  ['/importa', 'Importazioni', FolderInput],
  ['/cestino', 'Cestino', Trash2],
  ['/archivio', 'Backup e impostazioni', Archive],
]
const home = ref<Obj>({ comics: [], coins: [], recent: [], favorites: [] })
const remote = computed(() => s.access === 'read' || s.access === 'write')
const blocked = (path: string) =>
  (remote.value && ['/archivio', '/importa'].includes(path)) ||
  (s.access === 'read' && path === '/catalogazione')
const menu = computed(() => navs.filter(([url]) => !blocked(String(url))))
async function logout() {
  if (dirty.value && !confirm('Uscire senza salvare le modifiche?')) return
  await fetch('/api/v1/logout', { method: 'POST' })
  dirty.value = false
  location.replace('/')
}
const bySeries = computed(() => r.query.view === 'series')
const series = ref<Obj[]>([])
const pageName = computed(() =>
  String(navs.find((x) => x[0] === path.value)?.[1] || 'Esplora'),
)
let timer = 0,
  polling = false
async function poll() {
  if (polling) return
  polling = true
  try {
    const prev = s.job.status
    const j = await api('jobs')
    s.job = j
    if (
      (prev === 'running' && j.status !== 'running') ||
      (s.track && j.status === 'done')
    ) {
      s.track = false
      await refresh()
      if (j.status === 'done') {
        notify(labels[j.action] + ' completata')
        if (j.action === 'import' && path.value === '/importa')
          router.push({
            path: '/esplora',
            query: { batch: j.result.id, sort: 'old' },
          })
      }
      if (j.status === 'error') notify(j.error)
    }
  } catch {
    notify('Connessione locale interrotta. Verifica che Teca sia avviata.')
  } finally {
    polling = false
  }
}
watch(
  () => [path.value, s.epoch, bySeries.value],
  async () => {
    if (path.value !== '/' || !s.profile) return
    if (bySeries.value) {
      series.value = await api<Obj[]>('series')
      return
    }
    const group = async (o: Obj) =>
      (await api<Page>('items?' + params({ sort: 'recent', limit: 6, ...o })))
        .items
    const [comics, coins, recent, favorites] = await Promise.all([
      group({ kind: 'comics' }),
      group({ kind: 'coin' }),
      group({}),
      group({ favorite: 1 }),
    ])
    home.value = { comics, coins, recent, favorites }
  },
)
watch(
  () => r.fullPath,
  () => {
    nav.value = false
    q.value = String(r.query.q || '')
  },
  { immediate: true },
)
function open(x: Item) {
  s.back = r.fullPath
  s.page = home.value.recent.map((o: Item) => o.id)
  router.push('/scheda/' + x.id)
}
function runSearch() {
  router.push({ path: '/esplora', query: { q: q.value } })
}
function key(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    if (s.viewer) s.viewer = null
    else if (s.modal) close()
    else nav.value = false
    return
  }
  if (
    (e.target as Element)?.matches('input,textarea,select') ||
    s.viewer ||
    s.modal
  )
    return
  if (e.key === '/') {
    e.preventDefault()
    search.value?.focus()
  }
}
onMounted(async () => {
  window.addEventListener('keydown', key)
  await refresh()
  if (remote.value) {
    timer = window.setInterval(async () => {
      try {
        const check = await fetch('/api/v1/health')
        if ([401, 403].includes(check.status)) {
          dirty.value = false
          location.replace('/')
        }
      } catch {
        notify('Rete non disponibile. Controlla il Wi-Fi e l’accesso LAN.')
      }
    }, 15000)
    return
  }
  await poll()
  timer = window.setInterval(() => {
    if (s.job.status === 'running' || s.track) poll()
  }, 850)
})
onUnmounted(() => {
  clearInterval(timer)
  window.removeEventListener('keydown', key)
})
</script>
<template>
  <header>
    <button class="plain mobile" aria-label="Menu" @click="nav = !nav">
      <Menu /></button
    ><router-link class="brand" to="/"
      ><img src="/mark.svg" alt="" />Teca</router-link
    >
    <form class="search" @submit.prevent="runSearch">
      <Search /><input
        ref="search"
        placeholder="Cerca nella collezione"
        v-model="q"
        aria-label="Cerca nella collezione"
      /><kbd>/</kbd>
    </form>
    <router-link v-if="s.access === 'local'" class="button import" to="/importa" aria-label="Importa"
      ><FolderInput /><span>Importa</span></router-link
    >
    <button v-if="remote" @click="logout" aria-label="Esci da Teca" title="Esci da Teca"><LogOut />Esci</button>
    <button v-if="s.access && s.access !== 'read'" class="primary" @click="edit()" aria-label="Aggiungi">
      <Plus /><span>Aggiungi</span>
    </button>
  </header>
  <div v-if="nav" class="shade mobile" @click="nav = false"></div>
  <aside :class="{ reveal: nav }">
    <template v-for="([url, name, icon], i) in menu" :key="String(url)">
      <small v-if="i === 0 || url === '/verifica'" class="eyebrow">{{
        i ? 'Gestione' : 'Biblioteca'
      }}</small>
      <router-link :to="String(url)" :class="{ active: path === url }"
        ><component :is="icon" />{{ name
        }}<b v-if="url === '/verifica' && s.stats.pending">{{
          s.stats.pending.toLocaleString('it-IT')
        }}</b></router-link
      >
    </template>
    <div class="sidefoot">
      <span class="dot"></span
      >{{ s.profile === 'personal' ? 'Archivio personale' : s.profile }}
    </div>
  </aside>
  <main v-if="s.profile">
    <small v-if="remote" class="eyebrow">LAN · {{ s.access === 'read' ? 'Sola lettura' : 'Modifica completa' }}</small>
    <div v-if="s.job.status === 'running'" class="notice row">
      <LoaderCircle class="spin" />{{ labels[s.job.action] }}
      <span
        >{{ s.job.done }} / {{ s.job.total || '…' }} · Archivio in sola
        lettura</span
      ><progress :value="s.job.done" :max="s.job.total || 1" /><button
        @click="launch('pause')"
      >
        Interrompi
      </button>
    </div>
    <div
      v-else-if="['paused', 'error'].includes(s.job.status)"
      class="notice row"
    >
      {{ s.job.error || 'Lavoro interrotto' }}
      <button @click="launch('resume')">Riprendi</button>
    </div>
    <p v-if="blocked(path)" class="notice">Pagina riservata al PC principale o a chi può modificare la raccolta. <router-link to="/">Torna alla collezione</router-link></p>
    <template v-else-if="path === '/'">
      <div class="row heading">
        <div>
          <div class="eyebrow">Archivio privato</div>
          <h1>La collezione</h1>
        </div>
        <button
          v-if="!remote"
          class="plain push"
          @click="action('settings', { values: { hidden: !s.hidden } })"
        >
          <component :is="s.hidden ? Eye : EyeOff" />{{
            s.hidden ? 'Mostra stime' : 'Nascondi stime'
          }}
        </button>
      </div>
      <div class="stats">
        <span
          ><strong>{{ s.stats.cards }}</strong> schede</span
        ><span
          ><strong>{{ s.stats.confirmed }}</strong> oggetti confermati</span
        ><span
          ><strong>{{ s.stats.art }}</strong>
          {{ s.stats.art === 1 ? 'tavola' : 'tavole' }}</span
        ><router-link to="/verifica"
          >{{ s.stats.pending }} da verificare</router-link
        ><template v-if="!s.hidden"
          ><span v-if="!s.stats.values?.length">Nessuna stima disponibile</span
          ><span v-for="v in s.stats.values" :key="v.currency"
            :title="'Stime precise: ' + v.exact_count + ' · Fasce: ' + v.range_count"
            >{{ range(v) }} · {{ v.valued }} su {{ s.stats.confirmed }}</span
          ></template
        >
      </div>
      <nav class="tabs home-views" aria-label="Vista della collezione">
        <router-link to="/" :class="{ current: !bySeries }">
          <PanelsTopLeft />Panoramica
        </router-link>
        <router-link to="/?view=series" :class="{ current: bySeries }">
          <BookCopy />Per collana
        </router-link>
      </nav>
      <SeriesGrid v-if="bySeries" :series="series" />
      <template v-else>
      <div class="sections">
        <router-link
          v-for="(id, i) in ['comics', 'coins']"
          :key="id"
          :to="i ? '/monete' : '/fumetti'"
          class="section"
          ><component :is="i ? Coins : BookOpen" />
          <div>
            <h2>{{ i ? 'Numismatica' : 'Fumetti' }}</h2>
            <span
              >{{
                i ? s.stats.coin : s.stats.total - s.stats.coin
              }}
              elementi</span
            >
          </div>
          <div class="stack">
            <template v-for="(item, k) in home[id].slice(0, 3)" :key="k"
              ><img
                v-if="item.photo && item.status === 'ok'"
                :src="media(item.photo)"
                alt=""
            /></template>
          </div>
          <ArrowRight class="arrow"
        /></router-link>
      </div>
      <router-link
        v-if="s.last"
        class="row resume"
        :to="{ path: '/fumetti', query: { series: s.last, kind: 'book' } }"
        >Riprendi {{ s.last }}<ChevronRight
      /></router-link>
      <template v-for="(key, i) in ['recent', 'favorites']" :key="key"
        ><template v-if="home[key].length"
          ><div class="row subhead">
            <h2>{{ i ? 'Preferiti' : 'Ultimi inserimenti' }}</h2>
            <router-link
              :to="i ? '/preferiti' : '/esplora?sort=recent'"
              class="push row"
              >Vedi tutti<ArrowRight
            /></router-link>
          </div>
          <div class="grid home">
            <article
              v-for="x in home[key]"
              :key="x.id"
              @click="open(x)"
              tabindex="0"
              @keydown.enter="open(x)"
            >
              <div class="frame">
                <img
                  v-if="x.photo && x.status === 'ok'"
                  :src="media(x.photo)"
                  :alt="x.title"
                  loading="lazy"
                /><Images v-else />
              </div>
              <ItemCaption :item="x">
                <small>{{
                  x.state === 'pending' ? 'Da verificare' : x.code
                }}</small>
              </ItemCaption>
            </article>
          </div></template
        ></template
      >
      <div v-if="!s.stats.total" class="empty">
        <BookOpen />
        <h2>Inizia la tua collezione</h2>
        <p v-if="!remote">Analizza una cartella di scansioni o aggiungi il primo pezzo.</p>
        <router-link v-if="!remote" class="button primary" to="/importa"
          >Importa scansioni</router-link
        >
      </div>
      </template>
    </template>
    <Cataloguing v-else-if="path === '/catalogazione'" />
    <Analytics v-else-if="path === '/analytics'" />
    <ArchiveView
      v-else-if="['/archivio', '/importa'].includes(path)"
      :key="path"
      :imports="path === '/importa'"
    />
    <Detail
      v-else-if="path.startsWith('/scheda/')"
      :id="Number(path.split('/').pop())"
      :key="path"
    />
    <Browse v-else :name="pageName" :key="path" />
  </main>
  <div class="shade" v-if="s.modal" @click.self="close">
    <section class="dialog" role="dialog" aria-modal="true">
      <button @click="close" class="plain exit" aria-label="Chiudi">
        <X /></button
      ><Editor v-if="s.modal === 'edit'" /><Compare v-else />
    </section>
  </div>
  <Viewer v-if="s.viewer" />
  <div class="toast" role="status" v-if="s.alert" @click="s.alert = ''">
    {{ s.alert }}<X />
  </div>
</template>
