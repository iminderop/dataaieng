"""Prepare and check monthly Ketencontrole wage-component mutations.

Python translation of the revised A01_1_bulkmut / Z03 R script.
Requires prepared SAP DataFrames (the output of data_clean.py), not raw files.
Uses a dictionary of named tables, as in the earlier Ketencontrole translation.

The run() function populates that dictionary with the named results and writes
the same three CSV control reports as the R script. It does not modify the
contents of source DataFrames or export the individual sector tables.
"""

from dataclasses import dataclass
from pathlib import Path
import csv

import pandas as pd


@dataclass(frozen=True)
class BulkmutConfig:
    """Reporting-period settings; update these for every monthly run.

    The existing Ketencontrole Config class can also be passed to run().
    """

    var_outputdir: Path = Path("/data/iminderop/ketencontrole/output")
    var_vorigverw: str = "2026-11-16"
    var_selectiedatum: str = "2026-12-14"
    var_eindemaand: str = "2026-12-31"
    var_maand: str = "2026-12"


# Keep column names in one place to make the joins and report schemas consistent.
PERSON = "Personeelsnr_HR"
ORG = "OrgEenh_HR"
LC = "Looncomponent_HR"
START = "Ingangsdatum_HR"
END = "Einddatum_HR"
CHANGE = "Wijzigingsdatum_HR"
USER = "Gewijzigd_Door_HR"
DOC = "Documentnr_HR"

ORG_COLS = [ORG, "OrgEenh_NM", "SECTOR"]

EMPLOYEE_COLS = [
    PERSON, START, END, "Medewerkergroep_HR_IT0001",
    "Medewerkersubgroep_HR_IT0001", "Organisatienr_HR_IT0001",
    "Personeelsgebied", ORG, "NAAM_WN",
]

EMPLOYEE_LOOKUP_COLS = [
    PERSON, "Personeelsgebied", ORG, "NAAM_WN",
    "Pnr_MNGR", "MAIL_M", "MSG_HR",
]

MUTATION_COLS = [
    PERSON, USER, CHANGE, START, END, "Bedrag_HR", "Aantal_HR",
    LC, "Toewijznr_HR", DOC, "Infotype",
]

SECTOR_COLS = [
    PERSON, "NAAM_WN", "Personeelsgebied", START, END, "Toewijznr_HR",
    DOC, LC, "Omschrijving", "Bedrag_HR", "Aantal_HR", CHANGE, USER,
    "Infotype", "OrgEenh_NM", "SECTOR", ORG, "Proces_cat",
    "Proces_nr", "Pnr_MNGR", "MAIL_M", "MSG_HR",
]

# Each entry maps one KTN lookup to its source organisation tables and their
# sector labels. This replaces repeated ws_organ(), create_ktn() and rbind()
# calls, while retaining the original 25 groups and all 48 source tables.
#
# Corrections: OM and LNV receive their own sector labels, BFT is included
# in the combined lookup, and CJIB/RvdK contains only its two own sources.
ORGANISATION_GROUPS = {
    "AP": [("AP_org", "AP")],
    "ALG_REK": [("ALG_REK_org", "AR")],
    "JUS_BD": [
        ("JUS_ALG_LEIDING_org", "ALG_LEID"),
        ("JUS_HOGE_RAAD_org", "HOGE_RAAD"),
        ("JUS_JUSTID_org", "JUSTID"),
        ("JUS_CBP_org", "CBP"),
        ("JUS_CVDRM_org", "CVDRM"),
        ("JUS_NCSC_org", "NCSC"),
        ("JUS_NRGD_org", "NRGD"),
        ("JUS_NFI_org", "NFI"),
        ("JUS_SGM_org", "SGM"),
        ("JUS_JUSTIS_org", "JUSTIS"),
        ("JUS_WODC_org", "WODC"),
    ],
    "JUS_IND": [
        ("JUS_IND_org", "IND"),
        ("JUS_DTV_org", "DTV"),
    ],
    "JUS_NIKO": [("JUS_NIKO_org", "NIKO")],
    "JUS_DJI": [("JUS_DJI_org", "DJI")],
    "JUS_OM": [("JUS_OM_org", "OM")],
    "JUS_RvdK": [
        ("JUS_CJIB_org", "CJIB"),
        ("JUS_RvdK_org", "RVDK"),
    ],
    "AZ": [
        ("AZ_org", "AZ"),
        ("AZ_KDK_org", "KDK"),
    ],
    "NOM": [("NOM_org", "NOM")],
    "EK": [("EK_org", "EK")],
    "RVS": [("RVS_org", "RVS")],
    "TK": [("TK_org", "TK")],
    "BFT": [("BFT_org", "BFT")],
    "LNV": [("LNV_org", "LNV")],
    "IENM_RWS": [("IENM_RWS_org", "RWS")],
    "IENM": [
        ("IENM_ANVS_org", "ANVS"),
        ("IENM_B_B_org", "Beleid&Bestuur"),
        ("IENM_Beleid_org", "Beleid"),
        ("IENM_F_B_org", "Fin_Bedrf"),
        ("IENM_EXT_ORG_org", "EXT_ORG"),
        ("IENM_KNMI_org", "KNMI"),
        ("IENM_L_T_org", "Leefomg&transp"),
        ("IENM_NEA_org", "Ned_emissiaut"),
        ("IENM_PL_org", "Planbur_leefomg"),
    ],
    "SZW": [("SZW_org", "SZW")],
    "VWS": [("VWS_org", "VWS")],
    "FIN": [("FIN_org", "FIN")],
    "EZ": [("EZ_org", "EZ")],
    "BZK": [
        ("BZK_org", "BZK"),
        ("KANS_org", "KANS"),
        ("KABG_org", "KABG"),
    ],
    "OCW": [("OCW_org", "OCW")],
    "RM": [("RM_org", "Rechtspraak")],
    "BUZA": [("BUZA_org", "BUZA")],
}

