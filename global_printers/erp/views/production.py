"""
Production screens (Job Card & Delivery Kit):
Job Cards register, Machine Board, Job Card A4 print, Production dashboard, Machines & Operators lists.
"""
from decimal import Decimal

from django.contrib import messages
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode

from ..calc import production, reports
from ..forms.production import JobCardForm
from ..models import BusinessSettings, Customer, JobCard, Machine, Operator, UserProfile
from ..phones import phones_visible
from ..utils import format_inr
from .common import _confirm_delete, _page, staff_required


def _kpi_json(s):
    return {
        'cards_this_month': str(s['cards_this_month']),
        'good_this_month': format_inr(s['good_this_month']),
        'waste_pct_this_month': format_inr(s['waste_pct_this_month'], 1) + '%',
        'hours_this_month': format_inr(s['hours_this_month'], 1),
        'running_now': str(s['running_now']),
    }


# --------------------------------------------------------------------------
# Job Cards: the one register you type in
# --------------------------------------------------------------------------
@staff_required
def jobcard_list(request):
    s = production.summary()
    qs = JobCard.objects.select_related('customer', 'machine', 'operator').order_by('-number')
    f = {k: request.GET.get(k, '').strip() for k in ('q', 'type', 'status', 'machine', 'operator')}
    if f['type'] in dict(JobCard.ORDER_TYPES):
        qs = qs.filter(order_type=f['type'])
    if f['status']:
        qs = qs.filter(status=f['status'])
    if f['machine']:
        qs = qs.filter(machine_id=f['machine'])
    if f['operator']:
        qs = qs.filter(operator_id=f['operator'])
    if f['q']:
        qs = qs.filter(Q(card_no__icontains=f['q']) | Q(job__icontains=f['q']) | Q(customer__name__icontains=f['q']))
    return render(request, 'erp/production/jobcard_list.html', {
        's': s, 'page': _page(request, qs), 'f': f,
        'statuses': JobCard.STATUS_CHOICES, 'order_types': JobCard.ORDER_TYPES, 'machines': Machine.objects.all(), 'operators': Operator.objects.all(),
        'can_edit': request.erp_permission != UserProfile.VIEW,
        'querystring': urlencode({k: v for k, v in f.items() if v}),
        'has_lists': Machine.objects.exists() and Operator.objects.exists(),
    })


@staff_required
def jobcard_create(request):
    settings = BusinessSettings.load()
    if request.method == 'POST':
        form = JobCardForm(request.POST)
        if form.is_valid():
            card = form.save()
            messages.success(request, f'Job card {card.card_no} saved.')
            return redirect('erp:jobcard_list')
    else:
        initial = {'date': settings.today, 'status': JobCard.PLANNED,
                   'order_type': request.GET.get('type') if request.GET.get('type') in dict(JobCard.ORDER_TYPES)
                   else JobCard.B2C}
        # "Make job card" from a job order: copy customer, job, quantity and delivery date
        job_id = request.GET.get('job')
        if job_id:
            job = reports.jobs_with_received().filter(pk=job_id).first()
            if job:
                initial.update({'job_order': job.pk, 'customer': job.customer_id, 'job': job.job,
                                'planned_qty': job.quantity, 'needed_by': job.delivery_date,
                                'contact_no': job.customer.phone, 'size': job.size, 'paper_details': job.paper,
                                'gsm': f'{job.gsm} gsm' if job.gsm else '',
                                'total_amount': job.total.quantize(Decimal('0.01')),
                                'advance': job.received_amt})
        form = JobCardForm(initial=initial)
    return render(request, 'erp/production/jobcard_form.html', {'form': form, 'title': 'New job card',
                                                                'phones': _customer_phones()})


def _customer_phones():
    """customer id -> phone, so the form can fill "Contact no." when a customer is picked."""
    if not phones_visible():
        return {}   # numbers stay hidden; the form fills Contact no. on save instead
    return {str(pk): phone for pk, phone in Customer.objects.exclude(phone='').values_list('pk', 'phone')}


@staff_required
def jobcard_edit(request, pk):
    card = get_object_or_404(JobCard, pk=pk)
    form = JobCardForm(request.POST or None, instance=card)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'Job card {card.card_no} updated.')
        return redirect('erp:jobcard_list')
    return render(request, 'erp/production/jobcard_form.html', {'form': form, 'title': f'Edit {card.card_no}',
                                                                'card': card, 'phones': _customer_phones()})


TICK_GROUPS = ['paper_size', 'sides', 'matter', 'job_type', 'plate_type', 'numbering']


