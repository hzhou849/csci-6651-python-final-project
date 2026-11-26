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


class WithdrawTest(TestCase):

    def setUp(self):
        self.account = Account.objects.create(
            account_name="Main", currency="USD", cash_balance=Decimal("100.00"),
        )

    def test_takes_money_out_and_saves_negative_transaction(self):
        from .services import withdraw
        result = withdraw(self.account.account_id, "30.25")

        self.assertEqual(result["cash_balance"], Decimal("69.75"))
        self.account.refresh_from_db()
        self.assertEqual(self.account.cash_balance, Decimal("69.75"))
        txn = CTransaction.objects.get()
        self.assertEqual(txn.account_id, self.account)
        self.assertEqual(txn.txn_type, "WITHDRAW")
        self.assertEqual(txn.amount, Decimal("-30.25"))
        self.assertIsNone(txn.position_id)

    def test_can_withdraw_entire_balance(self):
        from .services import withdraw
        result = withdraw(self.account.account_id, 100)
        self.assertEqual(result["cash_balance"], Decimal("0.00"))

    def test_balance_matches_sum_of_transactions(self):
        from django.db.models import Sum
        from .services import create_account, deposit, withdraw
        account_id = create_account("Fresh", "USD", initial_deposit=500)["account_id"]
        deposit(account_id, 50)
        result = withdraw(account_id, 120.5)

        total = CTransaction.objects.filter(account_id=account_id).aggregate(s=Sum("amount"))["s"]
        self.assertEqual(result["cash_balance"], Decimal("429.50"))
        self.assertEqual(total, result["cash_balance"])

    def test_insufficient_funds_raises_and_saves_nothing(self):
        from .services import withdraw
        with self.assertRaisesRegex(ValueError, "insufficient funds"):
            withdraw(self.account.account_id, "100.01")
        self.account.refresh_from_db()
        self.assertEqual(self.account.cash_balance, Decimal("100.00"))
        self.assertEqual(CTransaction.objects.count(), 0)

    def test_unknown_account_raises(self):
        from .services import withdraw
        with self.assertRaisesRegex(ValueError, "not found"):
            withdraw(999999, 10)
        self.assertEqual(CTransaction.objects.count(), 0)

    def test_invalid_amounts_raise_and_save_nothing(self):
        from .services import withdraw
        for amount in [0, -5, "abc", "10.001", "NaN", None]:
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    withdraw(self.account.account_id, amount)
        self.account.refresh_from_db()
        self.assertEqual(self.account.cash_balance, Decimal("100.00"))
        self.assertEqual(CTransaction.objects.count(), 0)


class StockServiceTest(TestCase):

    def test_creates_new_stock_from_stock_id(self):
        from .services import get_or_create_stock
        stock = get_or_create_stock(" nasdaq:amzn ", "Amazon.com, Inc.")

        self.assertEqual(stock, {
            "stock_id": "NASDAQ:AMZN", "exchange": "NASDAQ",
            "ticker": "AMZN", "stock_name": "Amazon.com, Inc.",
        })
        self.assertEqual(Stock.objects.count(), 1)

    def test_existing_stock_is_returned_not_duplicated(self):
        from .services import get_or_create_stock
        get_or_create_stock("NASDAQ:AMZN", "Amazon")
        again = get_or_create_stock("NASDAQ:AMZN", "Different Name")

        self.assertEqual(again["stock_name"], "Amazon")
        self.assertEqual(Stock.objects.count(), 1)

    def test_name_defaults_to_ticker(self):
        from .services import get_or_create_stock
        self.assertEqual(get_or_create_stock("NYSE:BRK.B")["stock_name"], "BRK.B")

    def test_get_stock_and_get_all_stocks(self):
        from .services import get_all_stocks, get_or_create_stock, get_stock
        self.assertIsNone(get_stock("NASDAQ:AMZN"))
        get_or_create_stock("NYSE:IBM")
        get_or_create_stock("NASDAQ:AMZN")

        self.assertEqual(get_stock("nasdaq:amzn")["ticker"], "AMZN")
        self.assertEqual([s["stock_id"] for s in get_all_stocks()], ["NASDAQ:AMZN", "NYSE:IBM"])

    def test_invalid_stock_id_raises(self):
        from .services import get_or_create_stock
        for stock_id in ["", None, "AMZN", "NASDAQ:", ":AMZN", "NAS DAQ:AMZN",
                         "NASDAQ:AMZN:X", "TOOLONGEXCHANGE:AMZN", "NASDAQ:TOOLONGTICKER"]:
            with self.subTest(stock_id=stock_id):
                with self.assertRaises(ValueError):
                    get_or_create_stock(stock_id)
        self.assertEqual(Stock.objects.count(), 0)


