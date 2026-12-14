"""
Production screens (Job Card & Delivery Kit):
Job Cards register, Machine Board, Job Card A4 print, Production dashboard, Machines & Operators lists.
"""
from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode

from ..calc import production, reports
from ..calc.stock import stock_now
from ..forms.production import JobCardForm, JobCardLineFormSet, JobMaterialFormSet
from ..models import BusinessSettings, Customer, JobCard, JobMaterial, Machine, Operator, StockMovement, UserProfile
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


REPRINT_FIELDS = ('job', 'colour', 'size', 'gsm', 'sheets', 'planned_qty', 'paper_size', 'sides', 'paper_details',
                  'matter', 'copy_1', 'copy_2', 'copy_3', 'copy_4', 'binding_set', 'numbering', 'binding_note',
                  'processing_type')


def reprint_fill(card):
    """Job card boxes filled in when "Reprint" is clicked on one of the customer's old cards."""
    fill = {name: getattr(card, name) or '' for name in REPRINT_FIELDS}
    fill.update({'product_type': card.product_type_id or '', 'job_kind': card.job_kind_id or '',
                 'total_amount': f'{card.total_amount:.2f}' if card.total_amount else '',
                 'binding_works': card.binding_works or [],
                 'job_type': 'reprint',   # New / reprint = Reprint job, Plate = Existing plate
                 'plate_type': 'old', 'notes': f'Reprint of {card.card_no}'})
    return fill


@staff_required
def jobcard_customer_jobs(request, pk):
    """The customer's earlier job cards (newest first) for the job card form, each with its Reprint fill-in."""
    customer = get_object_or_404(Customer, pk=pk)
    cards = JobCard.objects.filter(customer=customer).order_by('-number')[:15]
    return JsonResponse({'customer': customer.name, 'cards': [
        {'pk': c.pk, 'card_no': c.card_no, 'date': c.date.strftime('%d-%m-%Y'), 'job': c.job, 'size': c.size,
         'qty': format_inr(c.planned_qty), 'total': format_inr(c.total_amount or 0, 2) if c.total_amount else '-',
         'status': c.get_status_display(), 'fill': reprint_fill(c)} for c in cards]})


@staff_required
def jobcard_create(request):
    settings = BusinessSettings.load()
    if request.method == 'POST':
        form = JobCardForm(request.POST, request.FILES)
        materials = _material_rows(request)
        lines = _line_rows(request)
        if form.is_valid() and (materials is None or materials.is_valid()) and (not lines.is_bound or lines.is_valid()):
            with transaction.atomic():
                card = form.save()
                if materials is not None:
                    materials.instance = card
                    materials.save()
                more = [f.save_with(card) for f in lines.forms if lines.is_bound and f.has_changed()]   # "+ Add" rows: one card each
            if more:
                messages.success(request, 'Job cards ' + ', '.join(c.card_no for c in [card] + more) + ' saved.')
                return redirect('erp:jobcard_list')
            messages.success(request, f'Job card {card.card_no} saved.')
            if card.materials.exists():      # show the stock check straight away
                return redirect('erp:jobcard_detail', pk=card.pk)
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
                                'advance': job.received_amt, 'job_kind': job.job_kind_id,
                                'product_type': job.product_type_id,
                                'processing_type': job.processing_type or JobCard.WITH_MATERIAL,
                                'plate_type': job.plate_type, 'colour': job.colour,
                                'paper_size': job.paper_size, 'sides': job.sides, 'sheets': job.sheets,
                                'numbering': job.numbering, 'binding_works': job.binding_works or [],
                                'binding_note': job.binding_note})
                if job.paper_details:
                    initial['paper_details'] = (f'{job.paper} - ' if job.paper else '') + job.paper_details
        form = JobCardForm(initial=initial)
        materials = JobMaterialFormSet(prefix='mat')
        lines = _line_rows(request)
    last = JobCard.objects.order_by('-number').values_list('number', flat=True).first()
    next_no = f'{settings.jobcard_prefix}{(last or 0) + 1:04d}'      # shown on the form; given on save
    return render(request, 'erp/production/jobcard_form.html', {'form': form, 'title': 'New job card',
                                                                'materials': materials, 'phones': _customer_phones(),
                                                                'next_no': next_no, 'lines': lines})


