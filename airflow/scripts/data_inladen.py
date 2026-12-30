"""
Auteur: Isabella Minderop
Datum: December 2026
Project: Ketencontrole
Doel: Benodigde data inladen en controleren
"""

from packages_inladen import *


def run(config):
    """Load all CSV files into a dictionary."""

    tables = {}

    # Check whether the input directory exists.
    if not config.inputdir.is_dir():
        raise FileNotFoundError(
            f"Input directory not found: {config.inputdir}"
        )

    # Collect all CSV files in a consistent order.
    paths = sorted(config.inputdir.glob("*.csv"))

    # Check whether the input directory contains CSV files.
    if not paths:
        raise ValueError(
            f"No CSV files found in: {config.inputdir}"
        )

    print(f"Found {len(paths)} CSV files.", flush=True)

    for path in paths:

        # Remove the SYN_ prefix from synthetic input files.
        name = path.stem.removeprefix("SYN_")

        # Prevent existing tables from being silently overwritten.
        if name in tables:
            raise ValueError(
                f"Duplicate input table: {name}. "
                f"Conflicting file: {path.name}"
            )

        print(f"Reading: {path.name}", flush=True)

        # Load the CSV file and provide an informative error if loading fails.
        try:
            tables[name] = pd.read_csv(
                path,
                sep=",",
                dtype="string",
                encoding="utf-8-sig",
                keep_default_na=False,
                na_values=["NA"]
            )

        except Exception as error:
            raise ValueError(
                f"Failed to load {path.name}: {error}"
            ) from error

        # Standardise column names before validating the input.
        tables[name] = tables[name].rename(columns={
            "Organisatie.eenheid": "Organisatie eenheid",
            "Org.eenh_benaming": "Org eenh_benaming"
        })

        print(
            f"Loaded {name}: {len(tables[name]):,} rows",
            flush=True
        )

    # Report the total number of loaded tables and records.
    print(
        f"Successfully loaded {len(tables)} tables.",
        flush=True
    )

    print(
        f"Total records: {sum(len(df) for df in tables.values()):,}",
        flush=True
    )

    return tables