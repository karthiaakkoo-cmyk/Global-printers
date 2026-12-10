"""
Stock screens (Paper & Ink Stock Kit):
Inward & Issue register, Stock & Reorder, Stock dashboard, Stock items & places lists.
"""
from decimal import Decimal

from django.contrib import messages
from django.db.models import Q
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode

from ..calc import stock
from ..forms.stock import StockMovementForm
from ..models import BusinessSettings, StockItem, StockMovement, StockPlace, UserProfile
from ..utils import format_inr
from .common import _confirm_delete, _page, staff_required

AXIS_STEPS = [Decimal(f) for f in ('1', '0.75', '0.5', '0.25')]


def _warn_if_short(request, item):
    """After an issue: warn when the item is at or below its reorder level."""
    now = stock.stock_now(item)
    status = stock.stock_status(now, item.reorder_level)
    if status != stock.STATUS_OK:
        messages.warning(request, f'{item.code} stock is now {format_inr(now, 2)} {item.unit} '
                                  f'(reorder level {format_inr(item.reorder_level, 2)}). {status}.')


# --------------------------------------------------------------------------
# Inward & Issue: the one register you type in
# --------------------------------------------------------------------------
@staff_required
def movement_list(request):
    s = stock.summary()
    qs = StockMovement.objects.select_related('item', 'place').order_by('-date', '-id')
    f = {k: request.GET.get(k, '').strip() for k in ('q', 'movement', 'item', 'place')}
    if f['movement']:
        qs = qs.filter(movement=f['movement'])
    if f['item']:
        qs = qs.filter(item_id=f['item'])
    if f['place']:
        qs = qs.filter(place_id=f['place'])
    if f['q']:
        qs = qs.filter(Q(item__code__icontains=f['q']) | Q(item__description__icontains=f['q'])
                       | Q(party__icontains=f['q']) | Q(ref__icontains=f['q']) | Q(note__icontains=f['q']))
    return render(request, 'erp/stock/movement_list.html', {
        's': s, 'page': _page(request, qs), 'f': f,
        'movements': StockMovement.MOVEMENT_CHOICES, 'items': StockItem.objects.filter(keep_stock=True),
        'places': StockPlace.objects.all(),
        'can_edit': request.erp_permission != UserProfile.VIEW,
        'querystring': urlencode({k: v for k, v in f.items() if v}),
        'has_items': StockItem.objects.exists(),
    })


@staff_required
def movement_create(request):
    settings = BusinessSettings.load()
    if request.method == 'POST':
        form = StockMovementForm(request.POST)
        if form.is_valid():
            move = form.save()
            messages.success(request, f'{move.get_movement_display()} of {format_inr(move.qty, 2)} '
                                      f'{move.item.unit} {move.item.code} saved.')
            if move.movement == StockMovement.ISSUE:
                _warn_if_short(request, move.item)
            if 'add_another' in request.POST:
                return redirect(reverse('erp:stock_movement_create') + '?' + urlencode(
                    {'movement': move.movement, 'date': move.date.isoformat()}))
            return redirect('erp:stock_movement_list')
    else:
        initial = {'date': settings.today, 'movement': StockMovement.ISSUE}
        if request.GET.get('movement') in dict(StockMovement.MOVEMENT_CHOICES):
            initial['movement'] = request.GET['movement']
        if request.GET.get('date'):
            initial['date'] = request.GET['date']
        if request.GET.get('item'):
            initial['item'] = request.GET['item']
        form = StockMovementForm(initial=initial)
    return render(request, 'erp/stock/movement_form.html', {'form': form, 'title': 'New stock movement'})


@staff_required
def movement_edit(request, pk):
    move = get_object_or_404(StockMovement, pk=pk)
    form = StockMovementForm(request.POST or None, instance=move)
    if request.method == 'POST' and form.is_valid():
        move = form.save()
        messages.success(request, 'Stock movement updated.')
        if move.movement == StockMovement.ISSUE:
            _warn_if_short(request, move.item)
        return redirect('erp:stock_movement_list')
    return render(request, 'erp/stock/movement_form.html', {'form': form, 'title': 'Edit stock movement', 'move': move})


@staff_required
def movement_delete(request, pk):
    move = get_object_or_404(StockMovement, pk=pk)
    return _confirm_delete(request, move, f'{move.get_movement_display()} of {move.item.code} on {move.date:%d-%b-%Y}',
                           reverse('erp:stock_movement_edit', args=[pk]), reverse('erp:stock_movement_list'))


# --------------------------------------------------------------------------
# Stock & Reorder and the Stock dashboard
# --------------------------------------------------------------------------
@staff_required
def stock_reorder(request):
    s = stock.summary()
    board = s['board']
    show = request.GET.get('show', '')
    if show == 'reorder':
        board = dict(board, rows=[r for r in board['rows'] if r['needs_reorder']])
    return render(request, 'erp/stock/reorder.html', {'s': s, 'b': board, 'show': show})