# The output-table and export names sometimes differ from the lookup names.
# Keep these explicitly mapped rather than constructing them from assumptions.
SECTORS = [
    ("AP", "AP", "AP"),
    ("ALG_REK", "ALG_REK", "AR"),
    ("AZ", "AZ", "AZ_KdK"),
    ("BFT", "BFT", "BFT"),
    ("BZK", "BZK", "BZK"),
    ("BUZA", "BUZA", "BUZA"),
    ("EZ", "EZ", "EZ"),
    ("FIN", "FIN", "FIN"),
    ("IENM", "IenM", "IenM_IBI"),
    ("IENM_RWS", "IenM_RWS", "IenM_RWS"),
    ("JUS_BD", "JUS_BD", "JUS_BD"),
    ("JUS_NIKO", "JUS_NIKO", "JUS_NIKO"),
    ("JUS_DJI", "JUS_DJI", "JUS_DJI"),
    ("JUS_OM", "JUS_OM", "JUS_OM"),
    ("JUS_RvdK", "JUS_CJIB_RvdK", "JUS_CJIB_RvdK"),
    ("JUS_IND", "JUS_IND", "JUS_IND_DTV"),
    ("NOM", "NOM", "NOM"),
    ("EK", "EK", "EK"),
    ("RVS", "RVS", "RVS"),
    ("TK", "TK", "TK"),
    ("LNV", "LNV", "LNV"),
    ("OCW", "OCW", "OCW_DUO"),
    ("RM", "RM", "RechtSpr"),
    ("SZW", "SZW", "SZW"),
    ("VWS", "VWS", "VWS"),
]

# Store the original reference-column name and required maximum length.
WAGE_FIELDS = {
    LC: ("looncomponent", 4),
    "Omschrijving": ("Omschrijving_LC", 26),
    "Proces_nr": ("Proces.nummer", 5),
    "Proces_cat": ("PROCES_C", 20),
    "Infotype_HR": ("Infotype", 6),
}

NON_ORG_TABLES = [
    "IT0001_MND", "IT0014", "IT0015", "ZHR_TOTAAL2",
    "tabel_looncomp_ADR_org", "tabel_looncomp_KTN_org",
]

REQUIRED_TABLES = NON_ORG_TABLES + [
    source for group in ORGANISATION_GROUPS.values() for source, _ in group
]


# ---------------------------------------------------------------------------
# Reusable transformation functions
# ---------------------------------------------------------------------------

def clean_text(series, n):
    """Trim surrounding whitespace and limit text to n characters."""
    return series.astype("string").str.strip().str.slice(0, n)


