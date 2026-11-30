"""
delete_account(account_id)

PERMANENTLY deletes an account together with all of its positions and cash
transactions (there is no undo, so ask the user to confirm first).

    result = delete_account(1)
    result["account"]               # the account as it was before deleting
    result["deleted_positions"]     # how many positions were deleted
    result["deleted_transactions"]  # how many cash transactions were deleted

- The account must have no OPEN positions: square them off first.
- Any cash left in the account is deleted with it.
- Other accounts and the Stock table are never touched.

Raises ValueError (and deletes nothing) if the account doesn't exist or
still has OPEN positions.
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
    square_off_position,
)


class DeleteAccountTest(TestCase):

    def setUp(self):
        self.account_id = create_account("Main", "USD", initial_deposit=1000)["account_id"]
        self.other_id = create_account("Other", "USD", initial_deposit=300)["account_id"]

    def test_deletes_the_account_and_its_positions_and_transactions(self):
        deposit(self.account_id, 50)
        position_id = buy_stock(self.account_id, "NASDAQ:AMZN", 2, 100)["position"]["position_id"]
        square_off_position(position_id, 120, quantity=1)  # partial close makes a 2nd position
        square_off_position(position_id, 130)

        result = delete_account(self.account_id)

        self.assertEqual(result["account"]["account_name"], "Main")
        self.assertEqual(result["deleted_positions"], 2)
        self.assertEqual(result["deleted_transactions"], 5)  # 2 deposits, 1 buy, 2 sells
        self.assertIsNone(get_account(self.account_id))
        self.assertFalse(Position.objects.filter(account_id=self.account_id).exists())

    def test_nothing_is_left_without_an_account(self):
        position_id = buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100)["position"]["position_id"]
        square_off_position(position_id, 110)

        delete_account(self.account_id)

        self.assertFalse(Position.objects.filter(account_id__isnull=True).exists())
        self.assertFalse(CTransaction.objects.filter(account_id__isnull=True).exists())

    def test_other_accounts_and_stocks_are_not_touched(self):
        buy_stock(self.other_id, "NASDAQ:AMZN", 1, 100)

        delete_account(self.account_id)

        other = Account.objects.get(account_id=self.other_id)
        self.assertEqual(other.cash_balance, Decimal("200.00"))
        self.assertEqual(Position.objects.filter(account_id=self.other_id).count(), 1)
        self.assertEqual(CTransaction.objects.filter(account_id=self.other_id).count(), 2)
        self.assertTrue(Stock.objects.filter(stock_id="NASDAQ:AMZN").exists())

    def test_refuses_while_the_account_has_open_positions(self):
        buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100)  # still OPEN

        with self.assertRaisesRegex(ValueError, "1 OPEN position"):
            delete_account(self.account_id)

        # nothing was deleted
        self.assertTrue(Account.objects.filter(account_id=self.account_id).exists())
        self.assertEqual(Position.objects.filter(account_id=self.account_id).count(), 1)
        self.assertEqual(CTransaction.objects.filter(account_id=self.account_id).count(), 2)

    def test_unknown_account_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            delete_account(999999)
        self.assertEqual(Account.objects.count(), 2)
