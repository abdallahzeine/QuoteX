import type { ProductPayload } from '../../../api/products'

export const PRODUCT_FIELD_LABELS = {
  name: 'Product Name',
  product_type: 'Product Type',
  manfacturer: 'Manufacturer',
  model_number: 'Model Number',
  cost_price: 'Cost Price',
  selling_price: 'Selling Price',
  description: 'Description',
}

export function emptyProductForm(): ProductPayload {
  return {
    name: '',
    description: '',
    product_type: '',
    manfacturer: '',
    model_number: '',
    cost_price: '',
    selling_price: '',
  }
}
