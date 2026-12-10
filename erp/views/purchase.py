"""
Purchase screens (Purchase & Supplier Ledger Kit):
Purchases register, Supplier Ledger, Purchase dashboard and the lists (suppliers, items you buy).
"""
from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode

from ..calc import purchase as calc
from ..forms.purchase import UNITS, PurchaseForm, PurchaseOrderForm
from ..models import BusinessSettings, Purchase, PurchaseOrder, StockItem, Supplier, UserProfile
from ..utils import format_inr
from .common import _confirm_delete, _page, staff_required


def _kpi_json(s):
    return {
        'bought_this_month': '₹' + format_inr(s['bought_this_month']),
        'to_pay': '₹' + format_inr(s['to_pay']),
        'pay_now': '₹' + format_inr(s['pay_now']),
        'bills_open': str(s['bills_open']),
        'gst_this_month': '₹' + format_inr(s['gst_this_month']),
    }


def _month(value):
    """'2026-11' -> date(2026, 11, 1), anything else -> None."""
    try:
        year, month = (int(p) for p in value.split('-'))
        return date(year, month, 1)
    except (ValueError, TypeError):
        return None


def _back(request, default):
    next_url = request.POST.get('next', '')
    return redirect(next_url if next_url.startswith('/') and not next_url.startswith('//') else default)


# --------------------------------------------------------------------------
# Purchases: the one register you type in
# --------------------------------------------------------------------------
@staff_required
def purchase_list(request):
    s = calc.summary()
    f = {k: request.GET.get(k, '').strip() for k in ('q', 'supplier', 'item', 'status', 'month')}
    qs = Purchase.objects.select_related('supplier', 'item')
    if f['supplier']:
        qs = qs.filter(supplier_id=f['supplier'])
    if f['item']:
        qs = qs.filter(item_id=f['item'])
    if f['q']:
        qs = qs.filter(Q(bill_no__icontains=f['q']) | Q(note__icontains=f['q']) | Q(supplier__name__icontains=f['q'])
                       | Q(item__description__icontains=f['q']) | Q(item__code__icontains=f['q']))
    first = _month(f['month'])
    if first:
        qs = qs.filter(date__year=first.year, date__month=first.month)
    # Status is worked out from the balance and the pay-by date, so filter the worked-out rows
    bills = calc.annotate(list(qs), s['today'])
    if f['status'] == 'open':
        bills = [x for x in bills if x.status != calc.PAID]
    elif f['status'] in calc.STATUS_CSS.values():
        bills = [x for x in bills if x.status_css == f['status']]
    if f['status'] in ('open', 'pay_now', 'not_due'):
        bills.sort(key=lambda x: (x.pay_by, x.id))  # pay the oldest first
    return render(request, 'erp/purchase/purchase_list.html', {
        's': s, 'page': _page(request, bills), 'f': f, 'statuses': calc.STATUSES,
        'suppliers': Supplier.objects.all(), 'items': StockItem.objects.filter(purchases__isnull=False).distinct(),
        'can_edit': request.erp_permission != UserProfile.VIEW,
        'querystring': urlencode({k: v for k, v in f.items() if v}),
        'has_lists': Supplier.objects.exists() and StockItem.objects.exists(),
    })


def _form_context(form, title, bill=None):
    return {'form': form, 'title': title, 'bill': bill, 'units': UNITS,
            'credit_days': {x.pk: x.credit_days for x in Supplier.objects.all()},
            'item_info': {x.pk: {'unit': x.unit, 'rate': str(x.rate), 'gst': str(x.gst_percent)}
                          for x in StockItem.objects.all()}}


