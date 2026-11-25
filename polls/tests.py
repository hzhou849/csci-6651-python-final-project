from django.test import TestCase

# Create your tests here.
from decimal import Decimal
from django.db import IntegrityError, transaction
from django.utils import timezone
from .models import Account, CTransaction, Position, Stock

class StockTest(TestCase):

    def test_create_stock(self):
        stock = Stock.objects.create(
            stock_id="NASDAQ:AMZN",
            exchange="NASDAQ",
            ticker="AMZN",
            stock_name="Amazon",
        )

        actual_stock = Stock.objects.get(stock_id="NASDAQ:AMZN")

        self.assertEqual(stock.stock_id, actual_stock.stock_id)
        self.assertEqual(actual_stock.stock_name, "Amazon")

    def test_database_starts_empty(self):
        # AMZN from the test above was rolled back
        self.assertEqual(Stock.objects.count(), 0)

class GetAllPositionsTest(TestCase):

    def setUp(self):
        from datetime import timedelta
        self.stock = Stock.objects.create(
            stock_id="NASDAQ:AMZN", exchange="NASDAQ", ticker="AMZN", stock_name="Amazon",
        )
        self.account = Account.objects.create(account_name="Main", currency="USD")
        self.other_account = Account.objects.create(account_name="Other", currency="USD")
        now = timezone.now()
        self.old_open = Position.objects.create(
            stock_id=self.stock, account_id=self.account, side=Position.Side.BUY,
            quantity=10, entry_price=Decimal("100.00"), entry_time=now - timedelta(days=2),
        )
        self.closed = Position.objects.create(
            stock_id=self.stock, account_id=self.account, side=Position.Side.BUY,
            quantity=5, entry_price=Decimal("120.00"), entry_time=now - timedelta(days=1),
            square_off_price=Decimal("130.00"), square_off_time=now, status=Position.Status.CLOSED,
        )
        self.new_open_other = Position.objects.create(
            stock_id=self.stock, account_id=self.other_account, side=Position.Side.SELL,
            quantity=3, entry_price=Decimal("125.00"), entry_time=now,
        )

    def test_returns_all_newest_first(self):
        from .services import get_all_positions
        ids = [p["position_id"] for p in get_all_positions()]
        self.assertEqual(ids, [self.new_open_other.position_id, self.closed.position_id, self.old_open.position_id])

    def test_dict_fields(self):
        from .services import get_all_positions
        p = get_all_positions(status="CLOSED")[0]
        self.assertEqual(p["stock_id"], "NASDAQ:AMZN")
        self.assertEqual(p["account_id"], self.account.account_id)
        self.assertEqual(p["quantity"], 5)
        self.assertEqual(p["square_off_price"], Decimal("130.00"))

    def test_filter_by_status_and_account(self):
        from .services import get_all_positions
        self.assertEqual(len(get_all_positions(status="open")), 2)
        self.assertEqual(len(get_all_positions(account_id=self.account.account_id)), 2)
        both = get_all_positions(status="OPEN", account_id=self.account.account_id)
        self.assertEqual([p["position_id"] for p in both], [self.old_open.position_id])

    def test_bad_status_raises(self):
        from .services import get_all_positions
        with self.assertRaises(ValueError):
            get_all_positions(status="PENDING")

    def test_empty_database(self):
        from .services import get_all_positions
        Position.objects.all().delete()
        self.assertEqual(get_all_positions(), [])


class GetAllAccountsTest(TestCase):

    def test_returns_all_oldest_first(self):
        from .services import get_all_accounts
        first = Account.objects.create(account_name="Main", currency="USD", cash_balance=Decimal("500.00"))
        second = Account.objects.create(account_name="Savings", currency="CAD")

        accounts = get_all_accounts()

        self.assertEqual([a["account_id"] for a in accounts], [first.account_id, second.account_id])
        self.assertEqual(accounts[0]["account_name"], "Main")
        self.assertEqual(accounts[0]["cash_balance"], Decimal("500.00"))
        self.assertEqual(accounts[1]["currency"], "CAD")
        self.assertEqual(accounts[1]["cash_balance"], Decimal("0.00"))

    def test_empty_database(self):
        from .services import get_all_accounts
        self.assertEqual(get_all_accounts(), [])


