from django.db import models
from decimal import Decimal
from django.db.models import Q, F

# Create your models here.
# Don't forget to type the following in terminal after each change in schema:
# python manage.py makemigrations
# python manage.py migrate

class Stock(models.Model):
    stock_id = models.CharField(max_length=20, primary_key=True) # e.g. NASDAQ:AMZN
    exchange = models.CharField(max_length=10)                   # e.g. NASDAQ
    ticker = models.CharField(max_length=10)                     # e.g. AMZN
    stock_name = models.CharField(max_length=255)                # Amazon Corporation

    def __str__(self):
        return self.stock_id

class Account(models.Model):
    account_id = models.BigAutoField(primary_key=True)
    account_name = models.CharField(max_length=100)
    currency = models.CharField(max_length=5)
    created_at = models.DateTimeField(auto_now_add=True)
    cash_balance = models.DecimalField(max_digits=18, decimal_places=2, default=Decimal("0.00"))

    def __str__(self):
        return f"{self.account_name} ({self.currency})"

class Position(models.Model):
    class Side(models.TextChoices):
        BUY = "BUY"
        SELL = "SELL"

    class Status(models.TextChoices):
        OPEN = "OPEN"
        CLOSED = "CLOSED"

    position_id = models.BigAutoField(primary_key=True)
    stock_id = models.ForeignKey(Stock, on_delete=models.SET_NULL, null=True)
    account_id = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True)
    side = models.CharField(
        max_length=5,
        choices=Side,
    )
    quantity = models.BigIntegerField()
    entry_price = models.DecimalField(max_digits=18, decimal_places=2)
    entry_time = models.DateTimeField()
    square_off_price = models.DecimalField(max_digits=18, decimal_places=2, null=True)
    square_off_time = models.DateTimeField(null=True)
    status = models.CharField(
        max_length=6,
        choices=Status,
        default=Status.OPEN,
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="position_quantity_positive",
            ),
            models.CheckConstraint(
                condition=Q(entry_price__gt=0),
                name="position_entry_price_positive",
            ),
            # OPEN: no square-off data yet. CLOSED: both square-off fields filled in.
            models.CheckConstraint(
                condition=(
                        Q(status="OPEN", square_off_price__isnull=True, square_off_time__isnull=True)
                        | Q(status="CLOSED", square_off_price__isnull=False, square_off_time__isnull=False)
                ),
                name="position_square_off_matches_status",
            ),
            models.CheckConstraint(
                condition=Q(square_off_time__isnull=True) | Q(square_off_time__gte=F("entry_time")),
                name="position_square_off_after_entry",
            ),
        ]

    def __str__(self):
        return f"#{self.position_id} {self.side} {self.quantity} {self.stock_id} ({self.status})"

class CTransaction(models.Model):
    class Transaction_Type(models.TextChoices):
        DEPOSIT = "DEPOSIT"
        WITHDRAW = "WITHDRAW"
        BUY = "BUY"
        SELL = "SELL"

    txn_id = models.BigAutoField(primary_key=True)
    account_id = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True)
    position_id = models.ForeignKey(Position, on_delete=models.SET_NULL, null=True)
    txn_type = models.CharField(
        max_length=8,
        choices=Transaction_Type,
    )
    amount = models.DecimalField(max_digits=18, decimal_places=2)  # + money in, - money out
    txn_time = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # A BUY or SELL must point at the position it belongs to.
            models.CheckConstraint(
                condition=~Q(txn_type__in=["BUY", "SELL"], position_id__isnull=True),
                name="cash_txn_trade_has_position",
            ),
        ]

    def __str__(self):
        return f"#{self.txn_id} {self.txn_type} {self.amount}"