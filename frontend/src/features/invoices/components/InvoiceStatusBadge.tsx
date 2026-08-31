import { StatusBadge } from '../../../components/ui/StatusBadge'

export function InvoiceStatusBadge({ status }: { status: string }) {
  const isPaid = status === 'paid'
  return <StatusBadge label={isPaid ? 'Paid' : 'Unpaid'} tone={isPaid ? 'success' : 'info'} />
}
