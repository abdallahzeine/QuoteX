import type { Company, CompanyWritePayload } from '../../../api/companies'

export type CompanyFormState = {
  name: string
  email: string
  phone: string
  website: string
  tax_code: string
  commercial_registration: string
  terms: string
  street: string
  building: string
  area: string
  city: string
  post_code: string
  country: string
  short_address: string
  add_no: string
  is_active: boolean
  logo: File | null
  remove_logo: boolean
}

export const emptyCompanyForm = (): CompanyFormState => ({
  name: '',
  email: '',
  phone: '',
  website: '',
  tax_code: '',
  commercial_registration: '',
  terms: '',
  street: '',
  building: '',
  area: '',
  city: '',
  post_code: '',
  country: '',
  short_address: '',
  add_no: '',
  is_active: true,
  logo: null,
  remove_logo: false,
})

export function companyFormFromCompany(c: Company): CompanyFormState {
  return {
    name: c.name,
    email: c.email,
    phone: c.phone,
    website: c.website,
    tax_code: c.tax_code,
    commercial_registration: c.commercial_registration,
    terms: c.terms,
    street: c.street,
    building: c.building,
    area: c.area,
    city: c.city,
    post_code: c.post_code,
    country: c.country,
    short_address: c.short_address,
    add_no: c.add_no,
    is_active: c.is_active,
    logo: null,
    remove_logo: false,
  }
}

export function companyFormToPayload(form: CompanyFormState): CompanyWritePayload {
  return {
    name: form.name,
    email: form.email,
    phone: form.phone,
    website: form.website,
    tax_code: form.tax_code,
    commercial_registration: form.commercial_registration,
    terms: form.terms,
    street: form.street,
    building: form.building,
    area: form.area,
    city: form.city,
    post_code: form.post_code,
    country: form.country,
    short_address: form.short_address,
    add_no: form.add_no,
    is_active: form.is_active,
    logo: form.logo,
    remove_logo: form.remove_logo,
  }
}
