"""Main dashboard."""
from decimal import Decimal

from django.shortcuts import render
from django.utils import timezone

from ..calc import reports
from ..models import BusinessSettings
from .common import staff_required


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------
@staff_required
def dashboard(request):
    settings = BusinessSettings.load()
    s = reports.summary(settings)
    months, month_totals = reports.last_six_months(s['jobs'], s['today'])
    status_rows, status_totals = reports.jobs_by_status(s['jobs'])

    # Bar chart scale (orders vs received)
    peak = max([r['orders'] for r in months] + [r['received'] for r in months] + [Decimal('1')])
    for r in months:
        r['orders_pct'] = float(r['orders'] / peak * 100)
        r['received_pct'] = float(r['received'] / peak * 100)
    max_status = max([r['count'] for r in status_rows] + [1])
    for r in status_rows:
        r['pct'] = r['count'] / max_status * 100

    # Top 5 customers by balance to collect (from the same job list, no extra queries)
    dues = {}
    for j in s['jobs']:
        if j.balance > 0:
            row = dues.setdefault(j.customer_id, {'customer': j.customer, 'balance': Decimal('0'), 'jobs': 0})
            row['balance'] += j.balance
            row['jobs'] += 1
    top_dues = sorted((r for r in dues.values() if r['balance'] >= 1), key=lambda r: r['balance'], reverse=True)[:5]
    for r in top_dues:
        r['pct'] = float(r['balance'] / top_dues[0]['balance'] * 100)

    # Latest 6 job orders
    recent_jobs = sorted(s['jobs'], key=lambda j: j.number, reverse=True)[:6]

    hour = timezone.localtime().hour
    greeting = 'Good morning' if hour < 12 else 'Good afternoon' if hour < 17 else 'Good evening'

    return render(request, 'erp/dashboard/dashboard.html', {
        's': s, 'months': months, 'month_totals': month_totals,
        'status_rows': status_rows, 'status_totals': status_totals,
        'axis': [peak * Decimal(f) for f in ('1', '0.75', '0.5', '0.25')],
        'top_dues': top_dues, 'recent_jobs': recent_jobs,
        'greeting': greeting,
    })
