import { BrowserRouter, Routes, Route } from 'react-router-dom'
import Sidebar from './components/Sidebar'
import Overview   from './pages/Overview'
import Mismatches from './pages/Mismatches'
import VendorRisk from './pages/VendorRisk'
import AuditTrail from './pages/AuditTrail'
import MLInsights from './pages/MLInsights'
import Admin      from './pages/Admin'
import { BackgroundBeams } from './components/ui/background-beams'

export default function App() {
  return (
    <BrowserRouter>
      <div className="flex min-h-screen bg-brand-bg font-sans selection:bg-brand-primary/30 text-brand-text-primary">
        <Sidebar />
        <main className="flex-1 ml-64 relative min-h-screen">
          <div className="relative z-10 p-8 max-w-7xl mx-auto space-y-8">
            <Routes>
              <Route path="/"           element={<Overview />} />
              <Route path="/mismatches" element={<Mismatches />} />
              <Route path="/vendors"    element={<VendorRisk />} />
              <Route path="/audit"      element={<AuditTrail />} />
              <Route path="/ml"         element={<MLInsights />} />
              <Route path="/admin"      element={<Admin />} />
            </Routes>
          </div>
          <BackgroundBeams className="fixed inset-0 z-0 pointer-events-none opacity-40 ml-64" />
        </main>
      </div>
    </BrowserRouter>
  )
}
