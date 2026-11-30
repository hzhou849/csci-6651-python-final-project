"""
get_account(account_id)

Returns one account as a dict, or None if there's no account with that id:
    {"account_id", "account_name", "currency", "created_at", "cash_balance"}

    account = get_account(1)
    if account is None:
        print("no such account")
    else:
        print(account["cash_balance"])
"""

from decimal import Decimal

from django.test import TestCase

from polls.services import create_account, deposit, get_account


class GetAccountTest(TestCase):

    def test_returns_the_account_as_a_dict(self):
        created = create_account("Main", "USD", initial_deposit=250)

        account = get_account(created["account_id"])

        self.assertEqual(account, created)
        self.assertEqual(account["account_name"], "Main")
        self.assertEqual(account["cash_balance"], Decimal("250.00"))

    def test_shows_the_current_balance(self):
        account_id = create_account("Main", "USD")["account_id"]
        deposit(account_id, 40)

        self.assertEqual(get_account(account_id)["cash_balance"], Decimal("40.00"))

    def test_returns_none_when_the_account_does_not_exist(self):
        self.assertIsNone(get_account(999999))
