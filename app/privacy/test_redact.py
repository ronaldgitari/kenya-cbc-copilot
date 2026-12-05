"""Unit tests for app/privacy/redact.py. Stdlib unittest only -- no pytest
dependency in this project (see requirements.txt), so this follows that.

Run with:  python3 -m unittest app.privacy.test_redact -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.privacy.redact import redact, redact_known


class TestRedact(unittest.TestCase):

    def test_empty_and_none(self):
        self.assertEqual(redact(""), "")
        self.assertEqual(redact(None), "")

    def test_mid_sentence_name_is_redacted(self):
        out = redact("James pushed Peter during break and I had to separate them.")
        self.assertNotIn("Peter", out)
        self.assertIn("[REDACTED-NAME]", out)

    def test_tsc_style_id_number_is_redacted(self):
        out = redact("My TSC number is 123456 and I teach at Kerugoya Boys.")
        self.assertNotIn("123456", out)
        self.assertIn("[REDACTED-ID]", out)

    def test_id_placeholder_is_not_double_wrapped(self):
        # Regression test: the capitalized-word pass must not re-match the
        # ID placeholder's own capital letters and wrap it a second time.
        out = redact("My TSC number is 123456.")
        self.assertNotIn("[[", out)
        self.assertEqual(out.count("[REDACTED-ID]"), 1)

    def test_domain_vocabulary_is_not_redacted(self):
        out = redact("The CBC Grade 7 Mathematics strand went well this term.")
        self.assertEqual(out, "The CBC Grade 7 Mathematics strand went well this term.")

    def test_sentence_initial_capitalization_is_not_redacted(self):
        # Documented limitation, not a bug: a name that opens a sentence is
        # indistinguishable here from ordinary English capitalization.
        out = redact("Kevin keeps copying his neighbour's homework.")
        self.assertIn("Kevin", out)

    def test_known_identifier_is_redacted_even_at_sentence_start(self):
        # redact_known() closes the sentence-initial blind spot for any
        # identifier the caller already has on hand.
        out = redact_known("James was late again, same as Mary.", "James")
        self.assertNotIn("James", out)

    def test_known_identifier_placeholder_is_not_double_wrapped(self):
        out = redact_known("Grace Wanjiru submitted her notes.", "Grace Wanjiru")
        self.assertNotIn("[[", out)

    def test_known_identifier_is_case_insensitive(self):
        out = redact_known("james was late again.", "James")
        self.assertNotIn("james", out.lower().replace("[redacted]", ""))

    def test_no_identifiers_given_falls_back_to_generic_pass(self):
        out = redact_known("He said Peter arrived early.", None, "")
        self.assertNotIn("Peter", out)


if __name__ == "__main__":
    unittest.main()
