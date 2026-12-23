"""
cmo.py
------
Downloads the half-hourly marginal operation cost (CMO) published by ONS and writes the
monthly average per subsystem to data/processed/, with a provenance manifest.

The files are public (no credentials). The half-hourly series starts in 2020.

Usage:
    python src/cmo.py
"""

import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

try:
    from src.proveniencia import ORIGEM_ONS_ABERTO, escrever_manifest, sha256_arquivo
except ImportError:  # run as a script
    from proveniencia import ORIGEM_ONS_ABERTO, escrever_manifest, sha256_arquivo

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "data" / "processed" / "cmo_mensal.parquet"
URL = "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/cmo_tm/CMO_SEMIHORARIO_{year}.csv"
YEARS = range(2020, 2026)  # complete years only


def monthly_average(half_hourly: pd.DataFrame) -> pd.DataFrame:
    """Mean CMO (R$/MWh) per subsystem and month, with the number of readings used."""
    df = half_hourly.assign(
        subsistema=half_hourly["id_subsistema"].str.strip(),
        data=pd.to_datetime(half_hourly["din_instante"]).dt.to_period("M").dt.to_timestamp(),
    )
    out = df.groupby(["subsistema", "data"])["val_cmo"].agg(cmo_rs_mwh="mean", leituras="count")
    return out.reset_index()


def main() -> int:
    urls = [URL.format(year=year) for year in YEARS]
    half_hourly = pd.concat([pd.read_csv(url, sep=";") for url in urls], ignore_index=True)
    monthly = monthly_average(half_hourly)
    monthly.to_parquet(OUTPUT, index=False)
    escrever_manifest(OUTPUT, {
        "origem": ORIGEM_ONS_ABERTO,
        "source": "ONS open data, CMO semi-hourly (dataset cmo_tm)",
        "urls": urls,
        "extraido_em_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rows": int(len(monthly)),
        "sha256_parquet": sha256_arquivo(OUTPUT),
    })
    print(f"OK: {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