def filter_hr(data):
    """Return a row mask excluding SAP headers and separator records.

    V1 must be an empty field, and V2 must exist and not start with P or *.
    Keep the raw V1/V2 columns until this check has been performed.
    """
    v1 = data["V1"].astype("string")
    v2 = data["V2"].astype("string")
    return (
        v1.str.strip().eq("").fillna(False)
        & v2.notna()
        & ~v2.str.startswith(("P", "*"), na=False)
    )


def date_values(series):
    """Use dates at second resolution to support SAP's 9999-12-31 value.

    Already-cleaned datetime columns can be compared directly. For Python
    dates or ISO date strings, convert without the nanosecond year-2262 limit.
    Invalid nonmissing values raise an error instead of silently disappearing.
    """
    if pd.api.types.is_datetime64_any_dtype(series.dtype):
        return series
    return pd.Series(
        pd.array(series, dtype="datetime64[s]"), index=series.index
    )


def sorted_df(data, keys):
    """Sort like the R reports, preserving source row order for tied keys."""
    return data.sort_values(keys, kind="stable", na_position="last").reset_index(
        drop=True
    )


def counts(data, keys):
    """Count observed combinations only, excluding missing grouping keys.

    Unlike R table() followed by COUNT > 0, groupby does not allocate every
    possible combination of department and organisation code.
    """
    return (
        data.groupby(keys, sort=True, observed=True, dropna=True)
        .size()
        .reset_index(name="COUNT")
    )


def first_join(left, right, key, fields):
    """Inner-join a lookup using its first row per key, as in the R script.

    Deduplication prevents repeated reference rows from multiplying mutations.
    validate verifies the expected many-to-one relationship.
    """
    lookup = right[[key, *fields]].drop_duplicates(key, keep="first")
    result = left.merge(lookup, on=key, how="inner", sort=True, validate="m:1")
    # R merge puts the join key first. Retain the same column order.
    return result[[key, *[col for col in result.columns if col != key]]]


def ws_organ(data):
    """Standardise the organisation ID and description from an Excel reference."""

    data = data.rename(columns={
        "Organisatie.eenheid": "Organisatie eenheid",
        "Org.eenh_benaming": "Org eenh_benaming"
    })
    
    org_map = {
        "2101": "1EK_LEDEN", "2102": "1EK_PERS",
        "2201": "2EK_LEDEN", "2202": "2EK_PERS",
    }
    return pd.DataFrame({
        ORG: data["Organisatie eenheid"].astype("string").str.strip().replace(org_map),
        "OrgEenh_NM": clean_text(data["Org eenh_benaming"], 40),
    })


def create_ktn(data, sector=None):
    """Summarise the organisation reference by code, name and sector."""
    if sector is not None:
        data = data.assign(SECTOR=sector)
    return counts(data, ORG_COLS)


def validate_inputs(t):
    """Check all required table names and source columns before processing."""

    requirements = {
        "IT0001_MND": ["V1", "V2", *EMPLOYEE_COLS],
        "IT0014": MUTATION_COLS,
        "IT0015": MUTATION_COLS,
        "ZHR_TOTAAL2": [PERSON, "Pnr_MNGR", "MAIL_M"],
        "tabel_looncomp_ADR_org": [
            col for col, _ in WAGE_FIELDS.values()
        ],
        "tabel_looncomp_KTN_org": [
            col for col, _ in WAGE_FIELDS.values()
        ],
    }

    # Define the required columns for organisational tables.
    for source in REQUIRED_TABLES[len(NON_ORG_TABLES):]:
        requirements[source] = [
            "Organisatie eenheid",
            "Org eenh_benaming"
        ]

    # Collect all missing tables and columns.
    errors = []

    for name, columns in requirements.items():
        if name not in t:
            errors.append(f"{name}: table missing")

        elif not isinstance(t[name], pd.DataFrame):
            errors.append(f"{name}: expected a pandas DataFrame")

        else:
            missing = set(columns) - set(t[name].columns)

            if missing:
                errors.append(
                    f"{name}: missing columns {sorted(missing)}"
                )

    # Stop processing if any input requirements are not met.
    if errors:
        raise ValueError(
            "Invalid input tables:\n" + "\n".join(errors)
        )


