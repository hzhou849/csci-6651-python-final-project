"""
withdraw(account_id, amount)

Takes money out of an account and returns the updated account dict.

    account = withdraw(1, 200)
    account = withdraw(1, 49.99)

- amount: more than 0, max 2 decimals (int or float).
- Saves a WITHDRAW cash transaction with a NEGATIVE amount (e.g. -200.00)
  AND lowers cash_balance, both or neither.
- The balance can never go below 0.

Raises ValueError (and saves nothing) if the amount is bad, the account
doesn't exist, or there isn't enough cash.
"""

from decimal import Decimal

from django.db.models import Sum
from django.test import TestCase

from polls.models import Account, CTransaction
from polls.services import create_account, deposit, withdraw


class WithdrawTest(TestCase):

    def setUp(self):
        self.account_id = create_account("Main", initial_deposit=100)["account_id"]
        CTransaction.objects.all().delete()  # start each test with no cash history

    def balance(self):
        return Account.objects.get(account_id=self.account_id).cash_balance

    def test_takes_the_money_out_of_the_balance(self):
        account = withdraw(self.account_id, 30.25)

        self.assertEqual(account["cash_balance"], Decimal("69.75"))
        self.assertEqual(self.balance(), Decimal("69.75"))

    def test_saves_a_withdraw_transaction_with_a_negative_amount(self):
        withdraw(self.account_id, 30.25)

        txn = CTransaction.objects.get()
        self.assertEqual(txn.txn_type, "WITHDRAW")
        self.assertEqual(txn.amount, Decimal("-30.25"))
        self.assertIsNone(txn.ticker_id)  # withdrawals aren't a trade, so no stock

    def test_you_can_withdraw_the_whole_balance(self):
        account = withdraw(self.account_id, 100)
        self.assertEqual(account["cash_balance"], Decimal("0.00"))

    def test_not_enough_cash_raises_value_error_and_changes_nothing(self):
        with self.assertRaisesRegex(ValueError, "insufficient funds"):
            withdraw(self.account_id, 100.01)

        self.assertEqual(self.balance(), Decimal("100.00"))
        self.assertEqual(CTransaction.objects.count(), 0)

    def test_balance_always_equals_the_sum_of_cash_transactions(self):
        account_id = create_account("Fresh", initial_deposit=500)["account_id"]
        deposit(account_id, 50)
        account = withdraw(account_id, 120.5)

        total = CTransaction.objects.filter(account_id=account_id).aggregate(s=Sum("amount"))["s"]
        self.assertEqual(account["cash_balance"], Decimal("429.50"))
        self.assertEqual(total, account["cash_balance"])

    def test_unknown_account_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            withdraw(999999, 10)

    def test_bad_amounts_raise_value_error_and_change_nothing(self):
        for amount in [0, -5, "abc", 10.001, float("nan"), None]:
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    withdraw(self.account_id, amount)

        self.assertEqual(self.balance(), Decimal("100.00"))
        self.assertEqual(CTransaction.objects.count(), 0)
