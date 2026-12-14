"""Job flow screens around the desks:
  - Customer inward: material the customer brings for a "Without material" job
  - Inward mapping: inward qty given to job cards; Mapping approval: each mapping approved -> Designing
  - Material issue: "With material" cards whose Materials needed are not all issued yet (before Printing)
  - To bill: delivered (dispatched) cards waiting to be billed
"""
from django.contrib import messages
from django.db import transaction
from decimal import Decimal, InvalidOperation

from django.db.models import Count, Prefetch, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from ..forms.production import CustomerInwardForm
from ..models import ZERO, CustomerInward, InwardMapping, JobCard, JobMaterial, MaterialIssue, MaterialIssueLine, UserProfile
from .common import _confirm_delete, _page, staff_required


def _back(request, default):
    url = request.POST.get('next', '')
    return redirect(url if url.startswith('/') and not url.startswith('//') else reverse(default))


# ------------------------------------------------------------------ Customer inward
INWARD_STATES = [('open', 'Balance to map'), ('mapped', 'Fully mapped'), ('unapproved', 'Mapping not approved')]


@staff_required
def inward_list(request):
    """Inward entries with mapped / approved qty, balance and the job cards they are mapped to."""
    qs = CustomerInward.with_totals(CustomerInward.objects.select_related('customer', 'received_by')).prefetch_related(
        Prefetch('mappings', queryset=InwardMapping.objects.select_related('card').order_by('mapped_at')))
    f = {k: request.GET.get(k, '').strip() for k in ('q', 'customer', 'state')}
    if f['customer'].isdigit():
        qs = qs.filter(customer_id=f['customer'])
    if f['q']:
        q = f['q']
        qs = qs.filter(Q(inward_no__icontains=q) | Q(customer__name__icontains=q) | Q(material__icontains=q)
                       | Q(dc_no__icontains=q) | Q(mappings__card__card_no__icontains=q)).distinct()
    rows = list(qs)
    if f['state'] == 'open':
        rows = [i for i in rows if i.balance > 0]
    elif f['state'] == 'mapped':
        rows = [i for i in rows if i.balance == 0]
    elif f['state'] == 'unapproved':
        rows = [i for i in rows if i.mapped_qty > i.approved_qty]
    to_approve = InwardMapping.objects.filter(approved_at__isnull=True).count()
    cards = [
        {'label': 'Cards waiting for material', 'value': JobCard.objects.filter(
            stage=JobCard.INWARD, processing_type=JobCard.WITHOUT_MATERIAL).count(),
         'icon': 'clock', 'tone': 'orange', 'href': reverse('erp:material_waiting')},
        {'label': 'Inward with balance to map', 'value': sum(1 for i in CustomerInward.with_totals() if i.balance > 0),
         'icon': 'list', 'tone': 'purple', 'href': '?state=open'},
        {'label': 'Mappings to approve', 'value': to_approve, 'icon': 'alert', 'tone': 'red',
         'href': reverse('erp:material_approval')},
        {'label': 'Inward today', 'value': CustomerInward.objects.filter(date=timezone.localdate()).count(),
         'icon': 'trend', 'tone': 'green'},
    ]
    from ..models import Customer
    return render(request, 'erp/flow/inward_list.html', {
        'page': _page(request, rows), 'f': f, 'states': INWARD_STATES, 'cards': cards,
        'customers': Customer.objects.filter(inwards__isnull=False).distinct().order_by('name'),
        'can_edit': request.erp_permission != UserProfile.VIEW,
    })


