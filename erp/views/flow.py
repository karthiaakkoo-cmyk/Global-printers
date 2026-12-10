"""Job flow screens around the desks:
  - Customer inward: material the customer brings for a "Without material" job, mapped to the card and approved
  - Material issue: "With material" cards whose Materials needed are not all issued yet (before Printing)
  - To bill: delivered (dispatched) cards waiting to be billed
"""
from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Prefetch, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from ..forms.production import CustomerInwardForm
from ..models import ZERO, CustomerInward, JobCard, JobMaterial, MaterialIssue, MaterialIssueLine, UserProfile
from .common import _confirm_delete, _page, staff_required


def _back(request, default):
    url = request.POST.get('next', '')
    return redirect(url if url.startswith('/') and not url.startswith('//') else reverse(default))


# ------------------------------------------------------------------ Customer inward
@staff_required
def inward_list(request):
    qs = CustomerInward.objects.select_related('customer', 'card', 'approved_by')
    f = {k: request.GET.get(k, '').strip() for k in ('q', 'status')}
    if f['status'] in dict(CustomerInward.STATUSES):
        qs = qs.filter(status=f['status'])
    if f['q']:
        q = f['q']
        qs = qs.filter(Q(inward_no__icontains=q) | Q(customer__name__icontains=q) | Q(material__icontains=q)
                       | Q(card__card_no__icontains=q) | Q(card__job__icontains=q))
    waiting_cards = list(JobCard.objects.filter(stage__in=[JobCard.INWARD, JobCard.ISSUE])
                         .select_related('customer').order_by('number'))
    _with_material_state(waiting_cards)
    cards = [
        {'label': 'Cards waiting for material', 'value': sum(1 for c in waiting_cards if c.stage == JobCard.INWARD),
         'icon': 'clock', 'tone': 'orange'},
        {'label': 'Material issued, to approve', 'value': sum(1 for c in waiting_cards if c.stage == JobCard.ISSUE),
         'icon': 'alert', 'tone': 'blue'},
        {'label': 'Inward to approve', 'value': CustomerInward.objects.filter(status=CustomerInward.PENDING).count(),
         'icon': 'alert', 'tone': 'red', 'href': '?status=pending'},
        {'label': 'Not mapped to a card', 'value': CustomerInward.objects.filter(card__isnull=True).count(),
         'icon': 'list', 'tone': 'purple'},
        {'label': 'Approved', 'value': CustomerInward.objects.filter(status=CustomerInward.APPROVED).count(),
         'icon': 'trend', 'tone': 'green', 'href': '?status=approved'},
    ]
    return render(request, 'erp/flow/inward_list.html', {
        'page': _page(request, qs), 'f': f, 'statuses': CustomerInward.STATUSES, 'cards': cards,
        'waiting_cards': waiting_cards, 'can_edit': request.erp_permission != UserProfile.VIEW,
    })


def _with_material_state(cards):
    """Per card on the Inward page: requirement rows, how many issued, what is left."""
    rows = _material_rows([c for c in cards if c.processing_type == JobCard.WITH_MATERIAL])
    by_card = {}
    for m in rows:
        by_card.setdefault(m.card_id, []).append(m)
    for c in cards:
        c.req_rows = by_card.get(c.pk, [])
        c.req_left = sum((m.balance for m in c.req_rows), ZERO)


@staff_required
def card_material_approve(request, pk):
    """Inward page: material issued -> Approve -> Designing (POST)."""
    if request.method != 'POST':
        return redirect('erp:inward_list')
    card = get_object_or_404(JobCard, pk=pk)
    if card.stage != JobCard.ISSUE:
        messages.error(request, f'{card.card_no}: issue all the material first ({card.get_stage_display()}).')
    else:
        card.approve_material(request.user)
        messages.success(request, f'{card.card_no}: material approved, sent to the Designer.')
    return _back(request, 'erp:inward_list')


def _inward_form(request, inward=None):
    initial = {}
    card_id = request.GET.get('card', '')
    if inward is None and card_id.isdigit():           # "+ Inward" from a waiting card
        card = JobCard.objects.filter(pk=card_id).first()
        if card:
            initial = {'card': card.pk, 'customer': card.customer_id}
    form = CustomerInwardForm(request.POST or None, instance=inward, initial=initial)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        if not obj.pk:
            obj.received_by = request.user
        obj.save()
        if request.POST.get('approve') and obj.status == CustomerInward.PENDING:
            if obj.card_id:
                obj.approve(request.user)
                messages.success(request, f'{obj.inward_no} saved and approved. {obj.card.card_no} goes to Designing.')
            else:
                messages.error(request, f'{obj.inward_no} saved. Map it to a job card to approve it.')
        else:
            messages.success(request, f'{obj.inward_no} saved.')
        return redirect('erp:inward_list')
    return render(request, 'erp/flow/inward_form.html', {
        'form': form, 'inward': inward, 'units': CustomerInward.UNIT_SUGGESTIONS,
        'title': f'Inward {inward.inward_no}' if inward else 'New inward entry'})