def _material_rows(request, card=None):
    """"Materials needed" rows of the job card form (None when a POST does not carry them)."""
    if request.method != 'POST':
        return JobMaterialFormSet(instance=card, prefix='mat')
    if 'mat-TOTAL_FORMS' not in request.POST:
        return None
    return JobMaterialFormSet(request.POST, instance=card, prefix='mat')


def _line_rows(request):
    """"+ Add" rows of the Paper details table on a new job card: each filled row is one more job card."""
    if request.method == 'POST' and 'line-TOTAL_FORMS' in request.POST:
        return JobCardLineFormSet(request.POST, request.FILES, prefix='line', queryset=JobCard.objects.none())
    return JobCardLineFormSet(prefix='line', queryset=JobCard.objects.none())


def _customer_phones():
    """customer id -> phone, so the form can fill "Contact no." when a customer is picked."""
    if not phones_visible():
        return {}   # numbers stay hidden; the form fills Contact no. on save instead
    return {str(pk): phone for pk, phone in Customer.objects.exclude(phone='').values_list('pk', 'phone')}


@staff_required
def jobcard_edit(request, pk):
    card = get_object_or_404(JobCard, pk=pk)
    form = JobCardForm(request.POST or None, request.FILES or None, instance=card)
    materials = _material_rows(request, card)
    if request.method == 'POST' and form.is_valid() and (materials is None or materials.is_valid()):
        form.save()
        if materials is not None:
            materials.save()
        messages.success(request, f'Job card {card.card_no} updated.')
        return redirect('erp:jobcard_list')
    return render(request, 'erp/production/jobcard_form.html', {'form': form, 'title': f'Edit {card.card_no}',
                                                                'card': card, 'materials': materials,
                                                                'phones': _customer_phones()})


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
        'materials': _materials(card), 'order_url': reverse('erp:po_create'),
    })


def _materials(card):
    """Materials of a job card, each checked against stock: issued / ok (enough) / short / no stock kept."""
    rows = list(card.materials.select_related('item', 'issue'))
    from ..models import PurchaseOrder
    ordered = {}                                         # item -> open purchase orders for this job card
    for po in PurchaseOrder.objects.filter(job_card=card, status=PurchaseOrder.OPEN).order_by('id'):
        ordered.setdefault(po.item_id, []).append(po)
    for m in rows:
        m.orders = ordered.get(m.item_id, [])
        m.stock = stock_now(m.item) if m.item.keep_stock else None
        m.left = m.balance                               # after the Material issue form lines
        m.short = max(m.left - m.stock, 0) if m.stock is not None else 0
        if m.left == 0:
            m.state = 'issued'
        elif m.stock is None:
            m.state = 'nostock'
        else:
            m.state = 'short' if m.short else 'ok'
        m.order_query = urlencode({'item': m.item_id, 'qty': f'{(m.short or m.qty).normalize():f}', 'card': card.pk,
                                   'next': reverse('erp:jobcard_detail', args=[card.pk]) + '#materials'})
    return rows


