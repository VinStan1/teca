import { reactive, ref } from 'vue'
export type Obj = Record<string, any>
export interface Photo extends Obj {
  id: number
  name: string
  status: string
  role: string
  hash: string
  detached: number
  cover: number
}
export interface Item extends Obj {
  id: number
  card: number
  title: string
  kind: string
  state: string
  code: string
}
export interface Page {
  items: Item[]
  total: number
}
export const kinds: Obj = {
  book: 'Albo',
  art: 'Tavola originale',
  coin: 'Numismatica',
  unknown: 'Da classificare',
}
export const roles = [
  'fronte',
  'retro',
  'dorso',
  'interno',
  'dettaglio',
  'difetto',
  'tavola intera',
  'firma',
  'altro',
  'dritto',
  'rovescio',
  'bordo',
]
export const fields: Obj = {
  title: 'Titolo o denominazione',
  series: 'Collana',
  number: 'Numero',
  authors: 'Autori e ruoli',
  cycle: 'Serie o ciclo',
  publisher: 'Editore',
  genre: 'Genere',
  gcdSeries: 'Collana GCD',
  wikidataSeries: 'Voce Wikidata',
  episode: 'Episodio',
  date: 'Data di pubblicazione',
  edition: 'Edizione o ristampa',
  variant: 'Variante',
  format: 'Formato',
  language: 'Lingua',
  isbn: 'Codice editoriale',
  description: 'Descrizione',
  notes: 'Note di catalogo',
  tags: 'Tag',
  subject: 'Soggetto',
  technique: 'Tecnica',
  medium: 'Supporto',
  page: 'Tavola o pagina',
  story: 'Storia',
  signed: 'Firma',
  made: 'Realizzazione',
  provenance: 'Provenienza',
  work: 'Tipo di opera',
  referenceText: 'Riferimento proposto',
  width: 'Larghezza',
  height: 'Altezza',
  thickness: 'Spessore',
  diameter: 'Diametro',
  weight: 'Peso',
  unit: 'Unità di misura',
  weightUnit: 'Unità di peso',
  label: 'Etichetta copia',
  condition: 'Condizioni',
  defects: 'Difetti',
  restoration: 'Restauri',
  certificate: 'Certificazione',
  origin: 'Provenienza copia',
  location: 'Collocazione',
  privateNotes: 'Note private',
  ownership: 'Stato di possesso',
  paid: 'Prezzo pagato',
  acquired: 'Data di acquisto',
  favorite: 'Preferito',
  owned: 'In collezione',
  low: 'Stima minima',
  high: 'Stima massima',
  currency: 'Valuta',
  stamp: 'Data della stima',
  note: 'Fonte o nota',
  role: 'Ruolo',
  kind: 'Tipo',
}
export const registry: Obj = {
  book: 'series number title authors date publisher genre cycle episode edition variant format language isbn width height thickness unit weight weightUnit',
  art: 'title authors subject work story page technique medium width height unit made date signed provenance referenceText',
  coin: 'title date diameter thickness unit weight weightUnit',
  unknown: 'title authors date width height unit weight weightUnit',
}
export const physical =
  'label condition location ownership defects restoration certificate origin privateNotes'