@staff_required
def purchase_create(request):
    settings = BusinessSettings.load()
    if request.method == 'POST':
        form = PurchaseForm(request.POST)
        if form.is_valid():
            bill = form.save()
            po = PurchaseOrder.objects.filter(pk=request.POST.get('po') or None, status=PurchaseOrder.OPEN).first()
            if po:          # goods of this purchase order came: it is Received now
                po.status, po.purchase = PurchaseOrder.RECEIVED, bill
                po.save(update_fields=['status', 'purchase', 'updated_at'])
                if po.job_card_id:      # bought for a job: back to it, to Issue the material
                    messages.success(request, f'{po.po_no} received, stock added. Now Issue it to {po.job_card.card_no}.')
                    return redirect(reverse('erp:jobcard_detail', args=[po.job_card_id]) + '#materials')
                messages.success(request, f'{po.po_no} received.')
                return redirect('erp:po_list')
            messages.success(request, f'Bill {bill.bill_no} saved. Bill total ₹{format_inr(bill.total)}.')
            next_url = request.POST.get('next', '')
            if next_url.startswith('/') and not next_url.startswith('//') and 'add_another' not in request.POST:
                return redirect(next_url)          # came from a job card's "Buy": go back to it
            if 'add_another' in request.POST:
                # Next line of the same bill: keep bill no., date and supplier
                return redirect(reverse('erp:purchase_create') + '?' + urlencode(
                    {'bill_no': bill.bill_no, 'date': bill.date.isoformat(), 'supplier': bill.supplier_id}))
            return redirect('erp:purchase_list')
    else:
        initial = {'date': request.GET.get('date') or settings.today, 'gst_percent': settings.gst_percent}
        for key in ('bill_no', 'supplier', 'qty', 'note'):
            if request.GET.get(key):
                initial[key] = request.GET[key]
        item = StockItem.objects.filter(pk=request.GET.get('item') or None).first()
        if item:     # "Buy" from a job card: the material, its unit, rate and GST
            initial.update({'item': item.pk, 'unit': item.unit, 'gst_percent': item.gst_percent})
            if item.rate:
                initial['rate'] = item.rate
        po = PurchaseOrder.objects.filter(pk=request.GET.get('po') or None, status=PurchaseOrder.OPEN).first()
        if po:       # "Received" on a purchase order: the bill is filled from it
            note = f'Against {po.po_no}' + (f' for {po.job_card.card_no}' if po.job_card_id else '')
            initial.update({'supplier': po.supplier_id, 'item': po.item_id, 'qty': po.qty, 'unit': po.unit,
                            'rate': po.rate, 'gst_percent': po.item.gst_percent, 'note': note})
        form = PurchaseForm(initial=initial)
    ctx = _form_context(form, 'New purchase bill')
    ctx['next'] = request.POST.get('next') or request.GET.get('next', '')
    ctx['po'] = PurchaseOrder.objects.filter(pk=request.POST.get('po') or request.GET.get('po') or None,
                                             status=PurchaseOrder.OPEN).first()
    return render(request, 'erp/purchase/purchase_form.html', ctx)


@staff_required
def purchase_edit(request, pk):
    bill = get_object_or_404(Purchase.objects.select_related('supplier', 'item'), pk=pk)
    form = PurchaseForm(request.POST or None, instance=bill)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'Bill {bill.bill_no} updated.')
        return redirect('erp:purchase_list')
    calc.annotate([bill], BusinessSettings.load().today)
    return render(request, 'erp/purchase/purchase_form.html',
                  _form_context(form, f'Edit bill · {bill.bill_no}', bill))


@staff_required
def purchase_delete(request, pk):
    bill = get_object_or_404(Purchase, pk=pk)
    return _confirm_delete(request, bill, f'Bill {bill.bill_no} ({bill.date:%d-%b-%Y})',
                           reverse('erp:purchase_edit', args=[pk]), reverse('erp:purchase_list'))


@staff_required
def purchase_pay(request, pk):
    """"Paid in full" from the Purchases list (POST): paid so far = bill total."""
    if request.method != 'POST':
        return redirect('erp:purchase_list')
    bill = get_object_or_404(Purchase.objects.select_related('supplier'), pk=pk)
    bill.paid = bill.total.quantize(Decimal('0.01'))
    bill.save(update_fields=['paid', 'updated_at'])
    if request.headers.get('Accept') == 'application/json':
        s = calc.summary()
        calc.annotate([bill], s['today'])
        return JsonResponse({
            'ok': True, 'kpis': _kpi_json(s),
            'cells': {
                'paid': {'text': format_inr(bill.paid)},
                'balance': {'text': '₹' + format_inr(bill.balance)},
                'status': {'text': bill.status, 'cls': f'badge ps-{bill.status_css}'},
            },
        })
    messages.success(request, f'Bill {bill.bill_no} marked paid (₹{format_inr(bill.paid)}).')
    return _back(request, 'erp:purchase_list')


# --------------------------------------------------------------------------
# Supplier Ledger and Purchase dashboard
# --------------------------------------------------------------------------
@staff_required
def supplier_ledger(request):
    s = calc.summary()
    return render(request, 'erp/purchase/ledger.html', {
        's': s, 'b': calc.supplier_ledger(s['bills'], s['today']),
    })


@staff_required
def purchase_dashboard(request):
    settings = BusinessSettings.load()
    s = calc.summary(settings)
    bills = s['bills']
    months, month_totals, peak = calc.last_six_months(bills, s['today'])
    fy_start, fy_rows, fy_totals, fy_peak = calc.financial_year(bills, s['today'], settings.fy_start_month)
    ledger = calc.supplier_ledger(bills, s['today'])
    owe = [r for r in ledger['rows'] if r['balance'] > calc.PAID_LIMIT]
    biggest = max([r['balance'] for r in owe] + [calc.PAID_LIMIT])
    for r in owe:
        r['owe_pct'] = r['balance'] / biggest * 100
    return render(request, 'erp/purchase/dashboard.html', {
        's': s, 'months': months, 'month_totals': month_totals,
        'axis': [peak * f for f in calc.AXIS_STEPS],
        'ledger': ledger, 'owe': sorted(owe, key=lambda r: -r['balance']),
        'fy_start': fy_start, 'fy_end': fy_rows[-1]['month'], 'fy_rows': fy_rows, 'fy_totals': fy_totals,
        'fy_axis': [fy_peak * f for f in calc.AXIS_STEPS],
    })


