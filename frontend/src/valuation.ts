export const estimateLabels: Record<string, string> = {
  exact: 'Stima precisa',
  range: 'Fascia di valore',
  partial: 'Fascia incompleta',
  missing: 'Senza stima',
}

type Bound = string | number | null
type Endpoints = { low?: Bound; high?: Bound }
export type Draft = {
  mode: 'exact' | 'range'
  amount: string
  low: string
  high: string
}

export function valuationDraft(data: Endpoints): Draft {
  const low = String(data.low ?? '').replace('.', ',')
  const high = String(data.high ?? '').replace('.', ',')
  return low === high
    ? { mode: 'exact', amount: low, low: '', high: '' }
    : { mode: 'range', amount: '', low, high }
}

export function bounds(draft: Draft) {
  const { mode, amount, low, high } = draft
  return mode === 'exact'
    ? { low: amount.trim(), high: amount.trim() }
    : { low: low.trim(), high: high.trim() }
}

export function validationError(draft: Draft) {
  const { low, high } = bounds(draft)
  if ([low, high].some(v => v && !/^\d+(?:[.,]\d{1,2})?$/.test(v)))
    return 'Usa importi non negativi con al massimo due decimali, ad esempio 12,50.'
  if (low && high && Number(low.replace(',', '.')) > Number(high.replace(',', '.')))
    return 'La stima minima supera la massima.'
  return ''
}