@staff_required
def material_waiting(request):
    """Every new job card waits here for its material: With material -> requirement + issue,
    Without material -> customer inward. Issued cards then go to Material approval."""
    q = request.GET.get('q', '').strip()
    qs = JobCard.objects.filter(stage__in=[JobCard.INWARD, JobCard.ISSUE]).select_related('customer')
    if q:
        qs = qs.filter(Q(card_no__icontains=q) | Q(job__icontains=q) | Q(customer__name__icontains=q))
    waiting_cards = list(qs.order_by('needed_by', 'number'))
    _with_material_state(waiting_cards)
    cards = [
        {'label': 'Waiting for material', 'value': sum(1 for c in waiting_cards if c.stage == JobCard.INWARD),
         'icon': 'clock', 'tone': 'orange'},
        {'label': 'With material: to issue', 'value': sum(1 for c in waiting_cards if c.stage == JobCard.INWARD
                                                          and c.processing_type == JobCard.WITH_MATERIAL),
         'icon': 'box', 'tone': 'purple', 'href': reverse('erp:issue_desk')},
        {'label': 'Without material: customer inward', 'value': sum(1 for c in waiting_cards if c.stage == JobCard.INWARD
                                                                    and c.processing_type == JobCard.WITHOUT_MATERIAL),
         'icon': 'list', 'tone': 'red', 'href': reverse('erp:inward_list')},
        {'label': 'Mappings to approve', 'value': InwardMapping.objects.filter(approved_at__isnull=True).count(),
         'icon': 'trend', 'tone': 'blue', 'href': reverse('erp:material_approval')},
    ]
    return render(request, 'erp/flow/material_waiting.html', {
        'waiting_cards': waiting_cards, 'cards': cards, 'q': q,
        'can_edit': request.erp_permission != UserProfile.VIEW})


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
    if inward is None and card_id.isdigit():           # "+ Inward" from a waiting card: its customer
        card = JobCard.objects.filter(pk=card_id).first()
        if card:
            initial = {'customer': card.customer_id}
    form = CustomerInwardForm(request.POST or None, instance=inward, initial=initial)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        if not obj.pk:
            obj.received_by = request.user
        obj.save()
        messages.success(request, f'{obj.inward_no} saved.')
        if request.POST.get('map'):                     # Save and map -> the mapping page for this customer
            return redirect(reverse('erp:inward_mapping') + f'?customer={obj.customer_id}&inward={obj.pk}')
        return redirect('erp:inward_list')
    return render(request, 'erp/flow/inward_form.html', {
        'form': form, 'inward': inward, 'units': CustomerInward.UNIT_SUGGESTIONS,
        'maps': list(inward.mappings.select_related('card', 'mapped_by', 'approved_by')) if inward else [],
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
    if inward.mappings.exists():
        messages.error(request, f'{inward.inward_no} is mapped to job cards. Delete the mappings first.')
        return redirect('erp:inward_edit', pk=pk)
    return _confirm_delete(request, inward, f'Inward {inward.inward_no}',
                           reverse('erp:inward_edit', args=[pk]), reverse('erp:inward_list'))


# ------------------------------------------------------------------ Inward mapping + approval
def _qty(raw):
    try:
        value = Decimal(str(raw).strip() or '0')
    except (InvalidOperation, ValueError):
        return None
    return value if value >= 0 else None


@staff_required
def inward_mapping(request):
    """Pick the customer: left = their inward entries with balance, right = their "Without material" job cards.
    Tick inward rows + job cards, type the qty per card, Map selected -> mappings (waiting approval)."""
    from ..models import Customer
    customer_id = (request.POST.get('customer') or request.GET.get('customer', '')).strip()
    customer = Customer.objects.filter(pk=customer_id).first() if customer_id.isdigit() else None
    inwards, cards, errors = [], [], []
    if customer:
        inwards = [i for i in CustomerInward.with_totals(CustomerInward.objects.filter(customer=customer))
                   .order_by('number') if i.balance > 0]
        cards = list(JobCard.objects.filter(customer=customer, processing_type=JobCard.WITHOUT_MATERIAL)
                     .exclude(stage=JobCard.DELIVERED).annotate(_mapped=Sum('inward_maps__qty'))
                     .order_by('-stage', 'number'))
        cards.sort(key=lambda c: (c.stage != JobCard.INWARD, c.number))
    if request.method == 'POST' and customer:
        picked_in = [i for i in inwards if str(i.pk) in request.POST.getlist('inwards')]
        wanted = []
        for c in cards:
            if str(c.pk) not in request.POST.getlist('cards'):
                continue
            q = _qty(request.POST.get(f'qty_{c.pk}', ''))
            if not q:
                errors.append(f'{c.card_no}: type the qty to map.')
            else:
                wanted.append((c, q))
        if not picked_in:
            errors.append('Tick at least one inward row.')
        if not wanted and not errors:
            errors.append('Tick at least one job card and type the qty.')
        total_bal = sum((i.balance for i in picked_in), ZERO)
        total_want = sum((q for _, q in wanted), ZERO)
        if not errors and total_want > total_bal:
            errors.append(f'Map qty {total_want.normalize():f} is more than the balance of the ticked inward '
                          f'rows ({total_bal.normalize():f}).')
        if not errors:
            made = []
            with transaction.atomic():
                left = {i.pk: i.balance for i in picked_in}
                for c, q in wanted:                      # fill each card from the ticked inward rows in order
                    for i in picked_in:
                        if q <= 0:
                            break
                        take = min(q, left[i.pk])
                        if take <= 0:
                            continue
                        made.append(InwardMapping.objects.create(inward=i, card=c, qty=take, mapped_by=request.user))
                        left[i.pk] -= take
                        q -= take
            messages.success(request, f'{len(made)} mapping(s) saved. Approve them on Mapping approval.')
            return redirect(reverse('erp:inward_mapping') + f'?customer={customer.pk}')
        for e in errors:
            messages.error(request, e)
    picked_inwards = set(request.POST.getlist('inwards')) or {request.GET.get('inward', '')}
    picked_cards = set(request.POST.getlist('cards'))
    for i in inwards:
        i.picked = str(i.pk) in picked_inwards
    for c in cards:
        c.mapped = c._mapped or ZERO
        c.picked = str(c.pk) in picked_cards
        c.typed = request.POST.get(f'qty_{c.pk}', '')
    today = (InwardMapping.objects.filter(mapped_at__date=timezone.localdate())
             .select_related('inward', 'card', 'mapped_by').order_by('-mapped_at'))
    customers = Customer.objects.filter(Q(inwards__isnull=False) | Q(
        job_cards__processing_type=JobCard.WITHOUT_MATERIAL, job_cards__stage=JobCard.INWARD)).distinct().order_by('name')
    return render(request, 'erp/flow/inward_mapping.html', {
        'customer': customer, 'customers': customers, 'inwards': inwards, 'cards': cards, 'today': today,
        'can_edit': request.erp_permission != UserProfile.VIEW})


@staff_required
def material_approval(request):
    """Mapping approval (Without material jobs): left = inward entries with mappings to approve, right = the
    mappings of the picked inward. Approve -> the job card goes to the Designer."""
    pending = InwardMapping.objects.filter(approved_at__isnull=True)
    # Only inwards that really have a mapping waiting (a plain mappings__approved_at__isnull filter also
    # matches inwards with no mapping at all, so the page opened on an empty one).
    inwards = list(CustomerInward.with_totals(CustomerInward.objects.filter(pk__in=pending.values('inward'))
                                              .select_related('customer')).order_by('number'))
    counts = dict(pending.values_list('inward').annotate(n=Count('id')))
    for i in inwards:
        i.to_approve = counts.get(i.pk, 0)
    picked = request.GET.get('inward', '')
    current = next((i for i in inwards if str(i.pk) == picked), inwards[0] if inwards else None)
    rows = list(pending.filter(inward=current).select_related('card', 'mapped_by')) if current else []
    summary = [
        {'label': 'Mappings to approve', 'value': pending.count(), 'icon': 'alert', 'tone': 'red'},
        {'label': 'Inward entries', 'value': len(inwards), 'icon': 'list', 'tone': 'purple'},
        {'label': 'Approved today', 'value': InwardMapping.objects.filter(
            approved_at__date=timezone.localdate()).count(), 'icon': 'trend', 'tone': 'green',
         'href': reverse('erp:inward_mapped_list')},
    ]
    return render(request, 'erp/flow/material_approval.html', {
        'inwards': inwards, 'sel': current, 'rows': rows, 'summary': summary,
        'can_edit': request.erp_permission != UserProfile.VIEW})


@staff_required
def mapping_action(request, pk):
    """POST action=approve / undo (approval) / delete (an unapproved mapping)."""
    m = get_object_or_404(InwardMapping.objects.select_related('inward', 'card'), pk=pk)
    if request.method != 'POST':
        return redirect('erp:material_approval')
    action = request.POST.get('action', '')
    label = f'{m.inward.inward_no} -> {m.card.card_no}'
    if action == 'approve' and not m.is_approved:
        m.approve(request.user)
        m.card.refresh_from_db()
        messages.success(request, f'{label}: approved.' + (' Sent to the Designer.'
                                                           if m.card.stage == JobCard.DESIGNING else ''))
    elif action == 'undo' and m.is_approved:
        m.undo()
        messages.success(request, f'{label}: approval undone.')
    elif action == 'delete' and not m.is_approved:
        card = m.card
        m.delete()
        card.save(update_fields=['updated_at'])
        messages.success(request, f'{label}: mapping deleted.')
    else:
        messages.error(request, f'{label}: that step is not possible now.')
    return _back(request, 'erp:material_approval')


@staff_required
def mapping_approve_all(request, pk):
    """Approve every mapping of one inward entry (POST)."""
    inward = get_object_or_404(CustomerInward, pk=pk)
    if request.method == 'POST':
        rows = list(inward.mappings.filter(approved_at__isnull=True).select_related('card'))
        for m in rows:
            m.approve(request.user)
        messages.success(request, f'{inward.inward_no}: {len(rows)} mapping(s) approved.')
    return _back(request, 'erp:material_approval')


@staff_required
def inward_mapped_list(request):
    """Approved mappings (with undo)."""
    qs = InwardMapping.objects.filter(approved_at__isnull=False).select_related(
        'inward__customer', 'card', 'mapped_by', 'approved_by').order_by('-approved_at')
    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(Q(inward__inward_no__icontains=q) | Q(card__card_no__icontains=q)
                       | Q(inward__customer__name__icontains=q) | Q(inward__material__icontains=q))
    return render(request, 'erp/flow/inward_mapped_list.html', {
        'page': _page(request, qs), 'q': q, 'can_edit': request.erp_permission != UserProfile.VIEW})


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
    initial = _requirement_fill(card)
    formset = RequirementFormSet(request.POST or None, instance=card, prefix='req', initial=initial)
    formset.extra = max(len(initial), 1)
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
        'card': card, 'formset': formset, 'rows': rows, 'fetched_from': getattr(card, 'fetched_from', None),
        'summary': _summary_by_material(rows, lambda m: m.qty),
        'total': sum((m.qty for m in rows), ZERO),
        'can_edit': request.erp_permission != UserProfile.VIEW,
        'cards_open': JobCard.objects.filter(processing_type=JobCard.WITH_MATERIAL).exclude(stage=JobCard.DELIVERED)
                                     .select_related('customer').order_by('-number')[:200],
    })


