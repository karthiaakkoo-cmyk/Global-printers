"""
Figures for the Job Card & Delivery Kit: Job Cards KPIs, Machine Board and the Production dashboard.

All figures are worked out from the job cards you type:
    waste %         = waste ÷ (good + waste)
    output per hour = good copies ÷ machine hours
Months go by the job card date.
"""
from decimal import Decimal

from ..models import BusinessSettings, JobCard, Machine, Operator, output_rate, waste_percent
from ..utils import add_months, last_months, month_range

ZERO = Decimal('0')


def all_cards():
    return list(JobCard.objects.select_related('customer', 'machine', 'operator'))


def _totals(cards):
    good = sum(c.good_qty for c in cards)
    waste = sum(c.waste_qty for c in cards)
    hours = sum((c.hours for c in cards), ZERO)
    return {
        'cards': len(cards), 'good': good, 'waste': waste, 'hours': hours,
        'waste_pct': waste_percent(good, waste), 'output_per_hour': output_rate(good, hours),
    }


def _in_month(cards, first):
    start, end = month_range(first)
    return [c for c in cards if start <= c.date < end]


def summary(settings=None, cards=None):
    """The 5 KPI tiles on Job Cards and the Production dashboard."""
    settings = settings or BusinessSettings.load()
    cards = all_cards() if cards is None else cards
    today = settings.today
    month = _totals(_in_month(cards, today))
    return {
        'today': today,
        'cards': cards,
        'cards_this_month': month['cards'],
        'good_this_month': month['good'],
        'waste_pct_this_month': month['waste_pct'],
        'hours_this_month': month['hours'],
        'running_now': sum(1 for c in cards if c.status == JobCard.RUNNING),
    }


def months_table(cards, firsts):
    """Rows of month / good / waste / hours for the given month starts, plus a TOTAL row."""
    rows = []
    for first in firsts:
        t = _totals(_in_month(cards, first))
        rows.append({'month': first, 'good': t['good'], 'waste': t['waste'], 'hours': t['hours']})
    totals = {
        'good': sum(r['good'] for r in rows),
        'waste': sum(r['waste'] for r in rows),
        'hours': sum((r['hours'] for r in rows), ZERO),
    }
    peak = max([r['good'] for r in rows] + [1])
    for r in rows:
        r['good_pct'] = r['good'] / peak * 100
        r['waste_pct_bar'] = r['waste'] / peak * 100
    return rows, totals, peak


def last_six_months(cards, today):
    return months_table(cards, last_months(today, 6))


def financial_year(cards, today, start_month=4):
    """The 12 months of the financial year that contains `today` (April-March in India)."""
    start_month = start_month if 1 <= (start_month or 0) <= 12 else 4
    year = today.year if today.month >= start_month else today.year - 1
    from datetime import date
    fy_start = date(year, start_month, 1)
    rows, totals, peak = months_table(cards, [add_months(fy_start, i) for i in range(12)])
    return fy_start, rows, totals, peak


def machine_board(cards, today):
    """Every machine: job cards, good copies, waste, hours, output/hour + good copies by month (heatmap)."""
    months = last_months(today, 6)
    by_machine = {}
    for c in cards:
        by_machine.setdefault(c.machine_id, []).append(c)

    rows = []
    for machine in Machine.objects.all():
        mcards = by_machine.get(machine.id, [])
        if not machine.is_active and not mcards:
            continue
        t = _totals(mcards)
        t['machine'] = machine
        t['monthly'] = [_totals(_in_month(mcards, m))['good'] for m in months]
        rows.append(t)

    biggest_month = max([v for r in rows for v in r['monthly']] + [1])
    biggest_good = max([r['good'] for r in rows] + [1])
    for r in rows:
        r['heat'] = [(v, v / biggest_month) for v in r['monthly']]
        r['good_bar'] = r['good'] / biggest_good * 100

    totals = _totals(cards)
    totals['monthly'] = [sum(r['monthly'][i] for r in rows) for i in range(len(months))]
    return {'months': months, 'rows': rows, 'totals': totals}


def by_operator(cards):
    """Good copies and waste of every operator."""
    by_op = {}
    for c in cards:
        by_op.setdefault(c.operator_id, []).append(c)
    rows = []
    for op in Operator.objects.all():
        ocards = by_op.get(op.id, [])
        if not op.is_active and not ocards:
            continue
        t = _totals(ocards)
        t['operator'] = op
        rows.append(t)
    peak = max([r['good'] for r in rows] + [1])
    for r in rows:
        r['good_bar'] = r['good'] / peak * 100
    return rows, _totals(cards)
