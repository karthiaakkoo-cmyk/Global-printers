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
from ..forms.purchase import UNITS, PurchaseForm
from ..models import BusinessSettings, Purchase, StockItem, Supplier, UserProfile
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
            messages.success(request, f'Bill {bill.bill_no} saved. Bill total ₹{format_inr(bill.total)}.')
            if 'add_another' in request.POST:
                # Next line of the same bill: keep bill no., date and supplier
                return redirect(reverse('erp:purchase_create') + '?' + urlencode(
                    {'bill_no': bill.bill_no, 'date': bill.date.isoformat(), 'supplier': bill.supplier_id}))
            return redirect('erp:purchase_list')
    else:
        initial = {'date': request.GET.get('date') or settings.today, 'gst_percent': settings.gst_percent}
        for key in ('bill_no', 'supplier'):
            if request.GET.get(key):
                initial[key] = request.GET[key]
        form = PurchaseForm(initial=initial)
    return render(request, 'erp/purchase/purchase_form.html', _form_context(form, 'New purchase bill'))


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
