"""Check verdicts, evidence, and the CLI's input handling."""

from pathlib import Path
import subprocess
import sys
import unittest

from checker import check
from examples import EXAMPLES


class CheckerTests(unittest.TestCase):
    def test_three_examples(self):
        expected = (
            ("GROUNDED", ["SUPPORTED", "SUPPORTED"]),
            ("UNGROUNDED", ["CONTRADICTED", "NOT_IN_REFERENCE"]),
            ("PARTIAL", ["PARTIALLY_SUPPORTED", "CONTRADICTED"]),
        )
        for (name, reference, answer), (overall, verdicts) in zip(EXAMPLES, expected):
            with self.subTest(name=name):
                result = check(reference, answer)
                self.assertEqual(result["overall"], overall)
                self.assertEqual([item["verdict"] for item in result["claims"]], verdicts)

    def test_partial_claim_stays_in_one_piece_and_cites_the_policy(self):
        reference = "Returns are free."
        answer = "Returns are free, but customers must print a label."
        result = check(reference, answer)
        self.assertEqual(result["overall"], "PARTIAL")
        self.assertEqual(len(result["claims"]), 1)
        claim = result["claims"][0]
        self.assertEqual(claim["claim"], answer)
        self.assertEqual(claim["verdict"], "PARTIALLY_SUPPORTED")
        self.assertEqual(claim["evidence"], reference)
        self.assertTrue(claim["reason"])

    def test_negation(self):
        for reference, answer in (
            ("Late fees never apply.", "Late fees apply."),
            ("No late fees apply.", "Late fees apply."),
            ("Orders are non-refundable.", "Orders are refundable."),
            ("Customers can cancel.", "Customers can't cancel."),
        ):
            with self.subTest(reference=reference):
                claim = check(reference, answer)["claims"][0]
                self.assertEqual(claim["verdict"], "CONTRADICTED")
                self.assertEqual(claim["evidence"], reference)

    def test_subscription_cancellation_and_partial_month_refund(self):
        cancellation = "Subscriptions can be cancelled anytime."
        refund = "Refunds are not given for partial months."
        answer = "You can cancel anytime. You will get a refund for the partial month."
        result = check(f"{cancellation} {refund}", answer)
        self.assertEqual(result["overall"], "PARTIAL")
        self.assertEqual(
            [(claim["verdict"], claim["evidence"]) for claim in result["claims"]],
            [("SUPPORTED", cancellation), ("CONTRADICTED", refund)],
        )

    def test_cancellation_of_an_explicitly_different_item_is_unsupported(self):
        result = check(
            "Subscriptions can be canceled anytime.",
            "You can cancel your order anytime.",
        )
        self.assertEqual(result["claims"][0]["verdict"], "NOT_IN_REFERENCE")

    def test_number_mismatch_in_same_rule(self):
        for reference, answer in (
            ("Refunds are allowed within 30 days.", "You can get a refund within 5 days."),
            ("Returns are accepted only within 30 days.", "Returns are accepted only within 60 days."),
            ("The fee is $2.50.", "The fee is $3.50."),
            ("The discount is 15 percent.", "The discount is 10%."),
        ):
            with self.subTest(reference=reference):
                claim = check(reference, answer)["claims"][0]
                self.assertEqual(claim["verdict"], "CONTRADICTED")
                self.assertEqual(claim["evidence"], reference)

    def test_number_without_matching_rule(self):
        reference = "Refunds are allowed within 30 days. Exchanges take 5 days."
        claim = check(reference, "Refunds take 5 days.")["claims"][0]
        self.assertEqual(claim["verdict"], "NOT_IN_REFERENCE")
        self.assertIsNone(claim["evidence"])

    def test_decimal_and_currency_are_preserved(self):
        reference = "The admin fee is $1,200.50. The discount is 5 percent."
        result = check(reference, "The admin fee is $1200.5; the discount is 5%.")
        self.assertEqual(result["overall"], "GROUNDED")
        self.assertEqual(result["claims"][0]["evidence"], "The admin fee is $1,200.50.")

    def test_overlap_without_matching_statement(self):
        reference = "Customers must use a receipt for returns."
        claim = check(reference, "Customers can return a used receipt.")["claims"][0]
        self.assertEqual(claim["verdict"], "NOT_IN_REFERENCE")

    def test_dropped_condition(self):
        reference = "Returns are free only if items are unused."
        claim = check(reference, "Returns are free.")["claims"][0]
        self.assertEqual(claim["verdict"], "NOT_IN_REFERENCE")

    def test_compound_claim_can_be_fully_supported(self):
        reference = "Returns are free. Customers must print a label."
        result = check(reference, "Returns are free and customers must print a label.")
        self.assertEqual(result["overall"], "GROUNDED")
        self.assertEqual(len(result["claims"]), 1)

    def test_non_prefix_on_subject_is_not_an_opposite_assertion(self):
        result = check("Non-members can return items.", "Members can return items.")
        self.assertEqual(result["claims"][0]["verdict"], "NOT_IN_REFERENCE")

    def test_potentially_missing_conditions(self):
        reference = "Returns are free. Items must be unused. Customers must include a receipt."
        result = check(reference, "Returns are free and items must be unused.")
        self.assertEqual(result["overall"], "GROUNDED")
        self.assertEqual(
            result["potentially_missing_conditions"],
            ["Customers must include a receipt."],
        )

    def test_blank_inputs_raise_value_error(self):
        for reference, answer, message in (
            ("", "An answer.", "Reference must not be empty."),
            (" \t\n", "An answer.", "Reference must not be empty."),
            ("A policy.", "", "Answer must not be empty."),
            ("A policy.", " \t\n", "Answer must not be empty."),
        ):
            with self.subTest(reference=reference, answer=answer):
                with self.assertRaises(ValueError) as error:
                    check(reference, answer)
                self.assertEqual(str(error.exception), message)

    def test_cli_rejects_empty_inputs(self):
        for reference, answer, message in (
            ("", "An answer.", "Reference must not be empty."),
            ("A policy.", "", "Answer must not be empty."),
        ):
            with self.subTest(reference=reference, answer=answer):
                script = Path(__file__).with_name("checker.py")
                result = subprocess.run(
                    [sys.executable, str(script), "--reference", reference, "--answer", answer],
                    capture_output=True, text=True, check=False,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)


if __name__ == "__main__":
    unittest.main()