class BuyStockTest(TestCase):

    def setUp(self):
        from .services import create_account
        self.account_id = create_account("Main", "USD", initial_deposit=1000)["account_id"]

    def test_buy_new_stock(self):
        from .services import buy_stock
        result = buy_stock(self.account_id, "nasdaq:amzn", 3, "150.10", stock_name="Amazon")

        # stock was added
        stock = Stock.objects.get(stock_id="NASDAQ:AMZN")
        self.assertEqual((stock.exchange, stock.ticker, stock.stock_name), ("NASDAQ", "AMZN", "Amazon"))

        # position is open
        pos = result["position"]
        self.assertEqual(pos["stock_id"], "NASDAQ:AMZN")
        self.assertEqual(pos["account_id"], self.account_id)
        self.assertEqual(pos["side"], "BUY")
        self.assertEqual(pos["quantity"], 3)
        self.assertEqual(pos["entry_price"], Decimal("150.10"))
        self.assertEqual(pos["status"], "OPEN")
        self.assertIsNone(pos["square_off_price"])

        # cash went down by 3 x 150.10 = 450.30
        self.assertEqual(result["account"]["cash_balance"], Decimal("549.70"))
        txn = CTransaction.objects.get(txn_type="BUY")
        self.assertEqual(txn.amount, Decimal("-450.30"))
        self.assertEqual(txn.position_id_id, pos["position_id"])

    def test_buy_existing_stock_does_not_duplicate_it(self):
        from .services import buy_stock, get_or_create_stock
        get_or_create_stock("NASDAQ:AMZN", "Amazon")
        buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100)
        buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100)

        self.assertEqual(Stock.objects.count(), 1)
        self.assertEqual(Position.objects.count(), 2)

    def test_price_with_more_than_2_decimals_raises(self):
        from .services import buy_stock
        with self.assertRaisesRegex(ValueError, "2 decimal places"):
            buy_stock(self.account_id, "NASDAQ:AMZN", 2, 229.1199951171875)
        self.assertEqual(Position.objects.count(), 0)

    def test_balance_matches_sum_of_transactions(self):
        from django.db.models import Sum
        from .services import buy_stock
        result = buy_stock(self.account_id, "NYSE:IBM", 4, "99.99")
        total = CTransaction.objects.filter(account_id=self.account_id).aggregate(s=Sum("amount"))["s"]
        self.assertEqual(total, result["account"]["cash_balance"])

    def test_can_spend_entire_balance(self):
        from .services import buy_stock
        result = buy_stock(self.account_id, "NASDAQ:AMZN", 10, 100)
        self.assertEqual(result["account"]["cash_balance"], Decimal("0.00"))

    def test_insufficient_funds_saves_nothing_not_even_the_stock(self):
        from .services import buy_stock
        with self.assertRaisesRegex(ValueError, "insufficient funds"):
            buy_stock(self.account_id, "NASDAQ:AMZN", 10, "100.01")

        self.assertEqual(Stock.objects.count(), 0)
        self.assertEqual(Position.objects.count(), 0)
        self.assertEqual(CTransaction.objects.filter(txn_type="BUY").count(), 0)
        self.assertEqual(Account.objects.get(account_id=self.account_id).cash_balance, Decimal("1000.00"))

    def test_unknown_account_saves_nothing(self):
        from .services import buy_stock
        with self.assertRaisesRegex(ValueError, "not found"):
            buy_stock(999999, "NASDAQ:AMZN", 1, 10)
        self.assertEqual(Stock.objects.count(), 0)
        self.assertEqual(Position.objects.count(), 0)

    def test_invalid_inputs_raise_and_save_nothing(self):
        from .services import buy_stock
        bad = [
            dict(stock_id="AMZN", quantity=1, price=10),
            dict(stock_id="NASDAQ:AMZN", quantity=0, price=10),
            dict(stock_id="NASDAQ:AMZN", quantity=-1, price=10),
            dict(stock_id="NASDAQ:AMZN", quantity=1.5, price=10),
            dict(stock_id="NASDAQ:AMZN", quantity="abc", price=10),
            dict(stock_id="NASDAQ:AMZN", quantity=True, price=10),
            dict(stock_id="NASDAQ:AMZN", quantity=1, price=0),
            dict(stock_id="NASDAQ:AMZN", quantity=1, price="0.004"),
            dict(stock_id="NASDAQ:AMZN", quantity=1, price=-10),
            dict(stock_id="NASDAQ:AMZN", quantity=1, price="NaN"),
            dict(stock_id="NASDAQ:AMZN", quantity=1, price=None),
        ]
        for kwargs in bad:
            with self.subTest(**kwargs):
                with self.assertRaises(ValueError):
                    buy_stock(self.account_id, **kwargs)
        with self.assertRaises(ValueError):
            buy_stock(self.account_id, "NASDAQ:AMZN", 1, 10, entry_time="2026-01-01")

        self.assertEqual(Stock.objects.count(), 0)
        self.assertEqual(Position.objects.count(), 0)
        self.assertEqual(Account.objects.get(account_id=self.account_id).cash_balance, Decimal("1000.00"))