class CreateAccountTest(TestCase):

    def test_creates_account_without_deposit(self):
        from .services import create_account
        account = create_account("  Main Brokerage ", "usd")

        self.assertEqual(account["account_name"], "Main Brokerage")
        self.assertEqual(account["currency"], "USD")
        self.assertEqual(account["cash_balance"], Decimal("0"))
        self.assertTrue(Account.objects.filter(account_id=account["account_id"]).exists())
        self.assertEqual(CTransaction.objects.count(), 0)

    def test_initial_deposit_creates_deposit_transaction(self):
        from .services import create_account
        account = create_account("Main", "USD", initial_deposit="1000.50")

        saved = Account.objects.get(account_id=account["account_id"])
        self.assertEqual(saved.cash_balance, Decimal("1000.50"))
        txn = CTransaction.objects.get()
        self.assertEqual(txn.account_id, saved)
        self.assertEqual(txn.txn_type, "DEPOSIT")
        self.assertEqual(txn.amount, Decimal("1000.50"))

    def test_float_deposit_is_exact(self):
        from .services import create_account
        account = create_account("Main", "USD", initial_deposit=0.1)
        self.assertEqual(account["cash_balance"], Decimal("0.1"))

    def test_invalid_inputs_raise_and_save_nothing(self):
        from .services import create_account
        bad_inputs = [
            ("", "USD", 0),
            ("   ", "USD", 0),
            ("x" * 101, "USD", 0),
            ("Main", "US", 0),
            ("Main", "US1", 0),
            ("Main", None, 0),
            ("Main", "USD", -5),
            ("Main", "USD", "abc"),
            ("Main", "USD", "10.001"),
            ("Main", "USD", "NaN"),
        ]
        for name, currency, deposit in bad_inputs:
            with self.subTest(name=name, currency=currency, deposit=deposit):
                with self.assertRaises(ValueError):
                    create_account(name, currency, deposit)
        self.assertEqual(Account.objects.count(), 0)
        self.assertEqual(CTransaction.objects.count(), 0)


class DepositTest(TestCase):

    def setUp(self):
        self.account = Account.objects.create(
            account_name="Main", currency="USD", cash_balance=Decimal("100.00"),
        )

    def test_adds_money_and_saves_transaction(self):
        from .services import deposit
        result = deposit(self.account.account_id, "50.25")

        self.assertEqual(result["cash_balance"], Decimal("150.25"))
        self.account.refresh_from_db()
        self.assertEqual(self.account.cash_balance, Decimal("150.25"))
        txn = CTransaction.objects.get()
        self.assertEqual(txn.account_id, self.account)
        self.assertEqual(txn.txn_type, "DEPOSIT")
        self.assertEqual(txn.amount, Decimal("50.25"))
        self.assertIsNone(txn.position_id)

    def test_multiple_deposits_add_up(self):
        from .services import deposit
        deposit(self.account.account_id, 10)
        deposit(self.account.account_id, 0.1)
        result = deposit(self.account.account_id, "0.20")

        self.assertEqual(result["cash_balance"], Decimal("110.30"))
        self.assertEqual(CTransaction.objects.count(), 3)

    def test_unknown_account_raises_and_saves_nothing(self):
        from .services import deposit
        with self.assertRaises(ValueError):
            deposit(999999, 50)
        self.assertEqual(CTransaction.objects.count(), 0)

    def test_invalid_amounts_raise_and_save_nothing(self):
        from .services import deposit
        for amount in [0, -5, "abc", "10.001", "NaN", "Infinity", None]:
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    deposit(self.account.account_id, amount)
        self.account.refresh_from_db()
        self.assertEqual(self.account.cash_balance, Decimal("100.00"))
        self.assertEqual(CTransaction.objects.count(), 0)


class GetAllTransactionsTest(TestCase):

    def setUp(self):
        from .services import create_account, deposit
        self.main_id = create_account("Main", "USD", initial_deposit=1000)["account_id"]
        self.other_id = create_account("Other", "USD", initial_deposit=50)["account_id"]
        deposit(self.main_id, 25)

        stock = Stock.objects.create(
            stock_id="NASDAQ:AMZN", exchange="NASDAQ", ticker="AMZN", stock_name="Amazon",
        )
        self.position = Position.objects.create(
            stock_id=stock, account_id_id=self.main_id, side=Position.Side.BUY,
            quantity=2, entry_price=Decimal("100.00"), entry_time=timezone.now(),
        )
        self.buy = CTransaction.objects.create(
            account_id_id=self.main_id, position_id=self.position,
            txn_type=CTransaction.Transaction_Type.BUY, amount=Decimal("-200.00"),
        )

    def test_returns_all_newest_first(self):
        from .services import get_all_transactions
        txns = get_all_transactions()
        ids = [t["txn_id"] for t in txns]
        self.assertEqual(len(txns), 4)
        self.assertEqual(ids, sorted(ids, reverse=True))
        self.assertEqual(txns[0]["txn_id"], self.buy.txn_id)

    def test_dict_fields(self):
        from .services import get_all_transactions
        buy = get_all_transactions(txn_type="BUY")[0]
        self.assertEqual(buy["account_id"], self.main_id)
        self.assertEqual(buy["position_id"], self.position.position_id)
        self.assertEqual(buy["amount"], Decimal("-200.00"))
        deposit_txn = get_all_transactions(account_id=self.other_id)[0]
        self.assertIsNone(deposit_txn["position_id"])
        self.assertEqual(deposit_txn["amount"], Decimal("50.00"))

    def test_filters(self):
        from .services import get_all_transactions
        self.assertEqual(len(get_all_transactions(account_id=self.main_id)), 3)
        self.assertEqual(len(get_all_transactions(txn_type="deposit")), 3)
        self.assertEqual(len(get_all_transactions(account_id=self.main_id, txn_type="DEPOSIT")), 2)
        self.assertEqual(get_all_transactions(txn_type="WITHDRAW"), [])

    def test_bad_txn_type_raises(self):
        from .services import get_all_transactions
        with self.assertRaises(ValueError):
            get_all_transactions(txn_type="REFUND")
