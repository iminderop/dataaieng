"""Shared transformations, matching utilities and report writers.

These helpers centralise the logic used repeatedly in the R/ACL workflow,
including string handling, date bounds, first-match joins and export formats.
Use vectorised pandas operations to avoid repeated row-by-row processing.
"""
import csv
from datetime import datetime
from functools import lru_cache
import numpy as np
import pandas as pd

# Avoid unnecessary deep copies on projections and index resets.
pd.options.mode.copy_on_write = True

# SAP uses 9999-12-31 as an open-ended validity date; seconds avoid the
# upper date limit of pandas nanosecond timestamps.
MAX_DATE = pd.Timestamp("9999-12-31").as_unit("s")

# Aliases for frequently used HR columns reduce spelling inconsistencies.
PERSON = "Personeelsnr_HR"
START = "Ingangsdatum_HR"
END = "Einddatum_HR"
CHANGE = "Wijzigingsdatum_HR"
USER = "Gewijzigd_Door_HR"
DOC = "Documentnr_HR"
LC = "Looncomponent_HR"
ORG = "OrgEenh_HR"

# Reusable projections and join keys keep table contracts consistent.
ORG_COLS = [ORG, "OrgEenh_NM", "SECTOR"]
PERSON_INFO = [PERSON, "Personeelsgebied", ORG, "NAAM_WN", "Pnr_MNGR", "MAIL_M", "MSG_HR"]
KEYS = [PERSON, START]
BASE = ["Sleutel_HR", PERSON, USER, CHANGE, START, END]
TAIL = [DOC, "Infotype"]


def clean_text(x, n):
    """Trim surrounding whitespace and limit a text Series to n characters."""
    return x.astype("string").str.strip().str.slice(0, n)


@lru_cache(maxsize=32768)
def _parse_sap_date(value):
    """Parse and cache one SAP date; represent invalid or blank values as NaT."""
    try: return np.datetime64(datetime.strptime(value, "%d.%m.%Y"), "s")
    except (ValueError, TypeError, OverflowError): return np.datetime64("NaT", "s")


def convert_date(data, col):
    """Convert a raw date column to datetime64[s], preserving the SAP sentinel.

    Return an index-aligned Series so assignment back to the source is safe.
    """

    # Parse distinct strings only; reuse parsed dates across infotypes.
    # Seconds rather than nanoseconds preserve 9999-12-31.
    s = data[col].astype("string").str.strip()

    # Map each distinct value once and restore the original row index.
    lookup = {v: _parse_sap_date(v) for v in s.dropna().unique()}
    return pd.Series(pd.array(s.map(lookup), dtype="datetime64[s]"), index=s.index)


def next_day(dates, preserve_max=False):
    """Return dates plus one day, optionally preserving the open-ended SAP date."""

    # Perform vectorised date addition without converting to nanoseconds.
    values = dates.to_numpy(dtype="datetime64[s]")

    # For open-ended contracts, optionally leave the sentinel date unchanged.
    days = (dates.ne(MAX_DATE).to_numpy() if preserve_max else np.ones(len(dates),dtype=bool))
    values = values + days.astype("timedelta64[D]")
    return pd.Series(values, index=dates.index, dtype="datetime64[s]")


def add_procedure_vars(data):
    """Add readable procedure/reason labels and original short codes to data."""
    if not {"V24","V25"}.issubset(data.columns): return data

    # Keep the four-character source codes, but classify by their two-character prefixes.
    pc, rc = clean_text(data.V24, 4), clean_text(data.V25, 4)
    p, r = pc.str[:2], rc.str[:2]

    # Action and reason dictionaries implement the supplied HR code definitions.
    pm = dict(Z6="Uit Dienst", Z1="Aanstelling", Z2="Heraanstelling", Z8="Fout dd InDienst", Z7="Juist dd InDienst", ZA="Overplaatsing")
    rm = dict(zip([f"{i:02}" for i in range(12)], ["Aanstelling","Verzoek medew","Ziekte","Orde maatregel","Disciplinair","Reorganisatie","Demotie","Detachering","Loopbaangarantie","Traineeship","Administratief","Functiewisseling BZ"]))

    # Preserve the original truncated code where no descriptive mapping exists.
    data["Procedure_HR"] = p.map(pm).astype("string").fillna(pc)
    data["RedenProc_HP"] = r.map(rm).astype("string").fillna(rc)

    # Apply the special WIA classification for the Z3/04 action/reason combination.
    data["RedenProc_HR"] = data["RedenProc_HP"].mask((p.eq("Z3") & r.eq("04")).fillna(False), "WIA")
    data["ProcC"], data["ProcR"] = pc, rc
    return data


