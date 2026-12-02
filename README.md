# Panel de análisis de costes de nube

## Uso
```bash
pip install -r requirements.txt
python generate_sample_data.py   # genera data/sample_cur.csv
streamlit run app.py
```

## Funciones
- **Importar CSV** tipo CUR (o usar datos de ejemplo): `date,service,resource_type,resource_id,environment,team,state,attached,age_days,cpu_avg,cost`
- **Agrupaciones**: por servicio, entorno y equipo + detección de recursos sin etiquetar.
- **Anomalías**: coste diario vs media móvil 7d (z-score + salto %). Umbrales ajustables en el sidebar.
- **Recomendaciones**: recursos parados con coste, discos EBS huérfanos, snapshots viejos (>90d configurable), con ahorro estimado mensual.
- **Exportar**: informe mensual en Markdown listo para enviar (botón de descarga + vista previa).

## Formato CSV esperado
Igual que `data/sample_cur.csv`. `environment` / `team` vacíos = sin etiquetar.
