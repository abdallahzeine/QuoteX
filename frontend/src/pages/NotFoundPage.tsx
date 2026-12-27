import { Link } from 'react-router-dom'
import { btnPrimary } from '../components/ui/classes'

export default function NotFoundPage() {
  return (
    <div className="py-16 text-center space-y-4">
      <h1 className="text-xl font-bold text-quotex-text">Page not found</h1>
      <p className="text-quotex-text-muted">There is nothing at this address.</p>
      <Link to="/quotes/" className={btnPrimary}>
        Go to Quotes
      </Link>
    </div>
  )
}
