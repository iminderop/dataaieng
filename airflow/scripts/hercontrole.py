"""Review status and confirmed rechecks for Ketencontrole.

The reviewer replaces complete reference CSVs and signals that the upload is
finished. Mutation and employee files must stay unchanged during the recheck.
"""

from datetime import date, datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import sys


# These four monthly inputs must not be changed during a reference-data review.
FIXED_SOURCES = ("IT0001_MND", "IT0014", "IT0015", "ZHR_TOTAAL2")


def source_hashes(config):
    """Fingerprint monthly sources so a recheck cannot mix different extracts."""
    hashes = {}
    files = list(config.inputdir.rglob("*.csv"))
    for name in FIXED_SOURCES:
        matches = [p for p in files if p.stem.removeprefix("SYN_") == name]
        if len(matches) != 1:
            raise ValueError(f"{name}: expected exactly one source CSV, found {len(matches)}")
        digest = hashlib.sha256()
        with matches[0].open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        hashes[name] = digest.hexdigest()
    return hashes


def state_path(config):
    """Keep the original input fingerprints and review status per month."""
    return config.var_outputdir / f"REVIEW_{config.var_maand}.json"


def check_sources(config):
    """Record the input version, and reject rechecks using changed extracts."""
    hashes = source_hashes(config)
    if os.getenv("KETEN_RECHECK") == "1":
        path = state_path(config)
        if not path.is_file():
            raise ValueError(f"No initial successful run recorded for {config.var_maand}.")
        previous = json.loads(path.read_text(encoding="utf-8"))
        if previous.get("source_hashes") != hashes:
            raise ValueError(
                "Monthly mutation or employee files changed since the initial run. "
                "Restore the original files before rechecking this month."
            )
    return hashes


def save_review_status(config, tables, hashes):
    """Report unresolved exceptions and guard against misleading empty tables."""
    # Do not mark the month complete if a source changed during processing.
    if hashes != source_hashes(config):
        raise ValueError("A monthly source changed during processing; rerun with stable input.")

    z1 = tables["KETEN_Z001_TOT"]
    z2 = tables["KETEN_Z002_TOT"]
    codes = z2["Looncomponent_HR"]
    # 1030 is intentionally excluded from the KTN reference.
    missing_ktn = ~codes.isin(tables["tabel_looncomp_KTN"]["Looncomponent_HR"]) & codes.fillna("").ne("1030")

    counts = {
        "unknown_organisations": len(tables["ORGANISATIE_CONTR_a"]),
        "missing_adr_wage_components": len(tables["LOONCOMP_TABEL_ADR_FOUT"]),
        "missing_ktn_wage_components": int(missing_ktn.sum()),
        "mutations_without_employee_match": len(z1) - len(z2),
    }
    # Empty control tables alone are not sufficient evidence of completeness.
    if z1.empty:
        status = "NO_MUTATIONS_CHECK_INPUT"
    else:
        status = "REVIEW_REQUIRED" if any(counts.values()) else "COMPLETE"

    result = {
        "reporting_month": config.var_maand,
        "status": status,
        "counts": counts,
        "missing_ktn_codes": sorted(codes[missing_ktn].dropna().astype(str).unique().tolist()),
        "source_hashes": hashes,
    }
    path = state_path(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, indent=2), encoding="utf-8")
    temporary.replace(path)
    print(f"{config.var_maand}: {status}; {counts}", flush=True)
    return result


def recheck_ready(outputdir):
    """Run one confirmed recheck, or return Airflow's skip exit code."""
    markers = sorted(Path(outputdir).glob("READY_*.txt"))
    if not markers:
        print("No confirmed corrections awaiting recheck.", flush=True)
        return 99
    if len(markers) != 1:
        raise ValueError("Keep exactly one READY_YYYY-MM.txt file in the output folder.")

    marker = markers[0]
    month = marker.stem.removeprefix("READY_")
    if not re.fullmatch(r"\d{4}-\d{2}", month):
        raise ValueError(f"Invalid confirmation filename: {marker.name}")
    date.fromisoformat(month + "-01")
    scripts = Path(__file__).resolve().parent
    env = dict(os.environ, KETEN_REPORTING_MONTH=month, KETEN_RECHECK="1")
    destination = "ERROR"
    try:
        # Keep the existing quality gate: a failed test stops processing.
        subprocess.run(
            [sys.executable, "-m", "unittest", "-v", "test_bulkmut"],
            cwd=scripts, env=env, check=True,
        )
        subprocess.run(
            [sys.executable, "run_bulkmut.py"], cwd=scripts, env=env, check=True
        )
        destination = "PROCESSED"
    finally:
        # Consume the marker once, avoiding repeated rechecks every hour.
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        marker.rename(marker.with_name(f"{destination}_{month}_{stamp}.txt"))
    return 0


if __name__ == "__main__":
    from config import Config

    sys.exit(recheck_ready(Config().var_outputdir))
