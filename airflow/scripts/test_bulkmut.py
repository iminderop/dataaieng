"""Monthly input validation for the Ketencontrole.

Run: python -m unittest -v test_input
"""

import unittest
import pandas as pd

import bulkmut as b
import data_inladen
from config import Config


class InputTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        """Load the actual monthly input data once."""

        cls.config = Config()
        cls.tables = data_inladen.run(cls.config)

    def test_input_directory(self):
        """Check whether the input directory exists."""

        self.assertTrue(
            self.config.inputdir.is_dir(),
            "Input directory does not exist."
        )

    def test_required_tables(self):
        """Check whether all required tables have been loaded."""

        missing = set(b.REQUIRED_TABLES) - set(self.tables)

        self.assertFalse(
            missing,
            f"Missing input tables: {sorted(missing)}"
        )



if __name__ == "__main__":
    unittest.main()