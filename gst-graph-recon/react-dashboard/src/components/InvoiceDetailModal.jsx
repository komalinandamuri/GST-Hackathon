/**
 * InvoiceDetailModal
 * ──────────────────
 * A slide-in modal that fetches the full audit trail for any invoice
 * and displays its details + issue status.
 *
 * Props:
 *   invoiceId  — string | null   (null = closed)
 *   onClose    — () => void
 */

import { useEffect, useState, useCallback } from 'react'
import { api, fmtInr, tierBadge } from '../api'
import { Spinner } from './UI'

function Field({ label, value, mono, children }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-xs text-slate-500 uppercase tracking-wider">{label}</span>
      {children ?? (
        <span className={`text-sm text-slate-200 ${mono ? 'font-mono' : 'font-medium'}`}>
          {value ?? '—'}
        </span>
      )}
    </div>
  )
}

function BoolField({ label, value }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-xs text-slate-500 uppercase tracking-wider">{label}</span>
      <span className={`text-sm font-medium ${value ? 'text-green-400' : 'text-red-400'}`}>
        {value ? '✅ Yes' : '❌ No'}
      </span>
    </div>
  )
}

export default function InvoiceDetailModal({ invoiceId, onClose }) {
  const [data,    setData]    = useState(null)
  const [loading, setLoading] = useState(false)
  const [error,   setError]   = useState(null)

  // Fetch whenever a new invoiceId is shown
  useEffect(() => {
    if (!invoiceId) return
    setData(null)
    setError(null)
    setLoading(true)
    api.auditTrail(invoiceId)
      .then(setData)
      .catch(() => setError(`Invoice "${invoiceId}" not found or API error.`))
      .finally(() => setLoading(false))
  }, [invoiceId])

  // Close on ESC
  const handleKey = useCallback((e) => {
    if (e.key === 'Escape') onClose()
  }, [onClose])

  useEffect(() => {
    if (!invoiceId) return
    document.addEventListener('keydown', handleKey)
    return () => document.removeEventListener('keydown', handleKey)
  }, [invoiceId, handleKey])

  if (!invoiceId) return null

  const hasIssue = data?.mismatch_flag === true

  return (
    /* Backdrop */
    <div
      className="fixed inset-0 z-50 flex items-start justify-end"
      onClick={onClose}
    >
      {/* Semi-transparent overlay */}
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" />

      {/* Panel — slides in from the right */}
      <div
        className="relative z-10 h-full w-full max-w-2xl bg-[#0F1117] border-l border-brand-border shadow-2xl overflow-y-auto"
        onClick={e => e.stopPropagation()}
        style={{ animation: 'slideInRight 0.25s ease-out' }}
      >
        {/* Header */}
        <div className="sticky top-0 z-20 flex items-center justify-between px-6 py-4 bg-[#0F1117]/95 backdrop-blur border-b border-brand-border/50">
          <div>
            <p className="text-xs text-slate-500 uppercase tracking-widest font-medium">Invoice Detail</p>
            <h2 className="text-lg font-bold text-white font-mono mt-0.5">{invoiceId}</h2>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 transition-all"
            aria-label="Close"
          >
            <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div className="p-6 space-y-6">
          {loading && <div className="flex justify-center py-12"><Spinner /></div>}

          {error && (
            <div className="p-4 rounded-xl border border-red-500/30 bg-red-500/10 text-red-400 text-sm">
              {error}
            </div>
          )}

          {data && (
            <>
              {/* ── Issue Status Banner ── */}
              {hasIssue ? (
                <div className="p-4 rounded-xl border border-red-500/40 bg-red-500/10">
                  <div className="flex items-start gap-3">
                    <span className="text-2xl">⚠️</span>
                    <div className="flex-1">
                      <p className="text-red-300 font-bold text-sm">Issue Detected</p>
                      <p className="text-red-200/80 text-xs mt-1">
                        Mismatch Type: <span className="font-mono font-semibold text-amber-300">{data.mismatch_type || 'Unknown'}</span>
                      </p>
                      {data.explanation && (
                        <p className="text-red-200/70 text-xs mt-2 leading-relaxed whitespace-pre-wrap border-t border-red-500/20 pt-2">
                          {data.explanation}
                        </p>
                      )}
                    </div>
                  </div>
                </div>
              ) : (
                <div className="p-4 rounded-xl border border-green-500/40 bg-green-500/10">
                  <div className="flex items-center gap-3">
                    <span className="text-2xl">✅</span>
                    <div>
                      <p className="text-green-300 font-bold text-sm">No Issue Detected</p>
                      <p className="text-green-200/70 text-xs mt-0.5">This invoice has no reconciliation mismatches.</p>
                    </div>
                  </div>
                </div>
              )}

              {/* ── Risk Classification ── */}
              <div className="rounded-xl border border-brand-border/50 bg-brand-surface p-4">
                <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-3">Risk Classification</h3>
                <div className="grid grid-cols-2 gap-4">
                  <Field label="Risk Score">
                    {data.risk_score != null ? (
                      <span className={`text-sm font-bold ${
                        data.risk_score >= 80 ? 'text-red-400'
                        : data.risk_score >= 45 ? 'text-yellow-400'
                        : 'text-green-400'
                      }`}>{data.risk_score}</span>
                    ) : <span className="text-sm text-slate-200">—</span>}
                  </Field>
                  <Field label="Risk Tier">
                    {tierBadge(data.risk_tier) ?? <span className="text-sm text-slate-400">—</span>}
                  </Field>
                  <BoolField label="In GSTR-1"  value={data.in_gstr1} />
                  <BoolField label="In GSTR-2B" value={data.in_gstr2b} />
                </div>
              </div>

              {/* ── Invoice Details ── */}
              <div className="rounded-xl border border-brand-border/50 bg-brand-surface p-4">
                <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-3">Invoice Details</h3>
                <div className="grid grid-cols-2 gap-4">
                  <Field label="Invoice Date"  value={data.invoice_date} />
                  <Field label="Filing Period" value={data.filing_period} />
                  <Field label="Invoice Value" value={fmtInr(data.invoice_value)} />
                  <Field label="Taxable Value" value={fmtInr(data.taxable_value)} />
                  <Field label="IGST"          value={fmtInr(data.igst)} />
                  <Field label="CGST"          value={fmtInr(data.cgst)} />
                  <Field label="SGST"          value={fmtInr(data.sgst)} />
                  <Field label="IRN Status"    value={data.irn_status} />
                  <Field label="IRN"           value={data.irn}         mono />
                  <Field label="E-Way Bill"    value={data.ewb_number}  mono />
                </div>
              </div>

              {/* ── Parties ── */}
              <div className="rounded-xl border border-brand-border/50 bg-brand-surface p-4">
                <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-3">Parties Involved</h3>
                <div className="space-y-2">
                  <div className="px-3 py-2.5 rounded-lg bg-[#1a1c2e]">
                    <p className="text-xs text-slate-500 mb-1">Supplier</p>
                    <p className="font-mono text-xs text-indigo-300">{data.supplier_gstin || '—'}</p>
                    <p className="text-sm text-slate-200">{data.supplier_name || '—'}</p>
                  </div>
                  <div className="text-center text-slate-500 text-xs">↕ Transaction</div>
                  <div className="px-3 py-2.5 rounded-lg bg-[#1a1c2e]">
                    <p className="text-xs text-slate-500 mb-1">Buyer</p>
                    <p className="font-mono text-xs text-indigo-300">{data.buyer_gstin || '—'}</p>
                    <p className="text-sm text-slate-200">{data.buyer_name || '—'}</p>
                  </div>
                </div>
              </div>

              {/* ── Filing Dates ── */}
              <div className="rounded-xl border border-brand-border/50 bg-brand-surface p-4">
                <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-3">Filing Dates</h3>
                <div className="grid grid-cols-2 gap-4">
                  <Field label="GSTR-1 Filing Date"  value={data.gstr1_filing_date} />
                  <Field label="GSTR-3B Filing Date" value={data.gstr3b_filing_date} />
                </div>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Keyframe injected inline (avoids needing to touch tailwind config) */}
      <style>{`
        @keyframes slideInRight {
          from { transform: translateX(100%); opacity: 0; }
          to   { transform: translateX(0);    opacity: 1; }
        }
      `}</style>
    </div>
  )
}