class SellStockTest(TestCase):

    def setUp(self):
        from .services import create_account
        self.account_id = create_account("Main", "USD", initial_deposit=100)["account_id"]

    def test_short_sell_opens_sell_position_and_adds_cash(self):
        from .services import sell_stock
        result = sell_stock(self.account_id, "nasdaq:amzn", 3, "150.10", stock_name="Amazon")

        self.assertTrue(Stock.objects.filter(stock_id="NASDAQ:AMZN").exists())
        pos = result["position"]
        self.assertEqual(pos["side"], "SELL")
        self.assertEqual(pos["status"], "OPEN")
        self.assertEqual(pos["quantity"], 3)
        self.assertEqual(pos["entry_price"], Decimal("150.10"))

        # cash went UP by 3 x 150.10 = 450.30
        self.assertEqual(result["account"]["cash_balance"], Decimal("550.30"))
        txn = CTransaction.objects.get(position_id=pos["position_id"])
        self.assertEqual(txn.txn_type, "SELL")
        self.assertEqual(txn.amount, Decimal("450.30"))

    def test_unknown_account_saves_nothing(self):
        from .services import sell_stock
        with self.assertRaisesRegex(ValueError, "not found"):
            sell_stock(999999, "NASDAQ:AMZN", 1, 10)
        self.assertEqual(Stock.objects.count(), 0)
        self.assertEqual(Position.objects.count(), 0)

    def test_invalid_inputs_raise(self):
        from .services import sell_stock
        for kwargs in [
            dict(stock_id="AMZN", quantity=1, price=10),
            dict(stock_id="NASDAQ:AMZN", quantity=0, price=10),
            dict(stock_id="NASDAQ:AMZN", quantity=1, price=0),
            dict(stock_id="NASDAQ:AMZN", quantity=1, price="10.001"),
        ]:
            with self.subTest(**kwargs):
                with self.assertRaises(ValueError):
                    sell_stock(self.account_id, **kwargs)
        self.assertEqual(Position.objects.count(), 0)


class SquareOffPositionTest(TestCase):

    def setUp(self):
        from .services import create_account
        self.account_id = create_account("Main", "USD", initial_deposit=1000)["account_id"]

    def _balance(self):
        return Account.objects.get(account_id=self.account_id).cash_balance

    def test_square_off_buy_position_at_profit(self):
        from .services import buy_stock, square_off_position
        pos_id = buy_stock(self.account_id, "NASDAQ:AMZN", 2, 100)["position"]["position_id"]
        self.assertEqual(self._balance(), Decimal("800.00"))

        result = square_off_position(pos_id, "130.50")

        pos = result["position"]
        self.assertEqual(pos["status"], "CLOSED")
        self.assertEqual(pos["square_off_price"], Decimal("130.50"))
        self.assertIsNotNone(pos["square_off_time"])
        self.assertEqual(result["realized_pnl"], Decimal("61.00"))  # (130.50 - 100) x 2
        self.assertEqual(result["account"]["cash_balance"], Decimal("1061.00"))
        self.assertEqual(self._balance(), Decimal("1061.00"))
        txn = CTransaction.objects.filter(position_id=pos_id).order_by("-txn_id").first()
        self.assertEqual(txn.txn_type, "SELL")
        self.assertEqual(txn.amount, Decimal("261.00"))

    def test_square_off_buy_position_at_loss(self):
        from .services import buy_stock, square_off_position
        pos_id = buy_stock(self.account_id, "NASDAQ:AMZN", 2, 100)["position"]["position_id"]
        result = square_off_position(pos_id, 90)
        self.assertEqual(result["realized_pnl"], Decimal("-20"))
        self.assertEqual(result["account"]["cash_balance"], Decimal("980.00"))

    def test_square_off_sell_position_at_profit(self):
        from .services import sell_stock, square_off_position
        pos_id = sell_stock(self.account_id, "NASDAQ:AMZN", 2, 100)["position"]["position_id"]
        self.assertEqual(self._balance(), Decimal("1200.00"))

        result = square_off_position(pos_id, 80)

        self.assertEqual(result["position"]["status"], "CLOSED")
        self.assertEqual(result["realized_pnl"], Decimal("40"))  # (100 - 80) x 2
        self.assertEqual(result["account"]["cash_balance"], Decimal("1040.00"))
        txn = CTransaction.objects.filter(position_id=pos_id).order_by("-txn_id").first()
        self.assertEqual(txn.txn_type, "BUY")
        self.assertEqual(txn.amount, Decimal("-160"))

    def test_square_off_sell_position_at_loss(self):
        from .services import sell_stock, square_off_position
        pos_id = sell_stock(self.account_id, "NASDAQ:AMZN", 2, 100)["position"]["position_id"]
        result = square_off_position(pos_id, 125)
        self.assertEqual(result["realized_pnl"], Decimal("-50"))
        self.assertEqual(result["account"]["cash_balance"], Decimal("950.00"))

    def test_balance_matches_sum_of_transactions(self):
        from django.db.models import Sum
        from .services import buy_stock, sell_stock, square_off_position
        long_id = buy_stock(self.account_id, "NASDAQ:AMZN", 3, "99.99")["position"]["position_id"]
        short_id = sell_stock(self.account_id, "NYSE:IBM", 5, "20.50")["position"]["position_id"]
        square_off_position(long_id, "101.01")
        result = square_off_position(short_id, "19.75")

        total = CTransaction.objects.filter(account_id=self.account_id).aggregate(s=Sum("amount"))["s"]
        self.assertEqual(total, result["account"]["cash_balance"])

    def test_cannot_square_off_twice(self):
        from .services import buy_stock, square_off_position
        pos_id = buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100)["position"]["position_id"]
        square_off_position(pos_id, 110)
        balance = self._balance()

        with self.assertRaisesRegex(ValueError, "already closed"):
            square_off_position(pos_id, 120)
        self.assertEqual(self._balance(), balance)
        self.assertEqual(CTransaction.objects.filter(position_id=pos_id).count(), 2)

    def test_unknown_position_raises(self):
        from .services import square_off_position
        with self.assertRaisesRegex(ValueError, "not found"):
            square_off_position(999999, 100)

    def test_short_without_enough_cash_to_buy_back_saves_nothing(self):
        from .services import sell_stock, square_off_position, withdraw
        pos_id = sell_stock(self.account_id, "NASDAQ:AMZN", 10, 100)["position"]["position_id"]
        withdraw(self.account_id, 1900)  # balance now 100.00

        with self.assertRaisesRegex(ValueError, "insufficient funds"):
            square_off_position(pos_id, 50)  # needs 500

        # still OPEN, no new cash row, balance unchanged
        pos = Position.objects.get(position_id=pos_id)
        self.assertEqual(pos.status, "OPEN")
        self.assertIsNone(pos.square_off_price)
        self.assertEqual(CTransaction.objects.filter(position_id=pos_id).count(), 1)
        self.assertEqual(self._balance(), Decimal("100.00"))

    def test_square_off_time_before_entry_raises(self):
        from datetime import timedelta
        from .services import buy_stock, square_off_position
        entry = timezone.now()
        pos_id = buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100, entry_time=entry)["position"]["position_id"]
        with self.assertRaisesRegex(ValueError, "before"):
            square_off_position(pos_id, 110, square_off_time=entry - timedelta(seconds=1))
        self.assertEqual(Position.objects.get(position_id=pos_id).status, "OPEN")

    def test_invalid_price_raises_and_keeps_position_open(self):
        from .services import buy_stock, square_off_position
        pos_id = buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100)["position"]["position_id"]
        for price in [0, -1, "abc", "1.001", None]:
            with self.subTest(price=price):
                with self.assertRaises(ValueError):
                    square_off_position(pos_id, price)
        with self.assertRaises(ValueError):
            square_off_position(pos_id, 100, square_off_time="2026-01-01")
        self.assertEqual(Position.objects.get(position_id=pos_id).status, "OPEN")