def load_required_inputs(config):
    """Optionally reuse the earlier project's loaders for just these 54 files.

    Requires the existing config.py, data_inladen.py and data_clean.py modules.
    Use the original Config class (not BulkmutConfig) here, because ingestion
    also needs input paths and the two monthly reference filenames.
    """
    from data_inladen import (
        ORG_FILES, TXT_FILES, minimum_width, read_excel,
        read_reference, read_sap, required_columns,
    )
    from data_clean import clean_infotype

    t = {}
    # Load and clean only the three SAP extracts used by this shorter workflow.
    for name in ("IT0001_MND", "IT0014", "IT0015"):
        columns = (
            None if config.keep_all_raw_columns else required_columns(name)
        )
        raw = read_sap(
            config.inputdir / TXT_FILES[name], minimum_width(name), columns
        )
        t[name] = clean_infotype(raw, name, config)

    # Reuse the same input delimiters and encodings as the earlier ingestion.
    for name, filename in (
        ("tabel_looncomp_ADR_org", config.adr_filename),
        ("tabel_looncomp_KTN_org", config.ktn_filename),
    ):
        t[name] = read_reference(
            config.reference_dir / filename, sep=";", encoding="cp1252"
        )
    t["ZHR_TOTAAL2"] = read_reference(
        config.reference_dir / "ZHR_TOTAAL2.csv", sep=","
    )

    # Read only organisational references in ORGANISATION_GROUPS, so unused
    # workbooks (e.g. DISA and BU P-Direkt) are not required for this workflow.
    for name in REQUIRED_TABLES[len(NON_ORG_TABLES):]:
        t[name] = read_excel(config.reference_dir / ORG_FILES[name.removesuffix("_org")])

    return t


# ---------------------------------------------------------------------------
# A01_1 — prepare wage components, organisations and the employee lookup
# ---------------------------------------------------------------------------

def prepare_wage_components(t):
    """Create the two cleaned wage-component reference tables."""
    for source, destination in (
        ("tabel_looncomp_ADR_org", "tabel_Looncomp_ADR"),
        ("tabel_looncomp_KTN_org", "tabel_looncomp_KTN"),
    ):
        # Project only the five columns required later; keep raw references intact.
        data = pd.DataFrame({
            target: clean_text(t[source][original], length)
            for target, (original, length) in WAGE_FIELDS.items()
        })
        if destination == "tabel_looncomp_KTN":
            # 1030 has been excluded from Ketencontrole since March 2018.
            # Do not exclude it from the ADR reference.
            data = data.loc[data[LC].notna() & data[LC].ne("1030")]
        t[destination] = data.reset_index(drop=True)


def prepare_organisations(t):
    """Build the 25 sector lookups and one consolidated organisation reference."""
    lookups = []

    for group, sources in ORGANISATION_GROUPS.items():
        # Clean and label each organisation table, then concatenate once per
        # group. This avoids progressively copying a growing DataFrame.
        parts = [
            ws_organ(t[source]).assign(SECTOR=sector)
            for source, sector in sources
        ]
        lookup = create_ktn(pd.concat(parts, ignore_index=True))
        t[f"{group}_KTN"] = lookup
        lookups.append(lookup[ORG_COLS])

    # Include every group's lookup exactly once, including BFT.
    # Do not globally deduplicate: an organisation may appear in several groups.
    t["ORG_KETEN_TOT"] = pd.concat(lookups, ignore_index=True)


