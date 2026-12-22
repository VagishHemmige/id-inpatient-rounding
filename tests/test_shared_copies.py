"""Each skill carries its own copy of sheet_common.py, because a skill can be
installed on its own. The copies must stay identical: change both together."""

import pathlib
import unittest

SKILLS = pathlib.Path(__file__).resolve().parents[1] / "plugin" / "skills"


class SharedCopies(unittest.TestCase):
    def test_sheet_common_copies_are_identical(self):
        copies = sorted(SKILLS.glob("*/scripts/sheet_common.py"))
        self.assertGreaterEqual(len(copies), 2, copies)
        first = copies[0].read_bytes()
        for other in copies[1:]:
            self.assertEqual(other.read_bytes(), first,
                             f"{other.relative_to(SKILLS)} differs from {copies[0].relative_to(SKILLS)}; "
                             "make the same change in every copy")


if __name__ == "__main__":
    unittest.main()