class GetAccountTest(TestCase):

    def test_returns_account(self):
        from .services import create_account, get_account
        created = create_account("Main", "USD", initial_deposit=250)
        account = get_account(created["account_id"])
        self.assertEqual(account, created)
        self.assertEqual(account["cash_balance"], Decimal("250.00"))

    def test_returns_current_balance(self):
        from .services import create_account, deposit, get_account
        account_id = create_account("Main", "USD")["account_id"]
        deposit(account_id, 40)
        self.assertEqual(get_account(account_id)["cash_balance"], Decimal("40.00"))

    def test_missing_account_returns_none(self):
        from .services import get_account
        self.assertIsNone(get_account(999999))


class GetPositionTest(TestCase):

    def setUp(self):
        from .services import create_account
        self.account_id = create_account("Main", "USD", initial_deposit=1000)["account_id"]

    def test_returns_open_position(self):
        from .services import buy_stock, get_position
        created = buy_stock(self.account_id, "NASDAQ:AMZN", 2, 100)["position"]
        self.assertEqual(get_position(created["position_id"]), created)

    def test_returns_closed_position(self):
        from .services import buy_stock, get_position, square_off_position
        pos_id = buy_stock(self.account_id, "NASDAQ:AMZN", 2, 100)["position"]["position_id"]
        square_off_position(pos_id, 110)

        pos = get_position(pos_id)
        self.assertEqual(pos["status"], "CLOSED")
        self.assertEqual(pos["square_off_price"], Decimal("110.00"))

    def test_missing_position_returns_none(self):
        from .services import get_position
        self.assertIsNone(get_position(999999))


