"""
delete_account(account_id)

PERMANENTLY deletes an account together with all of its cash transactions
(its whole history). There is no undo, so ask the user to confirm first.

    result = delete_account(1)
    result["account"]               # the account as it was before deleting
    result["deleted_transactions"]  # how many cash transactions were deleted

- The account must not hold any stock: sell everything first.
- Any cash left in the account is deleted with it.
- Other accounts and the Stock table are never touched.

Raises ValueError (and deletes nothing) if the account doesn't exist or
still holds stock.
"""

from decimal import Decimal

from django.test import TestCase

from polls.models import Account, CTransaction, Position, Stock
from polls.services import (
    buy_stock,
    create_account,
    delete_account,
    deposit,
    get_account,
    sell_stock,
)


class DeleteAccountTest(TestCase):

    def setUp(self):
        self.account_id = create_account("Main", initial_deposit=1000)["account_id"]
        self.other_id = create_account("Other", initial_deposit=300)["account_id"]

    def test_deletes_the_account_and_its_history(self):
        deposit(self.account_id, 50)
        buy_stock(self.account_id, "AMZN", 2, 100)
        sell_stock(self.account_id, "AMZN", 1, 120)
        sell_stock(self.account_id, "AMZN", 1, 130)

        result = delete_account(self.account_id)

        self.assertEqual(result["account"]["account_name"], "Main")
        self.assertEqual(result["deleted_transactions"], 5)  # 2 deposits, 1 buy, 2 sells
        self.assertIsNone(get_account(self.account_id))
        self.assertFalse(CTransaction.objects.filter(account_id=self.account_id).exists())

    def test_other_accounts_and_stocks_are_not_touched(self):
        buy_stock(self.other_id, "AMZN", 1, 100)

        delete_account(self.account_id)

        other = Account.objects.get(account_id=self.other_id)
        self.assertEqual(other.cash_balance, Decimal("200.00"))
        self.assertEqual(Position.objects.filter(account_id=self.other_id).count(), 1)
        self.assertEqual(CTransaction.objects.filter(account_id=self.other_id).count(), 2)
        self.assertTrue(Stock.objects.filter(ticker_id="AMZN").exists())

    def test_refuses_while_the_account_still_holds_stock(self):
        buy_stock(self.account_id, "IBM", 1, 50)
        buy_stock(self.account_id, "AMZN", 1, 100)

        with self.assertRaisesRegex(ValueError, "still holds AMZN, IBM"):
            delete_account(self.account_id)

        # nothing was deleted
        self.assertTrue(Account.objects.filter(account_id=self.account_id).exists())
        self.assertEqual(Position.objects.filter(account_id=self.account_id).count(), 2)
        self.assertEqual(CTransaction.objects.filter(account_id=self.account_id).count(), 3)

    def test_unknown_account_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            delete_account(999999)
        self.assertEqual(Account.objects.count(), 2)