def prepare_employees(t, config):
    """Select monthly IT0001 assignments and attach manager contact details."""
    source = t["IT0001_MND"]

    # Filter out the SAP header lines before selecting the necessary HR fields.
    # The source already contains all fields produced by data_clean.py.
    employees = source.loc[filter_hr(source), EMPLOYEE_COLS].copy()
    employees.rename(
        columns={"Medewerkersubgroep_HR_IT0001": "MSG_HR"}, inplace=True
    )
    # Identifiers must be compared as text, not as quantities.
    employees[PERSON] = employees[PERSON].astype("string")
    employees[ORG] = employees[ORG].astype("string")
    t["IT0001_KTN1"] = employees

    end_of_month = pd.Timestamp(config.var_eindemaand)
    starts = date_values(employees[START])

    # Keep the original division into future assignments and assignments
    # starting on/before month-end. Only the latter require a nonblank org.
    future = t["IT0001_KTN2"] = employees.loc[starts.gt(end_of_month)]
    org_present = employees[ORG].str.strip().ne("").fillna(False)
    current = t["IT0001_KTN3"] = employees.loc[
        starts.le(end_of_month) & org_present
    ]

    # Correction: calculate the anti-match on IT0001_KTN2 itself. This ensures
    # that each boolean value belongs to the row it selects. No IT0001 input
    # or unrelated pkey/skey vectors are needed.
    known_orgs = t["ORG_KETEN_TOT"][ORG]
    new_future = future.loc[~future[ORG].isin(known_orgs)]

    # Current/historical rows precede future unknown organisations. Keep this
    # order because the next chain join retains the first assignment per person.
    selected = t["IT0001_KTN4"] = pd.concat(
        [current, new_future], ignore_index=True
    )

    # R match() returns the first matching manager record. A single indexed
    # lookup serves both manager fields, and a missing match leaves them blank.
    managers = t["ZHR_TOTAAL2"][[PERSON, "Pnr_MNGR", "MAIL_M"]].copy()
    managers[PERSON] = managers[PERSON].astype("string").str.strip()
    managers = managers.drop_duplicates(PERSON, keep="first").set_index(PERSON)

    employees_with_managers = selected.copy()
    for field in ("Pnr_MNGR", "MAIL_M"):
        employees_with_managers[field] = selected[PERSON].map(managers[field])

    t["IT0001_KTN"] = sorted_df(employees_with_managers, PERSON)


def prepare_mutations(t, config):
    """Filter IT0014/IT0015 and build the three chain mutation tables."""
    previous = pd.Timestamp(config.var_vorigverw)
    selection = pd.Timestamp(config.var_selectiedatum)

    for name in ("IT0014", "IT0015"):
        data = t[name]
        changed = date_values(data[CHANGE])

        # The lower limit is exclusive: do not report the last run's records again.
        # IT0014 has an inclusive upper limit; IT0015 has no upper limit in R.
        # Preserve this difference pending confirmation of the business rule.
        eligible = changed.gt(previous)
        if name == "IT0014":
            eligible &= changed.le(selection)

        mutations = data.loc[eligible, MUTATION_COLS].copy()
        mutations[PERSON] = mutations[PERSON].astype("string")
        mutations[LC] = mutations[LC].astype("string")
        t[f"HR_{name}_KTN"] = mutations

    # Stack the common fields once, in the same IT0015 → IT0014 order as R.
    t["KETEN_Z001_TOT"] = pd.concat(
        [t["HR_IT0015_KTN"], t["HR_IT0014_KTN"]], ignore_index=True
    )

    # Add employee/manager information using the first employee assignment.
    # This is an inner join, so mutations without an employee match are excluded.
    t["KETEN_Z002_TOT"] = first_join(
        t["KETEN_Z001_TOT"], t["IT0001_KTN"], PERSON,
        EMPLOYEE_LOOKUP_COLS[1:],
    )

    # Add wage-component descriptions and process classifications.
    # Only codes registered in the KTN reference reach Z003.
    t["KETEN_Z003_TOT"] = first_join(
        t["KETEN_Z002_TOT"], t["tabel_looncomp_KTN"], LC,
        ["Omschrijving", "Proces_nr", "Proces_cat"],
    )


# ---------------------------------------------------------------------------
# Z03 — create sector-specific tables
# ---------------------------------------------------------------------------

def prepare_sector_tables(t):
    """Create the full and projected KTN_Tot tables for each sector."""
    t["sectoren"] = pd.DataFrame(SECTORS, columns=["bron", "tabel", "export"])
    t["kolommen_sector"] = SECTOR_COLS.copy()

    # Build one indexed-by-group lookup with the first organisation match
    # within each group. Keeping group identity preserves legitimate overlap
    # between different sector lists, just like separate R merges.
    group_col = "_lookup_group"
    lookup = pd.concat([
        t[f"{bron}_KTN"][ORG_COLS]
        .drop_duplicates(ORG, keep="first")
        .assign(**{group_col: bron})
        for bron, _, _ in SECTORS
    ], ignore_index=True)

    # Join the large mutation table only once, rather than scanning it 25 times.
    # A multi-group organisation belongs in each matching sector's results.
    # ACL: JOIN PKEY OrgEenh_HR ... WITH OrgEenh_NM SECTOR
    joined = t["KETEN_Z003_TOT"].merge(lookup, on=ORG, how="inner", sort=True)
    full_cols = [
        ORG, *[c for c in joined.columns if c not in (ORG, group_col)]
    ]
    table_names = {bron: tabel for bron, tabel, _ in SECTORS}

    # Create empty tables for sectors without matching mutations, so every
    # expected table is available to downstream scripts.
    for bron, tabel, _ in SECTORS:
        full = joined.iloc[:0][full_cols].copy()
        t[f"{tabel}_KTN_Tot"] = full
        t[f"{tabel}_KTN_Tot1"] = full[SECTOR_COLS].copy()

    # Partition the joined rows once and keep the original two output schemas.
    for bron, group in joined.groupby(group_col, sort=False, observed=True):
        tabel = table_names[bron]
        full = group.loc[:, full_cols].reset_index(drop=True)
        t[f"{tabel}_KTN_Tot"] = full
        t[f"{tabel}_KTN_Tot1"] = full[SECTOR_COLS].copy()