def add_sleutel(data):
    """Add Sleutel_HR in place using the original personnel-number format rule."""
    if PERSON not in data: return data
    p = clean_text(data[PERSON], 8)

    # Normalise personnel numbers of length 4–6 to the legacy seven-character key.
    # Preserve other lengths as specified by the original rule.
    data["Sleutel_HR"] = p.where(~p.str.len().isin([4,5,6]), p.str.pad(7, side="left", fillchar="0").str.replace(r"^0", "1", regex=True))
    return data


def add_infotype(data, name):
    """Set Infotype in place from the six-character logical source name."""

    # Derive the label from the table name rather than labelling every row IT0000.
    data["Infotype"] = name[:6]
    return data

# Personnel-area codes and labels from the supplied R lookup.
PGEBIED = dict(zip("0201 0202 0501 0701 1201 1202 1605 1801 1802 0601 1101 1501 1502 1601 1602 1603 1604 0801 0900 2101 2102 2201 2202 2301 0101 0401 1000 2401 2203 2501".split(),
                  "JUS JUS EZK SZW BZK KON RvS RVS RVS VROM OCW AZ KDK KABG AR KNO NOM VWS EZ 1EK 1EK 2EK 2EK LNV FIN IENM BUZA AP EP BFT".split()))

# Keep the alternate C mapping separate; it has different area definitions.
PGEBIED_C = {k:v for k,v in PGEBIED.items() if k not in ("1801","1802")}
PGEBIED_C.update({"0900":"EZK","1202":"BZK","0601":"IenW","1502":"KdK","1603":"KANS","0401":"IenW"})


def _pgebied(data, mapping):
    """Map personnel-area codes, retaining a short Anders label for unknown codes."""
    code = data.V25.astype("string").str.strip()
    return code.map(mapping).astype("string").fillna(("Anders: " + code.fillna("NA")).str[:10])


def add_pgebied(data):
    """Apply the standard personnel-area mapping."""
    return _pgebied(data, PGEBIED)


def add_pgebied_c(data):
    """Apply the alternate C personnel-area mapping."""
    return _pgebied(data, PGEBIED_C)

# Organisation aliases used for special parliamentary area codes.
ORGMAP = {"2101":"1EK_LEDEN","2102":"1EK_PERS","2201":"2EK_LEDEN","2202":"2EK_PERS"}


def add_org_eenheid(data):
    """Return organisation codes with the specified empty-field fallback."""
    org, code = clean_text(data.V35, 9), data.V25.astype("string").str.strip()

    # Use the personnel area as a fallback only for an empty organisation field.
    mapped = code.map({**ORGMAP,"2203":"EUR_PARL"}).astype("string")
    return org.mask(org.eq("").fillna(False) & mapped.notna(), mapped)


def clean_schaal(x):
    """Extract a salary-scale code using the original ordered substring rules."""
    x = x.astype("string").str.strip()

    # Start with the default two-character scale; later masks take precedence.
    # This reverse order preserves ACL priority: SCHAAL, GROEP, STA, then 09A.
    out = x.str[:2]
    for pattern, start, end in [("09A",0,3),("STA",0,8),("GROEP",5,8),("SCHAAL",6,8)]:
        out = out.mask(x.str.contains(pattern, regex=False, na=False), x.str[start:end])
    return out


def select(df, mask, cols=None):
    """Return a filtered, optionally projected dataframe with a fresh row index.

    Treat missing predicate values as false. This avoids creating meaningless
    all-missing rows in exception reports.
    """
    mask = mask.fillna(False) if hasattr(mask,"fillna") else mask
    return df.loc[mask, cols if cols is not None else df.columns].reset_index(drop=True)


