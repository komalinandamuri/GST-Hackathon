import { useEffect, useState } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, Tooltip,
  ResponsiveContainer, Cell,
} from 'recharts'
import { api, fmtInr, tierBadge } from '../api'
import { KPICard, Spinner, SectionTitle, Table } from '../components/UI'
import { Card } from '../components/ui/card'
import InvoiceDetailModal from '../components/InvoiceDetailModal'

export default function VendorRisk() {
  const [vendors, setVendors] = useState([])
  const [preds,   setPreds]   = useState([])
  const [summary, setSummary] = useState(null)
  const [selected, setSelected] = useState(null)
  const [detail,   setDetail]   = useState(null)
  const [loading,  setLoading]  = useState(true)
  const [activeInvoice, setActiveInvoice] = useState(null)

  useEffect(() => {
    Promise.all([api.vendorRisk(), api.mlPredictions(), api.summary()])
      .then(([v, p, s]) => {
        setVendors(v)
        setPreds(p)
        setSummary(s)
      })
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (selected) {
      setDetail(null)
      api.vendorDetail(selected).then(setDetail)
    }
  }, [selected])

  if (loading) return <Spinner />

  const mlMap = Object.fromEntries(preds.map(p => [p.gstin, p]))

  const merged = vendors.map(v => ({ ...v, ...mlMap[v.gstin] }))

  const totalItc  = summary?.total_itc_at_risk || 0
  const highCount = merged.filter(v => v.risk_tier === 'High').length
  const avgScore  = merged.length
    ? (merged.reduce((s, v) => s + (v.compliance_score || 0), 0) / merged.length).toFixed(1)
    : 0

  // Top 15 vendors by ML probability for chart
  const chartData = [...merged]
    .sort((a, b) => (b.high_risk_probability || 0) - (a.high_risk_probability || 0))
    .slice(0, 15)

  const selVendor = selected ? merged.find(v => v.gstin === selected) : null
  const selML     = selected ? mlMap[selected] : null

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-white">🏭 Vendor Risk Intelligence</h1>
        <p className="text-slate-400 text-sm mt-1">Rule-based compliance scores merged with ML risk probability.</p>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-4 gap-4">
        <KPICard label="High-Risk Vendors"   value={highCount}          color="red"    />
        <KPICard label="Total ITC at Risk"   value={fmtInr(totalItc)}  color="yellow" />
        <KPICard label="Avg Compliance Score" value={avgScore}          color="indigo" />
        <KPICard label="Total Vendors"        value={merged.length}     color="green"  />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* ML Risk Probability Chart */}
        <Card>
          <SectionTitle>🤖 ML Risk Probability (Top 15)</SectionTitle>
          <ResponsiveContainer width="100%" height={340}>
            <BarChart data={chartData} layout="vertical">
              <XAxis type="number" domain={[0, 1]} tickFormatter={v => `${(v*100).toFixed(0)}%`}
                stroke="#475569" tick={{ fill: '#94A3B8', fontSize: 10 }} />
              <YAxis type="category" dataKey="gstin" width={150}
                tick={{ fill: '#94A3B8', fontSize: 10 }} />
              <Tooltip
                formatter={(v) => [`${(v * 100).toFixed(1)}%`, 'P(High Risk)']}
                contentStyle={{ background: '#1A1D2E', border: '1px solid #2E3150', borderRadius: 8 }}
                labelStyle={{ color: '#E2E8F0' }}
              />
              <Bar dataKey="high_risk_probability" radius={[0, 4, 4, 0]}>
                {chartData.map((d, i) => (
                  <Cell key={i}
                    fill={d.high_risk_probability >= 0.7 ? '#EF4444' : d.high_risk_probability >= 0.4 ? '#F59E0B' : '#22C55E'}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </Card>

        {/* Compliance Score Chart */}
        <Card>
          <SectionTitle>📊 Compliance Score (Rule-Based)</SectionTitle>
          <ResponsiveContainer width="100%" height={340}>
            <BarChart data={[...merged].sort((a,b) => a.compliance_score - b.compliance_score).slice(0,15)} layout="vertical">
              <XAxis type="number" domain={[0, 100]} stroke="#475569" tick={{ fill: '#94A3B8', fontSize: 10 }} />
              <YAxis type="category" dataKey="gstin" width={150} tick={{ fill: '#94A3B8', fontSize: 10 }} />
              <Tooltip
                contentStyle={{ background: '#1A1D2E', border: '1px solid #2E3150', borderRadius: 8 }}
                labelStyle={{ color: '#E2E8F0' }}
              />
              <Bar dataKey="compliance_score" radius={[0, 4, 4, 0]}>
                {[...merged].sort((a,b) => a.compliance_score - b.compliance_score).slice(0,15).map((d, i) => (
                  <Cell key={i}
                    fill={d.compliance_score < 40 ? '#EF4444' : d.compliance_score < 70 ? '#F59E0B' : '#22C55E'}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </Card>
      </div>

      {/* Full Table */}
      <Card>
        <SectionTitle>📋 All Vendors</SectionTitle>
        <Table
          cols={['Vendor', 'GSTIN', 'Invoices', 'Mismatches', 'Mismatch Rate', 'ITC at Risk', 'Compliance', 'Rule Tier', 'ML P(High)', 'ML Tier']}
          rows={merged}
          renderCell={(row, col) => {
            if (col === 'Vendor')       return <span className="font-medium text-white">{row.name || '—'}</span>
            if (col === 'GSTIN')        return <span className="font-mono text-xs text-slate-300">{row.gstin}</span>
            if (col === 'Invoices')     return row.total_invoices ?? '—'
            if (col === 'Mismatches')   return <span className={row.mismatch_count > 0 ? 'text-red-400 font-bold' : ''}>{row.mismatch_count ?? 0}</span>
            if (col === 'Mismatch Rate')return `${parseFloat(row.mismatch_rate || 0).toFixed(1)}%`
            if (col === 'ITC at Risk')  return fmtInr(row.itc_at_risk)
            if (col === 'Compliance')   return (
              <div className="flex items-center gap-2">
                <div className="w-16 h-1.5 bg-[#2E3150] rounded-full">
                  <div className="h-full rounded-full transition-all"
                    style={{
                      width: `${row.compliance_score || 0}%`,
                      background: row.compliance_score < 40 ? '#EF4444' : row.compliance_score < 70 ? '#F59E0B' : '#22C55E',
                    }} />
                </div>
                <span className="text-xs">{row.compliance_score?.toFixed(0) ?? '—'}</span>
              </div>
            )
            if (col === 'Rule Tier')    return tierBadge(row.risk_tier)
            if (col === 'ML P(High)')   return row.high_risk_probability != null
              ? `${(row.high_risk_probability * 100).toFixed(0)}%`
              : '—'
            if (col === 'ML Tier')      return tierBadge(row.risk_label_predicted)
          }}
        />
      </Card>

      {/* Drill-Down */}
      <Card>
        <SectionTitle>🔎 Vendor Deep Dive</SectionTitle>
        <select
          className="px-3 py-2 rounded-lg bg-[#252840] border border-[#2E3150] text-sm text-slate-200 focus:outline-none focus:border-indigo-500 w-full mb-5"
          value={selected || ''}
          onChange={e => setSelected(e.target.value)}
        >
          <option value="">Select a vendor…</option>
          {merged.map(v => (
            <option key={v.gstin} value={v.gstin}>{v.gstin} — {v.name}</option>
          ))}
        </select>

        {selVendor && (
          <div className="grid grid-cols-2 gap-6">
            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-slate-300 uppercase tracking-wider">Rule-Based Metrics</h3>
              {[
                ['Compliance Score', selVendor.compliance_score?.toFixed(1)],
                ['Risk Tier',        selVendor.risk_tier],
                ['Total Invoices',   selVendor.total_invoices],
                ['Mismatches',       selVendor.mismatch_count],
                ['Mismatch Rate',    `${parseFloat(selVendor.mismatch_rate||0).toFixed(1)}%`],
                ['ITC at Risk',      fmtInr(selVendor.itc_at_risk)],
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between text-sm">
                  <span className="text-slate-400">{k}</span>
                  <span className="text-white font-medium">{v ?? '—'}</span>
                </div>
              ))}
            </div>

            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-slate-300 uppercase tracking-wider">ML Model Insights</h3>
              {selML ? (
                <>
                  {[
                    ['P(High Risk)',    `${((selML.high_risk_probability || 0) * 100).toFixed(1)}%`],
                    ['Predicted Tier',  selML.risk_label_predicted],
                    ['Confidence',      `${((selML.model_confidence || 0) * 100).toFixed(1)}%`],
                  ].map(([k, v]) => (
                    <div key={k} className="flex justify-between text-sm">
                      <span className="text-slate-400">{k}</span>
                      <span className="text-white font-medium">{v}</span>
                    </div>
                  ))}
                  <div className="mt-3">
                    <p className="text-xs text-slate-400 mb-2">Feature Drivers:</p>
                    {(selML.top_risk_factors || []).map((f, i) => (
                      <div key={i} className="flex items-center gap-2 text-xs py-1">
                        <span className={f.direction === 'increasing_risk' ? 'text-red-400' : 'text-green-400'}>
                          {f.direction === 'increasing_risk' ? '▲' : '▼'}
                        </span>
                        <span className="font-mono text-slate-300">{f.feature}</span>
                        <span className="ml-auto text-slate-400">{f.contribution > 0 ? '+' : ''}{f.contribution?.toFixed(3)}</span>
                      </div>
                    ))}
                  </div>
                </>
              ) : <p className="text-slate-500 text-sm">No ML data.</p>}
            </div>
          </div>
        )}

        {detail?.mismatch_invoices?.filter(i => i.invoice_id)?.length > 0 && (
          <div className="mt-5">
            <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-3">Flagged Invoices</p>
            <Table
              cols={['Invoice ID', 'Mismatch Type', 'Risk Score', 'Period']}
              rows={detail.mismatch_invoices.filter(i => i.invoice_id)}
              renderCell={(row, col) => {
                if (col === 'Invoice ID')    return (
                <button
                  onClick={() => setActiveInvoice(row.invoice_id)}
                  className="font-mono text-xs text-indigo-300 hover:text-indigo-100 hover:underline text-left transition-colors"
                >{row.invoice_id}</button>
              )
                if (col === 'Mismatch Type') return <span className="text-xs text-amber-300">{row.mismatch_type}</span>
                if (col === 'Risk Score')    return <span className="font-bold text-red-400">{row.risk_score}</span>
                if (col === 'Period')        return <span className="text-xs text-slate-400">{row.period}</span>
              }}
            />
          </div>
        )}
      </Card>

      <InvoiceDetailModal invoiceId={activeInvoice} onClose={() => setActiveInvoice(null)} />
    </div>
  )
}
