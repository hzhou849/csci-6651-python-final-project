from django.db import models
from decimal import Decimal
from django.db.models import Q
from django.utils import timezone

# Create your models here.
# Don't forget to type the following in terminal after each change in schema:
# python manage.py makemigrations
# python manage.py migrate

class Stock(models.Model):
    ticker_id = models.CharField(max_length=10, primary_key=True)  # e.g. AMZN
    stock_name = models.CharField(max_length=255)                  # Amazon Corporation

    def __str__(self):
        return self.ticker_id

class Account(models.Model):
    account_id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey("auth.User", on_delete=models.CASCADE)
    account_name = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)
    cash_balance = models.DecimalField(max_digits=18, decimal_places=2, default=Decimal("0.00"))

    def __str__(self):
        return self.account_name

class Position(models.Model):
    """
    The shares of one stock an account currently holds.

    There is at most one row per (account, ticker): buying more of the same
    stock adds to it and averages the price, selling takes shares away, and
    the row is deleted once every share is sold.
    """
    pk = models.CompositePrimaryKey("account_id", "ticker_id")
    account = models.ForeignKey(Account, on_delete=models.CASCADE)   # column: account_id
    ticker = models.ForeignKey(Stock, on_delete=models.PROTECT)      # column: ticker_id
    quantity = models.BigIntegerField()                              # shares held right now
    # What was paid for the shares still held. Stored instead of an average
    # price so it stays exact; average price = total_cost / quantity.
    total_cost = models.DecimalField(max_digits=18, decimal_places=2)
    opened_at = models.DateTimeField()          # first buy since the position was empty
    updated_at = models.DateTimeField()         # last buy or sell

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="position_quantity_positive",
            ),
            models.CheckConstraint(
                condition=Q(total_cost__gt=0),
                name="position_total_cost_positive",
            ),
        ]

    @property
    def average_price(self):
        return self.total_cost / self.quantity

    def __str__(self):
        return f"{self.account_id}: {self.quantity} {self.ticker_id} @ {self.average_price:.4f}"

class CTransaction(models.Model):
    class Transaction_Type(models.TextChoices):
        DEPOSIT = "DEPOSIT"
        WITHDRAW = "WITHDRAW"
        BUY = "BUY"
        SELL = "SELL"

    txn_id = models.BigAutoField(primary_key=True)
    account = models.ForeignKey(Account, on_delete=models.CASCADE)   # column: account_id
    txn_type = models.CharField(
        max_length=8,
        choices=Transaction_Type,
    )
    amount = models.DecimalField(max_digits=18, decimal_places=2)  # + money in, - money out
    txn_time = models.DateTimeField(default=timezone.now)

    # Only for BUY / SELL (empty for DEPOSIT / WITHDRAW):
    ticker = models.ForeignKey(Stock, on_delete=models.PROTECT, null=True, blank=True)
    quantity = models.BigIntegerField(null=True, blank=True)
    price = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    # Only for SELL: sale money minus what those shares cost.
    realized_pnl = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)

    class Meta:
        constraints = [
            # A BUY or SELL says which stock, how many shares and at what price;
            # a DEPOSIT or WITHDRAW has none of those.
            models.CheckConstraint(
                condition=(
                    Q(
                        txn_type__in=["BUY", "SELL"],
                        ticker__isnull=False,
                        quantity__gt=0,
                        price__gt=0,
                    )
                    | Q(
                        txn_type__in=["DEPOSIT", "WITHDRAW"],
                        ticker__isnull=True,
                        quantity__isnull=True,
                        price__isnull=True,
                    )
                ),
                name="cash_txn_trade_details_match_type",
            ),
            # Only a SELL has a realized profit / loss.
            models.CheckConstraint(
                condition=(
                    Q(txn_type="SELL", realized_pnl__isnull=False)
                    | (~Q(txn_type="SELL") & Q(realized_pnl__isnull=True))
                ),
                name="cash_txn_realized_pnl_only_on_sell",
            ),
        ]

    def __str__(self):
        return f"#{self.txn_id} {self.txn_type} {self.amount}"