def nonblank(s):
    """Identify text values that are neither missing nor whitespace-only."""
    return s.notna() & s.astype("string").str.strip().ne("")


def starts(s, prefix):
    """Test a string prefix, treating missing values as nonmatches."""
    return s.astype("string").str.startswith(prefix, na=False)


def filter_hr(df):
    """Keep genuine SAP data rows and exclude header/preamble markers."""
    return select(df, df.V1.notna() & df.V1.str.strip().eq("") & df.V2.notna() & ~starts(df.V2,"P") & ~starts(df.V2,"*"))


def changed(data, config, upper=False):
    """Return a mask for changes after the previous run, optionally through selection day."""

    # The lower boundary is exclusive to avoid reprocessing the previous run.
    # Apply the inclusive upper bound only when the original control requires it.
    valid = data[CHANGE].gt(config.date("var_vorigverw"))
    return valid & data[CHANGE].le(config.date("var_selectiedatum")) if upper else valid


def filter_docnr(data, config):
    """Keep mutations with a nonblank document number in the lower-bound period."""
    return select(data, nonblank(data[DOC]) & changed(data,config))


def filter_yaa(data, config):
    """Keep changes made by a user whose identifier starts with YAA after the last run."""
    return select(data, starts(data[USER],"YAA") & changed(data,config))


def ws_organ(data):
    """Standardise organisation reference identifiers and names for joining."""
    data = data.copy(deep=False)

    # Standardise the organisation identifier before matching it to SAP records.
    data[ORG] = data["Organisatie eenheid"].astype("string").str.strip().replace(ORGMAP)
    data["OrgEenh_NM"] = clean_text(data["Org eenh_benaming"], 40)
    return data


def counts(data, keys, name="COUNT", dropna=True):
    """Return one row per key combination and its row count.

    By default missing keys are omitted; set dropna=False when they must be reported.
    """
    return data.groupby(keys, dropna=dropna, sort=True, observed=True).size().reset_index(name=name)


def create_ktn(data, sector):
    """Build an organisation/sector lookup with a frequency per key combination."""
    return counts(data.assign(SECTOR=sector), ORG_COLS)


def concat(frames):
    """Append the supplied dataframes in order and reset their row index."""
    return pd.concat(list(frames), ignore_index=True)


def sorted_df(df, keys):
    """Sort by report keys, retaining input order for ties and putting missing values last."""
    return df.sort_values(keys, kind="stable", na_position="last").reset_index(drop=True)


def first_map(left, right, left_key, right_key, value):
    """Map a single reference column to primary rows, retaining the first match.

    left_key and right_key may differ. Unmatched keys remain missing.
    Unlike a many-to-many join, mapping cannot increase the row count.
    """
    table = right.drop_duplicates(right_key).set_index(right_key, drop=False)[value]
    return left[left_key].map(table)


def key_match(left, right, left_keys, right_keys=None):
    """Return an index-aligned boolean mask for whole-key membership.

    Match columns positionally when right_keys differs from left_keys; this
    implements matched and unmatched ACL extracts without string concatenation.
    """
    right_keys = right_keys or left_keys
    if len(left_keys) == 1: return left[left_keys[0]].isin(right[right_keys[0]])

    # Match whole tuples to avoid collisions between concatenated key strings.
    a = pd.MultiIndex.from_frame(left[left_keys])
    b = pd.MultiIndex.from_frame(right[right_keys].set_axis(left_keys, axis=1))
    return pd.Series(a.isin(b), index=left.index)


