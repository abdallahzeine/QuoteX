import type { Company } from '../../../api/companies'
import { CompanyCard } from './CompanyCard'

type CompanyGridProps = {
  companies: Company[]
  onEdit: (company: Company) => void
  onDelete: (company: Company) => void
  onView: (company: Company) => void
}

export function CompanyGrid({ companies, onEdit, onDelete, onView }: CompanyGridProps) {
  return (
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3 min-w-0">
      {companies.map((company) => (
        <CompanyCard
          key={company.id}
          company={company}
          onEdit={onEdit}
          onDelete={onDelete}
          onView={onView}
        />
      ))}
    </div>
  )
}
