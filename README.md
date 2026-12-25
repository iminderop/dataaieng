# Ketencontrole — Automated bulkmutaties controls

**Author:** Isabella Minderop  
**Project:** Ketencontrole  
**Last updated:** December 2026

## 1. Purpose

Ketencontrole is a Python-based data pipeline for checking monthly SAP HR mutations against the reference tables for wage components (*looncomponenten*) and organisational units (*stoelen*).

Apache Airflow orchestrates the pipeline in Docker. The monthly run, automated tests, exception reports and rechecks are automated. Researching missing reference data remains a manual responsibility.

This README describes one part of the workflow, namely a test whether we need to manually add wage components and/or organizational units, and how we go on after having manually added that.

## 2. Workflow

```mermaid
flowchart TD
    A["Monthly input files available (15th)"] --> B["Monthly DAG (16th, 09:00)"]
    B --> C["Run automated tests"]
    C -->|Pass| D["Load, validate and process input data"]
    C -->|Fail| X["Stop: inspect test logs"]
    D --> E["Write control reports and monthly review status"]
    E --> F{"Review status COMPLETE?"}
    F -->|Yes| G["Archive results: month complete"]
    F -->|Reference exceptions| H["Employee investigates exceptions"]
    F -->|Input or selection issue| Y["Investigate input and join quality"]
    H --> I["Replace corrected reference CSVs"]
    I --> J["Create READY_YYYY-MM.txt"]
    J --> K["Recheck DAG (hourly at :30)"]
    K --> L["Run tests and verify original monthly inputs"]
    L -->|Pass| D
    L -->|Fail| X
```

The employee adds the missing records to the appropriate reference tables. The pipeline does not research or invent missing reference data.

| Airflow DAG | Purpose | Schedule |
|---|---|---|
| `ketencontrole` | Initial monthly controls | 16th of each month at 09:00 |
| `ketencontrole_hercontrole` | Reprocess after confirmed manual corrections | Every hour at :30 |

Both schedules use the `Europe/Amsterdam` time zone. The recheck does not process data unless a ready marker is present. Both DAGs use the same one-slot Airflow pool for processing, preventing concurrent writes to the control reports.

## 3. Project structure

```text
Ketencontrole/
├── README.md
├── docker_compose.yaml
├── .env                              # Local settings and secrets; not committed
├── airflow/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── dags/
│   │   ├── ketencontrole_dag.py
│   │   └── ketencontrole_hercontrole_dag.py
│   ├── scripts/
│   │   ├── config.py
│   │   ├── packages_inladen.py
│   │   ├── data_inladen.py
│   │   ├── functies_transform.py
│   │   ├── data_clean.py
│   │   ├── bulkmut.py
│   │   ├── run_bulkmut.py
│   │   ├── test_bulkmut.py
│   │   └── hercontrole.py
│   └── logs/
└── data/
    ├── raw/                          # Monthly extracts and reference CSVs
    └── output/                       # Reports, review status and ready markers
```

The project root is `Ketencontrolenl`. Docker mounts the scripts and DAGs into the Airflow containers and makes the data available under `/opt/data/raw` and `/opt/data/output`. Input files are read-only to the containers; the output directory is writable.

## 4. Input 

### 4.1 Scripts

| File | Responsibility |
|---|---|
| `config.py` | Reporting dates, input/output paths and reporting-month override |
| `packages_inladen.py` | Shared external package imports |
| `data_inladen.py` | Read CSV inputs into a dictionary of named DataFrames and normalise source headers |
| `functies_transform.py` | Reusable SAP transformations and mappings |
| `data_clean.py` | Clean source infotype fields when required |
| `bulkmut.py` | Validate input schemas, prepare lookups, select mutations, join and classify records, create and export controls |
| `run_bulkmut.py` | Main entry point connecting the configuration, ingestion, cleaning, processing and review status |
| `test_bulkmut.py` | Synthetic automated tests for the control logic |
| `hercontrole.py` | Ready marker handling, source integrity checks and review status |
| `ketencontrole_dag.py` | Monthly schedule and test-before-processing dependency |
| `ketencontrole_hercontrole_dag.py` | Periodic check for confirmed reference updates |

