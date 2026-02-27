import { useEffect, useState } from 'react'
import {
  PieChart, Pie, Cell, BarChart, Bar,
  XAxis, YAxis, Tooltip, ResponsiveContainer, Legend,
} from 'recharts'
import { api, fmtInr, tierBadge } from '../api'
import { KPICard, Spinner, SectionTitle, Table } from '../components/UI'
import { Spotlight } from '../components/ui/spotlight'
import { TextGenerateEffect } from '../components/ui/text-generate'
import { Card } from '../components/ui/card'
import InvoiceDetailModal from '../components/InvoiceDetailModal'

const RISK_COLORS = { High: '#EF4444', Medium: '#F59E0B', Low: '#10B981' }

export default function Overview() {
  const [summary, setSummary]   = useState(null)
  const [highRisk, setHighRisk] = useState([])
  const [mismatches, setMismatches] = useState([])
  const [loading, setLoading]   = useState(true)
  const [activeInvoice, setActiveInvoice] = useState(null)

  useEffect(() => {
    Promise.all([
      api.summary(),
      api.highRisk(),
      api.mismatches(),
    ]).then(([s, hr, mm]) => {
      setSummary(s)
      setHighRisk(hr)
      setMismatches(mm)
    }).finally(() => setLoading(false))
  }, [])

  if (loading) return <Spinner />

  // Compute risk distribution directly from live mismatches so the pie
  // total is always in sync with the actual mismatch record count.
  const riskCounts = mismatches.reduce((acc, m) => {
    const tier = m.risk_tier || 'Low'
    acc[tier] = (acc[tier] || 0) + 1
    return acc
  }, {})
  const dist = Object.entries(riskCounts).map(([risk_level, count]) => ({ risk_level, count }))

  // Mismatch type bar data
  const typeCounts = mismatches.reduce((acc, m) => {
    const t = m.mismatch_type || 'unknown'
    acc[t] = (acc[t] || 0) + 1
    return acc
  }, {})
  const typeData = Object.entries(typeCounts).map(([type, count]) => ({ type, count }))

  return (
    <div className="space-y-8 relative">
      <Spotlight className="-top-40 -left-10 md:-left-32 md:-top-20 h-screen" fill="white" />
      
      <div className="relative z-10 w-full mb-8">
        <h1 className="text-4xl md:text-5xl font-bold bg-clip-text text-transparent bg-gradient-to-b from-neutral-50 to-neutral-400 bg-opacity-50 pb-4">
          GST Reconciliation Dashboard
        </h1>
        <TextGenerateEffect words={"Real-time insights from the Knowledge Graph reconciliation engine."} className="text-slate-400 text-sm font-normal mt-2" />
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 relative z-10">
        <KPICard label="Total Invoices"    value={summary?.total_invoices}     color="white" />
        <KPICard label="Matched Amount"    value={fmtInr(summary?.matched_amount || 0)} color="white" />
        <KPICard label="Disputed Amount"   value={fmtInr(summary?.total_itc_at_risk || 0)} color="white" />
        <KPICard label="Pending Actions"   value={mismatches.length}           color="white" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8 relative z-10">
        {/* Risk Distribution */}
        <Card className="min-h-[400px]"> 
          <SectionTitle>Mismatch Risk Distribution</SectionTitle>
          <div className="h-80 w-full relative">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={dist}
                  dataKey="count"
                  nameKey="risk_level"
                  cx="50%" cy="50%"
                  innerRadius={80}
                  outerRadius={120}
                  paddingAngle={5}
                >
                  {dist.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={RISK_COLORS[entry.risk_level] || '#6366F1'} stroke="rgba(0,0,0,0)" />
                  ))}
                </Pie>
                <Tooltip 
                  contentStyle={{ backgroundColor: '#09090B', borderColor: '#27272A', color: '#FAFAFA' }}
                  itemStyle={{ color: '#FAFAFA' }}
                  formatter={(value, name) => [value, `${name} Risk`]}
                />
              </PieChart>
            </ResponsiveContainer>
            {/* Custom Legend Overlay */}
            <div className="absolute top-1/2 left-1/2 transform -translate-x-1/2 -translate-y-1/2 text-center pointer-events-none">
              <span className="text-3xl font-bold text-brand-text-primary">{mismatches.length}</span>
              <p className="text-xs text-brand-text-muted mt-1">Total Mismatches</p>
            </div>
          </div>
          <div className="mt-6 flex justify-center gap-6">
            {dist.map(d => (
              <div key={d.risk_level} className="flex items-center gap-2">
                <div className="w-3 h-3 rounded-full" style={{ backgroundColor: RISK_COLORS[d.risk_level] }} />
                <span className="text-sm text-brand-text-secondary capitalize">{d.risk_level}: {d.count}</span>
              </div>
            ))}
          </div>
        </Card>

        {/* Mismatch Types */}
        <Card className="min-h-[400px]">
          <SectionTitle>Mismatch Categories</SectionTitle>
          <div className="h-80 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={typeData} layout="vertical" margin={{ top: 5, right: 30, left: 20, bottom: 5 }}>
                <XAxis type="number" hide />
                <YAxis dataKey="type" type="category" width={100} tick={{ fill: '#94A3B8', fontSize: 12 }} />
                <Tooltip
                  cursor={{ fill: 'rgba(255,255,255,0.05)' }}
                  contentStyle={{ backgroundColor: '#1A1D2E', borderColor: '#27272A', color: '#FAFAFA' }}
                />
                <Bar dataKey="count" fill="#FAFAFA" radius={[0, 4, 4, 0]} barSize={20} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
      
      {/* High Risk Items */}
      <Card className="relative z-10">
        <SectionTitle>⚠️ High Risk Invoices Needing Attention</SectionTitle>
        <Table
          cols={['Invoice ID', 'Vendor Name', 'GSTIN', 'Risk Score', 'Mismatch Type']}
          rows={highRisk}
          renderCell={(row, col) => {
            if (col === 'Invoice ID') return (
              <button
                onClick={() => row.invoice_id && setActiveInvoice(row.invoice_id)}
                className="font-mono text-xs text-indigo-300 hover:text-indigo-100 hover:underline text-left transition-colors"
              >{row.invoice_id || '—'}</button>
            )
            if (col === 'Vendor Name') return <span className="font-medium text-brand-text-primary">{row.supplier_name || row.supplier_gstin}</span>
            if (col === 'Risk Score') return tierBadge(row.risk_tier || (row.risk_score > 70 ? 'High' : 'Medium'))
            if (col === 'Mismatch Type') return <span className="text-brand-danger font-bold">{row.mismatch_type || 'Unknown'}</span>
            if (col === 'GSTIN') return <span className="font-mono text-brand-text-muted">{row.supplier_gstin}</span>
            return row[col.toLowerCase().replace(/ /g, '_')]
          }}
        />
      </Card>

      <InvoiceDetailModal invoiceId={activeInvoice} onClose={() => setActiveInvoice(null)} />
    </div>
  )
}
