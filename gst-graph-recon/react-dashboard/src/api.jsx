import axios from 'axios'

const BASE = '/api'

const get = (path, params = {}) =>
  axios.get(BASE + path, { params }).then(r => r.data)

export const api = {
  summary:           ()             => get('/summary'),
  mismatches:        (tier)         => get('/mismatches', tier ? { tier } : {}),
  highRisk:          ()             => get('/high-risk'),
  vendorRisk:        ()             => get('/vendor-risk'),
  vendorDetail:      (gstin)        => get(`/vendor-risk/${gstin}`),
  auditTrail:        (invoiceId)    => get(`/audit-trail/${invoiceId}`),
  allInvoices:       ()             => get('/invoices'),
  mlPredictions:     ()             => get('/ml/vendor-predictions'),
  mlAnomalies:       (onlyFlagged)  => get('/ml/anomalies', { only_flagged: onlyFlagged }),
  mlTrends:          ()             => get('/ml/trends'),
  adminIngest:       ()             => axios.post(BASE + '/admin/ingest').then(r => r.data),
  adminReconcile:    ()             => axios.post(BASE + '/admin/reconcile').then(r => r.data),
}

export const fmtInr = (v) => {
  const n = parseFloat(v) || 0
  if (n >= 1e7) return `₹${(n / 1e7).toFixed(2)} Cr`
  if (n >= 1e5) return `₹${(n / 1e5).toFixed(2)} L`
  return `₹${n.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export const tierBadge = (tier) => {
  if (!tier) return null
  const cls = { High: 'badge-high', Medium: 'badge-medium', Low: 'badge-low' }
  return <span className={cls[tier] || 'badge-low'}>{tier}</span>
}
