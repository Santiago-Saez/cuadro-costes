"""Lógica de análisis de costes: agrupaciones, anomalías, recomendaciones e informe Markdown."""
from __future__ import annotations
import pandas as pd
import numpy as np
from pathlib import Path

EXPECTED_COLS = ["date", "service", "resource_type", "resource_id", "environment",
                 "team", "state", "attached", "age_days", "cpu_avg", "cost"]


def load_cur(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["date"])
    # normalizar
    df["environment"] = df["environment"].fillna("").astype(str)
    df["team"] = df["team"].fillna("").astype(str)
    df["service"] = df["service"].fillna("desconocido").astype(str)
    df["cost"] = pd.to_numeric(df["cost"], errors="coerce").fillna(0)
    if "attached" in df.columns:
        df["attached"] = df["attached"].astype(str).str.lower().isin(["true", "1", "yes", "t"])
    return df


def kpis(df: pd.DataFrame) -> dict:
    total = float(df["cost"].sum())
    untagged = df[(df["environment"] == "") | (df["team"] == "")]
    return {
        "total": total,
        "days": int(df["date"].nunique()),
        "resources": int(df["resource_id"].nunique()),
        "untagged_cost": float(untagged["cost"].sum()),
        "untagged_pct": float(len(untagged) / len(df) * 100) if len(df) else 0,
    }


def group_cost(df: pd.DataFrame, by: str) -> pd.DataFrame:
    col = {"servicio": "service", "etiqueta_env": "environment",
           "entorno": "environment", "equipo": "team",
           "service": "service", "environment": "environment", "team": "team"}.get(by, by)
    g = df.groupby(col if col in df.columns else "service")["cost"].sum().reset_index()
    g.columns = ["grupo", "coste"]
    return g.sort_values("coste", ascending=False)


def daily_cost(df: pd.DataFrame) -> pd.DataFrame:
    return df.groupby("date")["cost"].sum().reset_index().sort_values("date")


def detect_anomalies(daily: pd.DataFrame, window: int = 7, z_thresh: float = 2.0, pct_thresh: float = 0.30) -> pd.DataFrame:
    """Anomalía = coste diario fuera de tendencia (z-score sobre media móvil + salto %).

    Usa solo el pasado (shift) para no contaminar la media con el propio día.
    """
    d = daily.copy().sort_values("date")
    roll_mean = d["cost"].shift(1).rolling(window, min_periods=window).mean()
    roll_std = d["cost"].shift(1).rolling(window, min_periods=window).std().fillna(0)
    d["media_7d"] = roll_mean
    d["std_7d"] = roll_std
    d["z"] = (d["cost"] - d["media_7d"]) / d["std_7d"].replace(0, np.nan)
    d["desvio_pct"] = (d["cost"] - d["media_7d"]) / d["media_7d"]
    d["es_anomalia"] = ((d["z"].abs() > z_thresh) | (d["desvio_pct"].abs() > pct_thresh)) & d["media_7d"].notna()
    return d


def untagged_resources(df: pd.DataFrame) -> pd.DataFrame:
    u = df[(df["environment"] == "") | (df["team"] == "")]
    if u.empty:
        return u
    return (u.groupby(["resource_id", "service", "environment", "team"])["cost"]
              .sum().reset_index().sort_values("cost", ascending=False))


