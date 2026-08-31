import { StatusBadge } from '../../../components/ui/StatusBadge'

export function SalesOrderStatusBadge({ status }: { status: string }) {
  const isFulfilled = status === 'fulfilled'
  return (
    <StatusBadge
      label={isFulfilled ? 'Fulfilled' : 'Confirmed'}
      tone={isFulfilled ? 'success' : 'info'}
    />
  )
}
