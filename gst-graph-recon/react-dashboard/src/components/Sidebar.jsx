import { NavLink } from 'react-router-dom'
import {
  LayoutDashboard, AlertTriangle, Building2,
  ClipboardList, Network, BrainCircuit, Settings,
} from 'lucide-react'
import { cn } from '../lib/utils'

const links = [
  { to: '/',           icon: LayoutDashboard, label: 'Overview' },
  { to: '/mismatches', icon: AlertTriangle,    label: 'Mismatches' },
  { to: '/vendors',    icon: Building2,        label: 'Vendor Risk' },
  { to: '/audit',      icon: ClipboardList,    label: 'Audit Trail' },
  { to: '/ml',         icon: BrainCircuit,     label: 'ML Insights' },
  { to: '/admin',      icon: Settings,         label: 'Admin' },
]

export default function Sidebar() {
  return (
    <aside className="fixed left-0 top-0 h-screen w-64 bg-brand-surface border-r border-brand-border flex flex-col z-50">
      {/* Logo */}
      <div className="px-6 py-8 border-b border-brand-border flex items-center gap-3">
        <div className="h-8 w-8 rounded-lg bg-brand-primary flex items-center justify-center shadow-lg shadow-brand-primary/20">
          <Network className="w-5 h-5 text-brand-bg" />
        </div>
        <div>
          <h1 className="text-lg font-bold text-white tracking-tight">GST Recon</h1>
          <p className="text-xs text-slate-400">Graph AI Engine</p>
        </div>
      </div>

      <nav className="flex-1 px-4 py-6 space-y-2 overflow-y-auto">
        <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-4 px-2">Main Menu</div>
        {links.map(({ to, icon: Icon, label }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) => cn(
              "flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all duration-200 group relative overflow-hidden",
              isActive 
                ? "bg-brand-primary/10 text-brand-primary shadow-sm ring-1 ring-brand-primary/20" 
                : "text-slate-400 hover:text-slate-100 hover:bg-white/[0.03]"
            )}
          >
            {({ isActive }) => (
              <>
                {isActive && (
                  <div className="absolute left-0 top-0 h-full w-1 bg-brand-primary rounded-r-full" />
                )}
                <Icon className={cn("w-5 h-5 transition-colors", isActive ? "text-brand-primary" : "text-slate-500 group-hover:text-slate-300")} />
                <span>{label}</span>
              </>
            )}
          </NavLink>
        ))}
      </nav>

      {/* User / Footer */}
      <div className="p-4 border-t border-brand-border">
        <div className="flex items-center gap-3 px-2 py-2 rounded-lg hover:bg-white/[0.03] cursor-pointer transition-colors">
          <div className="h-8 w-8 rounded-full bg-gradient-to-tr from-brand-primary to-brand-accent flex items-center justify-center text-xs font-bold text-white">
            AD
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-white truncate">Admin User</p>
            <p className="text-xs text-slate-500 truncate">admin@gst-recon.ai</p>
          </div>
        </div>
      </div>
    </aside>
  )
}
