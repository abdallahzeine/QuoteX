export type QuoteLineItem = {
  key: string
  productId: number | null
  productName: string
  modelNumber: string
  unitPrice: string
  costPrice: string
  quantity: string
}

export function newQuoteLine(): QuoteLineItem {
  return {
    key: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    productId: null,
    productName: '',
    modelNumber: '',
    unitPrice: '',
    costPrice: '',
    quantity: '1',
  }
}
