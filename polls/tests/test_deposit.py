"""
deposit(account_id, amount)

Adds money to an account and returns the updated account dict.

    account = deposit(1, 500)
    account = deposit(1, "49.99")
    print(account["cash_balance"])

- amount: more than 0, max 2 decimals (number or string).
- Saves a DEPOSIT cash transaction AND raises cash_balance, both or neither.

Raises ValueError (and saves nothing) if the amount is bad or the account
doesn't exist.
"""

from decimal import Decimal

from django.test import TestCase

from polls.models import Account, CTransaction
from polls.services import create_account, deposit


class DepositTest(TestCase):

    def setUp(self):
        self.account_id = create_account("Main", "USD", initial_deposit=100)["account_id"]
        CTransaction.objects.all().delete()  # start each test with no cash history

    def balance(self):
        return Account.objects.get(account_id=self.account_id).cash_balance

    def test_adds_the_money_to_the_balance(self):
        account = deposit(self.account_id, "50.25")

        self.assertEqual(account["cash_balance"], Decimal("150.25"))
        self.assertEqual(self.balance(), Decimal("150.25"))

    def test_saves_a_deposit_transaction(self):
        deposit(self.account_id, "50.25")

        txn = CTransaction.objects.get()
        self.assertEqual(txn.account_id_id, self.account_id)
        self.assertEqual(txn.txn_type, "DEPOSIT")
        self.assertEqual(txn.amount, Decimal("50.25"))
        self.assertIsNone(txn.position_id)  # deposits aren't linked to a position

    def test_several_deposits_add_up(self):
        deposit(self.account_id, 10)
        deposit(self.account_id, 0.1)
        account = deposit(self.account_id, "0.20")

        self.assertEqual(account["cash_balance"], Decimal("110.30"))
        self.assertEqual(CTransaction.objects.count(), 3)

    def test_unknown_account_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            deposit(999999, 50)
        self.assertEqual(CTransaction.objects.count(), 0)

    def test_bad_amounts_raise_value_error_and_change_nothing(self):
        for amount in [0, -5, "abc", "10.001", "NaN", "Infinity", None]:
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    deposit(self.account_id, amount)

        self.assertEqual(self.balance(), Decimal("100.00"))
        self.assertEqual(CTransaction.objects.count(), 0)
