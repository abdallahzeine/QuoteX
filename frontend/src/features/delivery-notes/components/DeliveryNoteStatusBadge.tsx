import { StatusBadge } from '../../../components/ui/StatusBadge'

export function DeliveryNoteStatusBadge({ status }: { status: string }) {
  const isDelivered = status === 'delivered'
  return (
    <StatusBadge
      label={isDelivered ? 'Delivered' : 'Pending'}
      tone={isDelivered ? 'success' : 'info'}
    />
  )
}
