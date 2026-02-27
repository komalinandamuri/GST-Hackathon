import { useState } from 'react'
import { api, fmtInr, tierBadge } from '../api'
import { Spinner, SectionTitle } from '../components/UI'
import { Card } from '../components/ui/card'

function Field({ label, value, mono }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-xs text-slate-500 uppercase tracking-wider">{label}</span>
      <span className={`text-sm text-slate-200 ${mono ? 'font-mono' : 'font-medium'}`}>{value ?? '—'}</span>
    </div>
  )
}

export default function AuditTrail() {
  const [invoiceId, setInvoiceId] = useState('')
  const [data,      setData]      = useState(null)
  const [loading,   setLoading]   = useState(false)
  const [error,     setError]     = useState(null)

  const lookup = () => {
    if (!invoiceId.trim()) return
    setLoading(true); setData(null); setError(null)
    api.auditTrail(invoiceId.trim())
      .then(setData)
      .catch(() => setError('Invoice not found or API error.'))
      .finally(() => setLoading(false))
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-white">📋 Audit Trail Generator</h1>
        <p className="text-slate-400 text-sm mt-1">Multi-hop invoice investigation with root-cause explanation.</p>
      </div>

      <Card>
        <SectionTitle>Lookup Invoice</SectionTitle>
        <div className="flex gap-3">
          <input
            type="text"
            placeholder="Enter Invoice ID (e.g. INV001, INV00034)…"
            className="flex-1 px-4 py-2.5 rounded-xl bg-brand-surface border border-brand-border text-sm text-brand-text-primary placeholder-brand-text-muted focus:outline-none focus:ring-2 focus:ring-brand-primary/50 transition-all shadow-sm"
            value={invoiceId}
            onChange={e => setInvoiceId(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && lookup()}
          />
          <button
            onClick={lookup}
            className="px-6 py-2.5 bg-brand-primary hover:bg-brand-primary/90 text-brand-bg text-sm font-bold rounded-xl transition-all shadow-lg shadow-brand-primary/20"
          >
            Lookup
          </button>
        </div>
      </Card>

      {loading && <Spinner />}
      {error   && <div className="p-4 rounded-xl border border-red-500/30 bg-red-500/10 text-red-400 text-sm shadow-sm">{error}</div>}

      {data && (
        <div className="space-y-5">
          {/* Explanation banner */}
          {data.explanation && (
            <div className="p-6 rounded-xl border border-brand-primary/30 bg-brand-primary/10 shadow-lg shadow-brand-primary/5">
              <p className="text-sm text-brand-text-primary leading-relaxed whitespace-pre-wrap">{data.explanation}</p>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {/* Invoice Details */}
            <Card>
              <SectionTitle>Invoice Details</SectionTitle>
              <div className="grid grid-cols-2 gap-4">
                <Field label="Invoice ID"    value={data.invoice_id}    mono />
                <Field label="Invoice Date"  value={data.invoice_date} />
                <Field label="Filing Period" value={data.filing_period} />
                <Field label="Invoice Value" value={fmtInr(data.invoice_value)} />
                <Field label="Taxable Value" value={fmtInr(data.taxable_value)} />
                <Field label="IGST"          value={fmtInr(data.igst)} />
                <Field label="CGST"          value={fmtInr(data.cgst)} />
                <Field label="SGST"          value={fmtInr(data.sgst)} />
                <Field label="IRN"           value={data.irn}           mono />
                <Field label="IRN Status"    value={data.irn_status} />
                <Field label="E-Way Bill"    value={data.ewb_number}    mono />
              </div>
            </Card>

            {/* Risk & Parties */}
            <Card>
              <SectionTitle>Risk Classification</SectionTitle>
              <div className="grid grid-cols-2 gap-4 mb-5">
                <Field label="Mismatch Flag"  value={data.mismatch_flag ? '⚠️ Yes' : '✅ No'} />
                <Field label="Mismatch Type"  value={data.mismatch_type} />
                <Field label="Risk Score"     value={data.risk_score} />
                <div className="flex flex-col gap-0.5">
                  <span className="text-xs text-slate-500 uppercase tracking-wider">Risk Tier</span>
                  {tierBadge(data.risk_tier)}
                </div>
                <div className="flex flex-col gap-0.5">
                  <span className="text-xs text-slate-500 uppercase tracking-wider">In GSTR-1</span>
                  <span className={`text-sm font-medium ${data.in_gstr1 ? 'text-green-400' : 'text-red-400'}`}>
                    {data.in_gstr1 ? '✅ Yes' : '❌ No'}
                  </span>
                </div>
                <div className="flex flex-col gap-0.5">
                  <span className="text-xs text-slate-500 uppercase tracking-wider">In GSTR-2B</span>
                  <span className={`text-sm font-medium ${data.in_gstr2b ? 'text-green-400' : 'text-red-400'}`}>
                    {data.in_gstr2b ? '✅ Yes' : '❌ No'}
                  </span>
                </div>
              </div>

              <SectionTitle>Parties Involved</SectionTitle>
              <div className="space-y-3">
                <div className="px-3 py-2.5 rounded-lg bg-[#252840]">
                  <p className="text-xs text-slate-500 mb-1">Supplier</p>
                  <p className="font-mono text-xs text-indigo-300">{data.supplier_gstin}</p>
                  <p className="text-sm text-slate-200">{data.supplier_name}</p>
                </div>
                <div className="text-center text-slate-500 text-xs">↕ Transaction</div>
                <div className="px-3 py-2.5 rounded-lg bg-[#252840]">
                  <p className="text-xs text-slate-500 mb-1">Buyer</p>
                  <p className="font-mono text-xs text-indigo-300">{data.buyer_gstin}</p>
                  <p className="text-sm text-slate-200">{data.buyer_name}</p>
                </div>
              </div>
            </Card>
          </div>

          {/* Filing dates */}
          <div className="card">
            <SectionTitle>Filing Dates</SectionTitle>
            <div className="grid grid-cols-2 gap-4">
              <Field label="GSTR-1 Filing Date"  value={data.gstr1_filing_date} />
              <Field label="GSTR-3B Filing Date" value={data.gstr3b_filing_date} />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
