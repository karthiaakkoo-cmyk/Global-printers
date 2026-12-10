"""
Figures for the Leads & Repeat Customer Kit: Leads KPIs, Source Board and the Leads dashboard.

Same rules as the kit:
    days open = as-on date − lead date (0 once Won or Lost)
    follow-up = "Closed" (Won / Lost), "No date set", "Call pending" (date before today),
                "Call today" (date = today) or "Planned" (date after today)
    calls pending = Call pending + Call today
    win rate  = won ÷ (won + lost)
Months go by the lead date (the day the enquiry came in), as in the kit.
"""
from datetime import date
from decimal import Decimal

from ..models import BusinessSettings, Lead, LeadSource
from ..utils import add_months, last_months, month_range

ZERO = Decimal('0')

FU_CLOSED = 'Closed'
FU_NO_DATE = 'No date set'
FU_PENDING = 'Call pending'
FU_TODAY = 'Call today'
FU_PLANNED = 'Planned'
FOLLOW_UPS = [  # (code used in filters / CSS, label)
    ('pending', FU_PENDING), ('today', FU_TODAY), ('planned', FU_PLANNED), ('nodate', FU_NO_DATE), ('closed', FU_CLOSED),
]
FU_CSS = {label: code for code, label in FOLLOW_UPS}


def follow_up(lead, today):
    if not lead.is_open:
        return FU_CLOSED
    if not lead.next_follow_up:
        return FU_NO_DATE
    if lead.next_follow_up < today:
        return FU_PENDING
    if lead.next_follow_up == today:
        return FU_TODAY
    return FU_PLANNED


def days_open(lead, today):
    return max(0, (today - lead.date).days) if lead.is_open else 0


def annotate(leads, today):
    """Add .follow_up, .follow_css and .days_open to each lead (the white columns)."""
    for lead in leads:
        lead.follow_up = follow_up(lead, today)
        lead.follow_css = FU_CSS[lead.follow_up]
        lead.days_open = days_open(lead, today)
    return leads


def all_leads(today):
    return annotate(list(Lead.objects.select_related('source', 'wants', 'handled_by')), today)


def win_rate(won, lost):
    return Decimal(won) * 100 / (won + lost) if won + lost else ZERO


def _in_month(leads, first):
    start, end = month_range(first)
    return [x for x in leads if start <= x.date < end]


def _won(leads):
    return [x for x in leads if x.stage == Lead.WON]


def _value(leads):
    return sum((x.expected_value for x in leads), ZERO)


def summary(settings=None, leads=None):
    """The KPI tiles on Leads and the Leads dashboard."""
    settings = settings or BusinessSettings.load()
    today = settings.today
    leads = all_leads(today) if leads is None else leads
    month = _in_month(leads, today)
    won = sum(1 for x in leads if x.stage == Lead.WON)
    lost = sum(1 for x in leads if x.stage == Lead.LOST)
    open_leads = [x for x in leads if x.is_open]
    return {
        'today': today,
        'leads': leads,
        'new_this_month': len(month),
        'open_now': len(open_leads),
        'calls_pending': sum(1 for x in leads if x.follow_up in (FU_PENDING, FU_TODAY)),
        'calls_today': sum(1 for x in leads if x.follow_up == FU_TODAY),
        'no_date': sum(1 for x in leads if x.follow_up == FU_NO_DATE),
        'won_this_month': _value(_won(month)),
        'win_rate': win_rate(won, lost),
        'open_pipeline': _value(open_leads),
    }


def source_board(leads, today):
    """Every source: leads, open, won, lost, win rate, won value + leads by month (heatmap)."""
    months = last_months(today, 6)
    by_source = {}
    for x in leads:
        by_source.setdefault(x.source_id, []).append(x)

    rows = []
    for source in LeadSource.objects.all():
        sl = by_source.get(source.id, [])
        if not source.is_active and not sl:
            continue
        won = len(_won(sl))
        lost = sum(1 for x in sl if x.stage == Lead.LOST)
        rows.append({
            'source': source, 'leads': len(sl), 'open': sum(1 for x in sl if x.is_open), 'won': won, 'lost': lost,
            'win_rate': win_rate(won, lost), 'won_value': _value(_won(sl)),
            'monthly': [len(_in_month(sl, m)) for m in months],
        })

    biggest_month = max([v for r in rows for v in r['monthly']] + [1])
    biggest_value = max([r['won_value'] for r in rows] + [Decimal('1')])
    for r in rows:
        r['heat'] = [(v, v / biggest_month) for v in r['monthly']]
        r['value_bar'] = r['won_value'] / biggest_value * 100

    totals = {key: sum(r[key] for r in rows) for key in ('leads', 'open', 'won', 'lost')}
    totals['won_value'] = sum((r['won_value'] for r in rows), ZERO)
    totals['win_rate'] = win_rate(totals['won'], totals['lost'])
    totals['monthly'] = [sum(r['monthly'][i] for r in rows) for i in range(len(months))]
    return {'months': months, 'rows': rows, 'totals': totals}


def months_table(leads, firsts):
    """Month / leads / won / won value rows, a TOTAL and the chart peak (by count)."""
    rows = []
    for first in firsts:
        ml = _in_month(leads, first)
        won = _won(ml)
        rows.append({'month': first, 'leads': len(ml), 'won': len(won), 'won_value': _value(won)})
    totals = {'leads': sum(r['leads'] for r in rows), 'won': sum(r['won'] for r in rows),
              'won_value': sum((r['won_value'] for r in rows), ZERO)}
    peak = max([r['leads'] for r in rows] + [1])
    for r in rows:
        r['leads_pct'] = r['leads'] / peak * 100
        r['won_pct'] = r['won'] / peak * 100
    return rows, totals, peak


def last_six_months(leads, today):
    return months_table(leads, last_months(today, 6))


def financial_year(leads, today, start_month=4):
    start_month = start_month if 1 <= (start_month or 0) <= 12 else 4
    year = today.year if today.month >= start_month else today.year - 1
    fy_start = date(year, start_month, 1)
    rows, totals, peak = months_table(leads, [add_months(fy_start, i) for i in range(12)])
    return fy_start, rows, totals, peak


def by_stage(leads):
    """Leads and value in every stage, with its share of all leads."""
    total = len(leads)
    rows = []
    for code, label in Lead.STAGE_CHOICES:
        sl = [x for x in leads if x.stage == code]
        rows.append({'code': code, 'label': label, 'leads': len(sl), 'value': _value(sl),
                     'share': Decimal(len(sl)) * 100 / total if total else ZERO})
    totals = {'leads': total, 'value': _value(leads)}
    return rows, totals