def recommendations(df: pd.DataFrame, snapshot_days: int = 90) -> pd.DataFrame:
    """Recomendaciones simples con ahorro estimado mensual (30 días)."""
    # último estado conocido por recurso
    last = df.sort_values("date").groupby("resource_id").tail(1).copy()
    recs = []

    parados = last[last["state"] == "stopped"]
    for _, r in parados.iterrows():
        daily_avg = float(df[df["resource_id"] == r["resource_id"]]["cost"].mean())
        recs.append({"tipo": "Recurso parado",
                     "resource_id": r["resource_id"], "service": r["service"],
                     "detalle": f"En estado 'stopped' pero con coste ({r['cost']:.2f} $/día). Apagar/terminar.",
                     "ahorro_mes": round(daily_avg * 30, 2)})

    huerfanos = last[(last["resource_type"] == "EBS") & (~last["attached"])]
    for _, r in huerfanos.iterrows():
        daily_avg = float(df[df["resource_id"] == r["resource_id"]]["cost"].mean())
        recs.append({"tipo": "Disco huérfano",
                     "resource_id": r["resource_id"], "service": r["service"],
                     "detalle": "Volumen EBS sin adjuntar. Borrar o crear snapshot y borrar.",
                     "ahorro_mes": round(daily_avg * 30, 2)})

    viejos = last[(last["resource_type"] == "Snapshot") & (last["age_days"] > snapshot_days)]
    for _, r in viejos.iterrows():
        daily_avg = float(df[df["resource_id"] == r["resource_id"]]["cost"].mean())
        recs.append({"tipo": "Snapshot viejo",
                     "resource_id": r["resource_id"], "service": r["service"],
                     "detalle": f"Snapshot con {int(r['age_days'])} días (límite {snapshot_days}). Revisar retención.",
                     "ahorro_mes": round(daily_avg * 30, 2)})

    if not recs:
        return pd.DataFrame(columns=["tipo", "resource_id", "service", "detalle", "ahorro_mes"])
    return pd.DataFrame(recs).sort_values("ahorro_mes", ascending=False)


def monthly_report(df: pd.DataFrame, anomalies: pd.DataFrame, recs: pd.DataFrame,
                   year_month: str | None = None) -> str:
    d = df.copy()
    d["ym"] = d["date"].dt.strftime("%Y-%m")
    ym = year_month or d["ym"].max()
    m = d[d["ym"] == ym]
    k = kpis(m)
    top_service = group_cost(m, "service").head(5)
    top_team = group_cost(m, "team").head(5)
    anom = anomalies[anomalies["es_anomalia"] == True] if "es_anomalia" in anomalies.columns else anomalies.head(0)
    anom = anom[anom["date"].dt.strftime("%Y-%m") == ym] if len(anom) else anom

    lines = [f"# Informe mensual de costes cloud — {ym}", "",
             f"- **Coste total:** {k['total']:.2f} $ en {k['days']} días",
             f"- **Recursos:** {k['resources']} | **Sin etiquetar:** {k['untagged_cost']:.2f} $ ({k['untagged_pct']:.1f}% filas)",
             f"- **Anomalías detectadas:** {int(anom['es_anomalia'].sum()) if 'es_anomalia' in anom.columns else 0}",
             f"- **Ahorro potencial:** {float(recs['ahorro_mes'].sum()):.2f} $/mes" if not recs.empty else "- **Ahorro potencial:** 0.00 $/mes",
             "", "## Top 5 servicios"]
    for _, r in top_service.iterrows():
        label = r['grupo'] if r['grupo'] != "" else "(sin etiqueta)"
        lines.append(f"- {label}: {r['coste']:.2f} $")
    lines += ["", "## Top 5 equipos"]
    for _, r in top_team.iterrows():
        label = r['grupo'] if r['grupo'] != "" else "(sin etiqueta)"
        lines.append(f"- {label}: {r['coste']:.2f} $")
    lines += ["", "## Anomalías (coste diario fuera de tendencia)"]
    if len(anom):
        for _, r in anom.iterrows():
            lines.append(f"- {r['date'].date()}: {r['cost']:.2f} $ (media 7d {r['media_7d']:.2f}, z={r['z']:.1f})")
    else:
        lines.append("- Sin anomalías.")
    lines += ["", "## Recomendaciones"]
    if len(recs):
        for _, r in recs.head(20).iterrows():
            lines.append(f"- **{r['tipo']}** `{r['resource_id']}` ({r['service']}): {r['detalle']} → ~{r['ahorro_mes']:.2f} $/mes")
    else:
        lines.append("- Sin recomendaciones. Todo etiquetado y limpio.")
    lines += ["", "---", "_Generado automáticamente. Listo para enviar._", ""]
    return "\n".join(lines)
