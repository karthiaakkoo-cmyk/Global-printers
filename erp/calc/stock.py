"""
Figures for the Paper & Ink Stock Kit: Inward & Issue KPIs, Stock & Reorder and the Stock dashboard.

Everything is worked out from the rows you type (same rules as the kit):
    value       = qty × the item's list rate
    stock now   = opening + inward − issued + returned
    status      = "Reorder now (nil)" if stock ≤ 0, "Reorder" if stock ≤ reorder level, else "OK"
    stock value = stock now (never below 0) × list rate
Months go by the movement date. "This month" is the month of the as-on date (Settings).
"""
from datetime import date
from decimal import Decimal

from ..models import BusinessSettings, StockItem, StockMovement, StockPlace
from ..utils import add_months, last_months, month_range

ZERO = Decimal('0')
INWARD, ISSUE, RETURN = StockMovement.INWARD, StockMovement.ISSUE, StockMovement.RETURN

STATUS_OK = 'OK'
STATUS_REORDER = 'Reorder'
STATUS_NIL = 'Reorder now (nil)'


def all_movements():
    return list(StockMovement.objects.select_related('item', 'place'))


def stock_status(stock_now, reorder_level):
    if stock_now <= 0:
        return STATUS_NIL
    if stock_now <= reorder_level:
        return STATUS_REORDER
    return STATUS_OK


def _in_month(moves, first):
    start, end = month_range(first)
    return [m for m in moves if start <= m.date < end]


def _qty(moves, kind):
    return sum((m.qty for m in moves if m.movement == kind), ZERO)


def _value(moves, kind):
    return sum((m.value for m in moves if m.movement == kind), ZERO)


def stock_rows(moves, today, items=None):
    """Stock & Reorder: one row per item with stock now, status, value and issues by month (heatmap)."""
    months = last_months(today, 6)
    by_item = {}
    for m in moves:
        by_item.setdefault(m.item_id, []).append(m)

    rows = []
    for item in (StockItem.objects.filter(keep_stock=True) if items is None else items):
        imoves = by_item.get(item.id, [])
        if not item.is_active and not imoves:
            continue
        inward, issued, returned = _qty(imoves, INWARD), _qty(imoves, ISSUE), _qty(imoves, RETURN)
        now = item.opening_stock + inward - issued + returned
        status = stock_status(now, item.reorder_level)
        rows.append({
            'item': item, 'opening': item.opening_stock, 'inward': inward, 'issued': issued, 'returned': returned,
            'stock_now': now, 'reorder_level': item.reorder_level, 'status': status,
            'needs_reorder': status != STATUS_OK,
            'value': max(ZERO, now) * item.rate,
            'monthly': [_qty(_in_month(imoves, first), ISSUE) for first in months],
        })

    # Heatmap shading is per item (each row has its own unit: kg, pcs, litre ...)
    for r in rows:
        peak = max(r['monthly'] + [Decimal('1')])
        r['heat'] = [(v, v / peak) for v in r['monthly']]
    totals = {
        'value': sum((r['value'] for r in rows), ZERO),
        'reorder': sum(1 for r in rows if r['needs_reorder']),
        'items': len(rows),
    }
    return {'months': months, 'rows': rows, 'totals': totals}


def summary(settings=None, moves=None):
    """The KPI tiles on Inward & Issue and the Stock dashboard."""
    settings = settings or BusinessSettings.load()
    moves = all_movements() if moves is None else moves
    today = settings.today
    month = _in_month(moves, today)
    board = stock_rows(moves, today)
    return {
        'today': today,
        'moves': moves,
        'board': board,
        'bought_this_month': _value(month, INWARD),
        'used_this_month': _value(month, ISSUE),
        'stock_value': board['totals']['value'],
        'to_reorder': board['totals']['reorder'],
        'movements': len(moves),
        'returned_qty': _qty(moves, RETURN),
    }


def months_table(moves, firsts):
    """Month / bought ₹ / used ₹ rows for the given month starts, a TOTAL and the chart peak."""
    rows = []
    for first in firsts:
        mm = _in_month(moves, first)
        rows.append({'month': first, 'bought': _value(mm, INWARD), 'used': _value(mm, ISSUE)})
    totals = {'bought': sum((r['bought'] for r in rows), ZERO), 'used': sum((r['used'] for r in rows), ZERO)}
    peak = max([r['bought'] for r in rows] + [r['used'] for r in rows] + [Decimal('1')])
    for r in rows:
        r['bought_pct'] = r['bought'] / peak * 100
        r['used_pct'] = r['used'] / peak * 100
    return rows, totals, peak


