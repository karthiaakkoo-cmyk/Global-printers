"""
Stock screens (Paper & Ink Stock Kit):
Inward & Issue register, Stock & Reorder, Stock dashboard, Stock items & places lists.
"""
from decimal import Decimal

from django.contrib import messages
from django.db.models import Q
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