### 4.2 Data

The current control requires **54 source tables**: six non-organisational tables and 48 organisational reference tables. The authoritative list is `REQUIRED_TABLES` in `bulkmut.py`.

### 4.2.1 Non-organisational tables

| Logical table name | Contents | Update frequency |
|---|---|---|
| `IT0001_MND` | Personnel and organisational assignments | Monthly |
| `IT0014` | Recurring payments and deductions | Monthly |
| `IT0015` | Additional payments | Monthly |
| `ZHR_TOTAAL2` | Employee and manager information | Monthly |
| `tabel_looncomp_ADR_org` | ADR wage-component reference | When corrections are required |
| `tabel_looncomp_KTN_org` | Ketencontrole wage-component reference | When corrections are required |

Place the CSV files in `data/raw/`. For testing, the corresponding synthetic files are:

```text
SYN_IT0001_MND.csv
SYN_IT0014.csv
SYN_IT0015.csv
SYN_ZHR_TOTAAL2.csv
SYN_tabel_looncomp_ADR_org.csv
SYN_tabel_looncomp_KTN_org.csv
```

The loader removes the optional `SYN_` prefix when naming the DataFrames. Production inputs can use the logical names without that prefix. Keep only one file per logical table name.

### 4.2.2 Organisational reference tables

The 48 organisation source tables are defined in `ORGANISATION_GROUPS` in `bulkmut.py`. They are grouped into sector-specific lookups and combined into `ORG_KETEN_TOT`.

Examples of filenames are `SYN_AP_org.csv`, `SYN_JUS_OM_org.csv`, `SYN_BFT_org.csv` and `SYN_BUZA_org.csv`. The two wage-component reference tables above also end in `_org`, but are not organisational reference tables.

To display the current complete list after starting Docker, run this from the project root:

```bash
docker compose -f docker_compose.yaml exec airflow-scheduler \
  bash -c 'cd /opt/airflow/scripts && python3 -c "from bulkmut import REQUIRED_TABLES; print(*REQUIRED_TABLES, sep=chr(10))"'
```

### 4.3 Input format and quality

- The current ingestion process expects comma-separated CSV files, with headers and UTF-8 encoding (a UTF-8 BOM is accepted).
- Store identifiers and codes as text to preserve leading zeros. Do not allow spreadsheet software to silently convert codes into numbers.
- `data_clean.py` prepares SAP fields where required; `bulkmut.py` validates required tables and columns before processing.
- Organisation references must expose `Organisatie eenheid` and `Org eenh_benaming`. The dotted versions of these headers from R exports are normalised during ingestion.
- Wage-component references require `looncomponent`, `Omschrijving_LC`, `Proces.nummer`, `PROCES_C` and `Infotype`.
- Personnel identifiers must match across eligible employee assignments, wage mutations and manager data. Synthetic test data must preserve these relationships.
- `SYN_validation.csv`, unrelated infotypes and intermediate outputs such as `IT0001_KTN` do not need to be supplied for this control.

Use synthetic data for development and testing. Keep production HR data, output files, logs containing HR information and credentials out of Git and other unauthorised storage.

## 5. Installation and initial setup

### 5.1 Requirements

- Docker with Docker Compose
- Apache Airflow 3, supplied by the existing Docker image/build
- PostgreSQL, managed by Docker Compose
- Python and the project dependencies installed in the Airflow image

The additional dependencies in `airflow/requirements.txt` are:

```text
# Data processing
pandas>=2.2,<3.0
numpy>=1.26,<3

# Excel processing, where needed
openpyxl>=3.1,<4
```

Airflow, its standard operators and Pendulum are already part of the working Docker environment. Standard-library modules such as `unittest`, `pathlib`, `datetime`, `hashlib` and `json` do not require additional installations.

### 5.2 Start Docker

Run all Docker Compose commands from the project root:

```bash
docker compose -f docker_compose.yaml up -d --build
docker compose -f docker_compose.yaml ps
```