class PartialSquareOffTest(TestCase):

    def setUp(self):
        from .services import create_account
        self.account_id = create_account("Main", "USD", initial_deposit=2000)["account_id"]

    def _balance(self):
        return Account.objects.get(account_id=self.account_id).cash_balance

    def test_partial_close_of_buy_position_splits_it(self):
        from .services import buy_stock, square_off_position
        entry = timezone.now()
        pos_id = buy_stock(self.account_id, "NASDAQ:AMZN", 10, 100, entry_time=entry)["position"]["position_id"]
        self.assertEqual(self._balance(), Decimal("1000.00"))

        result = square_off_position(pos_id, 120, quantity=4)

        # closed piece is a NEW position with 4 shares
        closed = result["position"]
        self.assertNotEqual(closed["position_id"], pos_id)
        self.assertEqual(closed["status"], "CLOSED")
        self.assertEqual(closed["quantity"], 4)
        self.assertEqual(closed["side"], "BUY")
        self.assertEqual(closed["stock_id"], "NASDAQ:AMZN")
        self.assertEqual(closed["account_id"], self.account_id)
        self.assertEqual(closed["entry_price"], Decimal("100.00"))
        self.assertEqual(closed["entry_time"], entry)
        self.assertEqual(closed["square_off_price"], Decimal("120.00"))

        # original keeps 6 shares and stays OPEN
        remaining = result["remaining_position"]
        self.assertEqual(remaining["position_id"], pos_id)
        self.assertEqual(remaining["status"], "OPEN")
        self.assertEqual(remaining["quantity"], 6)
        self.assertIsNone(remaining["square_off_price"])

        # cash + P&L only for the 4 closed shares
        self.assertEqual(result["realized_pnl"], Decimal("80"))  # (120 - 100) x 4
        self.assertEqual(result["account"]["cash_balance"], Decimal("1480.00"))
        txn = CTransaction.objects.get(position_id=closed["position_id"])
        self.assertEqual(txn.txn_type, "SELL")
        self.assertEqual(txn.amount, Decimal("480"))

    def test_partial_close_of_sell_position(self):
        from .services import sell_stock, square_off_position
        pos_id = sell_stock(self.account_id, "NASDAQ:AMZN", 10, 100)["position"]["position_id"]
        result = square_off_position(pos_id, 90, quantity=3)

        self.assertEqual(result["position"]["side"], "SELL")
        self.assertEqual(result["position"]["quantity"], 3)
        self.assertEqual(result["remaining_position"]["quantity"], 7)
        self.assertEqual(result["realized_pnl"], Decimal("30"))  # (100 - 90) x 3
        self.assertEqual(result["account"]["cash_balance"], Decimal("2730.00"))  # 2000 + 1000 - 270
        txn = CTransaction.objects.get(position_id=result["position"]["position_id"])
        self.assertEqual(txn.txn_type, "BUY")
        self.assertEqual(txn.amount, Decimal("-270"))

    def test_close_in_pieces_until_fully_closed(self):
        from .services import buy_stock, get_all_positions, square_off_position
        pos_id = buy_stock(self.account_id, "NASDAQ:AMZN", 10, 100)["position"]["position_id"]
        square_off_position(pos_id, 110, quantity=5)
        square_off_position(pos_id, 120, quantity=3)
        last = square_off_position(pos_id, 130)  # no quantity = the remaining 2

        self.assertEqual(last["position"]["position_id"], pos_id)
        self.assertEqual(last["position"]["quantity"], 2)
        self.assertEqual(last["position"]["status"], "CLOSED")
        self.assertIsNone(last["remaining_position"])

        closed = get_all_positions(status="CLOSED")
        self.assertEqual(sorted(p["quantity"] for p in closed), [2, 3, 5])
        self.assertEqual(get_all_positions(status="OPEN"), [])
        # 1000 + 550 + 360 + 260
        self.assertEqual(self._balance(), Decimal("2170.00"))

    def test_balance_matches_sum_of_transactions(self):
        from django.db.models import Sum
        from .services import buy_stock, sell_stock, square_off_position
        long_id = buy_stock(self.account_id, "NASDAQ:AMZN", 7, "99.99")["position"]["position_id"]
        short_id = sell_stock(self.account_id, "NYSE:IBM", 5, "20.50")["position"]["position_id"]
        square_off_position(long_id, "101.01", quantity=2)
        square_off_position(short_id, "19.75", quantity=4)
        square_off_position(long_id, "98.50")

        total = CTransaction.objects.filter(account_id=self.account_id).aggregate(s=Sum("amount"))["s"]
        self.assertEqual(total, self._balance())

    def test_quantity_equal_to_position_is_a_full_close(self):
        from .services import buy_stock, square_off_position
        pos_id = buy_stock(self.account_id, "NASDAQ:AMZN", 10, 100)["position"]["position_id"]
        result = square_off_position(pos_id, 110, quantity=10)

        self.assertEqual(result["position"]["position_id"], pos_id)
        self.assertEqual(result["position"]["status"], "CLOSED")
        self.assertIsNone(result["remaining_position"])
        self.assertEqual(Position.objects.count(), 1)

    def test_too_many_shares_raises_and_saves_nothing(self):
        from .services import buy_stock, square_off_position
        pos_id = buy_stock(self.account_id, "NASDAQ:AMZN", 10, 100)["position"]["position_id"]
        with self.assertRaisesRegex(ValueError, "only has 10"):
            square_off_position(pos_id, 110, quantity=11)

        pos = Position.objects.get(position_id=pos_id)
        self.assertEqual((pos.status, pos.quantity), ("OPEN", 10))
        self.assertEqual(Position.objects.count(), 1)
        self.assertEqual(self._balance(), Decimal("1000.00"))

    def test_invalid_quantity_raises(self):
        from .services import buy_stock, square_off_position
        pos_id = buy_stock(self.account_id, "NASDAQ:AMZN", 10, 100)["position"]["position_id"]
        for quantity in [0, -1, 2.5, "abc", True]:
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValueError):
                    square_off_position(pos_id, 110, quantity=quantity)
        self.assertEqual(Position.objects.get(position_id=pos_id).quantity, 10)
        self.assertEqual(Position.objects.count(), 1)

    def test_partial_short_without_enough_cash_saves_nothing(self):
        from .services import sell_stock, square_off_position, withdraw
        pos_id = sell_stock(self.account_id, "NASDAQ:AMZN", 10, 100)["position"]["position_id"]
        withdraw(self.account_id, 2900)  # balance now 100.00

        with self.assertRaisesRegex(ValueError, "insufficient funds"):
            square_off_position(pos_id, 50, quantity=3)  # needs 150

        pos = Position.objects.get(position_id=pos_id)
        self.assertEqual((pos.status, pos.quantity), ("OPEN", 10))
        self.assertEqual(Position.objects.count(), 1)
        self.assertEqual(self._balance(), Decimal("100.00"))

    def test_partial_close_on_closed_position_raises(self):
        from .services import buy_stock, square_off_position
        pos_id = buy_stock(self.account_id, "NASDAQ:AMZN", 10, 100)["position"]["position_id"]
        square_off_position(pos_id, 110)
        with self.assertRaisesRegex(ValueError, "already closed"):
            square_off_position(pos_id, 110, quantity=1)
        self.assertEqual(Position.objects.count(), 1)


