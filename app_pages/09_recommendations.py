"""Page 9: Business Recommendations — 14 Evidence-Based Fintech Action Plans."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app_utils import get_core_data, get_full_anomaly_results
from src.analytics_engine import export_dataframe_to_csv_bytes
from src.insights_generator import generate_evidence_based_insights


core = get_core_data()
anomalies = get_full_anomaly_results()
insights = generate_evidence_based_insights(core["enriched"], core["payment_attempts"], anomalies)

with st.container(horizontal=True, vertical_alignment="center"):
    st.caption(
        "14 evidence-based fintech insights computed directly from the full 150,000-transaction PayPulse warehouse. "
        "Associations are clearly distinguished from causal claims."
    )
    st.download_button(
        "Export recommendations matrix (CSV)",
        data=export_dataframe_to_csv_bytes(pd.DataFrame(insights)),
        file_name="paypulse_business_recommendations.csv",
        mime="text/csv",
        icon=":material/download:",
    )

priorities = ["All Priorities", "P0 – Critical", "P1 – High", "P2 – Medium"]
sel_prio = st.segmented_control(
    "Filter by priority",
    options=priorities,
    default="All Priorities",
    required=True,
)

shown = insights if sel_prio == "All Priorities" else [i for i in insights if i["priority"] == sel_prio]

# Summary KPI counts
p0_n = sum(1 for i in insights if i["priority"].startswith("P0"))
p1_n = sum(1 for i in insights if i["priority"].startswith("P1"))
p2_n = sum(1 for i in insights if i["priority"].startswith("P2"))

with st.grid(4, gap="medium"):
    st.metric("Total evidence-based insights", f"{len(insights)}", border=True, height="stretch")
    st.metric("P0 – Critical initiatives", f"{p0_n}", border=True, height="stretch")
    st.metric("P1 – High priority", f"{p1_n}", border=True, height="stretch")
    st.metric("P2 – Medium priority", f"{p2_n}", border=True, height="stretch")

for ins in shown:
    prio_color = "red" if ins["priority"].startswith("P0") else ("orange" if ins["priority"].startswith("P1") else "blue")
    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown(f"### {ins['id']} · {ins['title']}")
            st.badge(ins["priority"], color=prio_color)
            st.badge(ins["domain"], color="gray")

        st.markdown(f"**Quantified Metric:** `{ins['metric']}`")
        c1, c2 = st.columns(2)
        with c1:
            st.markdown(f"**Supporting Analysis:** {ins['supporting_analysis']}")
            st.markdown(f"**Business Interpretation:** {ins['business_interpretation']}")
            st.markdown(f"**Potential Operational Issue:** {ins['operational_issue']}")
        with c2:
            st.markdown(f"**Recommended Action:** {ins['recommended_action']}")
            st.markdown(f"**KPI to Monitor:** {ins['monitoring_kpi']}")
