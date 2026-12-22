<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import {
  X,
  ZoomIn,
  ZoomOut,
  ChevronLeft,
  ChevronRight,
  RotateCw,
  Maximize,
} from 'lucide-vue-next'
import { state as s, media } from './lib'
const v = s.viewer,
  scale = ref(1),
  dx = ref(0),
  dy = ref(0),
  rotation = ref(0),
  img = ref<HTMLImageElement>()
const p = computed(() => v.photos[v.index])
let last: number[] = []
function reset() {
  scale.value = 1
  dx.value = dy.value = rotation.value = 0
}
function change(n: number) {
  v.index = (v.index + n + v.photos.length) % v.photos.length
  reset()
}
function magnify(mult: number, x = 0, y = 0) {
  const prev = scale.value
  scale.value = Math.max(0.2, Math.min(20, prev * mult))
  dx.value = x - ((x - dx.value) * scale.value) / prev
  dy.value = y - ((y - dy.value) * scale.value) / prev
}
function pan(e: PointerEvent) {
  if (last.length) {
    dx.value += e.clientX - last[0]
    dy.value += e.clientY - last[1]
    last = [e.clientX, e.clientY]
  }
}
function key(e: KeyboardEvent) {
  if (e.key === 'Escape') return
  if (e.key === 'ArrowRight') change(1)
  if (e.key === 'ArrowLeft') change(-1)
}
onMounted(() => window.addEventListener('keydown', key))
onUnmounted(() => window.removeEventListener('keydown', key))
const win = window
</script>
<template>
  <div
    class="viewer"
    @wheel.prevent="
      magnify(
        $event.deltaY < 0 ? 1.18 : 1 / 1.18,
        $event.clientX - win.innerWidth / 2,
        $event.clientY - win.innerHeight / 2,
      )
    "
    @pointerdown="last = [$event.clientX, $event.clientY]"
    @pointermove="pan"
    @pointercancel="last = []"
    @pointerup="last = []"
    @pointerleave="last = []"
  >
    <img
      v-if="p.status === 'ok'"
      ref="img"
      draggable="false"
      :src="media(p.id, 'full')"
      :style="{
        transform:
          'translate(' +
          dx +
          'px,' +
          dy +
          'px) rotate(' +
          rotation +
          'deg) scale(' +
          scale +
          ')',
      }"
      :alt="p.name"
    /><span v-else>Anteprima non disponibile</span>
    <div class="viewerbar row" @pointerdown.stop>
      <button @click="change(-1)" aria-label="Indietro"><ChevronLeft /></button
      >{{ v.index + 1 }} / {{ v.photos.length
      }}<button @click="change(1)" aria-label="Avanti"><ChevronRight /></button
      ><button @click="magnify(0.8)" aria-label="Riduci"><ZoomOut /></button
      ><button @click="magnify(1.25)" aria-label="Ingrandisci">
        <ZoomIn /></button
      ><button @click="reset" aria-label="Adatta"><Maximize /></button
      ><button
        @click="
          reset();
          if (img) scale = img.naturalWidth / img.clientWidth
        "
      >
        1:1</button
      ><button @click="rotation += 90" aria-label="Ruota"><RotateCw /></button
      ><button aria-label="Chiudi" @click="s.viewer = null"><X /></button>
    </div>
  </div>
</template>
