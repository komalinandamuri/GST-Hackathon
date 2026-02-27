import { cn } from '../lib/utils'
import { Card } from './ui/card'

export function KPICard({ label, value, sub, color = 'white' }) {
  const gradient = {
    white:  'from-zinc-500/20 to-slate-500/20 text-zinc-100',
    red:    'from-red-500/20 to-orange-500/20 text-red-400',
    yellow: 'from-yellow-500/20 to-amber-500/20 text-yellow-400',
    green:  'from-emerald-500/20 to-green-500/20 text-emerald-400',
  }[color] || 'from-zinc-500/20 to-slate-500/20'

  return (
    <Card className="relative overflow-hidden group hover:shadow-xl transition-all duration-300 border-brand-border/50">
      <div className={cn("absolute inset-0 bg-gradient-to-br opacity-0 group-hover:opacity-100 transition-opacity duration-500", gradient)} />
      <div className="relative z-10">
        <div className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">{label}</div>
        <div className="text-3xl font-bold text-white tracking-tight">{value ?? '—'}</div>
        {sub && <div className="text-xs font-medium text-slate-500 mt-2">{sub}</div>}
      </div>
    </Card>
  )
}

export function Spinner() {
  return (
    <div className="flex items-center justify-center py-20">
      <div className="relative w-12 h-12">
        <div className="absolute inset-0 border-2 border-brand-border rounded-full"></div>
        <div className="absolute inset-0 border-2 border-brand-primary border-t-transparent rounded-full animate-spin"></div>
      </div>
    </div>
  )
}

export function SectionTitle({ children }) {
  return (
    <h2 className="text-lg font-semibold text-white mb-6 flex items-center gap-2">
      <span className="w-1 h-6 bg-brand-primary rounded-full block"></span>
      {children}
    </h2>
  )
}

export function Table({ cols, rows, renderCell }) {
  if (!rows?.length) return (
    <div className="p-8 text-center border border-dashed border-brand-border rounded-xl">
      <p className="text-slate-500">No data found.</p>
    </div>
  )
  
  return (
    <div className="overflow-x-auto rounded-xl border border-brand-border/50 shadow-sm bg-brand-surface/50 backdrop-blur-sm">
      <table className="w-full text-sm">
        <thead>
          <tr className="bg-white/[0.02] border-b border-brand-border/50">
            {cols.map(c => (
              <th key={c} className="text-left py-4 px-6 text-xs font-semibold text-slate-400 uppercase tracking-wider">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="border-b border-brand-border/50 hover:bg-white/[0.02] transition-colors group">
              {cols.map(c => (
                <td key={c} className="py-4 px-6 text-slate-300 group-hover:text-slate-200 transition-colors">
                  {renderCell ? renderCell(row, c) : String(row[c] ?? '—')}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