def join_first(left, right, keys, columns=None, how="inner", right_keys=None, suffixes=("", "_ontslag")):
    """Merge primary rows with the first reference row for each key.

    keys identifies primary join columns; right_keys can name corresponding
    secondary columns. columns optionally restricts the secondary projection.
    Use how="left" to retain unmatched primary rows; the default inner join
    keeps only matched rows, and suffixes distinguishes overlapping fields.
    """
    right_keys = right_keys or keys

    # Retain the first reference row, as in the original match()/deduplication logic.
    # This avoids multiplying primary records on duplicate lookup keys.
    right = right.drop_duplicates(right_keys)
    if columns is not None: right = right[columns]

    # Align differently named primary and secondary key columns before merging.
    if right_keys != keys: right = right.rename(columns=dict(zip(right_keys,keys)))

    # Validate the many-to-one relationship and sort keys for stable output.
    result = left.merge(right, on=keys, how=how, sort=True, suffixes=suffixes, validate="m:1")
    return result[keys + [c for c in result.columns if c not in keys]]


def insert_after(columns, after, addition):
    """Insert extra report fields after a named field without reordering others."""
    columns = list(columns); pos = columns.index(after)+1
    return columns[:pos]+list(addition)+columns[pos:]


def export_csv(df, config, name):
    """Write a CSV report to the configured output directory."""
    config.var_outputdir.mkdir(parents=True, exist_ok=True)

    # Use the common export convention: no index, blank missing values,
    # quoted text and ISO dates compatible with downstream reports.
    df.to_csv(config.var_outputdir / name, index=False, na_rep="", quoting=csv.QUOTE_NONNUMERIC, date_format="%Y-%m-%d")


def export_xlsx(df, config, name):
    """Write an Excel workbook with date columns formatted as ISO text."""
    config.var_outputdir.mkdir(parents=True, exist_ok=True)
    # Excel cannot represent the sentinel reliably in every client; export dates as ISO text.
    df = df.copy()

    # Write date columns as ISO text so Excel need not interpret the SAP sentinel.
    for col in df.select_dtypes(include=["datetime"]).columns:
        df[col] = df[col].dt.strftime("%Y-%m-%d")
    df.to_excel(config.var_outputdir / name, index=False, engine="openpyxl")


def process_sector(data, tables, config, sector, tabel, export, type, kolommen):
    """Create and export one named organisation-specific control table.

    The full joined result is retained in tables; kolommen defines the export projection.
    """

    # ACL: JOIN PKEY OrgEenh_HR FIELDS ALL SKEY OrgEenh_HR WITH OrgEenh_NM SECTOR
    # A matched join selects records belonging to this sector and attaches its label.
    result = join_first(data, tables[f"{sector}_KTN"], [ORG], ORG_COLS)
    tables[f"{tabel}_KTN_{type}"] = result
    export_csv(result[kolommen], config, f"{config.var_maand}_{export}_{type}.csv")


def process_KTN_cat(data, export, t, config, categories):
    """Export each process category for one organisation and its category-5 count."""

    # Create a separate exception/mutation export for each process category.
    for nr,cat in categories.items():
        d=t[f"KTN_{nr}"]=select(data,data["Proces_cat"].eq(cat))

        # Keep the historical report numbering, which differs from these category IDs.
        export_nr={"91":"10","92":"11"}.get(nr,nr)
        export_csv(d,config,f"{config.var_maand}_{export}_KTN_{export_nr}.csv")
    # ACL: SUMMARIZE ON Personeelsnr_HR Ingangsdatum_HR Einddatum_HR Wijzigingsdatum_HR
    # Count category-5 rows for each employee and validity/change-date combination.
    t["KTN_5a"]=counts(t["KTN_5"],[PERSON,START,END,CHANGE])
    export_csv(t["KTN_5a"],config,f"{config.var_maand}_{export}_KTN_5a.csv")