Once the services are running, open [Airflow](http://localhost:8081/dags).

The Compose environment includes the Airflow API server, scheduler, DAG processor, database initialisation and PostgreSQL. The host interface uses port 8081; the Airflow API server still uses port 8080 inside Docker.

Verify installed Python dependencies if needed:

```bash
docker compose -f docker_compose.yaml exec airflow-scheduler python3 -m pip check
```

### 5.3 Create the shared processing pool

Create the pool once when setting up a fresh Airflow database:

```bash
docker compose -f docker_compose.yaml exec airflow-scheduler \
  airflow pools set ketencontrole_pool 1 "Ketencontrole processing"
```

The monthly processing task and recheck task must both specify `pool="ketencontrole_pool"`. This prevents the two DAGs from processing and exporting simultaneously. The pool does not prevent an employee from editing input files, so do not edit data during a run.

### 5.4 Activate the DAGs

The DAGs are initially paused. In Airflow, check that both `ketencontrole` and `ketencontrole_hercontrole` appear and switch them on.

The scheduler and other Docker services must remain running for unattended monthly runs and rechecks. Docker on a sleeping or switched-off laptop cannot execute the scheduled tasks.

## 6. Reporting period

The production configuration is defined in `airflow/scripts/config.py`. Paths are resolved relative to the project structure so that the same scripts work locally and in Docker.

| Variable | Meaning |
|---|---|
| `var_maand` | Reporting month in YYYY-MM format |
| `var_selectiedatum` | Selection cutoff for the reporting month |
| `var_vorigverw` | Previous processing cutoff |
| `var_eindemaand` | Last calendar day of the reporting month |
| `var_datum` | Formatted selection date |
| `inputdir` | Input directory |
| `var_outputdir` | Output directory |

The monthly run derives the reporting month from the current date in the Amsterdam time zone. The current configuration assumes a cutoff on the 14th of the current and previous months. For example, the December 2026 selection period is 2026-11-14 to 2026-12-14.

**Confirm the fixed-day cutoff with the process owner before production use.** The original R settings included variable selection dates. If the real cutoff follows the extract date rather than a fixed day, adapt the configuration accordingly.

For rechecks, `hercontrole.py` sets `KETEN_REPORTING_MONTH` based on the month in the ready filename. This ensures that a recheck performed in a later calendar month uses the original reporting month. The original monthly inputs must still be available.

## 7. Monthly operation

1. On or around the 15th, supply the four monthly extract CSVs in `data/raw/`. Retain the current wage-component and organisation references.
2. Check that the input files are complete and the expected reporting period is correct before the 16th.
3. At 09:00 on the 16th, Airflow triggers `ketencontrole`.
4. The task `test_ketencontrole` runs the automated test suite.
5. If the tests pass, `run_ketencontrole` executes `run_bulkmut.py` to load, validate, clean and process the actual monthly input data.
6. Review the reports and the monthly review status in `data/output/`.
7. If corrections are required, follow the recheck procedure below.

The task dependency is:

```text
test_ketencontrole --> run_ketencontrole
```

A failed test prevents the processing task from running. Input schema validation also stops the processing task if required tables or columns are missing.

To test the monthly workflow immediately, use the manual trigger for `ketencontrole` in Airflow. Manual runs use the configured reporting period; they are not automatically historical backfills.

## 8. Manual corrections and automated rechecks

### Employee instructions

1. Open the exception reports and `REVIEW_YYYY-MM.json` in `data/output/`.
2. Research the missing looncomponenten and stoelen using the approved source systems.
3. Add the missing rows to the relevant ADR/KTN wage-component or organisation reference CSVs.
4. Save the complete corrected files back to `data/raw/`, overwriting the old reference files **with exactly the same filenames**. Keep the existing headers, records, column formats and leading zeros.
5. Once all updates are saved, create an empty confirmation file in **`data/output/`** with the correct reporting month.

For example, for December 2026, from the project root:

```bash
touch data/output/READY_2026-12.txt
```

The employee can also create the empty text file directly in the folder. The filename, rather than its contents, is the confirmation.

### Airflow behaviour

The recheck DAG checks for a ready file every hour at :30. It can also be triggered manually.

| Situation | Behaviour |
|---|---|
| No ready file | Skip processing; no error |
| Exactly one valid ready file | Run tests, verify the original monthly inputs and reprocess |
| Tests, source check or processing fail | Task fails; inspect the logs |
| Recheck runs successfully | Refresh the reports and review status |

A ready marker is consumed after an attempted recheck: it is renamed to `PROCESSED_<month>_<timestamp>.txt` on technical success or `ERROR_<month>_<timestamp>.txt` on technical failure. If a marker has an invalid filename or several ready markers exist, resolve the issue before retrying.

If the reports still contain reference exceptions, repeat the corrections and create a **new** ready marker once the next set of updates is complete. Investigate missing employee matches or empty selections separately; adding reference rows alone may not resolve them. A processed marker does not itself mean that all controls passed.

### Recheck safeguards

- Do not change the four monthly extract files during a reference-data review. SHA-256 fingerprints of those four files are stored in the monthly review status and checked during rechecks.
- Finish all uploads before creating the ready file; do not edit any inputs while processing is underway.
- Do not start a new monthly input cycle while an older recheck is pending unless the older source files and outputs are safely archived and can be restored.
- Only one ready marker may be present at a time.
- The current implementation does not verify that reference updates are strictly append-only, nor does it retain the original input CSVs automatically. Reference updates remain the employee's responsibility. Archive completed input/output snapshots in the approved storage location.

## 9. Outputs and completion criteria

The following three CSV reports are generated in `data/output/`:

| Report filename | Intermediate DataFrame | Contents |
|---|---|---|
| `ORG_CONTR_KTN.csv` | `ORGANISATIE_CONTR_b` | Counts of affected records by personnel area and unknown organisation |
| `ORG_CONTR_KTN_TOT.csv` | `ORGANISATIE_CONTR_a` | Detailed mutations with unknown organisations |
| `TABEL_ADR_CONTR_FOUT.csv` | `LOONCOMP_TABEL_ADR_FOUT` | Mutations with wage components missing from the ADR reference |

The export naming convention is controlled by `export_controls()` in `bulkmut.py`. If a reporting month prefix is enabled, the corresponding filenames begin with `YYYY-MM_`. Repeated runs overwrite reports with matching filenames. Archive previous versions if required for audit or comparison.

An additional file, `REVIEW_YYYY-MM.json`, records the reporting month, status, exception counts, missing KTN wage-component codes and input fingerprints.

| Review status | Meaning |
|---|---|
| `COMPLETE` | Selected mutations exist and the four recorded exception counts are zero |
| `REVIEW_REQUIRED` | At least one recorded exception remains unresolved |
| `NO_MUTATIONS_CHECK_INPUT` | No mutations were selected; check the inputs and dates before closing the month |

The four exception counts in the JSON file are:

- `unknown_organisations`
- `missing_adr_wage_components`
- `missing_ktn_wage_components` (excluding the intentionally excluded code 1030)
- `mutations_without_employee_match`

These counts refer to affected mutation rows, not distinct missing reference codes.

**A successful (green) Airflow task only indicates technical execution.** A header-only CSV may be a valid empty exception report, but it can also result from missing input data or rows excluded by an earlier join. Check the monthly review status as well as the chain counts before closing the month. `COMPLETE` reflects the implemented controls, not independent validation of all HR data.

The JSON file is updated on successful processing; a failed run may leave previous outputs or review status in place. Always verify that the latest intended Airflow run succeeded before relying on its results.

## 10. Monitoring and testing

### 10.1 Airflow interface

At [http://localhost:8081/dags](http://localhost:8081/dags):

- Select either DAG to view its schedule and execution history.
- Use the graph or run view to inspect task dependencies and states.
- Select an individual task and open **Logs** (Protokolle) to inspect test results, processing steps or errors.
- For skipped rechecks, check whether a ready marker was present.

### 10.2 Automated tests

The six tests in `test_bulkmut.py` use synthetic DataFrames, covering:

1. Missing wage components and organisational units at the correct join stages.
2. Employee date selection, row-aligned matching and first manager selection.
3. Empty inputs, retained output schemas and the three CSV exports.
4. Correct reference coverage and corrected sector assignments.
5. Equivalence of the optimised sector join to independent per-sector joins.
6. Required-schema validation and preservation of source DataFrames.

Run the suite inside Docker independently of the DAG:

```bash
docker compose -f docker_compose.yaml exec airflow-scheduler \
  bash -c "cd /opt/airflow/scripts && python3 -m unittest -v test_bulkmut"
```

The expected result is six successful tests. Both the monthly run and a confirmed recheck must pass the tests before processing.

The tests exercise the control logic with synthetic inputs; they do not prove that the real HR data are correct or that all real-data scenarios are covered.

### 10.3 Local development

For debugging outside Docker, use the existing Python environment:

```bash
cd airflow/scripts
python3 -m unittest -v test_bulkmut
python3 run_bulkmut.py
```

A direct execution of `run_bulkmut.py` bypasses the Airflow test dependency and shared pool. Do not run locally against the operational input/output directories while Airflow is processing. Use a separate test environment when changing control logic.

## 11. Table organisation and maintainability

### Intermediate tables

The DataFrames are organised in a dictionary rather than maintained as independent global variables.

| Table | Meaning |
|---|---|
| `IT0001_KTN` | Selected employee and manager lookup |
| `ORG_KETEN_TOT` | Consolidated organisation reference |
| `KETEN_Z001_TOT` | Selected IT0014 and IT0015 wage mutations |
| `KETEN_Z002_TOT` | Mutations matched to employee information |
| `KETEN_Z003_TOT` | Mutations matched to the KTN wage-component reference |

### Design choices and translated control rules

- Use vectorised pandas operations, reusable functions, mappings, grouped counts and concatenation rather than repeated row-by-row processing.
- Keep identifiers as strings and use suitable date handling for SAP sentinel dates such as 9999-12-31.
- Retain the first matching reference record where the original R procedure used first-match semantics. This is not a full time-validity join.
- The ADR missing-wage check starts from `KETEN_Z002_TOT`, before the KTN inner join can exclude unregistered wage components.
- The organisation check starts from `KETEN_Z003_TOT`. The additional review status identifies missing KTN wage components and employee join losses to avoid reporting misleadingly empty controls.
- Preserve the intentional exclusion of wage component 1030 from the KTN reference.


Before production adoption, confirm the selection rules and compare results against the original ACL/R procedure on the same permitted input snapshot. No production parity or performance benchmark is claimed.

## 12. Troubleshooting

| Symptom | What to check |
|---|---|
| DAG missing in Airflow | Both DAG files are present in `airflow/dags/`; check import errors |
| DAG waits without executing | DAG is active, scheduler is running and processing pool exists |
| Test task fails | Inspect its traceback; fix the test or processing code before retrying |
| Required table or column missing | Filenames, CSV delimiter, header spelling, input path and source schema |
| `KETEN_Z001_TOT` is empty | Reporting period, change dates and input records |
| `KETEN_Z002_TOT` is empty but Z001 is populated | Check personnel-number overlap and IT0001 employee selection |
| Z003 loses records compared with Z002 | Check the KTN wage-component reference and intentional exclusions |
| Recheck skipped | Check for `READY_YYYY-MM.txt` in `data/output/` |
| Recheck reports changed input files | Restore the original monthly extracts for the reporting month |
| Airflow reports success but reports are not empty | Inspect the JSON review status, research exceptions and repeat the correction procedure |

Useful Docker commands (from the project root):

```bash
# Inspect DAG import errors.
docker compose -f docker_compose.yaml exec airflow-dag-processor \
  airflow dags list-import-errors

# Inspect scheduler logs.
docker compose -f docker_compose.yaml logs --tail=100 airflow-scheduler

# Stop the environment without deleting the database volume.
docker compose -f docker_compose.yaml down
```
