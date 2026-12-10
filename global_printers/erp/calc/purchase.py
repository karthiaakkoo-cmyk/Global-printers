"""
Figures for the Purchase & Supplier Ledger Kit: Purchases KPIs, Supplier Ledger and the Purchase dashboard.

Same rules as the kit:
    amount     = qty × rate
    bill total = amount × (1 + GST %)
    balance    = bill total − paid so far
    pay by     = bill date + the supplier's credit days
    status     = "Paid" (balance ≤ ₹0.50), "Pay now" (pay-by date before today) or "Not yet due"
Months go by the bill date, as in the kit.
"""
from datetime import date, timedelta
from decimal import Decimal

from ..models import BusinessSettings, Purchase, Supplier
from ..utils import add_months, last_months, month_range

ZERO = Decimal('0')
PAID_LIMIT = Decimal('0.5')  # a balance up to 50 paise counts as paid

PAID = 'Paid'
PAY_NOW = 'Pay now'
NOT_DUE = 'Not yet due'
STATUSES = [('pay_now', PAY_NOW), ('not_due', NOT_DUE), ('paid', PAID)]  # (code used in filters / CSS, label)
STATUS_CSS = {label: code for code, label in STATUSES}
DUE_SOON_DAYS = 7
AXIS_STEPS = [Decimal(f) for f in ('1', '0.75', '0.5', '0.25')]  # chart axis labels


def pay_by(bill):
    return bill.date + timedelta(days=bill.supplier.credit_days)


def status(balance, due, today):
    if balance <= PAID_LIMIT:
        return PAID
    return PAY_NOW if due < today else NOT_DUE


def annotate(bills, today):
    """Add .pay_by, .status and .status_css to each bill (the white columns)."""
    for bill in bills:
        bill.pay_by = pay_by(bill)
        bill.status = status(bill.balance, bill.pay_by, today)
        bill.status_css = STATUS_CSS[bill.status]
    return bills


def all_purchases(today):
    return annotate(list(Purchase.objects.select_related('supplier', 'item')), today)


def _sum(bills, attr):
    return sum((getattr(x, attr) for x in bills), ZERO)


def _in_month(bills, first):
    start, end = month_range(first)
    return [x for x in bills if start <= x.date < end]


def summary(settings=None, bills=None):
    """The KPI tiles on Purchases and the Purchase dashboard."""
    settings = settings or BusinessSettings.load()
    today = settings.today
    bills = all_purchases(today) if bills is None else bills
    month = _in_month(bills, today)
    pay_now = [x for x in bills if x.status == PAY_NOW]
    due_soon = [x for x in bills if x.status == NOT_DUE and x.pay_by <= today + timedelta(days=DUE_SOON_DAYS)]
    return {
        'today': today,
        'bills': bills,
        'bought_this_month': _sum(month, 'total'),
        'to_pay': _sum(bills, 'balance'),
        'pay_now': _sum(pay_now, 'balance'),
        'pay_now_bills': len(pay_now),
        'bills_open': sum(1 for x in bills if x.status != PAID),
        'gst_this_month': _sum(month, 'gst'),
        'suppliers_used': len({x.supplier_id for x in bills}),
        'due_soon': _sum(due_soon, 'balance'),
        'due_soon_bills': len(due_soon),
    }


def supplier_ledger(bills, today):
    """Every supplier: bills, bought, paid, balance, pay now + bought by month (heatmap)."""
    months = last_months(today, 6)
    by_supplier = {}
    for x in bills:
        by_supplier.setdefault(x.supplier_id, []).append(x)

    rows = []
    for supplier in Supplier.objects.all():
        sb = by_supplier.get(supplier.id, [])
        if not supplier.is_active and not sb:
            continue
        bought, paid = _sum(sb, 'total'), _sum(sb, 'paid')
        rows.append({
            'supplier': supplier, 'bills': len(sb), 'bought': bought, 'paid': paid, 'balance': bought - paid,
            'pay_now': _sum([x for x in sb if x.status == PAY_NOW], 'balance'),
            'monthly': [_sum(_in_month(sb, m), 'total') for m in months],
        })

    biggest_month = max([v for r in rows for v in r['monthly']] + [Decimal('1')])
    biggest_balance = max([r['balance'] for r in rows] + [Decimal('1')])
    for r in rows:
        r['heat'] = [(v, v / biggest_month) for v in r['monthly']]
        r['balance_bar'] = max(r['balance'], ZERO) / biggest_balance * 100

    totals = {'bills': sum(r['bills'] for r in rows)}
    for key in ('bought', 'paid', 'balance', 'pay_now'):
        totals[key] = sum((r[key] for r in rows), ZERO)
    totals['monthly'] = [sum((r['monthly'][i] for r in rows), ZERO) for i in range(len(months))]
    return {'months': months, 'rows': rows, 'totals': totals}


def months_table(bills, firsts):
    """Month / bought / still unpaid rows, a TOTAL and the chart peak."""
    rows = []
    for first in firsts:
        mb = _in_month(bills, first)
        rows.append({'month': first, 'bought': _sum(mb, 'total'), 'unpaid': _sum(mb, 'balance')})
    totals = {'bought': _sum_rows(rows, 'bought'), 'unpaid': _sum_rows(rows, 'unpaid')}
    peak = max([r['bought'] for r in rows] + [r['unpaid'] for r in rows] + [Decimal('1')])
    for r in rows:
        r['bought_pct'] = r['bought'] / peak * 100
        r['unpaid_pct'] = max(r['unpaid'], ZERO) / peak * 100
    return rows, totals, peak


def _sum_rows(rows, key):
    return sum((r[key] for r in rows), ZERO)


def last_six_months(bills, today):
    return months_table(bills, last_months(today, 6))


def financial_year(bills, today, start_month=4):
    start_month = start_month if 1 <= (start_month or 0) <= 12 else 4
    year = today.year if today.month >= start_month else today.year - 1
    fy_start = date(year, start_month, 1)
    rows, totals, peak = months_table(bills, [add_months(fy_start, i) for i in range(12)])
    return fy_start, rows, totals, peak
