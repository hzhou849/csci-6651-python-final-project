# Written by hand: Stock is now keyed by ticker_id (e.g. "AMZN"), Position is
# one averaged row per (account, ticker), and cash transactions carry the
# trade details. The old Stock / Position / CTransaction tables are dropped
# and recreated (they held no data when this was written). Account is untouched.

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('polls', '0003_initial'),
    ]

    operations = [
        # --- drop the old tables (transactions first, they point at positions) ---
        migrations.DeleteModel(name='CTransaction'),
        migrations.DeleteModel(name='Position'),
        migrations.DeleteModel(name='Stock'),

        # --- new tables ---
        migrations.CreateModel(
            name='Stock',
            fields=[
                ('ticker_id', models.CharField(max_length=10, primary_key=True, serialize=False)),
                ('stock_name', models.CharField(max_length=255)),
            ],
        ),
        migrations.CreateModel(
            name='Position',
            fields=[
                ('pk', models.CompositePrimaryKey('account_id', 'ticker_id', blank=True, editable=False, primary_key=True, serialize=False)),
                ('account', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='polls.account')),
                ('ticker', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='polls.stock')),
                ('quantity', models.BigIntegerField()),
                ('total_cost', models.DecimalField(decimal_places=2, max_digits=18)),
                ('opened_at', models.DateTimeField()),
                ('updated_at', models.DateTimeField()),
            ],
            options={
                'constraints': [
                    models.CheckConstraint(condition=models.Q(('quantity__gt', 0)), name='position_quantity_positive'),
                    models.CheckConstraint(condition=models.Q(('total_cost__gt', 0)), name='position_total_cost_positive'),
                ],
            },
        ),
        migrations.CreateModel(
            name='CTransaction',
            fields=[
                ('txn_id', models.BigAutoField(primary_key=True, serialize=False)),
                ('account', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='polls.account')),
                ('txn_type', models.CharField(choices=[('DEPOSIT', 'Deposit'), ('WITHDRAW', 'Withdraw'), ('BUY', 'Buy'), ('SELL', 'Sell')], max_length=8)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=18)),
                ('txn_time', models.DateTimeField(default=django.utils.timezone.now)),
                ('ticker', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='polls.stock')),
                ('quantity', models.BigIntegerField(blank=True, null=True)),
                ('price', models.DecimalField(blank=True, decimal_places=2, max_digits=18, null=True)),
                ('realized_pnl', models.DecimalField(blank=True, decimal_places=2, max_digits=18, null=True)),
            ],
            options={
                'constraints': [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(('price__gt', 0), ('quantity__gt', 0), ('ticker__isnull', False), ('txn_type__in', ['BUY', 'SELL'])),
                            models.Q(('price__isnull', True), ('quantity__isnull', True), ('ticker__isnull', True), ('txn_type__in', ['DEPOSIT', 'WITHDRAW'])),
                            _connector='OR',
                        ),
                        name='cash_txn_trade_details_match_type',
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(('realized_pnl__isnull', False), ('txn_type', 'SELL')),
                            models.Q(models.Q(('txn_type', 'SELL'), _negated=True), ('realized_pnl__isnull', True)),
                            _connector='OR',
                        ),
                        name='cash_txn_realized_pnl_only_on_sell',
                    ),
                ],
            },
        ),
    ]
