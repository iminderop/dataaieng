"""Monthly settings for the Ketencontrole workflow.

Change these values for a new control period rather than modifying the
processing scripts. All stages receive the same configuration to prevent
inconsistent reporting dates and file locations.
"""

from pathlib import Path
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from calendar import monthrange
from zoneinfo import ZoneInfo

import os

def get_reporting_date():
    month = os.getenv("KETEN_REPORTING_MONTH")

    if month:
        return date.fromisoformat(month + "-01")

    return datetime.now(ZoneInfo("Europe/Amsterdam")).date()

@dataclass(frozen=True)
class Config:
    root: Path = Path(__file__).resolve().parent.parent

    # Determine the current date when the workflow starts.
    reporting_date: date = field(default_factory=get_reporting_date)

    @property
    def var_selectiedatum(self):
        """Selection date: 14th of the reporting month."""
        return self.reporting_date.replace(day=14).isoformat()

    @property
    def var_vorigverw(self):
        """Selection date of the previous reporting month."""
        previous_month = (
            self.reporting_date.replace(day=1) - timedelta(days=1)
        )
        return previous_month.replace(day=14).isoformat()

    @property
    def var_eindemaand(self):
        """Last calendar day of the reporting month."""
        last_day = monthrange(
            self.reporting_date.year,
            self.reporting_date.month
        )[1]

        return self.reporting_date.replace(day=last_day).isoformat()

    @property
    def var_maand(self):
        """Reporting month used in output filenames."""
        return self.reporting_date.strftime("%Y-%m")

    @property
    def inputdir(self):
        return Path(__file__).resolve().parents[2] / "data" / "raw"

    @property
    def var_outputdir(self):
        return Path(__file__).resolve().parents[2] / "data" / "output"
    @property
    def reference_dir(self):
        """Directory containing cross-month reference and lookup files."""
        return self.inputdir 
    def date(self, name):
        """Return a named configuration date at second resolution for SAP comparisons."""
        return pd.Timestamp(getattr(self, name)).as_unit("s")
