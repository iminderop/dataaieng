"""Regression tests for the translated monthly control using synthetic data.

Run: python -m unittest -v test_bulkmut
No production HR data or the earlier project modules are needed.
"""

from pathlib import Path
import tempfile
import unittest

import pandas as pd

import bulkmut as b


def dates(values):
    """Build dates with second resolution, including 9999-12-31."""
    return pd.array(values, dtype="datetime64[s]")


def fixture():
    """Create the 54 required inputs, using fictional identifiers and names."""
    tables = {}

    # Give each organisation source a unique code, with deliberate overlap
    # between AP and AZ to verify the combined sector join.
    for name in b.REQUIRED_TABLES[len(b.NON_ORG_TABLES):]:
        tables[name] = pd.DataFrame({
            "Organisatie eenheid": [name.removesuffix("_org")],
            "Org eenh_benaming": ["Synthetic " + name],
        })

    tables["AP_org"] = pd.DataFrame({
        "Organisatie eenheid": ["AP", "AP", "2101"],
        "Org eenh_benaming": ["AP reference", "AP reference", "Senate"],
    })
    tables["AZ_org"] = pd.DataFrame({
        "Organisatie eenheid": ["AZ", "AP"],
        "Org eenh_benaming": ["AZ reference", "Shared AP"],
    })

    # The current assignment wins over the future assignment for person 0001.
    # Known future assignments, raw headers and blank current organisations
    # are excluded; unknown future assignments are retained.
    employee_specs = [
        ("0001", "AP", "2026-01-01", ""),
        ("0001", "FUTURE_NEW", "2027-01-01", ""),
        ("0002", "NEW", "2026-12-01", ""),
        ("0003", "BFT", "2026-12-31", ""),
        ("0004", "JUS_OM", "2026-12-01", ""),
        ("0005", "LNV", "2026-12-01", ""),
        ("0006", "JUS_CJIB", "2026-12-01", ""),
        ("0007", "JUS_RvdK", "2026-12-01", ""),
        ("0008", "AP", "2027-01-01", ""),
        ("0009", "FUTURE_NEW", "2027-01-01", ""),
        ("0010", "", "2026-12-01", ""),
        ("0011", "AP", "2026-12-01", "HEADER"),
        ("P001", "AP", "2026-12-01", ""),
        ("*001", "AP", "2026-12-01", ""),
        ("0012", "AP", None, ""),
        ("0013", "1EK_LEDEN", "2026-12-01", ""),
    ]
    employees = pd.DataFrame([
        {
            "V1": v1, "V2": person, b.PERSON: person, b.START: start,
            b.END: "9999-12-31", "Medewerkergroep_HR_IT0001": "1",
            "Medewerkersubgroep_HR_IT0001": "10",
            "Organisatienr_HR_IT0001": "0010", "Personeelsgebied": "TEST",
            b.ORG: org, "NAAM_WN": f"Employee {person}",
        }
        for person, org, start, v1 in employee_specs
    ])
    for col in (b.START, b.END):
        employees[col] = dates(employees[col])
    tables["IT0001_MND"] = employees

    # Duplicate reference records must not multiply employee rows.
    tables["ZHR_TOTAAL2"] = pd.DataFrame({
        b.PERSON: [" 0001 ", "0001", "0002"],
        "Pnr_MNGR": ["M001", "WRONG", "M002"],
        "MAIL_M": ["a@example.invalid", "duplicate@example.invalid", "b@example.invalid"],
    })

    def mutations(infotype, specs):
        df = pd.DataFrame([
            {
                b.PERSON: person, b.USER: "TEST_USER", b.CHANGE: change,
                b.START: "2026-12-01", b.END: "9999-12-31", "Bedrag_HR": "100",
                "Aantal_HR": "1", b.LC: lc, "Toewijznr_HR": "",
                b.DOC: f"{i:09d}", "Infotype": infotype,
            }
            for i, (person, lc, change) in enumerate(specs)
        ], columns=b.MUTATION_COLS)
        for col in (b.CHANGE, b.START, b.END):
            df[col] = dates(df[col])
        return df

    tables["IT0014"] = mutations("IT0014", [
        (f"{i:04d}", "0431", "2026-12-14") for i in
        (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13)
    ] + [
        ("0002", "0431", "2026-12-01"),
        ("0001", "0431", "2026-11-16"),  # previous run excluded
        ("0001", "0431", "2026-12-15"),  # after selection excluded
        ("0001", "0431", None),
        ("0001", "1030", "2026-12-01"),  # KTN exclusion
        ("0001", "9998", "2026-12-01"),  # missing in both references
        ("0001", "5555", "2026-12-01"),  # present in KTN only
    ])
    tables["IT0015"] = mutations("IT0015", [
        ("0001", "0431", "2026-12-15"),  # no upper bound in the R script
        ("0001", "0431", "2026-11-16"),
    ])

    def reference(codes):
        return pd.DataFrame({
            "looncomponent": codes,
            "Omschrijving_LC": [" Description " + str(i) for i in range(len(codes))],
            "Proces.nummer": ["00001"] * len(codes),
            "PROCES_C": ["TEST PROCESS"] * len(codes),
            "Infotype": ["IT0014"] * len(codes),
        })

    tables["tabel_looncomp_ADR_org"] = reference([" 0431 ", "1030"])
    tables["tabel_looncomp_KTN_org"] = reference([" 0431 ", "0431", "5555", "1030", None])
    return tables


