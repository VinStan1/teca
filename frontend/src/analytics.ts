export type PriceType = 'exact' | 'range' | 'partial' | 'missing'
export type Dimension = 'series' | 'kind' | 'publisher' | 'condition'
export type Scope = 'confirmed' | 'pending' | 'all'
export interface Observation {
  id: number
  code: string
  state: 'confirmed' | 'pending'
  kind: string
  title: string
  number: string
  series: string
  publisher: string
  condition: string
  estimate_kind: PriceType
  low: number | null
  high: number | null
  estimated: string | null
  paid: number | null
  paid_updated: string | null
  currency: string
}

export const hasValue = (x: Observation) => x.low !== null && x.high !== null
export const hasPrice = (x: Observation) => x.paid !== null || x.low !== null || x.high !== null
export const inCurrency = (x: Observation, currency: string) => !hasPrice(x) || x.currency === currency
export function lastUpdate(x: Observation) {
  return [x.estimated || '', x.paid_updated || ''].sort()[1] || ''
}
export function stale(x: Observation, cutoff: number) {
  return hasValue(x) && !!x.estimated && Date.parse(x.estimated) < cutoff
}

export function summarize(rows: Observation[]) {
  // Individual amounts are integer cents below 10^15. Use arbitrary precision
  // for totals, which may exceed the safe range of a JavaScript number.
  const s = {
    total: rows.length, valued: 0, paidCount: 0, paired: 0,
    low: 0n, high: 0n, paid: 0n,
    pairedLow: 0n, pairedHigh: 0n, pairedCost: 0n,
    types: { exact: 0, range: 0, partial: 0, missing: 0 },
    estimated: '', paidUpdated: '',
  }
  let currency = ''
  for (const x of rows) {
    if (hasPrice(x)) {
      if (currency && x.currency !== currency) throw Error('Seleziona una sola valuta')
      currency = x.currency
    }
    s.types[x.estimate_kind]++
    if (x.paid !== null) {
      s.paidCount++
      s.paid += BigInt(x.paid)
      if (x.paid_updated && x.paid_updated > s.paidUpdated) s.paidUpdated = x.paid_updated
    }
    if (x.low === null || x.high === null) continue
    s.valued++
    s.low += BigInt(x.low)
    s.high += BigInt(x.high)
    if (x.estimated && x.estimated > s.estimated) s.estimated = x.estimated
    if (x.paid !== null) {
      s.paired++
      s.pairedLow += BigInt(x.low)
      s.pairedHigh += BigInt(x.high)
      s.pairedCost += BigInt(x.paid)
    }
  }
  return s
}

export type Summary = ReturnType<typeof summarize>
export function scenario(s: Summary, percent: number) {
  const part = BigInt(percent)
  const interpolate = (lo: bigint, hi: bigint) => lo * 100n + (hi - lo) * part
  const rounded = (n: bigint, by: bigint) => (n + by / 2n) / by
  const weight = interpolate(s.low, s.high)
  const matched = interpolate(s.pairedLow, s.pairedHigh)
  return {
    value: s.valued ? rounded(weight, 100n) : null,
    average: s.valued ? rounded(weight, BigInt(s.valued) * 100n) : null,
    difference: s.paired ? rounded(matched, 100n) - s.pairedCost : null,
    matched: s.paired ? rounded(matched, 100n) : null,
  }
}

export function grouped(rows: Observation[], by: Dimension) {
  const groups = new Map<string, Observation[]>()
  for (const x of rows) {
    const key = x[by]
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key)!.push(x)
  }
  return [...groups].map(([key, items]) => ({ key, items, ...summarize(items) }))
}

const integers = new Intl.NumberFormat('it-IT', { useGrouping: true })
export function amount(n: bigint | null, currency: string, signed = false) {
  if (n === null) return '—'
  const sign = n < 0n ? '−' : n && signed ? '+' : ''
  const abs = n < 0n ? -n : n
  const fraction = abs % 100n
  return sign + integers.format(abs / 100n) +
    (fraction ? ',' + String(fraction).padStart(2, '0') : '') +
    '\u00a0' + (currency === 'EUR' ? '€' : currency)
}

export function interval(lo: bigint, hi: bigint, currency: string) {
  return lo === hi ? amount(lo, currency) : amount(lo, currency) + ' – ' + amount(hi, currency)
}

export function exportPrices(rows: Observation[], currency: string) {
  const cell = (s: string) => {
    const safe = /^[\s\uFEFF]*[=+@-]/.test(s) ? "'" + s : s
    return '"' + safe.replaceAll('"', '""') + '"'
  }
  const decimal = (n: number | null) => n === null ? '' :
    String(Math.trunc(n / 100)) + ',' + String(n % 100).padStart(2, '0')
  const header = 'Codice;Titolo;Collana;Numero;Stato;Valuta;Minimo;Massimo;Pagato;Ultima stima UTC;Ultimo prezzo pagato UTC'
  return '\uFEFF' + [header, ...rows.map(x => [
    cell(x.code), cell(x.title), cell(x.series), cell(x.number),
    x.state === 'confirmed' ? 'Confermato' : 'Da verificare',
    hasPrice(x) ? currency : '', decimal(x.low), decimal(x.high), decimal(x.paid),
    x.estimated || '', x.paid_updated || '',
  ].join(';'))].join('\r\n')
}