def last_six_months(moves, today):
    return months_table(moves, last_months(today, 6))


def financial_year(moves, today, start_month=4):
    """The 12 months of the financial year that contains `today` (April-March in India)."""
    start_month = start_month if 1 <= (start_month or 0) <= 12 else 4
    year = today.year if today.month >= start_month else today.year - 1
    fy_start = date(year, start_month, 1)
    rows, totals, peak = months_table(moves, [add_months(fy_start, i) for i in range(12)])
    return fy_start, rows, totals, peak


def by_place(moves, today):
    """Used ₹ (issues) for every machine / place: all time and this month."""
    issues = [m for m in moves if m.movement == ISSUE]
    month_issues = _in_month(issues, today)
    rows = []
    for place in StockPlace.objects.all():
        used = sum((m.value for m in issues if m.place_id == place.id), ZERO)
        if not place.is_active and not used:
            continue
        rows.append({'place': place, 'used': used,
                     'this_month': sum((m.value for m in month_issues if m.place_id == place.id), ZERO)})
    unplaced = sum((m.value for m in issues if m.place_id is None), ZERO)
    if unplaced:
        rows.append({'place': None, 'used': unplaced,
                     'this_month': sum((m.value for m in month_issues if m.place_id is None), ZERO)})
    peak = max([r['used'] for r in rows] + [Decimal('1')])
    for r in rows:
        r['bar'] = r['used'] / peak * 100
    totals = {'used': sum((r['used'] for r in rows), ZERO), 'this_month': sum((r['this_month'] for r in rows), ZERO)}
    return rows, totals


def stock_now(item):
    """Stock now of one item (used for the warning after an issue)."""
    moves = list(item.movements.all())
    return item.opening_stock + _qty(moves, INWARD) - _qty(moves, ISSUE) + _qty(moves, RETURN)


def ledger(item):
    """Item-wise stock ledger: opening, then every row in date order with a running balance.
    In rows show the purchase bill no., issue rows the job card (and its customer)."""
    moves = (item.movements.select_related('place', 'purchase__purchase_order__job_card__customer',
                                           'job_material__card__customer')
             .order_by('date', 'id'))
    balance = item.opening_stock
    rows = []
    for m in moves:
        balance += m.signed_qty
        bill = getattr(m, 'purchase', None)
        material = getattr(m, 'job_material', None)
        card = material.card if material else None
        order = getattr(bill, 'purchase_order', None) if bill else None
        bought_for = order.job_card if order and order.job_card_id else None   # a purchase made for a job
        rows.append({
            'move': m, 'date': m.date, 'kind': m.get_movement_display(),
            'purchase_no': bill.bill_no if bill else (m.ref if m.movement == INWARD else ''),
            'card': card or bought_for,
            'card_no': (card or bought_for).card_no if (card or bought_for) else (m.ref if m.movement != INWARD else ''),
            'for_job': bool(bought_for),
            'party': card.customer.name if card else m.party,
            'qty_in': m.qty if m.movement != ISSUE else None,
            'qty_out': m.qty if m.movement == ISSUE else None,
            'balance': balance,
        })
    return {'opening': item.opening_stock, 'rows': rows, 'balance': balance,
            'value': max(ZERO, balance) * item.rate,
            'used': (sum((m.qty for m in moves if m.movement == ISSUE), ZERO)
                     - sum((m.qty for m in moves if m.movement == RETURN), ZERO)),
            'total_in': sum((r['qty_in'] or ZERO for r in rows), ZERO),
            'total_out': sum((r['qty_out'] or ZERO for r in rows), ZERO)}


def balances_after(moves):
    """{movement id: stock left of its item right after that row} (by date, then entry order)."""
    items = {m.item_id for m in moves}
    left = {}
    for item in StockItem.objects.filter(pk__in=items):
        running = item.opening_stock
        for m in item.movements.order_by('date', 'id'):
            running += m.signed_qty
            left[m.pk] = running
    return left
