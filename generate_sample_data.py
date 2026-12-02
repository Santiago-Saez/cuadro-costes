"""Genera datos de ejemplo estilo CUR de AWS (o equivalente) en CSV."""
from __future__ import annotations
import random
from datetime import date, timedelta
import csv
from pathlib import Path

SERVICES = ["EC2", "EBS", "S3", "RDS", "Lambda", "CloudFront", "Snapshot"]
ENVS = ["prod", "staging", "dev", "", ""]  # "" simula sin etiquetar (más peso al final)
TEAMS = ["plataforma", "datos", "frontend", "seguridad", ""]
RESOURCE_TYPES = {
    "EC2": "EC2",
    "EBS": "EBS",
    "S3": "S3",
    "RDS": "RDS",
    "Lambda": "Lambda",
    "CloudFront": "CloudFront",
    "Snapshot": "Snapshot",
}

BASE_COST = {
    "EC2": 2.5, "EBS": 0.4, "S3": 0.3, "RDS": 3.0,
    "Lambda": 0.15, "CloudFront": 0.5, "Snapshot": 0.2,
}


def generate(days: int = 60, resources: int = 60, seed: int = 42, out: str = "data/sample_cur.csv") -> Path:
    random.seed(seed)
    start = date.today() - timedelta(days=days - 1)

    # catálogo de recursos fijo para que haya tendencia por recurso
    catalog = []
    for i in range(resources):
        service = random.choice(SERVICES)
        catalog.append({
            "resource_id": f"{service.lower()}-{i:03d}-xyz",
            "service": service,
            "resource_type": RESOURCE_TYPES[service],
            "environment": random.choice(ENVS),
            "team": random.choice(TEAMS),
            "state": random.choices(["running", "stopped"], weights=[85, 15])[0] if service in ("EC2", "RDS") else "active",
            "attached": random.choices([True, False], weights=[90, 10])[0] if service == "EBS" else True,
            "age_days": random.randint(10, 200) if service == "Snapshot" else random.randint(1, 60),
            "cpu_avg": round(random.uniform(1, 95), 1),
        })
    # forzar casos para recomendaciones
    catalog[0].update(resource_id="ec2-000-xyz", service="EC2", resource_type="EC2", state="stopped", cpu_avg=0.5)
    catalog[1].update(resource_id="ebs-001-xyz", service="EBS", resource_type="EBS", attached=False)
    catalog[2].update(resource_id="snapshot-002-xyz", service="Snapshot", resource_type="Snapshot", age_days=150)

    rows = []
    for d in range(days):
        day = start + timedelta(days=d)
        # pico de anomalía el antepenúltimo día
        spike = 2.8 if d == days - 3 else 1.0
        weekend = 0.7 if day.weekday() >= 5 else 1.0
        for r in catalog:
            base = BASE_COST[r["service"]]
            noise = random.uniform(0.7, 1.3)
            cost = round(base * noise * weekend * spike, 4)
            # recursos parados siguen generando coste de disco
            if r["state"] == "stopped" and r["service"] == "EC2":
                cost = round(random.uniform(0.2, 0.6), 4)
            rows.append({
                "date": day.isoformat(),
                "service": r["service"],
                "resource_type": r["resource_type"],
                "resource_id": r["resource_id"],
                "environment": r["environment"],
                "team": r["team"],
                "state": r["state"],
                "attached": str(r["attached"]),
                "age_days": r["age_days"] + d,  # los snapshots envejecen
                "cpu_avg": r["cpu_avg"],
                "cost": cost,
            })

    out_path = Path(out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"OK: {out_path} ({len(rows)} filas, {days} días, {resources} recursos)")
    return out_path


if __name__ == "__main__":
    generate()
