"""Convert raw SAP fields into the named columns used in the controls.

The dictionaries describe the source column and field length from the R
translation. Shared fields are processed for every relevant infotype;
infotype-specific derived fields are added only where needed.
"""
from functies_transform import *

# Common text fields: (raw V-column, maximum field length).
# Keep identifiers as strings for exact joins and leading zeros.
BASE_TEXT = {'Personeelsnr_HR': ('V2', 8), 'Gewijzigd_Door_HR': ('V10', 15)}

# Common validity and change dates, parsed using the SAP dd.mm.yyyy format.
BASE_DATES = {'Einddatum_HR': 'V6', 'Ingangsdatum_HR': 'V7', 'Wijzigingsdatum_HR': 'V9'}

# Additional text field mappings by infotype. Preserve the supplied R field
# lengths and names so downstream column projections stay compatible.
TEXT_FIELDS = {'IT0000': {},
 'IT0001': {'Medewerkergroep_HR_IT0001': ('V26', 2),
            'Medewerkersubgroep_HR_IT0001': ('V27', 2),
            'Organisatienr_HR_IT0001': ('V28', 4),
            'Kostenplaats_HR': ('V34', 10),
            'NAAM_WN': ('V43', 40),
            'Documentnr_HR': ('V53', 15)},
 'IT0002': {'BSN_HR': ('V54', 10),
            'Achternaam_HR': ('V25', 14),
            'VoorLett_HR': ('V24', 5),
            'BurgStaat_HR': ('V49', 14),
            'Documentnr_HR': ('V71', 15)},
 'IT0006': {'AdresCd_HR': ('V24', 4),
            'Straat_HR': ('V26', 22),
            'Huisnummer_HR': ('V39', 6),
            'Postcode_HR': ('V29', 7),
            'Plaats_HR': ('V27', 18),
            'Land_HR': ('V30', 4),
            'Documentnr_HR': ('V64', 15)},
 'IT0007': {'Dienstrooster_HR': ('V24', 10),
            'Status_TM_HR': ('V25', 4),
            'DeeltijdFact_HR': ('V26', 10),
            'Uren_mnd_HR': ('V27', 10),
            'Uren_wk_HR': ('V28', 10),
            'Uren_dag_HR': ('V29', 4),
            'Weekdg_HR': ('V30', 4),
            'Uren_jr_HR': ('V31', 10),
            'Documentnr_HR': ('V45', 15)},
 'IT0008': {'WIJZ_RED': ('V16', 2),
            'Trede_HR': ('V27', 4),
            'DeeltijdFact_HR': ('V37', 10),
            'Looncomponent_HR': ('V42', 4),
            'Bedrag_HR': ('V43', 10),
            'Uren_HR': ('V38', 10),
            'CAOsoort_HR': ('V24', 4),
            'CAOgebied_HR': ('V25', 4),
            'Documentnr_HR': ('V64', 15)},
 'IT0009': {'Bankkey_HR': ('V35', 2),
            'Bankrekening_HR': ('V59', 18),
            'Documentnr_HR': ('V61', 15)},
 'IT0011': {'Bedrag_HR': ('V26', 10),
            'Aantal_HR': ('V28', 10),
            'TME_HR': ('V29', 10),
            'Looncomponent_HR': ('V24', 4),
            'BankReknr_HR': ('V55', 18),
            'Documentnr_HR': ('V57', 15)},
 'IT0014': {'Bedrag_HR': ('V26', 10),
            'Aantal_HR': ('V28', 10),
            'TME_HR': ('V29', 10),
            'Looncomponent_HR': ('V24', 4),
            'Toewijznr_HR': ('V35', 25),
            'Documentnr_HR': ('V38', 15)},
 'IT0015': {'Looncomponent_HR': ('V24', 4),
            'Bedrag_HR': ('V26', 10),
            'Aantal_HR': ('V28', 10),
            'Toewijznr_HR': ('V31', 25),
            'Documentnr_HR': ('V37', 15)},
 'IT0016': {'Contract_soort_HR': ('V39', 10), 'Documentnr_HR': ('V47', 15)},
 'IT0045': {'Objid_HR': ('V4', 4),
            'Soort_HR': ('V24', 10),
            'BedragLening_HR': ('V27', 10),
            'Conditie_HR': ('V29', 4),
            'Aflossingsbedrag_HR': ('V34', 10),
            'Documentnr_HR': ('V41', 15)},
 'IT0059': {'SVgroep_HR': ('V40', 4),
            'CodeZW_HR': ('V24', 10),
            'CodeWW_HR': ('V25', 4),
            'CodeWIA_HR': ('V26', 10),
            'CodeZVW_HR': ('V27', 10),
            'Verzekeraar_HR': ('V28', 10),
            'ZKVpremie_HR': ('V29', 10),
            'InhPremie_HR': ('V30', 10),
            'BijdrageWG_HR': ('V31', 10),
            'SV3extra_HR': ('V37', 4),
            'ArbGehKorting_HR': ('V48', 10),
            'LKVcode_HR': ('V63', 2),
            'ContractSrt_HR': ('V67', 10),
            'Schrift_AO_HR': ('V69', 10),
            'Oproep_AO_HR': ('V70', 10),
            'Jaarurennorm_HR': ('V72', 10),
            'Wijz_reden_HR': ('V71', 10),
            'Documentnr_HR': ('V73', 15)},
 'IT0060': {'SoFinr_HR': ('V24', 11),
            'Heffingkort_HR': ('V29', 2),
            'Berek_Tabel_HR': ('V27', 2),
            'Tijdvak_HR': ('V28', 2),
            'Spec_Aanduid_HR': ('V41', 2),
            'Spec_OnkosReg_HR': ('V48', 2),
            'JaarLnBT_HR': ('V32', 9),
            'AfwBT_HR': ('V33', 4),
            'Beschik_HR': ('V38', 2),
            'InkomCod_HR': ('V30', 2),
            'Documentnr_HR': ('V71', 15)},
 'IT0078': {'Betaalwijze_HR': ('V24', 4),
            'LeningSrt_HR': ('V25', 5),
            'Bedrag_HR': ('V27', 8),
            'Documentnr_HR': ('V31', 15)},
 'IT0105': {'COM_SOORT': ('V24', 4), 'ID_NUMMER': ('V25', 15)},
 'IT0110': {'PensCd_HR': ('V24', 5),
            'Premieplicht_HR': ('V26', 6),
            'PensGrsl_HR': ('V29', 10),
            'Deeltd_HR': ('V27', 6),
            'WGpremie_HR': ('V30', 4),
            'WNpremie_HR': ('V31', 4),
            'Documentnr_HR': ('V37', 15)},
 'IT0442': {'Subtype_HR': ('V3', 4),
            'Kenteken_HR': ('V28', 10),
            'CatalogusPrijs_HR': ('V36', 14),
            'VergoedingWG_HR': ('V39', 14),
            'PersBijdr_HR': ('V41', 10),
            'Ber_HR': ('V47', 2),
            'AR_HR': ('V48', 2),
            'Documentnr_HR': ('V76', 15)},
 'IT0854': {'Subtype_HR': ('V3', 4),
            'Soort_HR': ('V24', 6),
            'Aanspraken_HR': ('V25', 10),
            'Spaarbedrag_HR': ('V28', 14),
            'Ontvanger_HR': ('V31', 20),
            'Bankrekening_HR': ('V67', 18),
            'SpaarbedrBB_HR': ('V61', 14),
            'Bankkey_HR': ('V35', 2),
            'AantJaar_HR': ('V49', 2),
            'IntervalBB_HR': ('V63', 2),
            'Opname_HR': ('V40', 10),
            'RedenOpname_HR': ('V39', 2),
            'Documentnr_HR': ('V70', 15)},
 'IT0879': {}}

