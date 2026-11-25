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
