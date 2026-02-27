import { useEffect, useState } from 'react'
import { api, fmtInr, tierBadge } from '../api'
import { Spinner, SectionTitle, Table } from '../components/UI'
import { Card } from '../components/ui/card'
import InvoiceDetailModal from '../components/InvoiceDetailModal'

const TIERS = ['', 'High', 'Medium', 'Low']

export default function Mismatches() {
  const [data, setData]       = useState([])
  const [tier, setTier]       = useState('')
  const [search, setSearch]   = useState('')
  const [loading, setLoading] = useState(true)
  const [activeInvoice, setActiveInvoice] = useState(null)

  useEffect(() => {
    setLoading(true)
    api.mismatches(tier || undefined)
       .then(setData)
       .finally(() => setLoading(false))
  }, [tier])

  const filtered = data.filter(r =>
    !search ||
    r.invoice_id?.toLowerCase().includes(search.toLowerCase()) ||
    r.supplier_gstin?.toLowerCase().includes(search.toLowerCase()) ||
    r.buyer_gstin?.toLowerCase().includes(search.toLowerCase())
  )

  const cols = ['Invoice ID', 'Supplier', 'Buyer', 'Value', 'Taxable', 'IGST', 'Type', 'Score', 'Tier', 'Period']

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-white">🔍 Mismatch Registry</h1>
        <p className="text-slate-400 text-sm mt-1">All reconciliation mismatches detected by the graph traversal engine.</p>
      </div>

      {/* Filters */}
      <div className="flex flex-col md:flex-row gap-4 items-start md:items-center justify-between">
        <div className="relative w-full max-w-sm">
          <svg className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-slate-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
          </svg>
          <input
            type="text"
            placeholder="Search invoice ID or GSTIN…"
            className="w-full pl-10 pr-4 py-2.5 bg-brand-surface border border-brand-border rounded-xl text-sm text-brand-text-primary placeholder-brand-text-muted focus:outline-none focus:ring-2 focus:ring-brand-primary/50 transition-all shadow-sm"
            value={search}
            onChange={e => setSearch(e.target.value)}
          />
        </div>
        <div className="flex gap-2">
          {TIERS.map(t => (
            <button
              key={t}
              onClick={() => setTier(t)}
              className={`px-4 py-2 rounded-lg text-sm font-medium transition-all ${
                tier === t
                  ? 'bg-brand-primary text-brand-bg font-bold shadow-lg shadow-brand-primary/25 border border-brand-primary'
                  : 'bg-brand-surface border border-brand-border text-brand-text-secondary hover:text-brand-text-primary hover:bg-brand-surfaceHighlight hover:border-brand-primary/30'
              }`}
            >
              {t || 'All'}
            </button>
          ))}
        </div>
        <span className="text-slate-500 text-sm ml-auto">{filtered.length} records</span>
      </div>

      {loading ? <Spinner /> : (
        <Card className="border-brand-border/50">
          <Table
            cols={cols}
            rows={filtered}
            renderCell={(row, col) => {
              if (col === 'Invoice ID') return (
                <button
                  onClick={() => setActiveInvoice(row.invoice_id)}
                  className="font-mono text-xs text-indigo-300 hover:text-indigo-100 hover:underline text-left transition-colors"
                >{row.invoice_id}</button>
              )
              if (col === 'Supplier')   return <span className="font-mono text-xs">{row.supplier_gstin}<br /><span className="text-brand-text-muted">{row.supplier_name}</span></span>
              if (col === 'Buyer')      return <span className="font-mono text-xs">{row.buyer_gstin}<br /><span className="text-brand-text-muted">{row.buyer_name}</span></span>
              if (col === 'Value')      return fmtInr(row.invoice_value)
              if (col === 'Taxable')    return fmtInr(row.taxable_value)
              if (col === 'IGST')       return fmtInr(row.igst)
              if (col === 'Type')       return <span className="text-xs text-amber-300">{row.mismatch_type}</span>
              if (col === 'Score')      return <span className={`font-bold ${row.risk_score >= 80 ? 'text-red-400' : row.risk_score >= 45 ? 'text-yellow-400' : 'text-green-400'}`}>{row.risk_score}</span>
              if (col === 'Tier')       return tierBadge(row.risk_tier)
              if (col === 'Period')     return <span className="text-xs text-slate-400">{row.filing_period || '—'}</span>
            }}
          />
        </Card>
      )}

      <InvoiceDetailModal invoiceId={activeInvoice} onClose={() => setActiveInvoice(null)} />
    </div>
  )
}
