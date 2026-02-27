import { useState } from 'react'
import { api } from '../api'
import { SectionTitle } from '../components/UI'
import { Card } from '../components/ui/card'
import { RefreshCw, Database, CheckCircle, XCircle, Loader2, AlertTriangle, Play } from 'lucide-react'

function StatusBadge({ status }) {
  if (status === 'ok')    return <span className="px-2 py-0.5 rounded text-xs font-medium bg-brand-success/10 text-brand-success border border-brand-success/20 flex items-center gap-1 w-fit"><CheckCircle size={12}/> Success</span>
  if (status === 'error') return <span className="px-2 py-0.5 rounded text-xs font-medium bg-brand-danger/10 text-brand-danger border border-brand-danger/20 flex items-center gap-1 w-fit"><XCircle size={12}/> Failed</span>
  return null
}

function ActionCard({ icon: Icon, title, description, actionLabel, onRun, result, loading, variant = "primary" }) {
  const btnColor = variant === "destructive" ? "bg-brand-danger hover:bg-brand-danger/90 text-white" : "bg-brand-primary hover:bg-brand-primary/90 text-brand-bg font-bold";
  const iconColor = variant === "destructive" ? "text-brand-danger" : "text-brand-primary";
  const iconBg = variant === "destructive" ? "bg-brand-danger/10" : "bg-brand-primary/10";
  
  return (
    <Card className="">
      <div className="flex flex-col sm:flex-row gap-4 items-start sm:items-center">
        <div className={`p-3 rounded-xl ${iconBg} ${iconColor} shrink-0`}>
          <Icon size={24} />
        </div>
        <div className="flex-1 min-w-0">
          <h3 className="text-brand-text-primary font-semibold text-lg">{title}</h3>
          <p className="text-brand-text-muted text-sm mt-1">{description}</p>
        </div>
        <button
          onClick={onRun}
          disabled={loading}
          className={`flex items-center gap-2 px-5 py-2.5 rounded-xl ${btnColor} disabled:opacity-50 disabled:cursor-not-allowed text-sm font-medium transition-all shadow-lg hover:shadow-xl hover:-translate-y-0.5 active:translate-y-0 duration-200 shrink-0 mt-3 sm:mt-0 w-full sm:w-auto justify-center`}
        >
          {loading ? <Loader2 size={16} className="animate-spin" /> : <Play size={16} fill="currentColor" />}
          {loading ? 'Running…' : actionLabel}
        </button>
      </div>

      {result && (
        <div className="mt-5 pt-4 border-t border-brand-border space-y-3 animate-in fade-in slide-in-from-top-2">
          <div className="flex items-center justify-between">
            <StatusBadge status={result.status} />
            {result.duration && (
              <span className="text-xs text-brand-text-muted font-mono">⏱ {result.duration}</span>
            )}
          </div>
          {result.data && (
             <div className="relative group">
                <div className="absolute inset-0 bg-brand-primary/5 rounded-lg blur-sm group-hover:bg-brand-primary/10 transition-all"></div>
                <pre className="relative bg-brand-bg-darker rounded-lg p-4 text-xs text-brand-text-secondary font-mono overflow-x-auto max-h-64 border border-brand-border/50 scrollbar-thin scrollbar-thumb-brand-border scrollbar-track-transparent">
                  {JSON.stringify(result.data, null, 2)}
                </pre>
             </div>
          )}
        </div>
      )}
    </Card>
  )
}

export default function Admin() {
  const [ingestLoading,    setIngestLoading]    = useState(false)
  const [reconcileLoading, setReconcileLoading] = useState(false)
  const [ingestResult,     setIngestResult]     = useState(null)
  const [reconcileResult,  setReconcileResult]  = useState(null)

  async function runIngest() {
    setIngestLoading(true)
    const t0 = Date.now()
    try {
      const data = await api.adminIngest()
      setIngestResult({ status: 'ok', data, duration: `${((Date.now()-t0)/1000).toFixed(1)}s` })
    } catch (e) {
      setIngestResult({ status: 'error', data: { error: e.message } })
    } finally {
      setIngestLoading(false)
    }
  }

  async function runReconcile() {
    setReconcileLoading(true)
    const t0 = Date.now()
    try {
      const data = await api.adminReconcile()
      setReconcileResult({ status: 'ok', data, duration: `${((Date.now()-t0)/1000).toFixed(1)}s` })
    } catch (e) {
      setReconcileResult({ status: 'error', data: { error: e.message } })
    } finally {
      setReconcileLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">⚙️ Admin Panel</h1>
        <p className="text-slate-400 text-sm mt-1">
          Trigger data ingestion and reconciliation jobs. These operations write to Neo4j.
        </p>
      </div>

      <div className="rounded-xl border border-brand-warning/20 bg-brand-warning/5 p-4 flex gap-3 text-sm text-brand-warning shadow-sm backdrop-blur-sm">
        <AlertTriangle className="w-5 h-5 flex-shrink-0" />
        <p className="leading-relaxed">
          <strong>Backend Operations:</strong> Ingestion will re-process all CSV sources. Reconciliation will recompute all mismatches and risk scores.
          These are idempotent operations but may take a few seconds.
        </p>
      </div>

      <div className="flex items-center gap-3 mb-4">
           <SectionTitle>Data Pipeline</SectionTitle>
           <div className="h-px bg-brand-border flex-1 ml-4 opacity-50"></div>
        </div>

      <div className="space-y-6">
        <ActionCard
          icon={Database}
          title="Run Data Ingestion"
          description="Load all GST invoice, taxpayer and filing data from CSV sources into Neo4j."
          actionLabel="Ingest"
          onRun={runIngest}
          loading={ingestLoading}
          result={ingestResult}
        />
        <ActionCard
          icon={RefreshCw}
          title="Run Reconciliation"
          description="Detect GSTR-1 / GSTR-2B mismatches, compute risk scores and update all [:MISMATCH] relationships."
          actionLabel="Reconcile"
          onRun={runReconcile}
          loading={reconcileLoading}
          result={reconcileResult}
        />
      </div>

      <div className="space-y-6">
        <div className="flex items-center gap-3 mb-4">
           <SectionTitle>System Info</SectionTitle>
           <div className="h-px bg-brand-border flex-1 ml-4 opacity-50"></div>
        </div>

        <Card className="grid grid-cols-1 md:grid-cols-2 gap-6 text-sm">
          {[
            ['FastAPI Backend',    'http://127.0.0.1:8000'],
            ['Streamlit Dashboard','http://localhost:8501'],
            ['React Dashboard',    'http://localhost:3000'],
            ['Neo4j Browser',      'http://localhost:7474'],
          ].map(([k, v]) => (
            <div key={k} className="flex justify-between items-center border-b border-brand-border/50 pb-3 last:border-0 md:last:border-b">
              <span className="text-brand-text-muted font-medium">{k}</span>
              <a href={v} target="_blank" rel="noreferrer"
                className="text-brand-primary hover:text-brand-primary/80 font-mono text-xs underline decoration-brand-primary/30 underline-offset-4 transition-colors">
                {v}
              </a>
            </div>
          ))}
        </Card>
      </div>
    </div>
  )
}