# ---------------------------------------------------------------------------
# Controls — detect unknown organisations and missing ADR wage components
# ---------------------------------------------------------------------------

def organisatie_contr(t):
    """Find unknown organisations and count affected records per HR area."""
    mutations = t["KETEN_Z003_TOT"]
    known_orgs = t["ORG_KETEN_TOT"][ORG]

    # ACL: unmatched organisation codes. Keep all affected mutation details
    # to support investigation, not just unique organisation codes.
    missing = mutations.loc[~mutations[ORG].isin(known_orgs)]
    t["ORGANISATIE_CONTR_a"] = sorted_df(missing, ORG)

    # Count records per personnel area / organisation combination.
    t["ORGANISATIE_CONTR_b"] = counts(
        t["ORGANISATIE_CONTR_a"], ["Personeelsgebied", ORG]
    )


def looncomponent_adr_fout(t):
    """Find mutation wage components that are absent from the ADR reference."""
    # ACL: OPEN KETEN_Z002_TOT PRIM
    # ACL: OPEN Tabel_Looncomp_ADR SECONDARY
    # ACL: JOIN UNMATCHED PKEY Looncomponent_HR FIELDS ALL
    #      SKEY Looncomponent_HR TO LOONCOMP_TABEL_ADR_FOUT
    #
    # Start from Z002 rather than Z003: the KTN inner join may already have
    # discarded unregistered wage components that this check must report.
    mutations = t["KETEN_Z002_TOT"]
    known_codes = t["tabel_Looncomp_ADR"][LC]
    t["LOONCOMP_TABEL_ADR_FOUT"] = sorted_df(
        mutations.loc[~mutations[LC].isin(known_codes)], LC
    )


def export_controls(t, config):
    """Export the three controls with the original filenames and column order."""
    outputdir = Path(config.var_outputdir)
    outputdir.mkdir(parents=True, exist_ok=True)

    exports = {
        "ORGANISATIE_CONTR_b": "ORG_CONTR_KTN",
        "ORGANISATIE_CONTR_a": "ORG_CONTR_KTN_TOT",
        "LOONCOMP_TABEL_ADR_FOUT": "TABEL_ADR_CONTR_FOUT",
    }
    for table, suffix in exports.items():
        # ACL: EXPORT FIELDS ALL DELIMITED KEEPTITLE
        # Preserve headings, quote text, leave missing values blank and omit index.
        t[table].to_csv(
            outputdir / f"{suffix}.csv",
            index=False, na_rep="", quoting=csv.QUOTE_NONNUMERIC,
            date_format="%Y-%m-%d", encoding="utf-8",
        )


def run(t, config=None, *, export=True):
    """Execute the complete Ketencontrole workflow."""

    # Initialise the default configuration when none is provided.
    if config is None:
        config = BulkmutConfig()

    # Check that all required tables and columns are available.
    validate_inputs(t)

    # Prepare the reference tables and mutation data.
    prepare_wage_components(t)
    prepare_organisations(t)
    prepare_employees(t, config)
    prepare_mutations(t, config)

    # Execute the controls and create sector-specific tables.
    prepare_sector_tables(t)
    organisatie_contr(t)
    looncomponent_adr_fout(t)

    # Export reports if requested.
    if export:
        export_controls(t, config)

    # Always return the processed tables, including during testing.
    return t