class GetAllPositionsStockFilterTest(TestCase):

    def setUp(self):
        from .services import buy_stock, create_account, sell_stock, square_off_position
        self.account_id = create_account("Main", "USD", initial_deposit=5000)["account_id"]
        self.amzn_open = buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100)["position"]["position_id"]
        amzn_closed = buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100)["position"]["position_id"]
        square_off_position(amzn_closed, 110)
        self.amzn_closed = amzn_closed
        sell_stock(self.account_id, "NYSE:IBM", 1, 50)

    def test_filter_by_stock(self):
        from .services import get_all_positions
        amzn = get_all_positions(stock_id="NASDAQ:AMZN")
        self.assertEqual(sorted(p["position_id"] for p in amzn), sorted([self.amzn_open, self.amzn_closed]))
        self.assertTrue(all(p["stock_id"] == "NASDAQ:AMZN" for p in amzn))

    def test_stock_filter_is_case_insensitive(self):
        from .services import get_all_positions
        self.assertEqual(len(get_all_positions(stock_id=" nasdaq:amzn ")), 2)

    def test_open_amzn_positions(self):
        from .services import get_all_positions
        result = get_all_positions(status="OPEN", stock_id="NASDAQ:AMZN")
        self.assertEqual([p["position_id"] for p in result], [self.amzn_open])

    def test_stock_with_no_positions_returns_empty(self):
        from .services import get_all_positions
        self.assertEqual(get_all_positions(stock_id="NYSE:GE"), [])

    def test_bad_stock_id_raises(self):
        from .services import get_all_positions
        with self.assertRaises(ValueError):
            get_all_positions(stock_id="AMZN")


class GetTransactionTest(TestCase):

    def test_returns_transaction(self):
        from .services import buy_stock, create_account, get_all_transactions, get_transaction
        account_id = create_account("Main", "USD", initial_deposit=500)["account_id"]
        pos_id = buy_stock(account_id, "NASDAQ:AMZN", 2, 100)["position"]["position_id"]
        buy_txn = get_all_transactions(txn_type="BUY")[0]

        txn = get_transaction(buy_txn["txn_id"])
        self.assertEqual(txn, buy_txn)
        self.assertEqual(txn["account_id"], account_id)
        self.assertEqual(txn["position_id"], pos_id)
        self.assertEqual(txn["amount"], Decimal("-200"))

    def test_missing_transaction_returns_none(self):
        from .services import get_transaction
        self.assertIsNone(get_transaction(999999))


