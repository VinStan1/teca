import { expect, test } from 'vitest'
import {
  summarize, scenario, grouped, amount, stale, inCurrency, exportPrices,
  type Observation,
} from './analytics'

const base: Observation = {
  id: 1, code: 'A', title: 'Esempio', series: 'Serie', number: '1',
  kind: 'book', publisher: '', condition: '', state: 'confirmed',
  estimate_kind: 'missing', estimated: null, paid_updated: null,
  currency: 'EUR', low: null, high: null, paid: null,
}
const exact: Observation = { ...base, low: 3050, high: 3050, estimate_kind: 'exact', paid: 750 }
const band: Observation = { ...base, low: 1500, high: 2500, estimate_kind: 'range', id: 2 }

test('precise e fasce, costo mancante e costo senza stima', () => {
  const s = summarize([exact, band, { ...base, paid: 200 }, { ...base, high: 100, estimate_kind: 'partial' }])
  expect(s.types).toEqual({exact: 1, range: 1, partial: 1, missing: 1})
  expect([s.low, s.high, s.paid, s.paired]).toEqual([4550n, 5550n, 950n, 1])
  expect(scenario(s, 0).value).toBe(4550n)
  expect(scenario(s, 100).value).toBe(5550n)
  expect(scenario(s, 50)).toEqual({value: 5050n, average: 2525n, difference: 2300n, matched: 3050n})
})
test('un prezzo noto pari a zero conta, una stima assente resta sconosciuta', () => {
  const s = summarize([{ ...band, paid: 0 }, { ...exact, low: 0, high: 0, paid: 2000 }])
  expect(scenario(s, 25).difference).toBe(-250n)
  expect(scenario(summarize([base]), 50).value).toBeNull()
  expect(scenario(summarize([band]), 50).difference).toBeNull()
  expect(amount(0n, 'EUR')).toBe('0\u00a0€')
})
test('valute separate e filtro per anzianità del prezzo', () => {
  const usd = { ...exact, currency: 'USD', estimated: '2021-05-01T10:00:00Z' }
  expect(inCurrency(usd, 'EUR')).toBe(false)
  expect(inCurrency(base, 'USD')).toBe(true)
  expect(() => summarize([usd, band])).toThrow()
  expect(stale(usd, Date.parse('2022-01-01'))).toBe(true)
  expect(stale(base, Date.now())).toBe(false)
  expect(grouped([exact, band, { ...base, series: '' }], 'series').map(g => g.total)).toEqual([2, 1])
})
test('i calcoli arrotondano sul totale e preservano i centesimi oltre Number.MAX_SAFE_INTEGER', () => {
  const fractional = { ...band, low: 0, high: 1 }
  expect(scenario(summarize([fractional, fractional]), 50).value).toBe(1n)
  const big = { ...exact, low: 999999999999999, high: 999999999999999 }
  expect(summarize(Array(11).fill(big)).high).toBe(10999999999999989n)
})
test('CSV italiano preserva zero e separatori e neutralizza le formule', () => {
  const text = exportPrices([{ ...exact, paid: 0, title: '=1+2;"test"' }], 'EUR')
  expect(text).toContain("'=1+2;\"\"test\"\"")
  expect(text).toContain(';EUR;30,50;30,50;0,00;;')
})
