"""Panel de análisis de costes de nube (Streamlit)."""
from __future__ import annotations
from pathlib import Path
import streamlit as st
import pandas as pd

from cost_analyzer import (load_cur, kpis, group_cost, daily_cost,
                           detect_anomalies, untagged_resources,
                           recommendations, monthly_report)

st.set_page_config(page_title="Costes Cloud", layout="wide")
st.title("☁️ Panel de análisis de costes de nube")

SAMPLE = Path("data/sample_cur.csv")

with st.sidebar:
    st.header("Datos")
    uploaded = st.file_uploader("Importar informe de costes (CSV tipo CUR)", type=["csv"])
    st.divider()
    z_thresh = st.slider("Sensibilidad anomalías (z-score)", 1.0, 4.0, 2.0, 0.1)
    pct_thresh = st.slider("Salto mínimo %", 5, 100, 30, 5) / 100
    snapshot_days = st.slider("Snapshot viejo a partir de (días)", 30, 180, 90, 5)
    if st.button("🔄 Regenerar datos de ejemplo"):
        import generate_sample_data as g
        g.generate()
        st.rerun()

# cargar
if uploaded:
    df = load_cur(uploaded)
else:
    if not SAMPLE.exists():
        import generate_sample_data as g
        g.generate()
    df = load_cur(SAMPLE)
    st.caption(f"Usando datos de ejemplo: `{SAMPLE}` ({len(df)} filas). Sube un CSV para usar datos reales.")

# filtros
services = sorted(df["service"].unique())
sel_services = st.multiselect("Servicios", services, default=services)
df_f = df[df["service"].isin(sel_services)] if sel_services else df

# KPIs
k = kpis(df_f)
c1, c2, c3, c4 = st.columns(4)
c1.metric("Coste total", f"{k['total']:.2f} $")
c2.metric("Recursos", k["resources"])
c3.metric("Coste sin etiquetar", f"{k['untagged_cost']:.2f} $", f"{k['untagged_pct']:.1f}% filas")
daily = daily_cost(df_f)
anom = detect_anomalies(daily, z_thresh=z_thresh, pct_thresh=pct_thresh)
n_anom = int(anom["es_anomalia"].sum())
c4.metric("Anomalías", n_anom)

# tendencia + anomalías
st.subheader("Tendencia de coste diario y anomalías")
chart_df = anom.set_index("date")[["cost", "media_7d"]]
st.line_chart(chart_df)
if n_anom:
    st.warning(f"⚠️ {n_anom} día(s) fuera de tendencia:")
    st.dataframe(anom[anom["es_anomalia"]][["date", "cost", "media_7d", "z", "desvio_pct"]], use_container_width=True)
else:
    st.success("Sin anomalías con los umbrales actuales.")

# agrupaciones
st.subheader("Agrupaciones de coste")
t1, t2, t3 = st.tabs(["Por servicio", "Por entorno", "Por equipo"])
with t1:
    g = group_cost(df_f, "service")
    st.bar_chart(g.set_index("grupo"))
    st.dataframe(g, use_container_width=True)
with t2:
    g = group_cost(df_f, "environment")
    g["grupo"] = g["grupo"].replace("", "(sin etiqueta)")
    st.bar_chart(g.set_index("grupo"))
    st.dataframe(g, use_container_width=True)
with t3:
    g = group_cost(df_f, "team")
    g["grupo"] = g["grupo"].replace("", "(sin etiqueta)")
    st.bar_chart(g.set_index("grupo"))
    st.dataframe(g, use_container_width=True)

# sin etiquetar
st.subheader("Recursos sin etiquetar")
unt = untagged_resources(df_f)
if len(unt):
    st.dataframe(unt, use_container_width=True)
else:
    st.success("Todo etiquetado. 🎉")

# recomendaciones
st.subheader("Recomendaciones de ahorro")
recs = recommendations(df_f, snapshot_days=snapshot_days)
if len(recs):
    st.metric("Ahorro potencial", f"{recs['ahorro_mes'].sum():.2f} $/mes")
    st.dataframe(recs, use_container_width=True)
else:
    st.success("Sin recomendaciones.")

# exportar informe
st.subheader("Exportar informe mensual")
months = sorted(df_f["date"].dt.strftime("%Y-%m").unique())
ym = st.selectbox("Mes", months, index=len(months) - 1)
md = monthly_report(df_f, anom, recs, ym)
st.download_button("⬇️ Descargar informe (.md)", md, file_name=f"informe_costes_{ym}.md")
with st.expander("Vista previa"):
    st.markdown(md)
