
import streamlit as st
import pandas as pd
import numpy as np
from pathlib import Path
from io import BytesIO
from report_engine import build_report

st.set_page_config(page_title="Kafaa OE Assessment — Clean", layout="wide")
st.title("Kafaa OE Assessment (Clean Build)")
st.caption("A focused, stable build covering Financials → Product Selection → VSM Charter → Export.")

# --- Workspace controls ---
with st.sidebar:
    st.header("Workspace")
    ws_name = st.text_input("Name", value=st.session_state.get("ws_name","workspace"))
    st.session_state["ws_name"] = ws_name
    if st.button("💾 Save"):
        data = st.session_state.get("saved_state", {})
        Path("exports/workspaces").mkdir(parents=True, exist_ok=True)
        p = Path("exports/workspaces")/f"{ws_name}.json"
        import json
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        st.success(f"Saved workspace → {p}")
    if st.button("🔄 Load"):
        import json, glob
        p = Path("exports/workspaces")/f"{ws_name}.json"
        if p.exists():
            st.session_state["saved_state"] = json.loads(p.read_text(encoding="utf-8"))
            st.experimental_rerun()
        else:
            st.warning("No saved file for this name yet.")

tabs = st.tabs(["Collection","Assessment","Selection","Charter","Export"])

# --- Collection ---
with tabs[0]:
    st.subheader("01 — Data Collection")
    client_name = st.text_input("Client name (English)", value=st.session_state.get("client_name",""))
    logo_file = st.file_uploader("Client logo (PNG/JPG, optional)", type=["png","jpg","jpeg"])
    if logo_file is not None:
        st.session_state["client_logo_bytes"] = logo_file.getvalue()
        st.image(logo_file, width=160)
    st.session_state["client_name"] = client_name
    st.info("Tip: Fill Financials and Product Selection in the next tabs; these flow into the Charter and the export.")

# --- Financial Assessment ---
with tabs[1]:
    st.subheader("02 — Financial Assessment")
    st.write("Enter one row per year. You can paste from Excel; headers must match.")
    cols = ["Year","Revenue","COGS","Depreciation","G&A","Financial Expenses","Inventory","Current Assets","Current Liabilities",
            "Sales Target","Budgeted COGS","Budgeted G&A","Budgeted Depreciation","Budgeted Financial Expenses","Targeted Profit",
            "Targeted Profit Margin %","Cash (optional)"]
    if "fin_df" not in st.session_state:
        st.session_state["fin_df"] = pd.DataFrame([{c: (0 if c not in ["Year","Targeted Profit Margin %","Cash (optional)"] else ("" if c!="Year" else pd.Timestamp.now().year))} for c in cols]).T.T
    fin_df = st.data_editor(st.session_state["fin_df"], num_rows="dynamic", use_container_width=True, key="fin_editor")

    # Compute metrics for the latest filled row (or all rows)
    def compute_row(r: pd.Series):
        revenue = float(r.get("Revenue",0) or 0)
        cogs = float(r.get("COGS",0) or 0)
        dep = float(r.get("Depreciation",0) or 0)
        ga = float(r.get("G&A",0) or 0)
        finexp = float(r.get("Financial Expenses",0) or 0)
        ca = float(r.get("Current Assets",0) or 0)
        cl = float(r.get("Current Liabilities",0) or 1e-9)
        inv = float(r.get("Inventory",0) or 0)
        sales_target = float(r.get("Sales Target", revenue) or revenue)
        bud_cogs = float(r.get("Budgeted COGS", cogs) or cogs)
        bud_ga = float(r.get("Budgeted G&A", ga) or ga)
        bud_dep = float(r.get("Budgeted Depreciation", dep) or dep)
        bud_fin = float(r.get("Budgeted Financial Expenses", finexp) or finexp)
        tgt_profit_abs = r.get("Targeted Profit", None)
        tgt_margin_pct = r.get("Targeted Profit Margin %", None)
        try:
            tgt_margin = float(tgt_margin_pct)/100.0 if tgt_margin_pct not in (None,"") else None
        except Exception:
            tgt_margin = None
        if tgt_profit_abs in (None,"") and tgt_margin is not None:
            target_profit = sales_target * tgt_margin
        else:
            target_profit = float(tgt_profit_abs or 0)

        profit = revenue - cogs - dep - ga - finexp
        profit_margin = (profit / revenue) if revenue else np.nan

        quick_ratio = (ca - inv) / cl if cl else np.nan
        cash_opt = r.get("Cash (optional)", None)
        cash_ratio = (float(cash_opt)/cl) if (cash_opt not in (None,"") and cl) else np.nan

        allowed_total_cost = sales_target - target_profit
        planned_total_cost = bud_cogs + bud_ga + bud_dep + bud_fin
        cost_reduction_target = max(0.0, planned_total_cost - allowed_total_cost)

        return pd.Series({
            "Profit": profit,
            "Profit Margin": profit_margin,
            "Quick Ratio": quick_ratio,
            "Cash Ratio": cash_ratio,
            "Planned Total Cost": planned_total_cost,
            "Allowed Total Cost": allowed_total_cost,
            "Cost Reduction Target": cost_reduction_target
        })

    if len(fin_df)>0:
        metrics = fin_df.apply(compute_row, axis=1)
        show = pd.concat([fin_df, metrics], axis=1)
        st.dataframe(show, use_container_width=True)
        # Store essentials for other tabs
        st.session_state["fin_last"] = metrics.iloc[-1].to_dict()
        st.session_state["cr_targets"] = list(metrics["Cost Reduction Target"].fillna(0).values)
        st.session_state["profit_margin"] = float(metrics["Profit Margin"].iloc[-1] or 0)
        st.session_state["quick_ratio"] = float(metrics["Quick Ratio"].iloc[-1] or 0)

