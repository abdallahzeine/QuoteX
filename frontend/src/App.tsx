import { agentRoutes } from './features/agent'
import { Route, Routes } from 'react-router-dom'
import { RequireAuth } from './auth/SessionProvider'
import AppLayout from './components/layout/AppLayout'
import AiSettingsPage from './pages/AiSettingsPage'
import CompaniesPage from './pages/CompaniesPage'
import CompanyDetailPage from './pages/CompanyDetailPage'
import CustomerDetailPage from './pages/CustomerDetailPage'
import CustomersPage from './pages/CustomersPage'
import DashboardPage from './pages/DashboardPage'
import DeliveryNoteDetailPage from './pages/DeliveryNoteDetailPage'
import DeliveryNotesPage from './pages/DeliveryNotesPage'
import InvoiceDetailPage from './pages/InvoiceDetailPage'
import InvoicesPage from './pages/InvoicesPage'
import LoginPage from './pages/LoginPage'
import ProductDetailPage from './pages/ProductDetailPage'
import ProductFormPage from './pages/ProductFormPage'
import ProductImportPage from './pages/ProductImportPage'
import ProductsPage from './pages/ProductsPage'
import QuoteDetailPage from './pages/QuoteDetailPage'
import QuoteFormPage from './pages/QuoteFormPage'
import QuotesPage from './pages/QuotesPage'
import SalesOrderDetailPage from './pages/SalesOrderDetailPage'
import SalesOrdersPage from './pages/SalesOrdersPage'
import TaxesPage from './pages/TaxesPage'
import PrintTemplatesPage from './pages/PrintTemplatesPage'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<RequireAuth />}>
        <Route element={<AppLayout />}>
          {agentRoutes.map(route => <Route key={route.path} {...route} />)}
          <Route path="/" element={<DashboardPage />} />
          <Route path="/products/" element={<ProductsPage />} />
          <Route path="/products/add/" element={<ProductFormPage />} />
          <Route path="/products/import/" element={<ProductImportPage />} />
          <Route path="/products/:id/" element={<ProductDetailPage />} />
          <Route path="/products/:id/edit/" element={<ProductFormPage />} />
          <Route path="/quotes/" element={<QuotesPage />} />
          <Route path="/quotes/add/" element={<QuoteFormPage />} />
          <Route path="/quotes/:id/" element={<QuoteDetailPage />} />
          <Route path="/quotes/:id/edit/" element={<QuoteFormPage />} />
          <Route path="/sales-orders/" element={<SalesOrdersPage />} />
          <Route path="/sales-orders/:id/" element={<SalesOrderDetailPage />} />
          <Route path="/delivery-notes/" element={<DeliveryNotesPage />} />
          <Route path="/delivery-notes/:id/" element={<DeliveryNoteDetailPage />} />
          <Route path="/invoices/" element={<InvoicesPage />} />
          <Route path="/invoices/:id/" element={<InvoiceDetailPage />} />
          <Route path="/customers/" element={<CustomersPage />} />
          <Route path="/customers/:id/" element={<CustomerDetailPage />} />
          <Route path="/companies/" element={<CompaniesPage />} />
          <Route path="/companies/:id/" element={<CompanyDetailPage />} />
          <Route path="/taxes/" element={<TaxesPage />} />
          <Route path="/settings/ai/" element={<AiSettingsPage />} />
          <Route path="/settings/print-templates/" element={<PrintTemplatesPage />} />
        </Route>
      </Route>
    </Routes>
  )
}
