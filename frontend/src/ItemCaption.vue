<script setup lang="ts">
import { computed } from 'vue'
import type { Item } from './lib'

const props = defineProps<{ item: Item }>()
const heading = computed(() => {
  const { series, title, number } = props.item
  return series || (number && title === number ? 'Senza collana' : title)
})
const subtitle = computed(() => {
  const { series, title, number } = props.item
  return series && title !== series && title !== series + ' ' + number ? title : ''
})
</script>

<template>
  <div class="caption">
    <h3 :title="heading">{{ heading }}</h3>
    <b v-if="item.number" class="issue-number">N. {{ item.number }}</b>
    <small v-if="subtitle" :title="subtitle">{{ subtitle }}</small>
    <slot />
  </div>
</template>