@staff_required
def jobcard_detail(request, pk):
    """One job card, laid out to read: progress, machine and people, paper and plates (ticks), money, outside work."""
    card = get_object_or_404(JobCard.objects.select_related('customer', 'job_order', 'machine__machine_type', 'operator'),
                             pk=pk)
    today = BusinessSettings.load().today
    planned = card.planned_qty or 0
    good, waste = card.good_qty or 0, card.waste_qty or 0
    done_pct = min(round(good / planned * 100), 100) if planned else 0
    waste_part = min(round(waste / planned * 100), 100 - done_pct) if planned else 0
    days_left = (card.needed_by - today).days if card.needed_by else None
    steps = [(JobCard.PLANNED, 'Planned'),
             (JobCard.RUNNING, 'On hold' if card.status == JobCard.ON_HOLD else 'Running'), (JobCard.DONE, 'Done')]
    order = [s for s, _ in steps]
    reached = order.index(card.status) if card.status in order else 1   # on hold sits at Running
    ticks = []
    for name in TICK_GROUPS:
        field = JobCard._meta.get_field(name)
        ticks.append({'label': field.verbose_name,
                      'options': [(label, getattr(card, name) == code) for code, label in field.choices if code]})
    outside = list(card.job_order.outsource_works.select_related('work_type', 'vendor')) if card.job_order_id else []
    for w in outside:
        w.late = w.is_late(today)
    copies = [(label, getattr(card, f'copy_{i}')) for i, label in enumerate(['1st copy', '2nd copy', '3rd copy', '4th copy'], 1)]
    return render(request, 'erp/production/jobcard_detail.html', {
        'card': card, 'done_pct': done_pct, 'waste_part': waste_part, 'left_qty': max(planned - good - waste, 0),
        'ring': {'good': round(done_pct * 3.0159, 1), 'waste': round(waste_part * 3.0159, 1),
                 'waste_offset': round(-done_pct * 3.0159, 1)},
        'days_left': days_left, 'late': days_left is not None and days_left < 0 and card.status != JobCard.DONE,
        'steps': [{'code': s, 'label': l, 'on': i <= reached, 'now': i == reached} for i, (s, l) in enumerate(steps)],
        'step_pct': reached * 50, 'ticks': ticks, 'copies': [c for c in copies if c[1]], 'outside': outside,
        'paid_pct': min(float(card.advance / card.total_amount * 100), 100) if card.total_amount else 0,
        'siblings': (JobCard.objects.filter(job_order=card.job_order_id).exclude(pk=card.pk).select_related('machine')
                     if card.job_order_id else []),
        'can_edit': request.erp_permission != UserProfile.VIEW,
    })


@staff_required
def jobcard_delete(request, pk):
    card = get_object_or_404(JobCard, pk=pk)
    return _confirm_delete(request, card, f'Job card {card.card_no}',
                           reverse('erp:jobcard_edit', args=[pk]), reverse('erp:jobcard_list'))


@staff_required
def jobcard_status(request, pk):
    """Change only the status, straight from the Job Cards list (POST)."""
    if request.method != 'POST':
        return redirect('erp:jobcard_list')
    card = get_object_or_404(JobCard, pk=pk)
    wants_json = request.headers.get('Accept') == 'application/json'
    new_status = request.POST.get('status', '')
    if new_status not in dict(JobCard.STATUS_CHOICES):
        if wants_json:
            return JsonResponse({'ok': False, 'error': 'Unknown status.'}, status=400)
        messages.error(request, 'Unknown status.')
        return redirect('erp:jobcard_list')
    if new_status == JobCard.DONE and not card.good_qty:
        error = f'Job card {card.card_no}: type the good quantity on the card before marking it Done.'
        if wants_json:
            return JsonResponse({'ok': False, 'error': error}, status=400)
        messages.error(request, error)
        return redirect('erp:jobcard_list')
    card.status = new_status
    card.save(update_fields=['status', 'updated_at'])
    if wants_json:
        return JsonResponse({'ok': True, 'status': card.status, 'label': card.get_status_display(),
                             'kpis': _kpi_json(production.summary())})
    messages.success(request, f'Job card {card.card_no} is now {card.get_status_display()}.')
    next_url = request.POST.get('next', '')
    return redirect(next_url if next_url.startswith('/') and not next_url.startswith('//') else 'erp:jobcard_list')


@staff_required
def jobcard_print(request, pk):
    card = get_object_or_404(JobCard.objects.select_related('customer', 'machine', 'operator', 'job_order'), pk=pk)
    return render(request, 'erp/print/jobcard.html', {'card': card, 'biz': BusinessSettings.load()})


# --------------------------------------------------------------------------
# Machine Board and Production dashboard
# --------------------------------------------------------------------------
@staff_required
def machine_board(request):
    settings = BusinessSettings.load()
    cards = production.all_cards()
    return render(request, 'erp/production/machine_board.html', {
        'b': production.machine_board(cards, settings.today), 'today': settings.today,
    })


@staff_required
def production_dashboard(request):
    settings = BusinessSettings.load()
    s = production.summary(settings)
    cards = s['cards']
    months, month_totals, peak = production.last_six_months(cards, s['today'])
    operators, op_totals = production.by_operator(cards)
    fy_start, fy_rows, fy_totals, fy_peak = production.financial_year(cards, s['today'], settings.fy_start_month)
    machines = production.machine_board(cards, s['today'])['rows']
    return render(request, 'erp/production/production_dashboard.html', {
        's': s, 'months': months, 'month_totals': month_totals,
        'axis': [peak * f for f in (1, 0.75, 0.5, 0.25)],
        'operators': operators, 'op_totals': op_totals,
        'fy_start': fy_start, 'fy_end': fy_rows[-1]['month'], 'fy_rows': fy_rows, 'fy_totals': fy_totals,
        'fy_axis': [fy_peak * f for f in (1, 0.75, 0.5, 0.25)],
        'best_machine': max(machines, key=lambda r: r['output_per_hour'], default=None),
        'worst_waste': max((m for m in machines if m['good']), key=lambda r: r['waste_pct'], default=None),
    })
