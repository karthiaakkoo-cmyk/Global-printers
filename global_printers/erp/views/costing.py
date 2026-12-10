"""Print Costing."""
from decimal import ROUND_HALF_UP, Decimal

from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils.http import urlencode

from ..calc.costing import calculate
from ..forms.costing import CostingForm
from ..utils import format_inr
from .common import staff_required


# --------------------------------------------------------------------------
# Print Costing
# --------------------------------------------------------------------------
def _fmt(value, decimals=0):
    return format_inr(value, decimals)


@staff_required
def costing(request):
    data = request.GET if 'quantity' in request.GET else None
    if data is None:
        form = CostingForm(data={k: v for k, v in CostingForm.initial_values().items()})
    else:
        form = CostingForm(data=data)

    result = calculate(form.calc_input()) if form.is_valid() else None
    job_url = ''
    if result:
        params = {
            'job': form.cleaned_data['job_name'],
            'quantity': form.cleaned_data['quantity'],
            'rate': result['rate_per_copy'].quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'cost': result['total_cost'].quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'gsm': int(form.cleaned_data['gsm'].to_integral_value(rounding=ROUND_HALF_UP)),
            'size': f"{form.cleaned_data['sheet_width'].normalize():f} x "
                    f"{form.cleaned_data['sheet_height'].normalize():f} inch sheet",
            'gst_percent': form.cleaned_data['gst_percent'],
        }
        job_url = reverse('erp:job_create') + '?' + urlencode(params)

    # Live update from erp.js
    if request.GET.get('format') == 'json':
        if not result:
            return JsonResponse({'ok': False, 'errors': form.errors.get_json_data()}, status=400)
        payload = {
            'sheets': _fmt(result['sheets']), 'paper_kg': _fmt(result['paper_kg'], 1),
            'impressions': _fmt(result['impressions']),
            'paper': '₹' + _fmt(result['paper']), 'plates': '₹' + _fmt(result['plates']),
            'printing': '₹' + _fmt(result['printing']), 'lamination': '₹' + _fmt(result['lamination']),
            'finishing': '₹' + _fmt(result['finishing']), 'design_delivery': '₹' + _fmt(result['design_delivery']),
            'overhead': '₹' + _fmt(result['overhead']), 'total_cost': '₹' + _fmt(result['total_cost']),
            'extras_total': '₹' + _fmt(result['extras_total']),
            'price': '₹' + _fmt(result['price']), 'rate_per_copy': '₹' + _fmt(result['rate_per_copy'], 2),
            'rate_per_1000': '₹' + _fmt(result['rate_per_1000']), 'gst': '₹' + _fmt(result['gst']),
            'total_with_gst': '₹' + _fmt(result['total_with_gst']), 'profit': '₹' + _fmt(result['profit']),
            'quote_line': result['quote_line'], 'job_url': job_url,
            'extra_costs': ['₹' + _fmt(e['cost']) for e in result['extras']],
        }
        return JsonResponse({'ok': True, 'result': payload})

    # Map each extra row to its cost (only rows with an amount are in result['extras'])
    extra_costs = []
    if result:
        costs = iter(result['extras'])
        for i in range(len(form.extra_rows())):
            amount = form.cleaned_data.get(f'extra_amount_{i}')
            extra_costs.append(next(costs)['cost'] if amount else Decimal('0'))

    rows = list(zip(form.extra_rows(), extra_costs)) if result else [(r, None) for r in form.extra_rows()]
    return render(request, 'erp/costing/costing.html', {
        'form': form, 'r': result, 'job_url': job_url, 'extra_rows': rows,
    })