def salary_history(scope,t,config,suffix=""):
    """Link reporting-period salary records to adjacent historical salary records.

    scope is the salary input. Save BEV intermediate tables to t and return
    the matched old/new comparison. suffix keeps the independent TST branch
    separate from the main promotion and working-time controls.
    """

    # ACL: JOIN PKEY Personeelsnr_HR Ingangsdatum_HR SKEY Personeelsnr_HR BEGDA
    # Select changes in the current reporting window, then identify closed historical rows.
    new=t["BEV_1"+suffix]=select(scope,changed(scope,config,True))
    old=t["BEV_OLD1"+suffix]=select(scope,scope[END].lt(MAX_DATE))

    # Give historical columns distinct names so the values can be compared after joining.
    fields=[START,END,"Schaal_HR","Trede_HR","DeeltijdFact_HR","Uren_HR"]
    for field in fields: old[field.replace("_HR","_OLD")]=old[field]

    # Use the day after the old validity end as the key for its successor record.
    old["BEGDA"]=next_day(old[END])
    oldcols=[PERSON,"Ingangsdatum_OLD","Einddatum_OLD","BEGDA","Schaal_OLD","Trede_OLD","DeeltijdFact_OLD","Uren_OLD"]

    # Keep only the previous values and key needed for the succession join.
    hist=t["BEV_OLD2"+suffix]=old[oldcols]

    # Match the new start date to BEGDA for the same employee, using the first hit.
    d=t["BEV_2"+suffix]=join_first(new,hist,KEYS,right_keys=[PERSON,"BEGDA"])

    # Restore the historical join-key field expected by downstream controls.
    d["BEGDA"]=d[START]
    return d


def process_IDU(data,naam,t):
    """Enrich and sort an inflow or transfer table with hours and contract type."""

    # ACL: JOIN PRIMARY PKEY Personeelsnr_HR SKEY Personeelsnr_HR WITH Uren_HR DeeltijdFact_HR
    # Retain all selected movement rows even if hours or part-time data are absent.
    d=t[naam+"_KTNb"]=join_first(data,t["IDU_TAB_8a"],[PERSON],[PERSON,"Uren_HR","DeeltijdFact_HR"],how="left")

    # Look up the contract type separately from IT0016 for the movement export.
    d=t[naam+"_KTNC"]=d.assign(ContractSrt=first_map(d,t["HR_IT0016_x"],PERSON,PERSON,"ContractSrt_HR"))
    t[naam+"_KTN"]=sorted_df(d,[PERSON])


def process_YAA(infotype,cols,export,t,config):
    """Build and export the BU P-Direkt YAA control for one infotype.

    Retain each named intermediate stage in t for inspection and use cols
    for the final output schema.
    """
    name=f"HR_{infotype}_YAA"

    # Keep separate IDs for the employee whose record was changed and the modifying user.
    a=t[name].copy(); ref=t["YAA_01"]
    a["ID_NUMMER_B"]=first_map(a,ref,PERSON,PERSON,"ID_NUMMER")
    t[name+"1"]=a.copy()

    # Match the modifying user against the known YAA IDs; leave nonmatches missing.
    a["ID_NUMMER"]=first_map(a,ref,USER,"ID_NUMMER","ID_NUMMER")
    t[name+"1a"]=a

    # Enrich with current employee/organisation attributes before selecting the BU.
    d=t[name+"2"]=join_first(a,t["IT0001_KTN"],[PERSON],[PERSON,"Personeelsgebied",ORG,"NAAM_WN"],how="left")

    # Restrict this report to the separately supplied BU P-Direkt organisation lookup.
    d=t[name+"3"]=join_first(d,t["BU_P_DIREKT_KTN"],[ORG],[ORG,"OrgEenh_NM"])

    # Attach the wage-component description without dropping unknown components.
    d=t[name+"4"]=join_first(d,t["tabel_Looncomp_ADR"],[LC],[LC,"Omschrijving"],how="left")

    # Select the infotype-specific output schema before writing the control report.
    t[name+"5"]=d[cols]
    export_csv(t[name+"5"],config,f"{config.var_maand}_ACL_IC_DH_{export}.csv")


def process_DISCIPL(data,tabel_join,tabel_extract,cols,export,t,config):
    """Enrich one disciplinary selection and export its required columns."""

    # ACL: JOIN PKEY OrgEenh_HR SKEY OrgEenh_HR WITH OrgEenh_NM SECTOR
    # Attach the consolidated organisation and sector labels for the disciplinary extract.
    t[tabel_join]=join_first(data,t["AAA_ORG1"],[ORG],ORG_COLS)
    t[tabel_extract]=t[tabel_join][cols]
    export_csv(t[tabel_extract],config,f"{config.var_maand}_DISCIPL_{export}.csv")

