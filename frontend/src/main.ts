import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import { dirty, notify, state } from './lib'
import './style.css'
const router = createRouter({
  history: createWebHistory(),
  routes: [{ path: '/:pathMatch(.*)*', component: App }],
  scrollBehavior(to, from, saved) {
    return new Promise((resolve) =>
      setTimeout(() => resolve(saved || { top: 0 }), 100),
    )
  },
})
router.beforeEach(() => {
  if (dirty.value && !confirm('Lasciare la pagina senza salvare?')) return false
  dirty.value = false
  state.modal = ''
  state.viewer = null
})
window.addEventListener('beforeunload', (event) => {
  if (dirty.value) event.preventDefault()
})
const app = createApp(App)
app.config.errorHandler = (e: any) => notify(e.message || 'Errore inatteso')
app.use(router).mount('#app')