@staff_required
def inward_create(request):
    return _inward_form(request)


@staff_required
def inward_edit(request, pk):
    return _inward_form(request, get_object_or_404(CustomerInward, pk=pk))


@staff_required
def inward_delete(request, pk):
    inward = get_object_or_404(CustomerInward, pk=pk)
    return _confirm_delete(request, inward, f'Inward {inward.inward_no}',
                           reverse('erp:inward_edit', args=[pk]), reverse('erp:inward_list'))


@staff_required
def inward_approve(request, pk):
    """Approve (needs a mapped job card) or undo the approval (POST)."""
    if request.method != 'POST':
        return redirect('erp:inward_list')
    inward = get_object_or_404(CustomerInward.objects.select_related('card'), pk=pk)
    if request.POST.get('action') == 'undo':
        if inward.status == CustomerInward.APPROVED:
            inward.undo_approval()
            messages.success(request, f'{inward.inward_no}: approval undone.')
    elif inward.status == CustomerInward.PENDING:
        if not inward.card_id:
            messages.error(request, f'{inward.inward_no}: map it to a job card first (Edit).')
        else:
            inward.approve(request.user)
            messages.success(request, f'{inward.inward_no}: approved. {inward.card.card_no} goes to Designing.')
    return _back(request, 'erp:inward_list')


# ------------------------------------------------------------------ Material requirement entry
def _material_rows(cards):
    """Requirement rows of these cards with issued / balance / excess and the stock now."""
    from ..calc.stock import stock_now
    rows = list(JobMaterial.objects.filter(card__in=cards).select_related('card__customer', 'item', 'issue')
                .annotate(_lines_total=Sum('issue_lines__qty')).order_by('card__number', 'id'))
    stock = {}
    for m in rows:
        m._lines_total = m._lines_total or ZERO
        if m.item_id not in stock:
            stock[m.item_id] = stock_now(m.item) if m.item.keep_stock else None
        m.in_stock = stock[m.item_id]
    return rows


def _summary_by_material(rows, value):
    """[(material, unit, total)] for the requirement / issue summary under the table."""
    out = {}
    for m in rows:
        key = m.item_id
        if key not in out:
            out[key] = [m.item.description, m.item.unit, ZERO]
        out[key][2] += value(m)
    return [tuple(v) for v in out.values()]


@staff_required
def requirement_list(request):
    """Job cards (With material, not delivered) and whether their material requirement is entered / issued."""
    q = request.GET.get('q', '').strip()
    qs = (JobCard.objects.filter(processing_type=JobCard.WITH_MATERIAL).exclude(stage=JobCard.DELIVERED)
          .select_related('customer').annotate(n_rows=Count('materials', distinct=True)).order_by('-number'))
    if q:
        qs = qs.filter(Q(card_no__icontains=q) | Q(customer__name__icontains=q) | Q(job__icontains=q))
    show = request.GET.get('show', '')
    if show == 'none':
        qs = qs.filter(n_rows=0)
    page = _page(request, qs)
    rows = _material_rows([c.pk for c in page])
    by_card = {}
    for m in rows:
        by_card.setdefault(m.card_id, []).append(m)
    for c in page:
        mats = by_card.get(c.pk, [])
        c.req_total = sum((m.qty for m in mats), ZERO)
        c.issued_total = sum((m.issued_qty for m in mats), ZERO)
        c.req_status = ('none' if not mats else 'done' if all(m.balance == 0 for m in mats)
                        else 'part' if c.issued_total else 'entered')
    all_cards = JobCard.objects.filter(processing_type=JobCard.WITH_MATERIAL).exclude(stage=JobCard.DELIVERED)
    cards = [
        {'label': 'Without requirement', 'value': all_cards.filter(materials__isnull=True).count(), 'icon': 'alert',
         'tone': 'red', 'href': '?show=none'},
        {'label': 'Waiting for issue', 'value': all_cards.filter(stage=JobCard.INWARD,
                                                                  processing_type=JobCard.WITH_MATERIAL).count(), 'icon': 'clock',
         'tone': 'orange', 'href': reverse('erp:issue_desk')},
        {'label': 'Open job cards', 'value': all_cards.count(), 'icon': 'list', 'tone': 'blue', 'href': '?'},
    ]
    return render(request, 'erp/flow/requirement_list.html', {
        'page': page, 'q': q, 'show': show, 'cards': cards, 'can_edit': request.erp_permission != UserProfile.VIEW})