# Additional dates by infotype; date fields are not truncated as ordinary text.
DATE_FIELDS = {'IT0000': {},
 'IT0001': {},
 'IT0002': {},
 'IT0006': {},
 'IT0007': {},
 'IT0008': {'periodiekdatum_HR': 'V28'},
 'IT0009': {},
 'IT0011': {},
 'IT0014': {},
 'IT0015': {},
 'IT0016': {'Eerste_Indienst_HR': 'V36', 'DatDstConc_HR': 'V37'},
 'IT0045': {'IngangsddAfl_HR': 'V31', 'EindddAfl_HR': 'V36'},
 'IT0059': {'BeginddAGHK_HR': 'V49',
            'LKVBegda_HR': 'V64',
            'ContractEindd_HR': 'V68'},
 'IT0060': {},
 'IT0078': {},
 'IT0105': {},
 'IT0110': {},
 'IT0442': {'Aankoopdatum_HR': 'V25'},
 'IT0854': {},
 'IT0879': {'CorrectieddLA_HR': 'V27',
            'CorrectieddST_HR': 'V26',
            'CorrectieddSV_HR': 'V25',
            'CorrectieddBer_HR': 'V24'}}


def clean_infotype(data, name, config):
    """Return an enriched version of one raw infotype dataframe.

    name selects its field mappings; original V-columns remain available.
    config is retained for consistency with the workflow-stage interface.
    """

    # Strip file variants from the logical name so that they share a field mapping.
    base = name[:6]

    # Create a separate dataframe structure without eagerly copying all raw values.
    data = data.copy(deep=False)

    # Combine shared and infotype-specific mappings, then trim each whole column.
    for target, (source, size) in {**BASE_TEXT, **TEXT_FIELDS[base]}.items():
        data[target] = clean_text(data[source], size)

    # Convert validity and mutation dates before comparing reporting periods.
    for target, source in {**BASE_DATES, **DATE_FIELDS[base]}.items():
        data[target] = convert_date(data, source)

    # Derive readable action/reason codes used in termination and movement checks.
    if base == "IT0000": data = add_procedure_vars(data)

    # Resolve personnel area and organisation; preserve legacy employee-group
    # aliases used by later personnel movement controls.
    if base == "IT0001":
        data["Personeelsgebied"] = add_pgebied(data)
        data[ORG] = add_org_eenheid(data)
        data["Medewerkersubgroep"] = data["Medewerkersubgroep_HR_IT0001"]
        data["Medewerkergroep"] = data["Medewerkergroep_HR_IT0001"]

    # Normalise salary scale strings before comparing old and new scales.
    if base == "IT0008": data["Schaal_HR"] = clean_schaal(data.V26)

    # Add the legacy personnel join key and actual infotype label. IT0105 is
    # excluded here because the supplied workflow uses it as a user-ID lookup.
    if base != "IT0105":
        add_sleutel(data)
        add_infotype(data, name)
    return data


def run(tables, config):
    """Clean the input tables in place and return the shared table dictionary."""

    # IT0016 <- IT0016_onbew; preserve the raw version for later controls.
    tables["IT0016"] = tables["IT0016_onbew"]

    # Process each extract with the same helper, including mutation/month variants.
    for name in [*TEXT_FIELDS, "IT0000_MUT", "IT0001_MND"]:
        tables[name] = clean_infotype(tables[name], name, config)
    return tables
