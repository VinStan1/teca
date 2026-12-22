import { describe, it, expect } from 'vitest'
import { range, dateText, params, registry, updateText, conditionOptions } from './lib'
describe('condizioni per esemplare', () => {
  it('propone la scala degli albi alle schede ancora da classificare', () => {
    const scales = {book:['Da valutare','Buono','Ottimo'],unknown:['Da valutare']}
    expect(conditionOptions(scales,'unknown')).toEqual(['Buono','Ottimo'])
    expect(conditionOptions({},'book')).toContain('Edicola')
  })
  it('mantiene le scale personalizzate e i vecchi valori senza duplicati', () => {
    const scales = { unknown: ['Da valutare', ' A ', 'A', 'B'] }
    expect(conditionOptions(scales,'unknown','Storico')).toEqual(['A','B','Storico'])
    expect(conditionOptions(scales,'unknown','Da valutare')).toEqual(['A','B'])
  })
})
import { valuationDraft, bounds, validationError } from './valuation'
describe('catalogo italiano', () => {
  it('mostra gli aggiornamenti nel fuso italiano anche in ora legale', () => {
    expect(updateText('2026-07-01T22:05:00+00:00')).toContain('02 luglio 2026')
    expect(updateText('2026-07-01T22:05:00+00:00')).toContain('00:05')
    expect(updateText('2026-12-01T22:05:00+00:00')).toContain('23:05')
  })
  it('distingue zero da sconosciuto', () => {
    expect(range({ low: 0, high: 0 })).toContain('0')
    expect(range({})).toBe('Nessuna stima disponibile')
  })
  it('data parziale', () => expect(dateText('1982-05')).toBe('maggio 1982'))
  it('filtri', () =>
    expect(params({ kind: 'art', q: '', start: 0 })).toBe('kind=art&start=0'))
  it('campi pertinenti', () => expect(registry.coin).not.toContain('series'))
})

describe('valutazione', () => {
  it('un solo importo alimenta entrambi gli estremi, anche per zero', () => {
    const d = valuationDraft({low: 0, high: 0})
    expect(d.mode).toBe('exact')
    expect(bounds(d)).toEqual({low:'0',high:'0'})
    d.amount = '30,50'
    expect(bounds(d)).toEqual({low:'30,50',high:'30,50'})
    expect(valuationDraft({}).amount).toBe('')
  })
  it('cambia modalità conservando la bozza senza combinare gli importi', () => {
    const d = valuationDraft({low:'15.00',high:'25.00'})
    expect(d.mode).toBe('range')
    d.mode = 'exact'
    d.amount = '19'
    expect(bounds(d)).toEqual({low:'19',high:'19'})
    d.mode = 'range'
    expect(bounds(d)).toEqual({low:'15,00',high:'25,00'})
  })
  it('accetta una fascia parziale e respinge valori invertiti o negativi', () => {
    const d = valuationDraft({high:'10'})
    expect(d.mode).toBe('range')
    expect(validationError(d)).toBe('')
    d.low = '10,01'
    expect(validationError(d)).toContain('supera')
    d.low = '-1'
    expect(validationError(d)).not.toBe('')
  })
})