@staff_required
def stock_dashboard(request):
    settings = BusinessSettings.load()
    s = stock.summary(settings)
    moves = s['moves']
    months, month_totals, peak = stock.last_six_months(moves, s['today'])
    places, place_totals = stock.by_place(moves, s['today'])
    fy_start, fy_rows, fy_totals, fy_peak = stock.financial_year(moves, s['today'], settings.fy_start_month)
    rows = s['board']['rows']
    return render(request, 'erp/stock/dashboard.html', {
        's': s, 'months': months, 'month_totals': month_totals,
        'axis': [peak * f for f in AXIS_STEPS],
        'places': places, 'place_totals': place_totals,
        'fy_start': fy_start, 'fy_end': fy_rows[-1]['month'], 'fy_rows': fy_rows, 'fy_totals': fy_totals,
        'fy_axis': [fy_peak * f for f in AXIS_STEPS],
        'reorder_rows': [r for r in rows if r['needs_reorder']],
        'top_value': sorted(rows, key=lambda r: r['value'], reverse=True)[:5],
        'top_place': max(places, key=lambda r: r['used'], default=None),
    })


# --------------------------------------------------------------------------
# Consuming entry: consumables given to job cards (Issue rows), with the stock left after each
# --------------------------------------------------------------------------
@staff_required
def consumption_list(request):
    f = {k: request.GET.get(k, '').strip() for k in ('q', 'item', 'month')}
    qs = (StockMovement.objects.filter(movement=StockMovement.ISSUE)
          .select_related('item', 'place', 'job_material__card__customer').order_by('-date', '-id'))
    if f['item']:
        qs = qs.filter(item_id=f['item'])
    if f['q']:
        qs = qs.filter(Q(ref__icontains=f['q']) | Q(party__icontains=f['q']) | Q(item__description__icontains=f['q'])
                       | Q(item__code__icontains=f['q']) | Q(job_material__card__card_no__icontains=f['q']))
    if f['month']:
        try:
            year, month = (int(p) for p in f['month'].split('-'))
            qs = qs.filter(date__year=year, date__month=month)
        except ValueError:
            pass
    page = _page(request, qs)
    left = stock.balances_after(list(page.object_list))
    for m in page.object_list:
        material = getattr(m, 'job_material', None)
        m.card = material.card if material else None
        m.left = left.get(m.pk)
    today = timezone.localdate()
    issues = StockMovement.objects.filter(movement=StockMovement.ISSUE)
    month = issues.filter(date__year=today.year, date__month=today.month)
    cards = [
        {'label': 'Entries this month', 'value': month.count(), 'note': today.strftime('%B %Y'), 'tone': 'blue',
         'icon': 'list', 'href': f'{request.path}?month={today:%Y-%m}'},
        {'label': 'Today', 'value': issues.filter(date=today).count(), 'note': 'entries today', 'tone': 'green',
         'icon': 'clock'},
        {'label': 'Items used', 'value': month.values('item').distinct().count(), 'note': 'this month',
         'tone': 'purple', 'icon': 'box'},
        {'label': 'For job cards', 'value': month.filter(job_material__isnull=False).count(),
         'note': 'this month, from a job card', 'tone': 'orange', 'icon': 'file'},
    ]
    return render(request, 'erp/stock/consumption_list.html', {
        'cards': cards, 'page': page, 'f': f, 'items': StockItem.objects.filter(keep_stock=True),
        'can_edit': request.erp_permission != UserProfile.VIEW,
    })


@staff_required
def consumption_create(request):
    from ..forms.stock import ConsumptionForm
    from ..models import JobMaterial
    settings = BusinessSettings.load()
    form = ConsumptionForm(request.POST or None, initial={'date': settings.today, 'card': request.GET.get('card')})
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        card, item = d['card'], d['item']
        move = StockMovement.objects.create(
            date=d['date'], movement=StockMovement.ISSUE, item=item, qty=d['qty'], place=d['place'],
            party=card.customer.name[:120], ref=card.card_no,
            note=(d['note'] or f'Issued to job: {card.job}')[:200])
        JobMaterial.objects.create(card=card, item=item, qty=d['qty'], issue=move)
        left = stock.stock_now(item)
        messages.success(request, f'{format_inr(d["qty"], 2)} {item.unit} {item.description} given to {card.card_no}. '
                                  f'Stock left: {format_inr(left, 2)} {item.unit}.')
        _warn_if_short(request, item)
        if 'add_another' in request.POST:
            return redirect(reverse('erp:consumption_create') + '?' + urlencode({'card': card.pk}))
        return redirect('erp:consumption_list')
    return render(request, 'erp/stock/consumption_form.html', {
        'form': form,
        'stock_left': {str(i.pk): f'{format_inr(stock.stock_now(i), 2)} {i.unit}'
                       for i in form.fields['item'].queryset},
    })


# --------------------------------------------------------------------------
# Stock ledger: one consumable, every purchase in and job card out, with the running balance
# --------------------------------------------------------------------------
@staff_required
def stock_ledger(request):
    """No item picked: every consumable in one list (opening, in, out, balance).
    An item picked: its rows in date order with the running balance. Summary cards on top."""
    s = stock.summary()
    rows = s['board']['rows']
    q = request.GET.get('q', '').strip().lower()
    item = StockItem.objects.filter(pk=request.GET.get('item') or None, keep_stock=True).first()
    if q and not item:
        rows = [r for r in rows if q in r['item'].description.lower() or q in r['item'].code.lower()]
    for r in rows:
        r['used'] = r['issued'] - r['returned']          # given to jobs, less what came back
    return render(request, 'erp/stock/ledger.html', {
        's': s, 'rows': rows, 'q': request.GET.get('q', '').strip(),
        'all_items': [r['item'] for r in s['board']['rows']],
        'item': item, 'ledger': stock.ledger(item) if item else None,
        'totals': {k: sum((r[k] for r in rows), Decimal('0')) for k in ('inward', 'issued', 'value')},
    })
