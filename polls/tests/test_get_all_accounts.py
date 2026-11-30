"""
get_all_accounts()

Returns every account as a list of dicts, oldest first:
    [{"account_id", "account_name", "currency", "created_at", "cash_balance"}, ...]

    for account in get_all_accounts():
        print(account["account_name"], account["cash_balance"])

    # works straight away with pandas / Streamlit
    st.dataframe(pd.DataFrame(get_all_accounts()))
"""

from decimal import Decimal

from django.test import TestCase

from polls.services import create_account, get_all_accounts


class GetAllAccountsTest(TestCase):

    def test_returns_every_account_oldest_first(self):
        first = create_account("Main", "USD", initial_deposit=500)
        second = create_account("Savings", "CAD")

        accounts = get_all_accounts()

        self.assertEqual(
            [a["account_id"] for a in accounts],
            [first["account_id"], second["account_id"]],
        )

    def test_each_account_has_its_details(self):
        create_account("Main", "USD", initial_deposit=500)
        create_account("Savings", "CAD")

        main, savings = get_all_accounts()

        self.assertEqual(main["account_name"], "Main")
        self.assertEqual(main["cash_balance"], Decimal("500.00"))
        self.assertEqual(savings["currency"], "CAD")
        self.assertEqual(savings["cash_balance"], Decimal("0.00"))

    def test_returns_an_empty_list_when_there_are_no_accounts(self):
        self.assertEqual(get_all_accounts(), [])