@staff_required
def requirement_entry(request, pk):
    """Material requirement entry of one job card (like the job sheet): rows + requirement summary."""
    from ..forms.production import RequirementFormSet
    card = get_object_or_404(JobCard.objects.select_related('customer', 'product_type', 'job_kind'), pk=pk)
    formset = RequirementFormSet(request.POST or None, instance=card, prefix='req')
    if request.method == 'POST' and formset.is_valid():
        formset.save()
        card.refresh_from_db()
        card.save(update_fields=['updated_at'])          # Waiting for material issue <-> Ready to print
        messages.success(request, f'{card.card_no}: material requirement saved.')
        if request.POST.get('go') == 'issue':
            return redirect(reverse('erp:material_issue_create') + f'?cards={card.pk}')
        return redirect('erp:requirement_entry', pk=card.pk)
    rows = _material_rows([card.pk])
    issued = {m.pk: m for m in rows}
    for f in formset.forms:
        f.done = issued.get(f.instance.pk)
    return render(request, 'erp/flow/requirement_entry.html', {
        'card': card, 'formset': formset, 'rows': rows,
        'summary': _summary_by_material(rows, lambda m: m.qty),
        'total': sum((m.qty for m in rows), ZERO),
        'can_edit': request.erp_permission != UserProfile.VIEW,
        'cards_open': JobCard.objects.filter(processing_type=JobCard.WITH_MATERIAL).exclude(stage=JobCard.DELIVERED)
                                     .select_related('customer').order_by('-number')[:200],
    })


# ------------------------------------------------------------------ Material issue
@staff_required
def issue_desk(request):
    """Waiting for issue (With material, design done, balance to give) + the issues made."""
    waiting = list(JobCard.objects.filter(stage=JobCard.INWARD, processing_type=JobCard.WITH_MATERIAL)
                   .select_related('customer').order_by('needed_by', 'number'))
    rows = _material_rows(waiting)
    by_card = {}
    for m in rows:
        by_card.setdefault(m.card_id, []).append(m)
    for c in waiting:
        c.rows = by_card.get(c.pk, [])
        c.to_issue = sum((m.balance for m in c.rows), ZERO)
        c.short = any(m.in_stock is not None and m.in_stock < m.balance for m in c.rows)
    to_approve = list(JobCard.objects.filter(stage=JobCard.ISSUE).select_related('customer').order_by('needed_by', 'number'))
    _with_material_state(to_approve)
    issues = MaterialIssue.objects.select_related('issued_by').prefetch_related(
        Prefetch('lines', queryset=MaterialIssueLine.objects.select_related('material__card', 'material__item')))
    summary = [
        {'label': 'Waiting for issue', 'value': len(waiting), 'icon': 'box', 'tone': 'orange'},
        {'label': 'Issued, to approve', 'value': len(to_approve), 'icon': 'list', 'tone': 'blue'},
        {'label': 'Short in stock', 'value': sum(1 for c in waiting if c.short), 'icon': 'alert', 'tone': 'red'},
        {'label': 'Issues today', 'value': issues.filter(issued_at__date=timezone.localdate()).count(),
         'icon': 'trend', 'tone': 'green'},
    ]
    return render(request, 'erp/flow/issue_desk.html', {
        'waiting': waiting, 'to_approve': to_approve, 'issues': _page(request, issues), 'summary': summary,
        'can_edit': request.erp_permission != UserProfile.VIEW})


def _issue_cards(request):
    ids = [x for x in (request.POST.get('cards') or request.GET.get('cards', '')).split(',') if x.strip().isdigit()]
    return list(JobCard.objects.filter(pk__in=ids, materials__isnull=False).distinct()
                .select_related('customer').order_by('number'))