def _requirement_fill(card):
    """New rows of the requirement entry, filled in: Copies = the job card's No. of copies. A card with no rows yet
    also gets the rows of the last job card of the same job (material, wastage %)."""
    copies = card.planned_qty or None
    if card.materials.exists():
        return [{'copies': copies}]
    last = (JobCard.objects.filter(job=card.job, materials__isnull=False).exclude(pk=card.pk)
            .order_by('-number').first())
    if not last:
        return [{'copies': copies}]
    card.fetched_from = last
    return [{'item': m.item_id, 'copies': copies,
             'waste_pct': f'{m.waste_pct.normalize():f}' if m.waste_pct is not None else None}
            for m in last.materials.all()]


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
    summary = [
        {'label': 'Waiting for issue', 'value': len(waiting), 'icon': 'box', 'tone': 'orange'},
        {'label': 'Short in stock', 'value': sum(1 for c in waiting if c.short), 'icon': 'alert', 'tone': 'red'},
    ]
    return render(request, 'erp/flow/issue_desk.html', {
        'waiting': waiting, 'summary': summary, 'can_edit': request.erp_permission != UserProfile.VIEW})


@staff_required
def material_issues(request):
    """Issue register: every Material issue made (MIS no.), with undo."""
    issues = MaterialIssue.objects.select_related('issued_by').prefetch_related(
        Prefetch('lines', queryset=MaterialIssueLine.objects.select_related('material__card', 'material__item')))
    q = request.GET.get('q', '').strip()
    if q:
        issues = issues.filter(Q(issue_no__icontains=q) | Q(lines__material__card__card_no__icontains=q)
                               | Q(lines__material__item__description__icontains=q)).distinct()
    summary = [
        {'label': 'Issues today', 'value': issues.filter(issued_at__date=timezone.localdate()).count(),
         'icon': 'trend', 'tone': 'green'},
        {'label': 'Issues this month', 'value': issues.filter(issued_at__date__gte=timezone.localdate().replace(day=1)).count(),
         'icon': 'list', 'tone': 'blue'},
    ]
    return render(request, 'erp/flow/material_issues.html', {
        'issues': _page(request, issues), 'q': q, 'summary': summary,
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
                    c.save(update_fields=['updated_at'])     # fully issued -> Designing (no approval)
            sent = [c.card_no for c in cards if c.stage == JobCard.DESIGNING]
            messages.success(request, f'{issue.issue_no}: {len(lines)} row(s) issued.'
                             + (f' {", ".join(sent)} sent to the Designer.' if sent else ''))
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
        return redirect('erp:material_issues')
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
    return redirect('erp:material_issues')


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
    qs = (billed.order_by('-billed_at') if show == 'billed' else to_bill.order_by('-number'))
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
