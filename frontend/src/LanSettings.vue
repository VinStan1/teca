<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Wifi, Download, Copy, ShieldCheck } from 'lucide-vue-next'
import { api, notify } from './lib'

type Mode = 'off' | 'read' | 'write'
type Status = { mode: Mode; available: boolean; configured: boolean; url: string; error: string }
const status = ref<Status>()
const busy = ref(false)
const error = ref('')
const password = ref('')
const change = ref(false)
const enabled = computed(() => status.value && status.value.mode !== 'off')
const mode = ref<Mode>('read')
const showPassword = computed(() => !status.value?.configured || change.value)

async function load() {
  try {
    status.value = await api<Status>('lan')
    if (status.value.mode === 'write') mode.value = 'write'
  } catch (e: any) { error.value = e.message }
}
onMounted(load)

async function save(next: Mode) {
  if (busy.value) return
  error.value = ''
  busy.value = true
  try {
    status.value = await api<Status>('lan', {
      mode: next,
      ...(next !== 'off' && showPassword.value ? { password: password.value } : {}),
    })
    change.value = false
    password.value = ''
    mode.value = next === 'write' ? 'write' : 'read'
    notify(next === 'off' ? 'Accesso LAN disattivato' : 'Accesso LAN aggiornato')
  } catch (e: any) { error.value = e.message }
  finally { busy.value = false }
}
async function copyUrl() {
  try {
    await navigator.clipboard.writeText(status.value!.url)
    notify('Indirizzo copiato')
  } catch { notify('Seleziona l’indirizzo e copialo manualmente.') }
}
</script>

<template>
  <section class="panel lan" id="rete">
    <div class="row">
      <Wifi /><h2>Accesso LAN</h2>
      <span class="badge" v-if="status" :class="{ on: enabled }">
        {{ !enabled ? 'Disattivato' : status.mode === 'read' ? 'Attivo · Sola lettura' : 'Attivo · Modifica completa' }}
      </span>
      <button v-if="enabled" class="push" :disabled="busy" @click="save('off')">Disattiva LAN</button>
    </div>
    <p v-if="error || status?.error" role="alert" class="rust">{{ error || status?.error }}</p>
    <p v-if="status && !status.available">Configura l’IP della rete privata sul PC e riavvia Teca per abilitare l’accesso.</p>
    <div v-else-if="status" class="lan-body">
      <form @submit.prevent="save(mode)">
        <fieldset :disabled="busy">
          <legend class="eyebrow">Permessi sulla rete di casa</legend>
          <label class="inline"><input type="radio" v-model="mode" value="read" />Sola lettura</label>
          <small>Consente di consultare schede, foto, note, prezzi e Analytics.</small>
          <label class="inline"><input type="radio" v-model="mode" value="write" />Modifica completa</label>
          <small>Consente anche di aggiungere, modificare e cestinare gli oggetti. Backup e impostazioni restano su questo PC.</small>
        </fieldset>
        <div v-if="status.configured" class="row security">
          <ShieldCheck />Password impostata
          <button type="button" class="plain" @click="change = !change; password = ''">{{ change ? 'Annulla' : 'Cambia password' }}</button>
        </div>
        <label v-if="showPassword">Password LAN
          <input type="password" autocomplete="new-password" minlength="8" maxlength="128"
            required v-model="password" placeholder="Almeno 8 caratteri" />
        </label>
        <div v-if="!enabled || change || status.mode !== mode" class="row actions">
          <button class="primary" :disabled="busy">{{ enabled ? 'Applica modifiche' : 'Attiva LAN' }}</button>
          <small v-if="enabled">I dispositivi dovranno accedere di nuovo.</small>
        </div>
      </form>
      <div v-if="enabled" class="connect">
        <img :src="'/api/v1/lan/qr'" alt="QR code per aprire Teca in rete" width="158" height="158" />
        <div>
          <h3>Apri sul telefono</h3>
          <small>Collegati allo stesso Wi-Fi e inquadra il QR. Inserisci la password sul dispositivo.</small>
          <div class="row address">
            <code>{{ status.url }}</code>
            <button type="button" aria-label="Copia indirizzo LAN" @click="copyUrl"><Copy /></button>
          </div>
        </div>
        <details>
          <summary>Primo accesso e certificato HTTPS</summary>
          <small>Apri il QR nel browser del telefono. Se vedi la pagina di accesso e la connessione è attendibile, inserisci la password. Se il browser segnala un certificato non attendibile, fermati e verifica la connessione. Il certificato pubblico è disponibile qui per chi desidera configurarlo sui propri dispositivi.</small>
          <a class="button" href="/api/v1/lan/root.crt" download><Download />Scarica certificato pubblico</a>
        </details>
      </div>
    </div>
  </section>
</template>

<style scoped>
.lan { margin: 20px 0; }
.badge { padding: 5px 10px; font-size: 13px; font-weight: 600; background: var(--paper); border-radius: 20px; }
.badge.on { color: var(--pine); background: var(--tint); }
.lan-body { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(345px,100%),1fr)); gap: 20px; margin-top: 16px; }
fieldset { padding: 0; border: 0; margin: 0; min-width: 0; }
fieldset label { margin-top: 12px; }
fieldset small { margin: 3px 0 0 28px; }
.security { gap: 6px; margin-top: 12px; font-size: 14px; color: var(--pine); }
.actions { margin-top: 12px; }
.connect { background: var(--paper); border-radius: 10px; padding: 16px; display:flex; flex-wrap:wrap; align-items:center; gap: 12px; }
.connect img { max-width: 100%; height: auto; margin: auto; image-rendering: pixelated; }
.connect > div { flex: 1 1 190px; min-width: 0; }
.address { margin-top: 8px; gap: 6px; }
code { font-size: 13px; overflow-wrap: anywhere; }
details { width: 100%; margin-top: 0; padding-top: 8px; }
summary { font-size: 14px; padding-bottom: 4px; }
details a { margin-top: 12px; }
</style>