export const ungraded = 'Da valutare'
export function conditionOptions(scales: Record<string, string[]>, kind: string, current?: string | null) {
  const grades = (items: string[] = []) => items.map(v => v.trim()).filter(v => v && v !== ungraded)
  let choices = grades(scales[kind])
  if (!choices.length) choices = grades(scales.book)
  if (!choices.length) choices = ['Scarso', 'Discreto', 'Buono', 'Ottimo', 'Edicola']
  if (current && current !== ungraded) choices.push(current)
  return [...new Set(choices)]
}
export const costs = 'low high currency stamp note paid acquired'
export const shared = 'tags description notes'
export const state = reactive<Obj>({
  profile: '',
  access: '',
  stats: {},
  facets: {},
  job: {},
  selected: [],
  page: [],
  hidden: false,
  conditions: {},
  alert: '',
  modal: '',
  busy: false,
  epoch: 0,
  back: '/',
  filters: {},
})
export const dirty = ref(false)
const localTimestamp = new Intl.DateTimeFormat('it-IT', {
  day: '2-digit',
  month: 'long',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  timeZone: 'Europe/Rome',
})
export function updateText(iso?: string) {
  if (!iso) return 'Data non disponibile'
  return localTimestamp.format(new Date(iso))
}
export const dateText = (s: string) => {
  if (!s) return '—'
  if (s.length === 4) return s
  const parts = s.slice(0, 10).split('-').map(Number)
  return new Date(parts[0], parts[1] - 1, parts[2] || 1).toLocaleDateString(
    'it-IT',
    {
      year: 'numeric',
      month: 'long',
      day: s.length > 7 ? 'numeric' : undefined,
    },
  )
}
export function money(v: number | null, currency = 'EUR') {
  return v == null
    ? '—'
    : (v / 100).toLocaleString('it-IT', {
        style: 'currency',
        currency,
        minimumFractionDigits: v % 100 ? 2 : 0,
      })
}
export function range(o: Obj) {
  return o.low == null && o.high == null
    ? 'Nessuna stima disponibile'
    : o.low === o.high
      ? money(o.low, o.currency)
      : money(o.low, o.currency) + ' – ' + money(o.high, o.currency)
}
export function size(v: number) {
  return (
    ((v || 0) / (v >= 1073741824 ? 1073741824 : 1048576)).toLocaleString(
      'it-IT',
      { maximumFractionDigits: 1 },
    ) + (v >= 1073741824 ? ' GiB' : ' MiB')
  )
}
export function params(q: Obj) {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(q)) if (v || v === 0) p.set(k, String(v))
  return p.toString()
}
export function media(id: number, n = 'small') {
  return '/api/v1/media/' + id + '/' + n + '?p=' + state.profile
}
let timeout = 0
export function notify(s: string) {
  state.alert = s
  clearTimeout(timeout)
  timeout = window.setTimeout(() => (state.alert = ''), 5300)
}
export async function api<T = Obj>(path: string, body?: Obj): Promise<T> {
  const upload = body instanceof FormData
  const r = await fetch('/api/v1/' + path, {
    method: body ? 'POST' : 'GET',
    headers: {
      'X-Teca': state.profile,
      ...(upload ? {} : { 'Content-Type': 'application/json' }),
    },
    body: body ? (upload ? body : JSON.stringify(body)) : undefined,
  })
  if (!r.ok) {
    if (r.status === 401 && location.protocol === 'https:') {
      dirty.value = false
      location.replace('/')
      throw Error('Accedi di nuovo a Teca.')
    }
    if (r.status === 403) throw Error('Operazione non consentita. Controlla l’accesso LAN sul PC.')
    const e = await r.json().catch(() => ({}))
    throw Error(e.detail || 'Operazione non riuscita. Riprova.')
  }
  return r.json()
}
export async function refresh() {
  Object.assign(state, await api('summary'))
  state.epoch++
}
export async function action(action: string, data: Obj = {}) {
  if (state.access === 'read') throw Error('Accesso in sola lettura')
  const r = await api('action', { action, ...data })
  await refresh()
  return r
}
export async function perform(f: () => Promise<any>) {
  if (state.busy) return
  state.busy = true
  try {
    await f()
  } catch (e: any) {
    notify(e.message)
  } finally {
    state.busy = false
  }
}
export interface PriceReference {
  cents: number
  source: string
  checked: string
  url: string
}
export function edit(mode = 'new', item: Obj = {}, price?: PriceReference) {
  if (state.access === 'read') return
  state.editor = { mode, item, price }
  state.modal = 'edit'
}
export function close() {
  if (!dirty.value || confirm('Uscire senza salvare le modifiche?')) {
    dirty.value = false
    state.modal = ''
  }
}
export function zoom(photos: Photo[], index = 0) {
  state.viewer = { photos, index }
}
export const labels: Obj = {
  analyze: 'Analisi della cartella',
  import: 'Importazione',
  backup: 'Backup e verifica',
  restore: 'Ripristino',
  verify: 'Verifica backup',
  check: 'Verifica integrità',
  regen: 'Rigenerazione anteprime',
  export: 'Esportazione',
}
export async function launch(action: string, data: Obj = {}) {
  await perform(async () => {
    state.job = await api('jobs', { action, ...data })
    state.track = true
  })
}
