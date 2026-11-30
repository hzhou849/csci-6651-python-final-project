"""
create_account(account_name, currency, initial_deposit=0)

Creates a new account and returns it as a dict:
    {"account_id", "account_name", "currency", "created_at", "cash_balance"}

    account = create_account("Main Brokerage", "USD")
    account = create_account("Main Brokerage", "usd", initial_deposit=1000)

- account_name: 1-100 characters (spaces at the ends are removed).
- currency: 3 letters, saved in UPPERCASE.
- initial_deposit: optional starting cash (0 or more, max 2 decimals).
  If above 0, a DEPOSIT cash transaction is saved too.

Raises ValueError for bad input, and then nothing is saved.
"""

from decimal import Decimal

from django.test import TestCase

from polls.models import Account, CTransaction
from polls.services import create_account


class CreateAccountTest(TestCase):

    def test_creates_an_account_with_zero_cash(self):
        account = create_account("Main Brokerage", "USD")

        self.assertEqual(account["account_name"], "Main Brokerage")
        self.assertEqual(account["currency"], "USD")
        self.assertEqual(account["cash_balance"], Decimal("0"))
        self.assertIsNotNone(account["account_id"])
        self.assertIsNotNone(account["created_at"])
        self.assertTrue(Account.objects.filter(account_id=account["account_id"]).exists())

    def test_no_cash_transaction_is_saved_when_there_is_no_deposit(self):
        create_account("Main", "USD")
        self.assertEqual(CTransaction.objects.count(), 0)

    def test_name_is_trimmed_and_currency_is_uppercased(self):
        account = create_account("  Main Brokerage ", "usd")

        self.assertEqual(account["account_name"], "Main Brokerage")
        self.assertEqual(account["currency"], "USD")

    def test_initial_deposit_sets_the_balance_and_saves_a_deposit_transaction(self):
        account = create_account("Main", "USD", initial_deposit="1000.50")

        self.assertEqual(account["cash_balance"], Decimal("1000.50"))
        txn = CTransaction.objects.get()
        self.assertEqual(txn.account_id_id, account["account_id"])
        self.assertEqual(txn.txn_type, "DEPOSIT")
        self.assertEqual(txn.amount, Decimal("1000.50"))

    def test_initial_deposit_can_be_a_number_or_a_string(self):
        self.assertEqual(create_account("A", "USD", 250)["cash_balance"], Decimal("250"))
        self.assertEqual(create_account("B", "USD", "250.25")["cash_balance"], Decimal("250.25"))

    def test_float_deposits_are_stored_exactly(self):
        # 0.1 as a float is really 0.1000000000000000055..., but 0.1 is saved
        account = create_account("Main", "USD", initial_deposit=0.1)
        self.assertEqual(account["cash_balance"], Decimal("0.1"))

    def test_bad_input_raises_value_error_and_saves_nothing(self):
        bad_inputs = [
            ("", "USD", 0),              # empty name
            ("   ", "USD", 0),           # only spaces
            ("x" * 101, "USD", 0),       # name too long
            ("Main", "US", 0),           # currency not 3 letters
            ("Main", "US1", 0),          # currency has a digit
            ("Main", None, 0),           # no currency
            ("Main", "USD", -5),         # negative deposit
            ("Main", "USD", "abc"),      # deposit not a number
            ("Main", "USD", "10.001"),   # more than 2 decimals
            ("Main", "USD", "NaN"),      # not a real number
        ]
        for name, currency, deposit in bad_inputs:
            with self.subTest(name=name, currency=currency, deposit=deposit):
                with self.assertRaises(ValueError):
                    create_account(name, currency, deposit)

        self.assertEqual(Account.objects.count(), 0)
        self.assertEqual(CTransaction.objects.count(), 0)