class DeleteAccountTest(TestCase):

    def setUp(self):
        from .services import create_account
        self.account_id = create_account("Main", "USD", initial_deposit=1000)["account_id"]
        self.other_id = create_account("Other", "USD", initial_deposit=300)["account_id"]

    def test_deletes_account_with_its_positions_and_transactions(self):
        from .services import buy_stock, delete_account, deposit, get_account, square_off_position
        deposit(self.account_id, 50)
        pos_id = buy_stock(self.account_id, "NASDAQ:AMZN", 2, 100)["position"]["position_id"]
        square_off_position(pos_id, 120, quantity=1)
        square_off_position(pos_id, 130)

        result = delete_account(self.account_id)

        self.assertEqual(result["account"]["account_name"], "Main")
        self.assertEqual(result["deleted_positions"], 2)       # split by the partial close
        self.assertEqual(result["deleted_transactions"], 5)    # 2 deposits, 1 buy, 2 sells
        self.assertIsNone(get_account(self.account_id))
        self.assertFalse(Position.objects.filter(account_id=self.account_id).exists())
        # nothing left without an account
        self.assertFalse(Position.objects.filter(account_id__isnull=True).exists())
        self.assertFalse(CTransaction.objects.filter(account_id__isnull=True).exists())

    def test_other_accounts_and_stocks_are_untouched(self):
        from .services import buy_stock, delete_account
        buy_stock(self.other_id, "NASDAQ:AMZN", 1, 100)
        delete_account(self.account_id)

        other = Account.objects.get(account_id=self.other_id)
        self.assertEqual(other.cash_balance, Decimal("200.00"))
        self.assertEqual(Position.objects.filter(account_id=self.other_id).count(), 1)
        self.assertEqual(CTransaction.objects.filter(account_id=self.other_id).count(), 2)
        self.assertTrue(Stock.objects.filter(stock_id="NASDAQ:AMZN").exists())

    def test_refuses_while_positions_are_open_and_deletes_nothing(self):
        from .services import buy_stock, delete_account
        buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100)

        with self.assertRaisesRegex(ValueError, "1 OPEN position"):
            delete_account(self.account_id)

        self.assertTrue(Account.objects.filter(account_id=self.account_id).exists())
        self.assertEqual(Position.objects.filter(account_id=self.account_id).count(), 1)
        self.assertEqual(CTransaction.objects.filter(account_id=self.account_id).count(), 2)

    def test_unknown_account_raises(self):
        from .services import delete_account
        with self.assertRaisesRegex(ValueError, "not found"):
            delete_account(999999)
        self.assertEqual(Account.objects.count(), 2)


class GetRealizedPnlTest(TestCase):

    def setUp(self):
        from .services import create_account
        self.account_id = create_account("Main", "USD", initial_deposit=5000)["account_id"]
        self.other_id = create_account("Other", "USD", initial_deposit=5000)["account_id"]

    def test_no_closed_positions_is_zero(self):
        from .services import buy_stock, get_realized_pnl
        self.assertEqual(get_realized_pnl(self.account_id), Decimal("0.00"))
        buy_stock(self.account_id, "NASDAQ:AMZN", 5, 100)  # still OPEN, not counted
        self.assertEqual(get_realized_pnl(self.account_id), Decimal("0.00"))

    def test_adds_up_buy_and_sell_profits_and_losses(self):
        from .services import buy_stock, get_realized_pnl, sell_stock, square_off_position
        long_win = buy_stock(self.account_id, "NASDAQ:AMZN", 2, 100)["position"]["position_id"]
        long_loss = buy_stock(self.account_id, "NASDAQ:AMZN", 3, "50.50")["position"]["position_id"]
        short_win = sell_stock(self.account_id, "NYSE:IBM", 4, 20)["position"]["position_id"]
        short_loss = sell_stock(self.account_id, "NYSE:IBM", 1, 10)["position"]["position_id"]
        square_off_position(long_win, "130.25")   # +60.50
        square_off_position(long_loss, "40.00")   # -31.50
        square_off_position(short_win, "15.10")   # +19.60
        square_off_position(short_loss, "12.00")  # -2.00

        self.assertEqual(get_realized_pnl(self.account_id), Decimal("46.60"))

    def test_matches_sum_of_square_off_results(self):
        from .services import buy_stock, get_realized_pnl, sell_stock, square_off_position
        pos = buy_stock(self.account_id, "NASDAQ:AMZN", 10, "99.99")["position"]["position_id"]
        short = sell_stock(self.account_id, "NYSE:IBM", 6, "20.01")["position"]["position_id"]
        results = [
            square_off_position(pos, "101.11", quantity=3),
            square_off_position(short, "19.99", quantity=2),
            square_off_position(pos, "97.77"),
        ]
        expected = sum(r["realized_pnl"] for r in results)
        self.assertEqual(get_realized_pnl(self.account_id), expected)

    def test_only_counts_this_account(self):
        from .services import buy_stock, get_realized_pnl, square_off_position
        mine = buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100)["position"]["position_id"]
        theirs = buy_stock(self.other_id, "NASDAQ:AMZN", 1, 100)["position"]["position_id"]
        square_off_position(mine, 110)
        square_off_position(theirs, 50)

        self.assertEqual(get_realized_pnl(self.account_id), Decimal("10.00"))
        self.assertEqual(get_realized_pnl(self.other_id), Decimal("-50.00"))

    def test_unknown_account_raises(self):
        from .services import get_realized_pnl
        with self.assertRaisesRegex(ValueError, "not found"):
            get_realized_pnl(999999)