# --- Product Selection ---
with tabs[2]:
    st.subheader("03 — Product Selection")
    st.write("Paste or type multiple products. We score them and pick a Champion automatically (weights editable).")
    ps_cols = ["Product Name","Cost per Unit (SAR)","Profit per Unit","Total Margin / Unit","Total Cost / Unit",
               "Total Quantity (BOX)","Sales (SAR)","Gross-Margin / Unit  (SAR)","Gross Margin 2020 %",
               "Start Quantity in Inventory Jan 2019","End Quantity in Inventory Dec 2019","Days to Inventory Turnover",
               "Manufacturing Time (Hour)","# of Touching Points - Total"]
    if "ps_df" not in st.session_state:
        st.session_state["ps_df"] = pd.DataFrame(columns=ps_cols)
    w_rev = st.slider("Weight — Sales/Revenue", 0, 40, 20)
    w_cost = st.slider("Weight — Cost/Unit (higher cost, bigger savings potential)", 0, 30, 15)
    w_margin_u = st.slider("Weight — Gross Margin / Unit", 0, 30, 15)
    w_qty = st.slider("Weight — Volume (Total Quantity)", 0, 20, 10)
    w_inv_days = st.slider("Weight — Inventory Days (opportunity)", 0, 20, 10)
    w_ct = st.slider("Weight — Manufacturing Time (opportunity)", 0, 20, 10)
    w_touch = st.slider("Weight — Touch Points (complexity)", 0, 20, 10)

    ps_df = st.data_editor(st.session_state["ps_df"], num_rows="dynamic", use_container_width=True, key="ps_editor")

    def norm(col, positive=True):
        s = pd.to_numeric(ps_df[col], errors="coerce")
        if s.dropna().empty:
            return pd.Series([0]*len(ps_df))
        mn, mx = s.min(), s.max()
        if mx - mn == 0:
            out = s.apply(lambda x: 1.0 if not pd.isna(x) else 0.0)
        else:
            out = (s - mn) / (mx - mn)
        if not positive:
            out = 1 - out
        return out.fillna(0.0)

    if len(ps_df)>0:
        score = (
            norm("Sales (SAR)", True) * w_rev +
            norm("Cost per Unit (SAR)", True) * w_cost +
            norm("Gross-Margin / Unit  (SAR)", True) * w_margin_u +
            norm("Total Quantity (BOX)", True) * w_qty +
            norm("Days to Inventory Turnover", True) * w_inv_days +
            norm("Manufacturing Time (Hour)", True) * w_ct +
            norm("# of Touching Points - Total", True) * w_touch
        )
        ps_scored = ps_df.copy()
        ps_scored["Impact Score"] = score
        ps_scored = ps_scored.sort_values("Impact Score", ascending=False)
        st.dataframe(ps_scored, use_container_width=True)
        champion = ps_scored["Product Name"].iloc[0] if len(ps_scored)>0 else ""
        st.success(f"Champion product: **{champion}**")
        st.session_state["champion"] = champion
        st.session_state["ps_scored"] = ps_scored.to_dict(orient="records")

# --- VSM Charter ---
with tabs[3]:
    st.subheader("04 — VSM Charter")
    scope = st.text_area("Scope (area, line, process boundaries)",
                         value=st.session_state.get("scope",""))
    objectives = st.text_area("Objectives (cost, lead-time, quality)",
                              value=st.session_state.get("objectives",""))
    team = st.text_area("Team & stakeholders",
                        value=st.session_state.get("team",""))
    timeline = st.text_area("Timeline (workshop dates, milestones)",
                            value=st.session_state.get("timeline",""))
    # Load financial snapshots
    fin_last = st.session_state.get("fin_last", {})
    st.markdown("**Auto-filled financial snapshot**")
    col1, col2, col3 = st.columns(3)
    col1.metric("Profit margin (current)", f"{(st.session_state.get('profit_margin',np.nan))*100:.1f}%")
    col2.metric("Quick ratio", f"{st.session_state.get('quick_ratio',np.nan):.2f}")
    cr_first = st.session_state.get("cr_targets",[0,0,0])
    col3.metric("Cost reduction target (Y1)", f"{(cr_first[0] if cr_first else 0):,.0f} SAR")

    st.session_state.update({"scope":scope,"objectives":objectives,"team":team,"timeline":timeline})

# --- Export ---
with tabs[4]:
    st.subheader("Export")
    payload = {
        "client_name": st.session_state.get("client_name","Client"),
        "champion": st.session_state.get("champion","—"),
        "financial": {
            "cr_targets": st.session_state.get("cr_targets",[0,0,0]),
            "quick_ratio": st.session_state.get("quick_ratio",np.nan),
            "profit_margin": st.session_state.get("profit_margin",np.nan)
        },
        "charter": {
            "scope": st.session_state.get("scope",""),
            "objectives": st.session_state.get("objectives",""),
            "team": st.session_state.get("team",""),
            "timeline": st.session_state.get("timeline","")
        }
    }
    st.session_state["saved_state"] = payload  # for Save/Load buttons

    st.code(str(payload)[:800])

    tpl = "assets/Kafaa_Template.pptx" if Path("assets/Kafaa_Template.pptx").exists() else None
    if st.button("Generate PPTX"):
        out = f"exports/OE_Assessment_{st.session_state.get('ws_name','workspace')}.pptx"
        build_report(payload, out, tpl)
        st.success(f"Created {out}")
        with open(out, "rb") as f:
            st.download_button("Download PPTX", f, file_name=Path(out).name)