@staff_required
def material_issue_create(request):
    """Material issue form: pick job card(s); per requirement row type the qty given (more than the balance =
    excess issued). Create issue -> one stock Issue row per line; cards with nothing left go on to Printing."""
    from decimal import Decimal, InvalidOperation
    from ..models import BusinessSettings, StockMovement
    cards = _issue_cards(request)
    rows = _material_rows(cards)
    errors = {}
    if request.method == 'POST':
        lines = []
        for m in rows:
            raw = request.POST.get(f'qty_{m.pk}', '').strip().replace(',', '')
            if not raw:
                continue
            try:
                qty = Decimal(raw)
            except InvalidOperation:
                errors[m.pk] = 'Not a number.'
                continue
            if qty < 0:
                errors[m.pk] = 'Cannot be below 0.'
            elif qty > 0:
                if m.in_stock is not None and qty > m.in_stock:
                    errors[m.pk] = f'Only {m.in_stock.normalize():f} {m.item.unit} in stock.'
                lines.append((m, qty))
        if not errors and not lines:
            messages.error(request, 'Type the qty to issue in at least one row.')
        elif not errors:
            with transaction.atomic():
                issue = MaterialIssue.objects.create(issued_by=request.user, note=request.POST.get('note', '')[:200])
                today = BusinessSettings.load().today
                for m, qty in lines:
                    move = StockMovement.objects.create(
                        date=today, movement=StockMovement.ISSUE, item=m.item, qty=qty,
                        party=m.card.customer.name[:120], ref=f'{m.card.card_no} {issue.issue_no}'[:60],
                        note=f'Issued to job: {m.card.job}'[:200])
                    MaterialIssueLine.objects.create(issue=issue, material=m, qty=qty, movement=move)
                for c in cards:
                    c.refresh_from_db()
                    c.save(update_fields=['updated_at'])     # nothing left -> Ready to print
            messages.success(request, f'{issue.issue_no}: {len(lines)} row(s) issued.')
            return redirect('erp:issue_desk')
    for m in rows:
        m.error = errors.get(m.pk, '')
        m.typed = request.POST.get(f'qty_{m.pk}', '') if request.method == 'POST' else ''
    picked = {c.pk for c in cards}
    options = (JobCard.objects.filter(materials__isnull=False).exclude(stage=JobCard.DELIVERED).distinct()
               .select_related('customer').order_by('-number')[:300])
    return render(request, 'erp/flow/issue_form.html', {
        'cards': cards, 'rows': rows, 'options': [c for c in options if c.pk not in picked],
        'card_ids': ','.join(str(c.pk) for c in cards), 'now': timezone.localtime(),
        'summary': _summary_by_material(rows, lambda m: m.balance),
        'totals': {'req': sum((m.qty for m in rows), ZERO), 'issued': sum((m.issued_qty for m in rows), ZERO),
                   'balance': sum((m.balance for m in rows), ZERO)},
    })


@staff_required
def material_issue_delete(request, pk):
    """Undo a whole issue: its stock Issue rows go (stock comes back), cards may wait for issue again."""
    issue = get_object_or_404(MaterialIssue, pk=pk)
    if request.method != 'POST':
        return redirect('erp:issue_desk')
    cards = {l.material.card for l in issue.lines.select_related('material__card')}
    with transaction.atomic():
        moves = [l.movement_id for l in issue.lines.all()]
        issue.lines.all().delete()
        _delete_movements(moves)
        issue.delete()
        for c in cards:
            c.refresh_from_db()
            c.save(update_fields=['updated_at'])
    messages.success(request, f'{issue.issue_no} undone, stock is back.')
    return redirect('erp:issue_desk')


def _delete_movements(ids):
    from ..models import StockMovement
    StockMovement.objects.filter(pk__in=ids).delete()


# ------------------------------------------------------------------ To bill
@staff_required
def bill_desk(request):
    show = request.GET.get('show', '')
    base = JobCard.objects.filter(stage=JobCard.DELIVERED).select_related('customer', 'job_order', 'billed_by')
    to_bill = base.filter(billed_at__isnull=True)
    billed = base.filter(billed_at__isnull=False)
    qs = (billed.order_by('-billed_at') if show == 'billed' else to_bill.order_by('delivered_at', 'number'))
    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(Q(card_no__icontains=q) | Q(customer__name__icontains=q) | Q(job__icontains=q)
                       | Q(dc_no__icontains=q) | Q(bill_no__icontains=q))
    month = timezone.localdate().replace(day=1)
    summary = [
        {'label': 'To bill', 'value': to_bill.count(), 'icon': 'file', 'tone': 'orange', 'href': '?'},
        {'label': 'Billed this month', 'value': billed.filter(billed_at__date__gte=month).count(), 'icon': 'trend',
         'tone': 'green', 'href': '?show=billed'},
    ]
    return render(request, 'erp/flow/bill_desk.html', {
        'page': _page(request, qs), 'show': show, 'q': q, 'summary': summary,
        'can_edit': request.erp_permission != UserProfile.VIEW})


@staff_required
def bill_action(request, pk):
    """Mark a delivered card billed (with an optional bill no.) or undo it (POST)."""
    if request.method != 'POST':
        return redirect('erp:bill_desk')
    card = get_object_or_404(JobCard, pk=pk, stage=JobCard.DELIVERED)
    if request.POST.get('action') == 'undo':
        card.billed_at, card.billed_by, card.bill_no = None, None, ''
        messages.success(request, f'{card.card_no}: back on the To-bill list.')
    else:
        card.billed_at, card.billed_by = timezone.now(), request.user
        card.bill_no = request.POST.get('bill_no', '').strip()[:40]
        messages.success(request, f'{card.card_no}: billed{" (" + card.bill_no + ")" if card.bill_no else ""}.')
    card.save(update_fields=['billed_at', 'billed_by', 'bill_no', 'updated_at'])
    return _back(request, 'erp:bill_desk')
