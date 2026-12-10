"""
Figures for Dashboard, Job Orders, Payments and Customer Dues.

All figures are "as on" the date in Business Settings (blank = today):
jobs dated after it and payments received after it are ignored, so you
can look back at any earlier date.
"""
from datetime import timedelta
from decimal import Decimal

from django.db.models import DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce

from ..models import BusinessSettings, Customer, JobOrder, Payment
from ..utils import add_months, last_months, month_range

ZERO = Decimal('0')


def jobs_with_received(as_on=None):
    """Job orders with `received_amt` (payments up to as_on) already summed."""
    pay_filter = Q(payments__date__lte=as_on) if as_on else Q()
    qs = JobOrder.objects.select_related('customer').annotate(
        received_amt=Coalesce(
            Sum('payments__amount', filter=pay_filter),
            Value(ZERO), output_field=DecimalField(max_digits=14, decimal_places=2),
        )
    )
    if as_on:
        qs = qs.filter(date__lte=as_on)
    return qs


def _in_month(d, month_first):
    start, end = month_range(month_first)
    return start <= d < end


def payments_total(start, end):
    return Payment.objects.filter(date__gte=start, date__lt=end).aggregate(s=Sum('amount'))['s'] or ZERO


def summary(settings=None):
    """The KPI tiles shared by Dashboard, Job Orders and Payments."""
    settings = settings or BusinessSettings.load()
    today = settings.today
    jobs = list(jobs_with_received(today))
    this_start, this_end = month_range(today)
    last_start = add_months(this_start, -1)

    billed_this_month = [j for j in jobs if j.is_billed and _in_month(j.date, this_start)]
    return {
        'today': today,
        'jobs': jobs,
        'orders_this_month': sum((j.total for j in billed_this_month), ZERO),
        'profit_this_month': sum((j.profit for j in billed_this_month), ZERO),
        'received_this_month': payments_total(this_start, min(this_end, today + _one_day())),
        'received_last_month': payments_total(last_start, this_start),
        'receipts_count': Payment.objects.filter(date__lte=today).count(),
        'balance_to_collect': sum((j.balance for j in jobs), ZERO),
        'open_now': sum(1 for j in jobs if j.status in JobOrder.OPEN),
        'quotes_waiting': sum(1 for j in jobs if j.status == JobOrder.QUOTE),
    }


def _one_day():
    return timedelta(days=1)


def last_six_months(jobs, today):
    """Rows of month, orders, received, profit for the last 6 months."""
    rows = []
    for first in last_months(today, 6):
        start, end = month_range(first)
        month_jobs = [j for j in jobs if j.is_billed and start <= j.date < end]
        received_end = min(end, today + _one_day())
        rows.append({
            'month': first,
            'orders': sum((j.total for j in month_jobs), ZERO),
            'received': payments_total(start, received_end),
            'profit': sum((j.profit for j in month_jobs), ZERO),
        })
    totals = {
        'orders': sum((r['orders'] for r in rows), ZERO),
        'received': sum((r['received'] for r in rows), ZERO),
        'profit': sum((r['profit'] for r in rows), ZERO),
    }
    return rows, totals


def jobs_by_status(jobs):
    rows = []
    for code, label in JobOrder.STATUS_CHOICES:
        subset = [j for j in jobs if j.status == code]
        rows.append({'code': code, 'label': label, 'count': len(subset),
                     'value': sum((j.total for j in subset), ZERO)})
    totals = {'count': sum(r['count'] for r in rows), 'value': sum((r['value'] for r in rows), ZERO)}
    return rows, totals


def customer_dues(settings=None):
    """Customer-wise billed / received / balance, plus billing by month (last 6 months)."""
    settings = settings or BusinessSettings.load()
    today = settings.today
    months = last_months(today, 6)
    jobs = [j for j in jobs_with_received(today) if j.is_billed]

    by_customer = {}
    for j in jobs:
        by_customer.setdefault(j.customer_id, []).append(j)

    rows = []
    for customer in Customer.objects.all():
        cjobs = by_customer.get(customer.id, [])
        monthly = []
        for first in months:
            start, end = month_range(first)
            monthly.append(sum((j.total for j in cjobs if start <= j.date < end), ZERO))
        billed = sum((j.total for j in cjobs), ZERO)
        received = sum((j.received for j in cjobs), ZERO)
        balance = billed - received
        rows.append({
            'customer': customer,
            'jobs': len(cjobs),
            'billed': billed,
            'received': received,
            'balance': balance,
            'has_due': balance >= 1,  # ignore paise left over from GST rounding
            'monthly': monthly,
        })

    # Heatmap shading: 0 (white) .. 1 (strongest) relative to the biggest month
    biggest = max((v for r in rows for v in r['monthly']), default=ZERO) or Decimal('1')
    max_balance = max((r['balance'] for r in rows), default=ZERO)
    for r in rows:
        r['heat'] = [(v, float(v / biggest)) for v in r['monthly']]
        r['balance_pct'] = float(r['balance'] / max_balance * 100) if max_balance > 0 and r['balance'] > 0 else 0

    totals = {
        'jobs': sum(r['jobs'] for r in rows),
        'billed': sum((r['billed'] for r in rows), ZERO),
        'received': sum((r['received'] for r in rows), ZERO),
        'balance': sum((r['balance'] for r in rows), ZERO),
        'monthly': [sum((r['monthly'][i] for r in rows), ZERO) for i in range(len(months))],
        'with_dues': sum(1 for r in rows if r['has_due']),
    }
    return {'today': today, 'months': months, 'rows': rows, 'totals': totals}