@staff_required
def jobcard_material(request, pk, mid):
    """Job card page: Issue a material to the job (stock goes out) or Undo that issue (POST)."""
    if request.method != 'POST':
        return redirect('erp:jobcard_detail', pk=pk)
    card = get_object_or_404(JobCard, pk=pk)
    m = get_object_or_404(JobMaterial.objects.select_related('item', 'issue'), pk=mid, card=card)
    action, name = request.POST.get('action'), m.item.description
    balance = m.balance             # what is left after the Material issue form lines
    if action == 'issue' and not m.issue_id and balance > 0:
        if not m.item.keep_stock:
            messages.error(request, f'{name}: no stock is kept for this item.')
        elif stock_now(m.item) < balance:
            messages.error(request, f'{name}: not enough stock. Order it first (Order (PO)).')
        else:
            m.issue = StockMovement.objects.create(
                date=BusinessSettings.load().today, movement=StockMovement.ISSUE, item=m.item, qty=balance,
                party=card.customer.name[:120], ref=card.card_no, note=f'Issued to job: {card.job}'[:200])
            m.save(update_fields=['issue'])
            messages.success(request, f'{name}: {balance.normalize():f} {m.item.unit} issued to {card.card_no}.')
    elif action == 'undo' and m.issue_id:
        m.issue.delete()          # stock comes back; the row is "not issued" again
        messages.success(request, f'{name}: issue undone, stock is back.')
    # With material: all issued -> Designing (and back to waiting when an issue is undone)
    stage = card.stage
    card.refresh_from_db()
    card.save(update_fields=['updated_at'])
    if card.stage != stage and card.stage == JobCard.DESIGNING:
        messages.success(request, f'{card.card_no}: all material issued, sent to the Designer.')
    url = request.POST.get('next', '')
    return redirect(url if url.startswith('/') and not url.startswith('//') else reverse('erp:jobcard_detail', args=[pk]))


@staff_required
def jobcard_send_printing(request, pk):
    """Job cards list: a card whose design is approved goes to the Printing screen (POST)."""
    if request.method != 'POST':
        return redirect('erp:jobcard_list')
    card = get_object_or_404(JobCard, pk=pk)
    if card.stage != JobCard.DESIGNED:
        messages.error(request, f'{card.card_no}: design is not approved yet ({card.get_stage_display()}).')
    else:
        card.send_to_printing()
        messages.success(request, f'{card.card_no}: sent to Cutting (before printing); printing comes next.'
                         if card.stage == JobCard.PRECUT else f'{card.card_no}: sent to Printing.')
    next_url = request.POST.get('next', '')
    return redirect(next_url if next_url.startswith('/') and not next_url.startswith('//') else 'erp:jobcard_list')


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
    fields = ['status', 'updated_at']
    if card.stage == JobCard.PRINTING:   # keep the Printing screen's machine timer in step
        now = timezone.now()
        if new_status == JobCard.RUNNING and not card.print_run_since:
            card.print_run_since = now
        elif new_status != JobCard.RUNNING and card.print_run_since:
            card.print_secs, card.print_run_since = card.print_seconds(now), None
            if new_status == JobCard.DONE and not card.hours:
                card.hours = (Decimal(card.print_secs) / 3600).quantize(Decimal('0.01'))
                fields.append('hours')
        fields += ['print_secs', 'print_run_since']
    card.status = new_status
    if new_status == JobCard.DONE and card.stage in (JobCard.DESIGNING, JobCard.DESIGNED, JobCard.PRECUT,
                                                     JobCard.PRECUTTING, JobCard.READY, JobCard.PRINTING):   # printed: to Cutting
        card.stage = JobCard.PRINTED
        card.printed_at = card.printed_at or timezone.now()
        fields += ['stage', 'printed_at']
    card.save(update_fields=fields)
    if wants_json:
        return JsonResponse({'ok': True, 'status': card.status, 'label': card.get_status_display(),
                             'kpis': _kpi_json(production.summary())})
    messages.success(request, f'Job card {card.card_no} is now {card.get_status_display()}.')
    next_url = request.POST.get('next', '')
    return redirect(next_url if next_url.startswith('/') and not next_url.startswith('//') else 'erp:jobcard_list')


@staff_required
def jobcard_print(request, pk):
    card = get_object_or_404(JobCard.objects.select_related('customer', 'machine', 'operator', 'job_order', 'product_type'),
                             pk=pk)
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
