<script setup lang="ts">
import { ref } from 'vue'
import {
  state as s,
  api,
  action,
  perform,
  notify,
  fields,
  kinds,
  type Obj,
} from './lib'
const props = defineProps<{ aliases?: boolean }>()
const rows = ref<Obj>(),
  from = ref(''),
  to = ref('')
const name = props.aliases ? 'alias' : 'rules'
async function preview() {
  await perform(async () => {
    rows.value = await api('action', {
      action: name + 'Preview',
      source: from.value,
      destination: to.value,
    })
  })
}
async function apply() {
  if (!confirm('Applicare le modifiche a ' + rows.value?.count + ' elementi?'))
    return
  await perform(async () => {
    const r = await action(name + 'Apply', {
      source: from.value,
      destination: to.value,
      count: rows.value?.count,
    })
    rows.value = undefined
    from.value = to.value = ''
    notify(r.count + ' elementi aggiornati')
  })
}
</script>
<template>
  <details>
    <summary>
      {{ aliases ? 'Unisci nomi di collana' : 'Applica regole ai provvisori' }}
    </summary>
    <template v-if="aliases">
      <p>
        Uniforma il nome di una collana, mantenendo distinte le schede e le
        copie. Teca ricorderà l’alias nelle prossime analisi.
      </p>
      <div class="formgrid">
        <label
          >Nome attuale<select v-model="from" @change="rows = undefined">
            <option v-for="v in s.facets.series" :key="v">{{ v }}</option>
          </select></label
        ><label
          >Nome definitivo<input
            v-model="to"
            list="seriesNames"
            @input="rows = undefined"
          /><datalist id="seriesNames">
            <option v-for="v in s.facets.series" :key="v">{{ v }}</option>
          </datalist></label
        >
      </div>
      <p v-for="(v, k) in s.aliases" :key="k">{{ k }} → {{ v }}</p></template
    >
    <p v-else>
      Controlla i valori che cambieranno con le regole attuali. Sono escluse le
      schede condivise, confermate o già modificate.
    </p>
    <button @click="preview">Anteprima modifiche</button>
    <template v-if="rows"
      ><p>{{ rows.count }} elementi coinvolti</p>
      <div style="max-height: 300px; overflow: auto">
        <div v-for="(x, i) in rows.changes" :key="i" class="block">
          {{ x.title
          }}<small v-for="(v, k) in x.values" :key="k"
            >{{ fields[k] }} →
            {{ String(k) === 'kind' ? kinds[v] : v || 'Vuoto' }}</small
          >
        </div>
      </div>
      <button class="primary" :disabled="!rows.count" @click="apply">
        Conferma modifiche
      </button></template
    >
  </details>
</template>
