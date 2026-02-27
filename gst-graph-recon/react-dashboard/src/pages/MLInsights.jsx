import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import {
  ScatterChart, Scatter, XAxis, YAxis, Tooltip, ResponsiveContainer,
  LineChart, Line, BarChart, Bar, Cell, Legend,
} from 'recharts'
import { api, fmtInr, tierBadge } from '../api'
import { KPICard, Spinner, SectionTitle, Table } from '../components/UI'
import InvoiceDetailModal from '../components/InvoiceDetailModal'

const TRAJ_COLOR = { Deteriorating: '#EF4444', Stable: '#F59E0B', Improving: '#22C55E' }

const tabs = ['🎯 Vendor Predictor', '🔵 Anomaly Detection', '📈 Compliance Trends']

export default function MLInsights() {
  const [activeTab, setActiveTab] = useState(0)
  const [preds,     setPreds]     = useState([])
  const [anoms,     setAnoms]     = useState([])
  const [onlyFlag,  setOnlyFlag]  = useState(true)
  const [trends,    setTrends]    = useState({})
  const [selVendor, setSelVendor] = useState('')
  const [selExplain,setSelExplain]= useState('')
  const [loading,   setLoading]   = useState(true)
  const [activeInvoice, setActiveInvoice] = useState(null)

  useEffect(() => {
    Promise.all([
      api.mlPredictions(),
      api.mlAnomalies(true),
      api.mlTrends(),
    ]).then(([p, a, t]) => {
      setPreds(p)
      setAnoms(a)
      setTrends(t)
    }).finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    api.mlAnomalies(onlyFlag).then(setAnoms)
  }, [onlyFlag])

  if (loading) return <Spinner />

  const vt = trends.vendor_trends || []
  const pt = trends.portfolio_trend || []

  const explainRow = preds.find(p => p.gstin === selExplain)
  const selVendorTrend = vt.find(v => v.gstin === selVendor)

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-white">🤖 ML Predictive Intelligence</h1>
        <p className="text-slate-400 text-sm mt-1">
          Logistic Regression · Isolation Forest · Period-over-Period Trend Analysis
        </p>
      </div>

      {/* Tab switcher */}
      <div className="flex gap-1 border-b border-brand-border/50 pb-0 relative">
        {tabs.map((t, i) => (
          <button key={i} onClick={() => setActiveTab(i)}
            className={`relative px-6 py-3 text-sm font-medium transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-primary/50 rounded-t-lg ${
              activeTab === i ? 'text-brand-primary font-semibold' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            {activeTab === i && (
              <motion.div
                layoutId="activeTab"
                className="absolute bottom-0 left-0 right-0 h-0.5 bg-brand-primary shadow-[0_-2px_10px_rgba(99,102,241,0.5)]"
                transition={{ type: "spring", bounce: 0.2, duration: 0.6 }}
              />
            )}
            <span className="relative z-10">{t}</span>
          </button>
        ))}
      </div>

      {/* ── TAB 1: Vendor Predictor ── */}
      {activeTab === 0 && (
        <div className="space-y-5">
          <div className="grid grid-cols-3 gap-4">
            <KPICard label="🔴 High Risk Predicted"  value={preds.filter(p => p.risk_label_predicted === 'High').length}   color="red" />
            <KPICard label="🟠 Medium Risk Predicted" value={preds.filter(p => p.risk_label_predicted === 'Medium').length} color="yellow" />
            <KPICard label="✅ Low Risk Predicted"    value={preds.filter(p => p.risk_label_predicted === 'Low').length}    color="green" />
          </div>

          <div className="card">
            <SectionTitle>Vendor Risk Probability (Top 15 — Worst First)</SectionTitle>
            <ResponsiveContainer width="100%" height={360}>
              <BarChart data={[...preds].sort((a,b) => b.high_risk_probability - a.high_risk_probability).slice(0,15)} layout="vertical">
                <XAxis type="number" domain={[0,1]} tickFormatter={v=>`${(v*100).toFixed(0)}%`}
                  stroke="#475569" tick={{ fill: '#94A3B8', fontSize: 10 }} />
                <YAxis type="category" dataKey="gstin" width={155}
                  tick={{ fill: '#94A3B8', fontSize: 10 }} />
                <Tooltip formatter={v=>[`${(v*100).toFixed(1)}%`,'P(High Risk)']}
                  contentStyle={{ background: '#1A1D2E', border: '1px solid #2E3150', borderRadius: 8 }}
                  labelStyle={{ color: '#E2E8F0' }} />
                <Bar dataKey="high_risk_probability" radius={[0,4,4,0]}>
                  {[...preds].sort((a,b)=>b.high_risk_probability-a.high_risk_probability).slice(0,15).map((d,i)=>(
                    <Cell key={i} fill={d.high_risk_probability>=0.7?'#EF4444':d.high_risk_probability>=0.4?'#F59E0B':'#22C55E'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Full table */}
          <div className="card">
            <SectionTitle>All Vendor Predictions</SectionTitle>
            <Table
              cols={['GSTIN','Name','Compliance','Invoices','Mismatch Rate','P(High Risk)','ML Tier','Confidence']}
              rows={preds}
              renderCell={(row, col) => {
                if (col === 'GSTIN')        return <span className="font-mono text-xs text-indigo-300">{row.gstin}</span>
                if (col === 'Name')         return row.name || '—'
                if (col === 'Compliance')   return row.compliance_score?.toFixed(1)
                if (col === 'Invoices')     return row.total_invoices
                if (col === 'Mismatch Rate')return `${((row.mismatch_rate||0)*100).toFixed(1)}%`
                if (col === 'P(High Risk)') return <span className={`font-bold ${row.high_risk_probability>=0.7?'text-red-400':row.high_risk_probability>=0.4?'text-yellow-400':'text-green-400'}`}>{((row.high_risk_probability||0)*100).toFixed(0)}%</span>
                if (col === 'ML Tier')      return tierBadge(row.risk_label_predicted)
                if (col === 'Confidence')   return `${((row.model_confidence||0)*100).toFixed(0)}%`
              }}
            />
          </div>

          {/* Feature Explainability */}
          <div className="card">
            <SectionTitle>🔎 Feature Explainability</SectionTitle>
            <select className="px-3 py-2 rounded-lg bg-[#252840] border border-[#2E3150] text-sm text-slate-200 w-full mb-4 focus:outline-none focus:border-indigo-500"
              value={selExplain} onChange={e=>setSelExplain(e.target.value)}>
              <option value="">Select vendor…</option>
              {preds.map(p=><option key={p.gstin} value={p.gstin}>{p.gstin} — {p.name}</option>)}
            </select>
            {explainRow && (
              <div className="grid grid-cols-2 gap-6">
                <div className="space-y-2">
                  {[['P(High Risk)',`${((explainRow.high_risk_probability||0)*100).toFixed(1)}%`],
                    ['Confidence',`${((explainRow.model_confidence||0)*100).toFixed(1)}%`],
                    ['Predicted',explainRow.risk_label_predicted]].map(([k,v])=>(
                    <div key={k} className="flex justify-between text-sm">
                      <span className="text-slate-400">{k}</span>
                      <span className="text-white font-medium">{v}</span>
                    </div>
                  ))}
                </div>
                <div>
                  <p className="text-xs text-slate-400 mb-2">Top risk drivers:</p>
                  {(explainRow.top_risk_factors||[]).map((f,i)=>(
                    <div key={i} className="flex items-center gap-2 py-1.5 border-b border-[#2E3150]/50 text-xs">
                      <span className={f.direction==='increasing_risk'?'text-red-400':'text-green-400'}>
                        {f.direction==='increasing_risk'?'▲':'▼'}
                      </span>
                      <span className="font-mono text-slate-300 flex-1">{f.feature}</span>
                      <span className="text-slate-400">val: {f.raw_value?.toFixed(3)}</span>
                      <span className={`ml-2 font-bold ${f.contribution>0?'text-red-400':'text-green-400'}`}>
                        {f.contribution>0?'+':''}{f.contribution?.toFixed(3)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── TAB 2: Anomaly Detection ── */}
      {activeTab === 1 && (
        <div className="space-y-5">
          <div className="flex items-center gap-4">
            <div className="grid grid-cols-3 gap-4 flex-1">
              <KPICard label="Anomalies Flagged" value={anoms.filter(a=>a.is_anomaly).length} color="red" />
              <KPICard label="Invoices Scanned"  value={anoms.length} color="indigo" />
              <KPICard label="Anomaly Rate"       value={`${anoms.length ? ((anoms.filter(a=>a.is_anomaly).length/anoms.length)*100).toFixed(1) : 0}%`} color="yellow" />
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-300 cursor-pointer whitespace-nowrap">
              <input type="checkbox" checked={onlyFlag} onChange={e=>setOnlyFlag(e.target.checked)}
                className="accent-indigo-500 w-4 h-4" />
              Anomalies only
            </label>
          </div>

          <div className="card">
            <SectionTitle>Invoice Value vs Anomaly Score</SectionTitle>
            <ResponsiveContainer width="100%" height={320}>
              <ScatterChart>
                <XAxis dataKey="invoice_value" name="Invoice Value" tickFormatter={v=>fmtInr(v)}
                  stroke="#475569" tick={{ fill: '#94A3B8', fontSize: 10 }} />
                <YAxis dataKey="anomaly_score" name="Anomaly Score" domain={[0,1]}
                  stroke="#475569" tick={{ fill: '#94A3B8', fontSize: 10 }} />
                <Tooltip
                  cursor={{ strokeDasharray: '3 3' }}
                  content={({ payload }) => {
                    if (!payload?.length) return null
                    const d = payload[0].payload
                    return (
                      <div className="bg-[#1A1D2E] border border-[#2E3150] rounded-lg p-3 text-xs space-y-1">
                        <p className="font-mono text-indigo-300">{d.invoice_id}</p>
                        <p className="text-slate-300">Value: {fmtInr(d.invoice_value)}</p>
                        <p className="text-slate-300">Anomaly Score: {parseFloat(d.anomaly_score).toFixed(3)}</p>
                        <p className="text-slate-300">GSTIN: {d.supplier_gstin}</p>
                        <p className={d.is_anomaly ? 'text-red-400' : 'text-green-400'}>
                          {d.is_anomaly ? '🔴 Anomalous' : '✅ Normal'}
                        </p>
                      </div>
                    )
                  }}
                />
                <Scatter data={anoms} fill="#5865F2"
                  shape={(props) => {
                    const { cx, cy, payload } = props
                    return <circle cx={cx} cy={cy} r={5}
                      fill={payload.is_anomaly ? '#EF4444' : '#22C55E'} fillOpacity={0.7} />
                  }}
                />
              </ScatterChart>
            </ResponsiveContainer>
          </div>

          <div className="card">
            <SectionTitle>Anomaly Records</SectionTitle>
            <Table
              cols={['Invoice ID','Supplier GSTIN','Value','Tax Ratio','Score','Anomalous','Reasons','Period']}
              rows={anoms}
              renderCell={(row, col) => {
                if (col === 'Invoice ID')      return (
                  <button
                    onClick={() => setActiveInvoice(row.invoice_id)}
                    className="font-mono text-xs text-indigo-300 hover:text-indigo-100 hover:underline text-left transition-colors"
                  >{row.invoice_id}</button>
                )
                if (col === 'Supplier GSTIN')  return <span className="font-mono text-xs">{row.supplier_gstin}</span>
                if (col === 'Value')           return fmtInr(row.invoice_value)
                if (col === 'Tax Ratio')       return `${((row.tax_ratio||0)*100).toFixed(1)}%`
                if (col === 'Score')           return <span className={`font-bold ${parseFloat(row.anomaly_score)>0.7?'text-red-400':'text-yellow-400'}`}>{parseFloat(row.anomaly_score).toFixed(3)}</span>
                if (col === 'Anomalous')       return row.is_anomaly ? <span className="badge-high">Anomaly</span> : <span className="badge-low">Normal</span>
                if (col === 'Reasons')         return <span className="text-xs text-slate-400">{Array.isArray(row.anomaly_reasons) ? row.anomaly_reasons.join('; ') : row.anomaly_reasons}</span>
                if (col === 'Period')          return <span className="text-xs text-slate-400">{row.filing_period||'—'}</span>
              }}
            />
          </div>
        </div>
      )}

      {/* ── TAB 3: Compliance Trends ── */}
      {activeTab === 2 && (
        <div className="space-y-5">
          <div className="grid grid-cols-3 gap-4">
            <KPICard label="📉 Deteriorating" value={vt.filter(v=>v.trajectory==='Deteriorating').length} color="red" />
            <KPICard label="↔️ Stable"         value={vt.filter(v=>v.trajectory==='Stable').length}        color="yellow" />
            <KPICard label="📈 Improving"      value={vt.filter(v=>v.trajectory==='Improving').length}     color="green" />
          </div>

          {pt.length > 0 && (
            <div className="grid grid-cols-2 gap-5">
              <div className="card">
                <SectionTitle>Portfolio Mismatch Rate by Period</SectionTitle>
                <ResponsiveContainer width="100%" height={220}>
                  <LineChart data={pt}>
                    <XAxis dataKey="period" stroke="#475569" tick={{ fill: '#94A3B8', fontSize: 11 }} />
                    <YAxis tickFormatter={v=>`${(v*100).toFixed(0)}%`} stroke="#475569" tick={{ fill: '#94A3B8', fontSize: 11 }} />
                    <Tooltip formatter={v=>[`${(v*100).toFixed(1)}%`,'Mismatch Rate']}
                      contentStyle={{ background: '#1A1D2E', border: '1px solid #2E3150', borderRadius: 8 }}
                      labelStyle={{ color: '#E2E8F0' }} />
                    <Line type="monotone" dataKey="mismatch_rate" stroke="#F59E0B" strokeWidth={2} dot={{ fill: '#F59E0B' }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className="card">
                <SectionTitle>Portfolio ITC at Risk by Period</SectionTitle>
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={pt}>
                    <XAxis dataKey="period" stroke="#475569" tick={{ fill: '#94A3B8', fontSize: 11 }} />
                    <YAxis tickFormatter={v=>fmtInr(v)} stroke="#475569" tick={{ fill: '#94A3B8', fontSize: 10 }} />
                    <Tooltip formatter={v=>[fmtInr(v),'ITC at Risk']}
                      contentStyle={{ background: '#1A1D2E', border: '1px solid #2E3150', borderRadius: 8 }}
                      labelStyle={{ color: '#E2E8F0' }} />
                    <Bar dataKey="itc_at_risk" fill="#EF4444" radius={[4,4,0,0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Slope chart */}
          <div className="card">
            <SectionTitle>Vendor Mismatch Rate Slope (positive = deteriorating)</SectionTitle>
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={[...vt].sort((a,b)=>b.slope-a.slope).slice(0,20)} layout="vertical">
                <XAxis type="number" stroke="#475569" tick={{ fill: '#94A3B8', fontSize: 10 }} />
                <YAxis type="category" dataKey="gstin" width={155} tick={{ fill: '#94A3B8', fontSize: 10 }} />
                <Tooltip contentStyle={{ background: '#1A1D2E', border: '1px solid #2E3150', borderRadius: 8 }}
                  labelStyle={{ color: '#E2E8F0' }} />
                <Bar dataKey="slope" radius={[0,4,4,0]}>
                  {[...vt].sort((a,b)=>b.slope-a.slope).slice(0,20).map((d,i)=>(
                    <Cell key={i} fill={TRAJ_COLOR[d.trajectory]||'#8B5CF6'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Vendor drill-down */}
          <div className="card">
            <SectionTitle>Vendor Period Breakdown</SectionTitle>
            <select className="px-3 py-2 rounded-lg bg-[#252840] border border-[#2E3150] text-sm text-slate-200 w-full mb-4 focus:outline-none focus:border-indigo-500"
              value={selVendor} onChange={e=>setSelVendor(e.target.value)}>
              <option value="">Select vendor…</option>
              {vt.map(v=><option key={v.gstin} value={v.gstin}>{v.gstin} — {v.trajectory}</option>)}
            </select>
            {selVendorTrend?.periods?.length > 0 && (
              <>
                <ResponsiveContainer width="100%" height={200}>
                  <LineChart data={selVendorTrend.periods}>
                    <XAxis dataKey="period" stroke="#475569" tick={{ fill: '#94A3B8', fontSize: 11 }} />
                    <YAxis tickFormatter={v=>`${(v*100).toFixed(0)}%`} stroke="#475569" tick={{ fill: '#94A3B8', fontSize: 11 }} />
                    <Tooltip formatter={v=>[`${(v*100).toFixed(1)}%`,'Mismatch Rate']}
                      contentStyle={{ background: '#1A1D2E', border: '1px solid #2E3150', borderRadius: 8 }} />
                    <Line type="monotone" dataKey="mismatch_rate"
                      stroke={TRAJ_COLOR[selVendorTrend.trajectory]||'#8B5CF6'}
                      strokeWidth={2} dot={{ fill: TRAJ_COLOR[selVendorTrend.trajectory] }} />
                  </LineChart>
                </ResponsiveContainer>
                <Table
                  cols={['Period','Mismatch Rate','Mismatches','Total Invoices']}
                  rows={selVendorTrend.periods}
                  renderCell={(row, col) => {
                    if (col === 'Period')         return row.period
                    if (col === 'Mismatch Rate')  return `${((row.mismatch_rate||0)*100).toFixed(1)}%`
                    if (col === 'Mismatches')     return row.mismatch_count
                    if (col === 'Total Invoices') return row.total_invoices
                  }}
                />
              </>
            )}
          </div>
        </div>
      )}
      <InvoiceDetailModal invoiceId={activeInvoice} onClose={() => setActiveInvoice(null)} />
    </div>
  )
}
