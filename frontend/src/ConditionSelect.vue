<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { action, conditionOptions, notify, state, ungraded, type Obj } from './lib'

const props = defineProps<{
  kind: string
  modelValue?: string | null
  record?: Obj
  label?: string
}>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const saved = computed(() => props.modelValue === ungraded ? '' : props.modelValue || '')
const choices = computed(() => conditionOptions(state.conditions, props.kind, saved.value))
const pending = ref<string | null>(null)
const saving = ref(false)
watch(() => props.record, () => { pending.value = null })

async function change(event: Event) {
  const select = event.target as HTMLSelectElement
  const value = select.value
  const item = props.record
  if (!item) {
    emit('update:modelValue', value)
    return
  }
  if (value === saved.value || saving.value) return
  pending.value = value
  saving.value = true
  try {
    await action('save', {
      id: item.id, rev: item.rev, cardRev: item.cardRev, data: { condition: value },
    })
    notify('Condizioni salvate · ' + (value || ungraded))
  } catch (e: any) {
    pending.value = null
    select.value = saved.value
    notify(e.message)
    state.epoch++
  } finally {
    saving.value = false
  }
}
</script>
<template>
  <select
    :aria-label="label || 'Condizioni'"
    :value="pending ?? saved"
    :disabled="saving || (!!record && (state.job.status === 'running' || state.busy))"
    :aria-busy="saving"
    @click.stop
    @keydown.enter.stop
    @change="change"
  >
    <option value="">{{ ungraded }}</option>
    <option v-for="grade in choices" :key="grade" :value="grade">{{ grade }}</option>
  </select>
</template>
