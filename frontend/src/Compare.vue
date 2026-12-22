<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, ArrowRight, X, Star } from 'lucide-vue-next'
import {
  state as s,
  action,
  api,
  fields,
  conditionOptions,
  ungraded,
  kinds,
  roles,
  zoom,
  notify,
  perform,
  physical,
  costs,
  range,
  type Obj,
  type Photo,
} from './lib'
const mode = s.comparison,
  router = useRouter()
const items = ref<Obj[]>([]),
  lead = ref(0),
  pics = ref<Photo[]>([]),
  cover = ref(0),
  values = ref<Obj>({}),
  field = ref('series')
const customCondition = ref(false)
const grades = computed(() => [...new Set(
  Object.keys(kinds).flatMap(kind => conditionOptions(s.conditions, kind))
)])
const token = crypto.randomUUID()
const leader = computed(() => items.value.find((x) => x.id === lead.value))
const conflicts = computed(() => {
  const all: Obj = {}
  for (const x of items.value)
    for (const [k, v] of Object.entries(x.data)) {
      if (
        v === '' ||
        v == null ||
        k === 'kind' ||
        (mode === 'copies' &&
          (physical + ' ' + costs + ' owned favorite').split(' ').includes(k))
      )
        continue
      if (!all[k]) all[k] = []
      if (!all[k].includes(v)) all[k].push(v)
    }
  return Object.keys(all)
    .filter((k) => all[k].length > 1)
    .map((k) => ({ key: k, options: all[k] }))
})
function reset() {
  if (!leader.value) lead.value = items.value[0]?.id
  values.value = {}
  pics.value = items.value.flatMap((x) =>
    x.photos.filter((p: Photo) => !p.detached),
  )
  cover.value =
    leader.value?.photos.find((p: Photo) => p.cover)?.id || pics.value[0]?.id
}
function move(i: number, by: number) {
  const a = pics.value
  a.splice(i + by, 0, a.splice(i, 1)[0])
}
onMounted(async () => {
  if (mode === 'edit') return
  for (let i = 0; i < s.selected.length; i += 12)
    items.value.push(
      ...(await Promise.all(
        s.selected.slice(i, i + 12).map((id: number) => api('items/' + id)),
      )),
    )
  reset()
})
async function apply() {
  if (
    mode === 'edit' &&
    !confirm('Applicare la correzione a ' + s.selected.length + ' elementi?')
  )
    return
  await perform(async () => {
    const ids =
      mode === 'edit'
        ? s.selected
        : [
            lead.value,
            ...items.value.filter((x) => x.id !== lead.value).map((x) => x.id),
          ]
    if (mode === 'edit' && values.value[field.value] === undefined)
      throw Error('Indica il nuovo valore.')
    const r = await action(mode, {
      ids,
      values: values.value,
      photos: pics.value,
      cover: cover.value,
      token,
      versions: Object.fromEntries(
        items.value.map((x) => [x.id, [x.rev, x.cardRev]]),
      ),
    })
    s.selected = []
    s.modal = ''
    notify('Operazione completata')
    if (r.id) router.push('/scheda/' + r.id)
  })
}
</script>
<template>
  <div class="eyebrow">Revisione</div>
  <template v-if="mode === 'edit'"
    ><h2>Correzione in blocco</h2>
    <p>
      Modifica di {{ s.selected.length }} elementi. Il nuovo valore sostituirà
      quello attuale per il solo campo selezionato.
    </p>
    <div class="formgrid">
      <label
        >Campo<select v-model="field" @change="values = {}; customCondition = false">
          <option
            v-for="f in [
              'series',
              'kind',
              'authors',
              'role',
              'tags',
              'location',
              'condition',
              'publisher',
              'cycle',
            ]"
            :key="f"
            :value="f"
          >
            {{ fields[f] }}
          </option>
        </select></label
      ><label
        >Nuovo valore<select v-if="field === 'kind'" v-model="values[field]">
          <option v-for="(n, k) in kinds" :key="k" :value="k">
            {{ n }}
          </option></select
        ><select v-else-if="field === 'role'" v-model="values[field]">
          <option v-for="v in roles" :key="v">{{ v }}</option></select
        ><select v-else-if="field === 'condition' && !customCondition"
          v-model="values[field]" aria-label="Nuove condizioni">
          <option disabled :value="undefined">Scegli condizioni</option>
          <option value="">{{ ungraded }}</option>
          <option v-for="grade in grades" :key="grade" :value="grade">{{ grade }}</option>
        </select><input v-else v-model="values[field]"
      /></label>
      <label v-if="field === 'condition'" class="inline">
        <input type="checkbox" v-model="customCondition" @change="values = {}" />
        Inserisci un valore personalizzato
      </label></div
  ></template>
  <template v-else>
    <h2>
      {{ mode === 'copies' ? 'Stesso albo, copie diverse' : 'Raggruppa' }}
    </h2>
    <p>
      {{
        mode === 'copies'
          ? 'Ogni esemplare mantiene foto, stato fisico e stime. Scegli la scheda editoriale comune.'
          : 'Scegli il principale. Le altre schede saranno conservate nello storico.'
      }}
    </p>
    <div class="comparison">
      <section v-for="(x, i) in items" :key="x.id" class="panel">
        <div class="row">
          <label class="inline"
            ><input
              type="radio"
              :value="x.id"
              v-model="lead"
              @change="reset"
            />Principale</label
          ><button
            class="plain push"
            @click="
              items.splice(i, 1);
              reset()
            "
            aria-label="Rimuovi"
          >
            <X />
          </button>
        </div>
        <h3>{{ x.title }}</h3>
        <small>{{ x.code }} · {{ kinds[x.kind] }}</small>
        <template v-if="!s.hidden">
          <small v-for="e in x.history.filter((entry: Obj) => entry.current)" :key="e.id">
            Stima · {{ range(e) }}
          </small>
        </template>
        <div class="tiny" v-for="(v, k) in x.data" :key="k">
          <template
            v-if="v && !['kind', 'owned', 'currency', 'low', 'high'].includes(String(k)) && !(s.hidden && String(k) === 'paid')"
            >{{ fields[k] }} · {{ v }}</template
          >
        </div>
        <template v-if="mode === 'copies'"
          ><img
            v-for="p in x.photos.filter((z: Photo) => !z.detached)"
            :key="p.id"
            :src="'/api/v1/media/' + p.id + '/small?p=' + s.profile"
            @click="zoom([p])"
            :alt="p.name"
        /></template>
      </section>
    </div>
    <div class="comparison" v-if="mode === 'group'">
      <div class="panel" v-for="(p, i) in pics" :key="p.id">
        <img
          v-if="p.status === 'ok'"
          @click="zoom(pics, i)"
          :src="'/api/v1/media/' + p.id + '/small?p=' + s.profile"
          :alt="p.name"
        /><small>{{ p.path }}</small
        ><b class="rust" v-if="pics.filter((x) => x.hash === p.hash).length > 1"
          >Foto identica</b
        >
        <select v-model="p.role" aria-label="Ruolo">
          <option v-for="v in roles" :key="v">{{ v }}</option>
        </select>
        <div class="row">
          <button :disabled="!i" @click="move(i, -1)" aria-label="Anticipa">
            <ArrowLeft /></button
          ><button
            @click="cover = p.id"
            aria-label="Copertina"
            :class="{ chosen: cover === p.id }"
          >
            <Star /></button
          ><button
            :disabled="i === pics.length - 1"
            @click="move(i, 1)"
            aria-label="Posticipa"
          >
            <ArrowRight />
          </button>
        </div>
      </div>
    </div>
    <template v-if="conflicts.length"
      ><h3>Risolvi i valori diversi</h3>
      <div class="formgrid">
        <label v-for="c in conflicts" :key="c.key"
          >{{ fields[c.key]
          }}<select v-model="values[c.key]">
            <option v-for="v in c.options" :value="v" :key="String(v)">
              {{ v }} {{ v === leader?.data[c.key] ? '(principale)' : '' }}
            </option>
          </select></label
        >
      </div></template
    >
  </template>
  <footer class="row">
    <b v-if="mode !== 'edit'"
      >{{ items.length }} elementi →
      {{ mode === 'copies' ? items.length + ' copie' : '1 oggetto' }} ·
      {{ pics.length }} foto conservate</b
    >
    <button
      class="primary push"
      :disabled="
        s.busy ||
        (mode === 'edit' && field === 'condition' && values[field] === undefined) ||
        (mode !== 'edit' &&
          (!lead ||
            items.length < 2 ||
            conflicts.some((x) => values[x.key] === undefined)))
      "
      @click="apply"
    >
      {{
        mode === 'edit'
          ? 'Applica correzione'
          : mode === 'copies'
            ? 'Conferma copie'
            : 'Conferma raggruppamento'
      }}
    </button>
  </footer>
</template>
