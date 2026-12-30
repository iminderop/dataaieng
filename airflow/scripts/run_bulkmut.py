from config import Config
from data_clean import clean_infotype
import data_inladen
import bulkmut
from hercontrole import check_sources, save_review_status

config = Config()

fingerprints = check_sources(config)

# Load the input tables.
tables = data_inladen.run(config)

# Transform the required SAP tables if they have not been cleaned yet.
for name in ["IT0001_MND", "IT0014", "IT0015"]:
    if "Personeelsnr_HR" not in tables[name].columns:
        tables[name] = clean_infotype(tables[name], name, config)

# Execute the controls.
tables = bulkmut.run(tables, config)

save_review_status(config, tables, fingerprints)

print("Selection period:",
      config.var_vorigverw,
      config.var_selectiedatum)

reference = tables["tabel_Looncomp_ADR"]["Looncomponent_HR"]

for name in ["KETEN_Z001_TOT", "KETEN_Z002_TOT"]:
    df = tables[name]

    missing = ~df["Looncomponent_HR"].isin(reference)

    print(
        f"{name}: {len(df)} records, "
        f"{missing.sum()} non-matching wage components"
    )

print("Final output:", len(tables["LOONCOMP_TABEL_ADR_FOUT"]))

print("IT0001_KTN rows:", len(tables["IT0001_KTN"]))

for name in ["IT0001_KTN", "IT0014", "IT0015"]:
    print(name)
    print(tables[name][["Personeelsnr_HR"]].head())
