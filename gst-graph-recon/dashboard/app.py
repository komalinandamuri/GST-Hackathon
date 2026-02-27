"""
dashboard/app.py
────────────────
Streamlit dashboard for the GST Reconciliation Knowledge Graph.

Pages:
  🏠 Overview        — KPI tiles, risk distribution chart
  🔍 Mismatches      — Full mismatch table with drill-down
  🏭 Vendor Risk     — Supplier compliance ranking
  📋 Audit Trail     — Per-invoice explainability view
  ⚙  Admin           — Trigger ingestion / reconciliation

Run:
    streamlit run dashboard/app.py
"""

import sys
from pathlib import Path

import math

import networkx as nx
import requests
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ── Page config (must be first Streamlit call) ────────────────────────────────
st.set_page_config(
    page_title="GST Reconciliation KG",
    page_icon="🔷",
    layout="wide",
    initial_sidebar_state="expanded",
)

API_BASE = "http://127.0.0.1:8000"

# ════════════════════════════════════════════════════════════════════════════════
# THEME / STYLE
# ════════════════════════════════════════════════════════════════════════════════

RISK_COLORS = {"High": "#E74C3C", "Medium": "#F39C12", "Low": "#27AE60"}

st.markdown(
    """
    <style>
    .metric-card {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        border: 1px solid #0f3460;
        border-radius: 12px;
        padding: 20px;
        text-align: center;
        color: white;
    }
    .metric-value { font-size: 2.4rem; font-weight: 700; color: #e94560; }
    .metric-label { font-size: 0.85rem; color: #a0a0b0; margin-top: 4px; }
    .risk-high   { color: #E74C3C; font-weight: bold; }
    .risk-medium { color: #F39C12; font-weight: bold; }
    .risk-low    { color: #27AE60; font-weight: bold; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ════════════════════════════════════════════════════════════════════════════════
# API CLIENT HELPERS
# ════════════════════════════════════════════════════════════════════════════════

@st.cache_data(ttl=60, show_spinner=False)
def fetch(endpoint: str, params: dict | None = None):
    """Call the FastAPI backend and return JSON or None on error."""
    try:
        resp = requests.get(f"{API_BASE}{endpoint}", params=params, timeout=10)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        st.error(
            "⚠️ Cannot connect to the API. "
            "Make sure the FastAPI server is running:\n\n"
            "`uvicorn api.main:app --reload`"
        )
        return None
    except Exception as exc:
        st.error(f"API error: {exc}")
        return None


def post(endpoint: str) -> dict | None:
    """POST with no body — used for admin triggers."""
    try:
        resp = requests.post(f"{API_BASE}{endpoint}", timeout=60)
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        st.error(f"API error: {exc}")
        return None


# ════════════════════════════════════════════════════════════════════════════════
# SHARED COMPONENTS
# ════════════════════════════════════════════════════════════════════════════════

def risk_badge(tier: str) -> str:
    cls = {"High": "risk-high", "Medium": "risk-medium", "Low": "risk-low"}.get(tier, "")
    return f'<span class="{cls}">{tier}</span>'


def kpi_tile(label: str, value: str, col):
    with col:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-value">{value}</div>
                <div class="metric-label">{label}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def fmt_inr(amount: float) -> str:
    """Format as Indian Rupees in lakh notation."""
    if amount >= 1_00_000:
        return f"₹{amount / 1_00_000:.1f}L"
    return f"₹{amount:,.0f}"


# ════════════════════════════════════════════════════════════════════════════════
# SIDEBAR NAVIGATION
# ════════════════════════════════════════════════════════════════════════════════

with st.sidebar:
    st.image(
        "https://upload.wikimedia.org/wikipedia/commons/thumb/2/24/"
        "GST_logo.svg/240px-GST_logo.svg.png",
        width=80,
    )
    st.markdown("## GST Recon · KG")
    st.markdown("*Knowledge Graph Reconciliation Engine*")
    st.divider()

    page = st.radio(
        "Navigation",
        ["🏠 Overview", "🔍 Mismatches", "🏭 Vendor Risk", "📋 Audit Trail", "🕸️ Graph View", "⚙️ Admin"],
        label_visibility="collapsed",
    )
    st.divider()
    st.caption("Neo4j · FastAPI · Streamlit · v1.0")


# ════════════════════════════════════════════════════════════════════════════════
# PAGE: OVERVIEW
# ════════════════════════════════════════════════════════════════════════════════

if page == "🏠 Overview":
    st.title("🔷 GST Reconciliation Dashboard")
    st.markdown("Real-time insights from the Knowledge Graph reconciliation engine.")

    summary  = fetch("/summary")
    # Fetch mismatches early so pie chart can use live counts
    all_mm   = fetch("/mismatches")

    if summary:
        st.subheader("Key Performance Indicators")
        c1, c2, c3, c4 = st.columns(4)
        kpi_tile("Total Invoices",     str(summary.get("total_invoices", 0)),          c1)
        kpi_tile("Total Mismatches",   str(summary.get("total_mismatches", 0)),         c2)
        kpi_tile("ITC at Risk",        fmt_inr(summary.get("total_itc_at_risk", 0)),    c3)
        kpi_tile("Taxpayers in Graph", str(summary.get("total_taxpayers", 0)),          c4)

        st.divider()

        # ── Risk Distribution Chart ──────────────────────────────────────────
        col_a, col_b = st.columns([1, 1])

        with col_a:
            st.subheader("Risk Distribution")
            # Derive risk distribution from the live mismatches list so the
            # chart total always matches the actual record count.
            if all_mm:
                df_mm_pie = pd.DataFrame(all_mm)
                if not df_mm_pie.empty and "risk_tier" in df_mm_pie.columns:
                    df_mm_pie["risk_tier"] = df_mm_pie["risk_tier"].fillna("Low")
                    df_dist = (
                        df_mm_pie["risk_tier"]
                        .value_counts()
                        .reset_index()
                    )
                    df_dist.columns = ["Risk Tier", "Count"]
                    total_mm = len(df_mm_pie)
                    fig_pie = px.pie(
                        df_dist,
                        names="Risk Tier",
                        values="Count",
                        color="Risk Tier",
                        color_discrete_map=RISK_COLORS,
                        hole=0.5,
                        title=f"Total Mismatches: {total_mm}",
                    )
                    fig_pie.update_layout(
                        showlegend=True,
                        margin=dict(t=40, b=10, l=10, r=10),
                        paper_bgcolor="rgba(0,0,0,0)",
                        font_color="white",
                    )
                    st.plotly_chart(fig_pie, use_container_width=True)
                else:
                    st.info("No mismatch data. Run reconciliation first.")
            else:
                st.info("No mismatch data. Run reconciliation first.")

        with col_b:
            st.subheader("Top High-Risk Invoices")
            hr = fetch("/high-risk")
            if hr:
                df_hr = pd.DataFrame(hr)
                if not df_hr.empty:
                    df_display = df_hr[
                        ["invoice_id", "supplier_gstin", "invoice_value", "mismatch_type", "risk_score"]
                    ].head(8).copy()
                    df_display["invoice_value"] = df_display["invoice_value"].apply(
                        lambda v: fmt_inr(float(v)) if v else "-"
                    )
                    df_display.columns = ["Invoice", "Supplier GSTIN", "Value", "Mismatch Type", "Score"]
                    st.dataframe(df_display, use_container_width=True, hide_index=True)

    else:
        st.warning("Could not load summary. Check API connectivity.")

    # ── Mismatch Trend by Period ─────────────────────────────────────────────
    st.subheader("Mismatch Inventory by Type")
    if all_mm:
        df_mm = pd.DataFrame(all_mm)
        if not df_mm.empty and "mismatch_type" in df_mm.columns:
            type_counts = df_mm["mismatch_type"].value_counts().reset_index()
            type_counts.columns = ["Mismatch Type", "Count"]
            fig_bar = px.bar(
                type_counts,
                x="Mismatch Type",
                y="Count",
                color="Count",
                color_continuous_scale="Reds",
                title="",
            )
            fig_bar.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font_color="white",
            )
            st.plotly_chart(fig_bar, use_container_width=True)


# ════════════════════════════════════════════════════════════════════════════════
# PAGE: MISMATCHES
# ════════════════════════════════════════════════════════════════════════════════

elif page == "🔍 Mismatches":
    st.title("🔍 Mismatch Explorer")
    st.markdown("All invoices with reconciliation mismatches, ordered by risk score.")

    # ── Filters ──────────────────────────────────────────────────────────────
    fc1, fc2 = st.columns([1, 3])
    with fc1:
        tier_filter = st.selectbox("Filter by Risk Tier", ["All", "High", "Medium", "Low"])

    params = {"tier": tier_filter} if tier_filter != "All" else {}
    data = fetch("/mismatches", params if params else None)

    if data:
        df = pd.DataFrame(data)

        if tier_filter != "All":
            df = df[df["risk_tier"] == tier_filter]

        if df.empty:
            st.info(f"No {tier_filter} risk mismatches found.")
        else:
            total_itc = (
                df["igst"].fillna(0).astype(float)
                + df["cgst"].fillna(0).astype(float)
                + df["sgst"].fillna(0).astype(float)
            ).sum()
            st.markdown(
                f"**{len(df)} mismatch(es) found** "
                f"| ITC at risk: **{fmt_inr(total_itc)}**"
            )

            display_cols = {
                "invoice_id":    "Invoice ID",
                "supplier_gstin":"Supplier GSTIN",
                "buyer_gstin":   "Buyer GSTIN",
                "invoice_value": "Invoice Value",
                "igst":          "IGST (₹)",
                "filing_period": "Period",
                "mismatch_type": "Mismatch Type",
                "risk_score":    "Risk Score",
                "risk_tier":     "Risk Tier",
            }
            df_show = df[[c for c in display_cols if c in df.columns]].copy()
            df_show = df_show.rename(columns=display_cols)

            def highlight_tier(row):
                color_map = {"High": "#5a1010", "Medium": "#5a3a00", "Low": "#0d3b1e"}
                bg = color_map.get(row.get("Risk Tier", ""), "")
                return [f"background-color: {bg}" if bg else "" for _ in row]

            styled = df_show.style.apply(highlight_tier, axis=1)
            st.dataframe(styled, use_container_width=True, hide_index=True)

            # Drill-down
            st.divider()
            st.subheader("Invoice Drill-Down")
            inv_id = st.selectbox("Select Invoice ID", options=df["invoice_id"].tolist())
            if inv_id:
                trail = fetch(f"/audit-trail/{inv_id}")
                if trail:
                    t1, t2 = st.columns(2)
                    with t1:
                        st.metric("Invoice Value", fmt_inr(trail.get("invoice_value") or 0))
                        st.metric("Risk Tier", trail.get("risk_tier") or "-")
                        st.metric("Risk Score", trail.get("risk_score") or 0)
                    with t2:
                        st.metric("Supplier GSTIN", trail.get("supplier_gstin") or "-")
                        st.metric("Buyer GSTIN",    trail.get("buyer_gstin") or "-")
                        st.metric("Filing Period",  trail.get("filing_period") or "-")

                    st.markdown("##### Audit Explanation")
                    exp = trail.get("explanation") or "No explanation generated yet."
                    st.info(exp)

                    with st.expander("Full Invoice Record"):
                        st.json(trail)


# ════════════════════════════════════════════════════════════════════════════════
# PAGE: VENDOR RISK
# ════════════════════════════════════════════════════════════════════════════════

elif page == "🏭 Vendor Risk":
    st.title("🏭 Vendor Compliance & Risk Intelligence")
    st.markdown(
        "Live-computed from the graph — every number is consistent with the Mismatches "
        "and Overview pages. ML risk probability is merged inline from the Logistic Regression model."
    )

    with st.spinner("Loading vendor risk + ML predictions…"):
        vendors = fetch("/vendor-risk")
        preds   = fetch("/ml/vendor-predictions")
        summary = fetch("/summary")

    if not vendors:
        st.warning("No vendor data. Run reconciliation first.")
    else:
        df_v = pd.DataFrame(vendors)

        # ── Merge ML predictions ──────────────────────────────────────────────
        if preds:
            df_ml = pd.DataFrame(preds)[
                ["gstin", "high_risk_probability", "risk_label_predicted",
                 "model_confidence", "top_risk_factors"]
            ]
            df_v = df_v.merge(df_ml, on="gstin", how="left")
        else:
            df_v["high_risk_probability"] = None
            df_v["risk_label_predicted"]  = df_v["risk_tier"]
            df_v["model_confidence"]      = None

        # ── KPIs ──────────────────────────────────────────────────────────────
        # Use summary's canonical ITC (covers all mismatch invoices)
        total_itc = summary.get("total_itc_at_risk", 0) if summary else df_v["itc_at_risk"].sum()
        high_risk = len(df_v[df_v["risk_tier"] == "High"])
        avg_score = df_v["compliance_score"].mean()
        worst = df_v.loc[df_v["compliance_score"].idxmin(), "name"] if not df_v.empty else "—"

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("🔴 High-Risk Vendors",  high_risk)
        k2.metric("💰 Total ITC at Risk",   fmt_inr(total_itc))
        k3.metric("📊 Avg Compliance Score", f"{avg_score:.1f}")
        k4.metric("⚠️ Worst Vendor",         worst)

        st.divider()

        # ── Two-column layout ─────────────────────────────────────────────────
        col_chart, col_ml = st.columns([3, 2])

        with col_chart:
            st.subheader("Compliance Score (rule-based)")
            df_sorted = df_v.sort_values("compliance_score")
            fig_h = px.bar(
                df_sorted,
                y="gstin", x="compliance_score",
                color="compliance_score",
                color_continuous_scale=["#E74C3C", "#F39C12", "#27AE60"],
                range_color=[0, 100],
                orientation="h",
                text="compliance_score",
                hover_data=["name", "mismatch_count", "total_invoices"],
                labels={"gstin": "GSTIN", "compliance_score": "Score"},
            )
            fig_h.update_layout(
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                font_color="white", showlegend=False, height=520,
            )
            st.plotly_chart(fig_h, use_container_width=True)

        with col_ml:
            st.subheader("🤖 ML Risk Probability")
            if "high_risk_probability" in df_v.columns and df_v["high_risk_probability"].notna().any():
                df_ml_chart = df_v.dropna(subset=["high_risk_probability"]) \
                                   .sort_values("high_risk_probability", ascending=True)
                fig_ml = px.bar(
                    df_ml_chart,
                    y="gstin", x="high_risk_probability",
                    color="high_risk_probability",
                    color_continuous_scale=["#27AE60", "#F39C12", "#E74C3C"],
                    range_color=[0, 1],
                    orientation="h",
                    text=df_ml_chart["high_risk_probability"].apply(lambda v: f"{float(v):.0%}"),
                    labels={"gstin": "GSTIN", "high_risk_probability": "P(High Risk)"},
                )
                fig_ml.update_layout(
                    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                    font_color="white", showlegend=False, height=520,
                )
                st.plotly_chart(fig_ml, use_container_width=True)
            else:
                st.info("ML predictions not available.")

        # ── Unified Table ─────────────────────────────────────────────────────
        st.divider()
        st.subheader("📋 Full Vendor Risk Table")

        df_table = df_v.copy()
        df_table["mismatch_rate"]         = df_table["mismatch_rate"].apply(lambda v: f"{float(v or 0):.1f}%")
        df_table["itc_at_risk"]           = df_table["itc_at_risk"].apply(lambda v: fmt_inr(float(v or 0)))
        df_table["high_risk_probability"] = df_table["high_risk_probability"].apply(
            lambda v: f"{float(v):.0%}" if v is not None else "—")
        df_table["model_confidence"]      = df_table["model_confidence"].apply(
            lambda v: f"{float(v):.0%}" if v is not None else "—")

        show_cols = {
            "gstin":                 "GSTIN",
            "name":                  "Vendor Name",
            "total_invoices":        "Total Invoices",
            "mismatch_count":        "Mismatches",
            "mismatch_rate":         "Mismatch Rate",
            "itc_at_risk":           "ITC at Risk",
            "avg_risk_score":        "Avg Risk Score",
            "compliance_score":      "Compliance Score",
            "risk_tier":             "Rule-Based Tier",
            "high_risk_probability": "ML P(High Risk)",
            "risk_label_predicted":  "ML Predicted Tier",
            "model_confidence":      "ML Confidence",
        }
        existing = [c for c in show_cols if c in df_table.columns]
        df_display = df_table[existing].rename(columns=show_cols)
        st.dataframe(df_display, use_container_width=True, hide_index=True)

        # ── Vendor Drill-Down ─────────────────────────────────────────────────
        st.divider()
        st.subheader("🔎 Vendor Deep Dive")
        sel_gstin = st.selectbox("Select Supplier GSTIN", df_v["gstin"].tolist())
        if sel_gstin:
            vrow = df_v[df_v["gstin"] == sel_gstin].iloc[0].to_dict()
            ml_row = next((r for r in (preds or []) if r["gstin"] == sel_gstin), None)

            d1, d2 = st.columns(2)
            with d1:
                st.markdown("**Rule-Based Metrics**")
                st.metric("Compliance Score", f"{vrow.get('compliance_score', 0):.1f}")
                st.metric("Risk Tier",        vrow.get("risk_tier", "—"))
                st.metric("Total Invoices",   vrow.get("total_invoices", 0))
                st.metric("Mismatches",       vrow.get("mismatch_count", 0))
                st.metric("Mismatch Rate",    f"{float(vrow.get('mismatch_rate') or 0):.1f}%")
                st.metric("ITC at Risk",      fmt_inr(float(vrow.get("itc_at_risk") or 0)))
            with d2:
                st.markdown("**ML Model Insights**")
                if ml_row:
                    prob = ml_row.get("high_risk_probability", 0) or 0
                    st.metric("P(High Risk)",    f"{prob:.1%}")
                    st.metric("Predicted Tier",  ml_row.get("risk_label_predicted", "—"))
                    st.metric("Model Confidence",f"{float(ml_row.get('model_confidence') or 0):.1%}")
                    st.markdown("**Feature drivers:**")
                    for f in (ml_row.get("top_risk_factors") or []):
                        icon = "🔺" if f["direction"] == "increasing_risk" else "🔻"
                        st.markdown(f"{icon} `{f['feature']}` → {f['contribution']:+.3f}")
                else:
                    st.info("No ML prediction available for this vendor.")

            # Show flagged invoices
            vdata = fetch(f"/vendor-risk/{sel_gstin}")
            if vdata and vdata.get("mismatch_invoices"):
                mis_inv = [m for m in vdata["mismatch_invoices"] if m.get("invoice_id")]
                if mis_inv:
                    st.markdown("**Flagged Invoices:**")
                    st.dataframe(pd.DataFrame(mis_inv), use_container_width=True, hide_index=True)


# ════════════════════════════════════════════════════════════════════════════════
# PAGE: AUDIT TRAIL
# ════════════════════════════════════════════════════════════════════════════════

elif page == "📋 Audit Trail":
    st.title("📋 Invoice Audit Trail")
    st.markdown(
        "Multi-hop graph traversal: Buyer → Invoice → Supplier → Returns → IRN → EWayBill"
    )

    invoice_id = st.text_input(
        "Enter Invoice ID",
        placeholder="e.g., INV001",
        max_chars=20,
    ).strip().upper()

    if invoice_id:
        trail = fetch(f"/audit-trail/{invoice_id}")

        if not trail:
            st.error(f"Invoice `{invoice_id}` not found in graph.")
        else:
            # ── Header KPIs ──────────────────────────────────────────────────
            risk_tier = trail.get("risk_tier", "Low")
            risk_color = RISK_COLORS.get(risk_tier, "#888")
            st.markdown(
                f"### Invoice `{invoice_id}` "
                f"<span style='color:{risk_color}; font-size:1.1rem;'>"
                f"● {risk_tier} Risk</span>",
                unsafe_allow_html=True,
            )

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Invoice Value",  fmt_inr(trail.get("invoice_value") or 0))
            c2.metric("Tax (IGST)",     fmt_inr(trail.get("igst") or 0))
            c3.metric("Risk Score",     trail.get("risk_score") or 0)
            c4.metric("Filing Period",  trail.get("filing_period") or "-")

            st.divider()

            # ── Graph Node Status ────────────────────────────────────────────
            col_a, col_b = st.columns(2)

            with col_a:
                st.subheader("Document Chain Status")

                def status_row(label: str, present: bool, detail: str = ""):
                    icon = "✅" if present else "❌"
                    st.markdown(f"{icon} **{label}** {detail}")

                status_row("In GSTR-1",   bool(trail.get("in_gstr1")),   f"(Supplier filing)")
                status_row("In GSTR-2B",  bool(trail.get("in_gstr2b")),  f"(Buyer claim)")
                status_row("GSTR-3B Filed",
                           bool(trail.get("gstr3b_filing_date")),
                           f"— {trail.get('gstr3b_filing_date') or ''}")
                status_row("IRN Present",
                           bool(trail.get("irn")),
                           f"— {trail.get('irn') or ''}")
                status_row("E-Way Bill",
                           bool(trail.get("ewb_number")),
                           f"— {trail.get('ewb_number') or ''}")

            with col_b:
                st.subheader("Parties")
                st.markdown(f"**Supplier:** {trail.get('supplier_name') or '-'}")
                st.markdown(f"GSTIN: `{trail.get('supplier_gstin') or '-'}`")
                st.divider()
                st.markdown(f"**Buyer:** {trail.get('buyer_name') or '-'}")
                st.markdown(f"GSTIN: `{trail.get('buyer_gstin') or '-'}`")

            # ── Explainability ───────────────────────────────────────────────
            st.divider()
            st.subheader("🧠 Audit Explanation")
            explanation = trail.get("explanation")
            if explanation:
                mismatch_type = trail.get("mismatch_type", "N/A")
                label_map = {
                    "claimed_not_in_gstr1": "🔴 ITC Claimed — Supplier GSTR-1 Missing",
                    "missing_gstr3b":       "🔴 GSTR-1 Filed — GSTR-3B Not Paid",
                    "tax_amount_mismatch":  "🟠 Tax Amount Discrepancy",
                    "missing_irn":          "🟠 e-Invoice IRN Missing",
                }
                st.markdown(f"**Root Cause:** `{label_map.get(mismatch_type, mismatch_type)}`")
                st.info(explanation)
            else:
                st.success("No mismatches detected on this invoice.")

            with st.expander("Raw Graph Data"):
                st.json(trail)


# ════════════════════════════════════════════════════════════════════════════════
# PAGE: GRAPH VIEW
# ════════════════════════════════════════════════════════════════════════════════

elif page == "🕸️ Graph View":
    st.title("🕸️ Knowledge Graph Explorer")
    st.markdown(
        "Interactive multi-hop traversal: select any mismatch invoice to see "
        "its full document chain rendered as a knowledge graph."
    )

    # ── Invoice selector ─────────────────────────────────────────────────────
    mm_data = fetch("/mismatches")
    if not mm_data:
        st.warning("No mismatch data available. Run reconciliation first.")
        st.stop()

    df_mm_g = pd.DataFrame(mm_data)
    inv_options = df_mm_g["invoice_id"].tolist()

    col_sel, col_info = st.columns([2, 3])
    with col_sel:
        sel_inv = st.selectbox("Pick a mismatch invoice", inv_options,
                               key="graph_inv_select")
        show_all = st.toggle("Show clean invoices too", value=False)

    trail = fetch(f"/audit-trail/{sel_inv}")

    if not trail:
        st.error(f"Could not load audit trail for {sel_inv}")
        st.stop()

    with col_info:
        risk_tier = trail.get("risk_tier", "Low")
        risk_color = RISK_COLORS.get(risk_tier, "#888")
        st.markdown(f"**Invoice:** `{sel_inv}`  "
                    f"<span style='color:{risk_color}'>● {risk_tier} Risk</span>  "
                    f"| Score: **{trail.get('risk_score', 0)}** "
                    f"| Period: **{trail.get('filing_period', '-')}**",
                    unsafe_allow_html=True)
        st.markdown(
            f"**Supplier:** {trail.get('supplier_name') or trail.get('supplier_gstin', '-')}  \n"
            f"**Buyer:** {trail.get('buyer_name') or trail.get('buyer_gstin', '-')}"
        )

    st.divider()

    # ── Build NetworkX graph ──────────────────────────────────────────────────
    G = nx.DiGraph()

    # node metadata: id → (label, node_type, color)
    nodes_meta: dict[str, dict] = {}

    def add_node(node_id: str, label: str, ntype: str, color: str):
        G.add_node(node_id)
        nodes_meta[node_id] = {"label": label, "type": ntype, "color": color}

    def add_edge(src: str, dst: str, rel: str):
        G.add_edge(src, dst, rel=rel)

    # Core nodes
    inv_node    = f"INV:{sel_inv}"
    sup_gstin   = trail.get("supplier_gstin", "Unknown")
    buy_gstin   = trail.get("buyer_gstin", "Unknown")
    sup_name    = trail.get("supplier_name") or sup_gstin
    buy_name    = trail.get("buyer_name")    or buy_gstin
    sup_node    = f"SUP:{sup_gstin}"
    buy_node    = f"BUY:{buy_gstin}"

    add_node(inv_node, sel_inv, "Invoice",   "#4FC3F7")
    add_node(sup_node, f"Supplier\n{sup_gstin[-6:]}", "Taxpayer", "#81C784")
    add_node(buy_node, f"Buyer\n{buy_gstin[-6:]}",    "Taxpayer", "#FFB74D")

    add_edge(sup_node, inv_node, "ISSUED")
    add_edge(inv_node, buy_node, "BILLED_TO")

    # GSTR-1 Return
    in_gstr1 = bool(trail.get("in_gstr1"))
    gstr1_node = f"R1:{sup_gstin[:8]}"
    add_node(gstr1_node,
             "GSTR-1" + ("\n✅ Filed" if in_gstr1 else "\n❌ Missing"),
             "Return",
             "#4CAF50" if in_gstr1 else "#E53935")
    add_edge(sup_node, gstr1_node, "FILED")
    add_edge(gstr1_node, inv_node, "COVERS")

    # GSTR-2B (buyer claim)
    in_gstr2b = bool(trail.get("in_gstr2b"))
    gstr2b_node = f"2B:{buy_gstin[:8]}"
    add_node(gstr2b_node,
             "GSTR-2B" + ("\n✅ Claimed" if in_gstr2b else "\n⚠ Not claimed"),
             "Return",
             "#26A69A" if in_gstr2b else "#FFA726")
    add_edge(buy_node, gstr2b_node, "CLAIMED_IN")
    add_edge(gstr2b_node, inv_node, "REFERENCES")

    # GSTR-3B Return
    gstr3b_date = trail.get("gstr3b_filing_date")
    gstr3b_node = f"3B:{sup_gstin[:8]}"
    add_node(gstr3b_node,
             "GSTR-3B" + (f"\n✅ {gstr3b_date}" if gstr3b_date else "\n❌ Missing"),
             "Return",
             "#66BB6A" if gstr3b_date else "#E53935")
    add_edge(sup_node, gstr3b_node, "FILED")

    # IRN
    irn_val = trail.get("irn")
    irn_node = f"IRN:{sel_inv}"
    add_node(irn_node,
             "e-Invoice\n" + (f"✅ {str(irn_val)[:8]}…" if irn_val else "❌ Missing"),
             "IRN",
             "#AB47BC" if irn_val else "#E53935")
    add_edge(inv_node, irn_node, "HAS_IRN")

    # E-Way Bill
    ewb_num = trail.get("ewb_number")
    ewb_node = f"EWB:{sel_inv}"
    add_node(ewb_node,
             "e-Way Bill\n" + (f"✅ {str(ewb_num)[:12]}" if ewb_num else "⚠ N/A"),
             "EWayBill",
             "#78909C" if ewb_num else "#90A4AE")
    add_edge(inv_node, ewb_node, "HAS_EWB")

    # ── Compute layout ────────────────────────────────────────────────────────
    pos = nx.spring_layout(G, seed=7, k=2.5)

    # ── Plotly traces ─────────────────────────────────────────────────────────
    # Edge traces
    edge_x, edge_y, mid_x, mid_y, edge_labels = [], [], [], [], []
    for src, dst, data in G.edges(data=True):
        x0, y0 = pos[src]
        x1, y1 = pos[dst]
        edge_x += [x0, x1, None]
        edge_y += [y0, y1, None]
        mid_x.append((x0 + x1) / 2)
        mid_y.append((y0 + y1) / 2)
        edge_labels.append(data.get("rel", ""))

    edge_trace = go.Scatter(
        x=edge_x, y=edge_y, mode="lines",
        line=dict(width=1.5, color="#555"),
        hoverinfo="none",
        showlegend=False,
    )

    annotation_traces = go.Scatter(
        x=mid_x, y=mid_y,
        mode="text",
        text=edge_labels,
        textfont=dict(size=9, color="#aaa"),
        hoverinfo="none",
        showlegend=False,
    )

    # Node traces grouped by type
    node_types = sorted(set(v["type"] for v in nodes_meta.values()))
    node_traces = []
    for ntype in node_types:
        ids = [n for n, m in nodes_meta.items() if m["type"] == ntype]
        nx_arr = [pos[n][0] for n in ids]
        ny_arr = [pos[n][1] for n in ids]
        colors  = [nodes_meta[n]["color"] for n in ids]
        labels  = [nodes_meta[n]["label"] for n in ids]
        hover   = [f"{nodes_meta[n]['type']}: {n}" for n in ids]

        node_traces.append(go.Scatter(
            x=nx_arr, y=ny_arr,
            mode="markers+text",
            text=labels,
            textposition="top center",
            textfont=dict(size=10, color="white"),
            hovertext=hover,
            hoverinfo="text",
            name=ntype,
            marker=dict(
                size=28,
                color=colors,
                line=dict(width=2, color="white"),
                opacity=0.92,
            ),
        ))

    fig_g = go.Figure(
        data=[edge_trace, annotation_traces] + node_traces,
        layout=go.Layout(
            title=dict(
                text=f"Knowledge Graph — Invoice {sel_inv}",
                font=dict(size=16, color="white"),
            ),
            showlegend=True,
            hovermode="closest",
            height=560,
            margin=dict(b=20, l=5, r=5, t=50),
            paper_bgcolor="#0e1117",
            plot_bgcolor="#0e1117",
            xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            legend=dict(
                bgcolor="rgba(20,20,30,0.8)",
                bordercolor="#444",
                borderwidth=1,
                font=dict(color="white"),
            ),
        ),
    )

    st.plotly_chart(fig_g, use_container_width=True)

    # ── Legend / explanation ─────────────────────────────────────────────────
    st.divider()
    leg1, leg2 = st.columns(2)
    with leg1:
        st.markdown("##### Node Types")
        for ntype, color in [
            ("Invoice",   "#4FC3F7"),
            ("Taxpayer",  "#81C784 / #FFB74D"),
            ("Return",    "#4CAF50 (filed) / #E53935 (missing)"),
            ("IRN",       "#AB47BC (present) / #E53935 (missing)"),
            ("EWayBill",  "#78909C"),
        ]:
            st.markdown(f"🔵 **{ntype}**")
    with leg2:
        st.markdown("##### Mismatch Summary")
        mtype = trail.get("mismatch_type", "none")
        score = trail.get("risk_score", 0)
        tier  = trail.get("risk_tier", "Low")
        st.markdown(f"- **Mismatch:** `{mtype}`")
        st.markdown(f"- **Risk Score:** {score}")
        st.markdown(f"- **Risk Tier:** `{tier}`")
        exp = trail.get("explanation", "No explanation.")
        st.info(exp)


# ════════════════════════════════════════════════════════════════════════════════
# PAGE: ML INSIGHTS
# ════════════════════════════════════════════════════════════════════════════════

elif page == "🤖 ML Insights":
    st.title("🤖 ML Predictive Intelligence")
    st.markdown(
        "Three ML models running on live graph data to go beyond rule-based detection: \n"
        "**Logistic Regression** (vendor risk probability) | "
        "**Isolation Forest** (invoice anomaly detection) | "
        "**Linear Trend** (period-over-period compliance trajectory)"
    )

    ml_tab1, ml_tab2, ml_tab3 = st.tabs([
        "🎯 Vendor Risk Predictor",
        "🔵 Anomaly Detection",
        "📈 Compliance Trends",
    ])

    # ─ TAB 1: Logistic Regression Vendor Predictions ─────────────────────────────
    with ml_tab1:
        st.subheader("🎯 Logistic Regression — Vendor High-Risk Probability")
        st.caption(
            "9 graph-derived features → probability that a vendor is non-compliant. "
            "Feature contributions explain each prediction (like SHAP)."
        )
        with st.spinner("Running logistic regression on graph features…"):
            preds = fetch("/ml/vendor-predictions")

        if not preds:
            st.warning("ML prediction unavailable. Ensure API is running.")
        else:
            df_p = pd.DataFrame(preds)
            k1, k2, k3 = st.columns(3)
            k1.metric("🔴 Predicted High-Risk",
                      len(df_p[df_p["risk_label_predicted"] == "High"]))
            k2.metric("🟠 Predicted Medium",
                      len(df_p[df_p["risk_label_predicted"] == "Medium"]))
            k3.metric("✅ Predicted Compliant",
                      len(df_p[df_p["risk_label_predicted"] == "Low"]))

            st.divider()
            df_chart = df_p.sort_values("high_risk_probability", ascending=True).tail(20)
            fig_prob = px.bar(
                df_chart,
                x="high_risk_probability",
                y="gstin",
                color="high_risk_probability",
                color_continuous_scale=["#27AE60", "#F39C12", "#E74C3C"],
                orientation="h",
                range_color=[0, 1],
                text=df_chart["high_risk_probability"].apply(lambda v: f"{v:.0%}"),
                title="Top 20 Vendors by Predicted Risk Probability",
                labels={"high_risk_probability": "P(High Risk)", "gstin": "Supplier GSTIN"},
            )
            fig_prob.update_layout(
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                font_color="white", height=500, showlegend=False,
            )
            st.plotly_chart(fig_prob, use_container_width=True)

            st.subheader("All Vendor Predictions")
            show_cols = ["gstin", "name", "compliance_score", "total_invoices",
                         "mismatch_rate", "high_risk_probability",
                         "risk_label_predicted", "model_confidence"]
            df_show = df_p[show_cols].copy()
            df_show["mismatch_rate"]        = df_show["mismatch_rate"].apply(lambda v: f"{float(v or 0):.1%}")
            df_show["high_risk_probability"] = df_show["high_risk_probability"].apply(lambda v: f"{float(v or 0):.1%}")
            df_show["model_confidence"]      = df_show["model_confidence"].apply(lambda v: f"{float(v or 0):.1%}")
            df_show.columns = ["GSTIN", "Name", "Compliance Score", "Invoices",
                                "Mismatch Rate", "P(High Risk)", "Predicted Tier", "Confidence"]
            st.dataframe(df_show, use_container_width=True, hide_index=True)

            st.divider()
            st.subheader("🔎 Feature Explainability")
            sel_gstin = st.selectbox("Select vendor to explain",
                                     df_p["gstin"].tolist(), key="ml_v_explain")
            if sel_gstin:
                row_p = next((r for r in preds if r["gstin"] == sel_gstin), None)
                if row_p:
                    c1, c2 = st.columns(2)
                    with c1:
                        st.metric("P(High Risk)", f"{row_p['high_risk_probability']:.1%}")
                        st.metric("Confidence",   f"{row_p['model_confidence']:.1%}")
                        st.metric("Predicted",     row_p["risk_label_predicted"])
                    with c2:
                        st.markdown("**Top 3 driving features:**")
                        for f in (row_p.get("top_risk_factors") or []):
                            icon = "🔺" if f["direction"] == "increasing_risk" else "🔻"
                            st.markdown(f"{icon} `{f['feature']}` — "
                                        f"value: **{f['raw_value']:.4f}** "
                                        f"(impact: {f['contribution']:+.3f})")

    # ─ TAB 2: Isolation Forest Anomaly Detection ─────────────────────────────
    with ml_tab2:
        st.subheader("🔵 Isolation Forest — Invoice Anomaly Detection")
        st.caption(
            "Statistically unusual invoices surfaced even before rule-based flags. "
            "Catches circular billing, value stuffing, and split-invoice patterns."
        )
        only_anomalies = st.toggle("Show only anomalous invoices", value=True)
        with st.spinner("Running Isolation Forest on all invoices…"):
            anoms = fetch("/ml/anomalies",
                          {"only_flagged": "true" if only_anomalies else "false"})

        if not anoms:
            st.warning("No anomaly results.")
        else:
            df_a = pd.DataFrame(anoms)
            n_anom = int(df_a["is_anomaly"].sum()) if "is_anomaly" in df_a else 0
            a1, a2, a3 = st.columns(3)
            a1.metric("🔵 Anomalies Flagged", n_anom)
            a2.metric("📦 Invoices Scanned", len(df_a))
            a3.metric("📊 Anomaly Rate", f"{n_anom / max(len(df_a), 1):.1%}")

            st.divider()
            fig_scat = px.scatter(
                df_a,
                x="invoice_value", y="anomaly_score",
                color="is_anomaly",
                color_discrete_map={True: "#E74C3C", False: "#27AE60"},
                size="total_tax", size_max=18,
                hover_data=["invoice_id", "supplier_gstin", "tax_ratio", "filing_period"],
                title="Invoice Value vs Anomaly Score (larger bubble = more tax)",
                labels={"invoice_value": "Invoice Value (₹)",
                        "anomaly_score": "Anomaly Score", "is_anomaly": "Anomalous"},
            )
            fig_scat.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                                   plot_bgcolor="rgba(0,0,0,0)",
                                   font_color="white", height=420)
            st.plotly_chart(fig_scat, use_container_width=True)

            df_a_show = df_a.copy()
            df_a_show["invoice_value"] = df_a_show["invoice_value"].apply(
                lambda v: fmt_inr(float(v or 0)))
            df_a_show["tax_ratio"] = df_a_show["tax_ratio"].apply(
                lambda v: f"{float(v or 0)*100:.1f}%")
            df_a_show["anomaly_score"] = df_a_show["anomaly_score"].apply(
                lambda v: f"{float(v or 0):.3f}")
            df_a_show["anomaly_reasons"] = df_a_show["anomaly_reasons"].apply(
                lambda r: "; ".join(r) if isinstance(r, list) else (r or ""))
            st.dataframe(
                df_a_show[["invoice_id", "supplier_gstin", "invoice_value",
                            "tax_ratio", "anomaly_score", "is_anomaly",
                            "anomaly_reasons", "filing_period"]],
                use_container_width=True, hide_index=True,
            )

    # ─ TAB 3: Period Trend Analysis ─────────────────────────────────────
    with ml_tab3:
        st.subheader("📈 Period-over-Period Compliance Trend")
        st.caption(
            "Linear slope of each vendor’s mismatch rate detects Improving / "
            "Stable / Deteriorating trajectories. Positive slope = getting worse."
        )
        with st.spinner("Computing compliance trends…"):
            trend_data = fetch("/ml/trends")

        if not trend_data:
            st.warning("Trend data unavailable.")
        else:
            vt = trend_data.get("vendor_trends", [])
            pt = trend_data.get("portfolio_trend", [])

            if pt:
                df_port = pd.DataFrame(pt)
                p1, p2 = st.columns(2)
                with p1:
                    fig_mr = px.line(df_port, x="period", y="mismatch_rate",
                                     markers=True,
                                     title="Portfolio Mismatch Rate by Period",
                                     color_discrete_sequence=["#F39C12"])
                    fig_mr.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                                         plot_bgcolor="rgba(0,0,0,0)",
                                         font_color="white")
                    st.plotly_chart(fig_mr, use_container_width=True)
                with p2:
                    fig_itc = px.bar(df_port, x="period", y="itc_at_risk",
                                     title="ITC at Risk (₹) by Period",
                                     color_discrete_sequence=["#E74C3C"])
                    fig_itc.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                                          plot_bgcolor="rgba(0,0,0,0)",
                                          font_color="white")
                    st.plotly_chart(fig_itc, use_container_width=True)

            st.divider()
            if vt:
                df_vt = pd.DataFrame(vt)
                TRAJ = {"Deteriorating": "#E74C3C",
                        "Stable":         "#F39C12",
                        "Improving":      "#27AE60"}
                t1, t2, t3 = st.columns(3)
                t1.metric("📉 Deteriorating",
                          len(df_vt[df_vt["trajectory"] == "Deteriorating"]))
                t2.metric("↔️ Stable",
                          len(df_vt[df_vt["trajectory"] == "Stable"]))
                t3.metric("📈 Improving",
                          len(df_vt[df_vt["trajectory"] == "Improving"]))

                fig_sl = px.bar(
                    df_vt.sort_values("slope", ascending=False).head(25),
                    x="gstin", y="slope",
                    color="trajectory",
                    color_discrete_map=TRAJ,
                    title="Vendor Mismatch Rate Slope (positive = deteriorating)",
                    text="trajectory",
                    labels={"slope": "Trend Slope", "gstin": "Supplier GSTIN"},
                )
                fig_sl.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                                     plot_bgcolor="rgba(0,0,0,0)",
                                     font_color="white", height=420,
                                     xaxis_tickangle=45)
                st.plotly_chart(fig_sl, use_container_width=True)

                st.subheader("Vendor Period Breakdown")
                sel_v = st.selectbox("Select vendor",
                                     [r["gstin"] for r in vt],
                                     key="ml_trend_v")
                if sel_v:
                    vrow = next((r for r in vt if r["gstin"] == sel_v), None)
                    if vrow and vrow.get("periods"):
                        df_vd = pd.DataFrame(vrow["periods"])
                        fig_vl = px.line(
                            df_vd, x="period", y="mismatch_rate",
                            markers=True,
                            title=f"{sel_v} — {vrow['trajectory']}",
                            color_discrete_sequence=[TRAJ.get(vrow['trajectory'], '#aaa')],
                        )
                        fig_vl.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                                             plot_bgcolor="rgba(0,0,0,0)",
                                             font_color="white")
                        st.plotly_chart(fig_vl, use_container_width=True)
                        st.dataframe(df_vd, use_container_width=True, hide_index=True)


# ════════════════════════════════════════════════════════════════════════════════
# PAGE: ADMIN
# ════════════════════════════════════════════════════════════════════════════════

elif page == "⚙️ Admin":
    st.title("⚙️ Admin Controls")
    st.markdown(
        "Trigger data pipeline stages. "
        "These operations write to the Neo4j graph — results are immediately "
        "visible in all other dashboard sections."
    )

    st.subheader("Pipeline Steps")
    col_a, col_b = st.columns(2)

    with col_a:
        st.markdown("#### 1. Data Ingestion")
        st.markdown(
            "Reads all CSV files and loads nodes + relationships into Neo4j. "
            "Safe to re-run (uses MERGE — idempotent)."
        )
        if st.button("▶ Run Ingestion", type="primary"):
            with st.spinner("Running ingestion..."):
                result = post("/admin/ingest")
            if result:
                st.success("Ingestion complete!")
                st.json(result)

    with col_b:
        st.markdown("#### 2. Reconciliation Engine")
        st.markdown(
            "Runs all mismatch detectors, scores risk, generates explanations, "
            "and updates vendor compliance scores."
        )
        if st.button("▶ Run Reconciliation", type="primary"):
            with st.spinner("Running reconciliation engine..."):
                result = post("/admin/reconcile")
            if result:
                st.success("Reconciliation complete!")
                st.json(result)

    st.divider()
    st.subheader("System Health")
    health = fetch("/health")
    if health:
        st.success(f"API is healthy: `{health}`")
    else:
        st.error("API unreachable.")

    st.markdown("##### Quick Start Guide")
    st.code(
        """
# Step 1: Start Neo4j (Docker or Desktop)
# Step 2: Start API
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000

# Step 3: Start Dashboard (this app)
streamlit run dashboard/app.py

# Step 4: Click 'Run Ingestion' then 'Run Reconciliation'
        """,
        language="bash",
    )