class BulkmutTests(unittest.TestCase):
    def test_reference_corrections(self):
        """Check source coverage, grouping, and the four sector corrections."""
        t = b.run(fixture(), export=False)
        self.assertEqual(len(b.REQUIRED_TABLES), 54)
        self.assertEqual(len(set(b.REQUIRED_TABLES)), 54)
        self.assertEqual(len(b.ORGANISATION_GROUPS), 25)
        self.assertIn("BFT", t["ORG_KETEN_TOT"][b.ORG].tolist())
        self.assertEqual(t["JUS_OM_KTN"]["SECTOR"].tolist(), ["OM"])
        self.assertEqual(t["LNV_KTN"]["SECTOR"].tolist(), ["LNV"])
        self.assertEqual(
            set(t["JUS_RvdK_KTN"][b.ORG]), {"JUS_CJIB", "JUS_RvdK"}
        )
        self.assertEqual(t["AP_KTN"].loc[
            t["AP_KTN"][b.ORG].eq("AP"), "COUNT"
        ].item(), 2)
        self.assertIn("1EK_LEDEN", t["AP_KTN"][b.ORG].tolist())

    def test_employee_selection(self):
        """Check date bounds, row-aligned matching and first manager selection."""
        t = b.run(fixture(), export=False)
        self.assertEqual(
            set(t["IT0001_KTN"][b.PERSON]),
            {"0001", "0002", "0003", "0004", "0005", "0006", "0007", "0009", "0013"},
        )
        person = t["IT0001_KTN"].query("Personeelsnr_HR == '0001'")
        self.assertEqual(person[b.ORG].tolist(), ["AP", "FUTURE_NEW"])
        self.assertEqual(person["Pnr_MNGR"].tolist(), ["M001", "M001"])
        self.assertEqual(str(person[b.END].iloc[0].date()), "9999-12-31")

    def test_controls(self):
        """Check wage and organisation anti-matches at the correct join stages."""
        t = b.run(fixture(), export=False)
        self.assertEqual(len(t["HR_IT0015_KTN"]), 1)
        self.assertTrue(t["HR_IT0014_KTN"][b.CHANGE].le(pd.Timestamp("2026-12-14")).all())
        self.assertNotIn("1030", t["KETEN_Z003_TOT"][b.LC].tolist())
        self.assertIn("1030", t["KETEN_Z002_TOT"][b.LC].tolist())
        self.assertEqual(
            t["LOONCOMP_TABEL_ADR_FOUT"][b.LC].tolist(), ["5555", "9998"]
        )
        self.assertEqual(
            t["ORGANISATIE_CONTR_b"].set_index(b.ORG)["COUNT"].to_dict(),
            {"FUTURE_NEW": 1, "NEW": 2},
        )
        self.assertTrue(
            t["JUS_CJIB_RvdK_KTN_Tot"][b.ORG].isin(["JUS_CJIB", "JUS_RvdK"]).all()
        )
        self.assertEqual(
            set(t["AP_KTN_Tot"][b.PERSON]), {"0001", "0013"}
        )
        self.assertEqual(set(t["AZ_KTN_Tot"][b.PERSON]), {"0001"})

    def test_single_join_equivalence(self):
        """Compare the optimised sector join to independent per-group joins."""
        t = b.run(fixture(), export=False)
        for bron, tabel, _ in b.SECTORS:
            expected = b.first_join(
                t["KETEN_Z003_TOT"], t[f"{bron}_KTN"],
                b.ORG, ["OrgEenh_NM", "SECTOR"],
            )
            actual = t[f"{tabel}_KTN_Tot"]
            # Compare all values and column order, disregarding order within
            # tied organisation keys (R merge does not guarantee tie ordering).
            keys = [b.ORG, b.PERSON, b.LC, "Infotype", b.DOC]
            with self.subTest(sector=bron):
                pd.testing.assert_frame_equal(
                    b.sorted_df(actual, keys), b.sorted_df(expected, keys)
                )
                pd.testing.assert_frame_equal(
                    actual[b.SECTOR_COLS], t[f"{tabel}_KTN_Tot1"]
                )

    def test_empty_and_csv(self):
        """Keep all schemas and export three reports even with empty input."""
        t = fixture()
        for name in ("IT0001_MND", "IT0014", "IT0015"):
            t[name] = t[name].iloc[:0]
        with tempfile.TemporaryDirectory() as tmp:
            config = b.BulkmutConfig(var_outputdir=Path(tmp))
            results = b.run(t, config)
            self.assertTrue(results["ORGANISATIE_CONTR_a"].empty)
            self.assertTrue(results["LOONCOMP_TABEL_ADR_FOUT"].empty)
            self.assertEqual(set(p.name for p in Path(tmp).iterdir()), {
                "ORG_CONTR_KTN.csv",
                "ORG_CONTR_KTN_TOT.csv",
                "TABEL_ADR_CONTR_FOUT.csv",
            })
            for _, tabel, _ in b.SECTORS:
                self.assertEqual(list(results[f"{tabel}_KTN_Tot1"].columns), b.SECTOR_COLS)
                self.assertTrue(results[f"{tabel}_KTN_Tot1"].empty)

    def test_validate_and_no_source_mutation(self):
        """Check helpful missing-schema errors and read-only input frames."""
        t = fixture()
        before = {name: data.copy(deep=True) for name, data in t.items()}
        b.run(t, export=False)
        for name, data in before.items():
            pd.testing.assert_frame_equal(data, t[name])
        del t["IT0015"]
        with self.assertRaisesRegex(ValueError, "IT0015: table missing"):
            b.run(t, export=False)


if __name__ == "__main__":
    unittest.main()