class RealizedPnlByPeriodTest(TestCase):
    """Positions closed at fixed past dates, counted back from a fixed 'now'."""

    def setUp(self):
        from datetime import datetime, timezone as dt_timezone
        from .services import create_account
        self.utc = dt_timezone.utc
        self.now = datetime(2026, 11, 25, 12, 0, tzinfo=self.utc)
        self.account_id = create_account("Main", "USD", initial_deposit=100000)["account_id"]

        # (square-off date, P&L): bought 1 share at 100, sold at 100 + pnl
        self.closes = [
            (datetime(2026, 11, 20, tzinfo=self.utc), 1),     # 5 days ago
            (datetime(2026, 9, 1, tzinfo=self.utc), 10),      # ~3 months ago (inside 3M)
            (datetime(2026, 7, 1, tzinfo=self.utc), -50),     # ~5 months ago
            (datetime(2026, 1, 15, tzinfo=self.utc), 1000),   # this year, ~10 months ago
            (datetime(2025, 12, 1, tzinfo=self.utc), 10000),  # last year, inside 1Y
            (datetime(2024, 6, 1, tzinfo=self.utc), 100000),  # long ago
        ]
        for when, pnl in self.closes:
            self._close_one(when, 100 + pnl)

    def _close_one(self, square_off_time, sell_price):
        from datetime import timedelta
        from .services import buy_stock, square_off_position
        pos_id = buy_stock(
            self.account_id, "NASDAQ:AMZN", 1, 100,
            entry_time=square_off_time - timedelta(days=1),
        )["position"]["position_id"]
        square_off_position(pos_id, sell_price, square_off_time=square_off_time)

    def test_all_periods(self):
        from .services import get_realized_pnl_by_period
        result = get_realized_pnl_by_period(self.account_id, now=self.now)
        self.assertEqual(result, {
            "1M": Decimal("1.00"),
            "3M": Decimal("11.00"),
            "6M": Decimal("-39.00"),
            "1Y": Decimal("10961.00"),
            "YTD": Decimal("961.00"),
            "ALL": Decimal("110961.00"),
        })

    def test_ignores_open_positions_and_other_accounts(self):
        from .services import buy_stock, create_account, get_realized_pnl_by_period
        buy_stock(self.account_id, "NASDAQ:AMZN", 1, 100)  # still OPEN
        other_id = create_account("Other", "USD", initial_deposit=1000)["account_id"]
        self.assertEqual(
            get_realized_pnl_by_period(other_id, now=self.now),
            {k: Decimal("0.00") for k in ["1M", "3M", "6M", "1Y", "YTD", "ALL"]},
        )
        self.assertEqual(get_realized_pnl_by_period(self.account_id, now=self.now)["ALL"],
                         Decimal("110961.00"))

    def test_period_edge_is_included(self):
        from datetime import datetime
        from .services import get_realized_pnl_by_period
        # exactly 3 months before now counts in 3M
        self._close_one(datetime(2026, 8, 25, 12, 0, tzinfo=self.utc), 105)
        self.assertEqual(get_realized_pnl_by_period(self.account_id, now=self.now)["3M"],
                         Decimal("16.00"))

    def test_defaults_to_now(self):
        from .services import get_realized_pnl_by_period
        self.assertEqual(set(get_realized_pnl_by_period(self.account_id)),
                         {"1M", "3M", "6M", "1Y", "YTD", "ALL"})

    def test_unknown_account_and_bad_now_raise(self):
        from .services import get_realized_pnl_by_period
        with self.assertRaisesRegex(ValueError, "not found"):
            get_realized_pnl_by_period(999999)
        with self.assertRaises(ValueError):
            get_realized_pnl_by_period(self.account_id, now="2026-11-25")

    def test_get_realized_pnl_with_since_and_until(self):
        from datetime import datetime
        from .services import get_realized_pnl
        since = datetime(2026, 1, 1, tzinfo=self.utc)
        until = datetime(2026, 8, 1, tzinfo=self.utc)
        self.assertEqual(get_realized_pnl(self.account_id, since=since), Decimal("961.00"))
        self.assertEqual(get_realized_pnl(self.account_id, until=until), Decimal("110950.00"))
        self.assertEqual(get_realized_pnl(self.account_id, since=since, until=until), Decimal("950.00"))
        with self.assertRaises(ValueError):
            get_realized_pnl(self.account_id, since="2026-01-01")


class MonthsAgoTest(TestCase):

    def test_months_ago(self):
        from datetime import datetime, timezone as dt_timezone
        from .services.position_service import _months_ago
        utc = dt_timezone.utc
        self.assertEqual(_months_ago(datetime(2026, 11, 25, 9, tzinfo=utc), 3),
                         datetime(2026, 8, 25, 9, tzinfo=utc))
        self.assertEqual(_months_ago(datetime(2026, 2, 10, tzinfo=utc), 12),
                         datetime(2025, 2, 10, tzinfo=utc))
        self.assertEqual(_months_ago(datetime(2026, 3, 15, tzinfo=utc), 6),
                         datetime(2025, 9, 15, tzinfo=utc))
        # day clamped to the shorter month
        self.assertEqual(_months_ago(datetime(2026, 5, 31, tzinfo=utc), 3),
                         datetime(2026, 2, 28, tzinfo=utc))
        self.assertEqual(_months_ago(datetime(2024, 5, 31, tzinfo=utc), 3),
                         datetime(2024, 2, 29, tzinfo=utc))
