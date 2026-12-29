import { Navigate, Route, Routes } from 'react-router-dom'
import { RequireAuth } from './auth/SessionProvider'
import AppLayout from './components/layout/AppLayout'
import AccountPage from './pages/AccountPage'
import AiSettingsPage from './pages/AiSettingsPage'
import CompaniesPage from './pages/CompaniesPage'
import CompanyDetailPage from './pages/CompanyDetailPage'
import CustomerDetailPage from './pages/CustomerDetailPage'
import CustomersPage from './pages/CustomersPage'
import DeliveryNoteDetailPage from './pages/DeliveryNoteDetailPage'
import DeliveryNotesPage from './pages/DeliveryNotesPage'
import ForgotPasswordPage from './pages/ForgotPasswordPage'
import LoadDataPage from './pages/LoadDataPage'
import LoginPage from './pages/LoginPage'
import NotFoundPage from './pages/NotFoundPage'
import ProductDetailPage from './pages/ProductDetailPage'
import ProductFormPage from './pages/ProductFormPage'
import ProductImportPage from './pages/ProductImportPage'
import ProductsPage from './pages/ProductsPage'
import QuoteDetailPage from './pages/QuoteDetailPage'
import QuoteFormPage from './pages/QuoteFormPage'
import QuotesPage from './pages/QuotesPage'
import SetupPage from './pages/SetupPage'
import TaxesPage from './pages/TaxesPage'
import PrintTemplatesPage from './pages/PrintTemplatesPage'

export default function App() {
  return (
    <Routes>
      <Route path="/setup" element={<SetupPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route element={<RequireAuth />}>
        <Route element={<AppLayout />}>
          <Route path="/" element={<Navigate to="/quotes/" replace />} />
          <Route path="/products/" element={<ProductsPage />} />
          <Route path="/products/add/" element={<ProductFormPage />} />
          <Route path="/products/import/" element={<ProductImportPage />} />
          <Route path="/products/:id/" element={<ProductDetailPage />} />
          <Route path="/products/:id/edit/" element={<ProductFormPage />} />
          <Route path="/quotes/" element={<QuotesPage />} />
          <Route path="/quotes/add/" element={<QuoteFormPage />} />
          <Route path="/quotes/:id/" element={<QuoteDetailPage />} />
          <Route path="/quotes/:id/edit/" element={<QuoteFormPage />} />
          <Route path="/delivery-notes/" element={<DeliveryNotesPage />} />
          <Route path="/delivery-notes/:id/" element={<DeliveryNoteDetailPage />} />
          <Route path="/customers/" element={<CustomersPage />} />
          <Route path="/customers/:id/" element={<CustomerDetailPage />} />
          <Route path="/companies/" element={<CompaniesPage />} />
          <Route path="/companies/:id/" element={<CompanyDetailPage />} />
          <Route path="/taxes/" element={<TaxesPage />} />
          <Route path="/settings/account/" element={<AccountPage />} />
          <Route path="/settings/ai/" element={<AiSettingsPage />} />
          <Route path="/settings/print-templates/" element={<PrintTemplatesPage />} />
          <Route path="/settings/load-data/" element={<LoadDataPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Route>
    </Routes>
  )
}
