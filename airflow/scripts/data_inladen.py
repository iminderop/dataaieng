"""
Auteur: Isabella Minderop
Datum: December 2026
Project: Ketencontrole
Doel: Benodigde data inladen
"""

from packages_inladen import *


def run(config):
    """Load all CSV files into a dictionary."""

    tables = {}

    for path in config.inputdir.glob("*.csv"):

        name = path.stem.replace("SYN_", "", 1)

        print(f"Reading: {path.name}", flush=True)

        tables[name] = pd.read_csv(
            path,
            sep=",",
            dtype="string",
            encoding="utf-8-sig",
            keep_default_na=False,
            na_values=["NA"]
        )

        # Standardise column names before validating the input.
        tables[name] = tables[name].rename(columns={
            "Organisatie.eenheid": "Organisatie eenheid",
            "Org.eenh_benaming": "Org eenh_benaming"
        })

        print(f"Loaded {name}: {len(tables[name]):,} rows", flush=True)

    return tables