# --------------------------------------------------------------------------
# Purchase orders: Open -> Received (makes the purchase bill, which adds the stock) / Cancelled
# --------------------------------------------------------------------------
@staff_required
def po_list(request):
    f = {k: request.GET.get(k, '').strip() for k in ('q', 'status', 'supplier')}
    qs = PurchaseOrder.objects.select_related('supplier', 'item', 'purchase', 'job_card__customer')
    if f['status'] in dict(PurchaseOrder.STATUSES):
        qs = qs.filter(status=f['status'])
    if f['supplier']:
        qs = qs.filter(supplier_id=f['supplier'])
    if f['q']:
        qs = qs.filter(Q(po_no__icontains=f['q']) | Q(supplier__name__icontains=f['q'])
                       | Q(item__description__icontains=f['q']) | Q(note__icontains=f['q'])
                       | Q(job_card__card_no__icontains=f['q']) | Q(job_card__customer__name__icontains=f['q']))
    open_pos = PurchaseOrder.objects.filter(status=PurchaseOrder.OPEN)
    return render(request, 'erp/purchase/po_list.html', {
        'page': _page(request, qs), 'f': f, 'statuses': PurchaseOrder.STATUSES,
        'suppliers': Supplier.objects.all(),
        'open_count': open_pos.count(), 'open_amount': sum((p.amount for p in open_pos), Decimal('0')),
        'can_edit': request.erp_permission != UserProfile.VIEW,
    })


def _po_form(request, form, title, po=None, next_url=''):
    return render(request, 'erp/purchase/po_form.html', {
        'form': form, 'title': title, 'po': po, 'units': UNITS, 'next': next_url,
        'item_info': {x.pk: {'unit': x.unit, 'rate': str(x.rate)} for x in StockItem.objects.all()}})


@staff_required
def po_create(request):
    """New purchase order. From a job card's "Order" button: ?card=&item=&qty= fill it in,
    and saving goes back to that job card."""
    initial = {'date': BusinessSettings.load().today}
    item = StockItem.objects.filter(pk=request.GET.get('item') or None).first()
    if item:
        initial.update({'item': item.pk, 'unit': item.unit})
        if item.rate:
            initial['rate'] = item.rate
        supplier = (PurchaseOrder.objects.filter(item=item).order_by('-date', '-id').values_list('supplier', flat=True)
                    .first() or Purchase.objects.filter(item=item).values_list('supplier', flat=True).first())
        if supplier:
            initial['supplier'] = supplier          # the one you bought it from last time
    for key in ('qty', 'card'):
        if request.GET.get(key):
            initial['job_card' if key == 'card' else key] = request.GET[key]
    form = PurchaseOrderForm(request.POST or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        po = form.save()
        text = f'{po.po_no} saved. Amount ₹{format_inr(po.amount)}.'
        if po.job_card:
            text = f'{po.po_no} saved for {po.job_card.card_no}. Amount ₹{format_inr(po.amount)}.'
        messages.success(request, text)
        return _back(request, 'erp:po_list')
    ctx_next = request.POST.get('next') or request.GET.get('next', '')
    response = _po_form(request, form, 'New purchase order', next_url=ctx_next)
    return response


@staff_required
def po_edit(request, pk):
    po = get_object_or_404(PurchaseOrder, pk=pk)
    form = PurchaseOrderForm(request.POST or None, instance=po)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'{po.po_no} updated.')
        return redirect('erp:po_list')
    return _po_form(request, form, f'Edit purchase order · {po.po_no}', po)


@staff_required
def po_delete(request, pk):
    po = get_object_or_404(PurchaseOrder, pk=pk)
    return _confirm_delete(request, po, f'Purchase order {po.po_no}',
                           reverse('erp:po_edit', args=[pk]), reverse('erp:po_list'))


@staff_required
def po_status(request, pk):
    """POST to=received (opens the purchase bill form filled from this PO) / cancelled / open."""
    if request.method != 'POST':
        return redirect('erp:po_list')
    po = get_object_or_404(PurchaseOrder, pk=pk)
    to = request.POST.get('to', '')
    if to == PurchaseOrder.RECEIVED and po.status == PurchaseOrder.OPEN:
        return redirect(reverse('erp:purchase_create') + '?' + urlencode({'po': po.pk}))
    if to in (PurchaseOrder.OPEN, PurchaseOrder.CANCELLED) and po.status != PurchaseOrder.RECEIVED:
        po.status = to
        po.save(update_fields=['status', 'updated_at'])
        messages.success(request, f'{po.po_no}: {po.get_status_display().lower()}.')
    elif po.status == PurchaseOrder.RECEIVED:
        messages.error(request, f'{po.po_no} is already received (bill {po.purchase.bill_no if po.purchase else "-"}). '
                                'Delete or edit that bill instead.')
    return _back(request, 'erp:po_list')
