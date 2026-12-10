"""
Lead screens (Leads & Repeat Customer Kit):
Leads register, Source Board, Leads dashboard, lists (sources, what they ask for, team),
and "Make job order" for a won lead.
"""
import re

from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode

from ..calc import leads as calc
from ..forms.leads import LeadContactFormSet, LeadEmailFormSet, LeadForm
from ..models import BusinessSettings, Customer, Lead, LeadSource, TeamMember, UserProfile
from ..utils import format_inr
from .common import _confirm_delete, _page, staff_required


def _kpi_json(s):
    return {
        'new_this_month': str(s['new_this_month']),
        'open_now': str(s['open_now']),
        'calls_pending': str(s['calls_pending']),
        'won_this_month': '₹' + format_inr(s['won_this_month']),
        'win_rate': format_inr(s['win_rate']) + '%',
    }


def _filter(qs, f, today):
    if f['stage'] == 'open':
        qs = qs.filter(stage__in=Lead.OPEN)
    elif f['stage']:
        qs = qs.filter(stage=f['stage'])
    if f['source']:
        qs = qs.filter(source_id=f['source'])
    if f['handled_by']:
        qs = qs.filter(handled_by_id=f['handled_by'])
    if f['q']:
        qs = qs.filter(Q(name__icontains=f['q']) | Q(company__icontains=f['q']) | Q(phone__icontains=f['q'])
                       | Q(email__icontains=f['q']) | Q(city__name__icontains=f['q']) | Q(note__icontains=f['q']))
    # Follow-up is worked out from the stage and next date, so filter it the same way
    follow = f['follow']
    if follow == 'calls':  # "Calls pending" tile: pending + today
        qs = qs.filter(stage__in=Lead.OPEN, next_follow_up__lte=today)
    elif follow == 'pending':
        qs = qs.filter(stage__in=Lead.OPEN, next_follow_up__lt=today)
    elif follow == 'today':
        qs = qs.filter(stage__in=Lead.OPEN, next_follow_up=today)
    elif follow == 'planned':
        qs = qs.filter(stage__in=Lead.OPEN, next_follow_up__gt=today)
    elif follow == 'nodate':
        qs = qs.filter(stage__in=Lead.OPEN, next_follow_up__isnull=True)
    elif follow == 'closed':
        qs = qs.filter(stage__in=Lead.CLOSED)
    return qs


# --------------------------------------------------------------------------
# Leads: the one register you type in
# --------------------------------------------------------------------------
@staff_required
def lead_list(request):
    s = calc.summary()
    today = s['today']
    f = {k: request.GET.get(k, '').strip() for k in ('q', 'stage', 'source', 'handled_by', 'follow')}
    qs = _filter(Lead.objects.select_related('source', 'wants', 'handled_by', 'customer'), f, today)
    if f['follow'] in ('calls', 'pending', 'today'):
        qs = qs.order_by('next_follow_up', 'id')  # oldest promise first
    page = _page(request, qs)
    calc.annotate(page.object_list, today)
    return render(request, 'erp/leads/lead_list.html', {
        's': s, 'page': page, 'f': f,
        'stages': Lead.STAGE_CHOICES, 'follow_ups': calc.FOLLOW_UPS,
        'sources': LeadSource.objects.all(), 'team': TeamMember.objects.all(),
        'can_edit': request.erp_permission != UserProfile.VIEW,
        'querystring': urlencode({k: v for k, v in f.items() if v}),
        'has_lists': LeadSource.objects.exists(),
    })


@staff_required
def lead_create(request):
    settings = BusinessSettings.load()
    if request.method == 'POST':
        form = LeadForm(request.POST)
        data = _with_sets(request.POST)
        contacts = LeadContactFormSet(data, prefix='contacts')
        emails = LeadEmailFormSet(data, prefix='emails')
        if form.is_valid() and contacts.is_valid() and emails.is_valid():
            with transaction.atomic():
                lead = form.save()
                _save_sets(lead, contacts, emails)
            messages.success(request, f'Lead {lead.name} saved.')
            if 'add_another' in request.POST:
                return redirect('erp:lead_create')
            return redirect('erp:lead_list')
    else:
        initial = {'date': settings.today, 'stage': Lead.NEW}
        # "New enquiry" from a customer: repeat customer, copy name, city and phone
        customer = Customer.objects.filter(pk=request.GET.get('customer') or 0).first()
        if customer:
            initial.update({'name': customer.name, 'city': customer.city_id, 'phone': customer.phone})
            old = LeadSource.objects.filter(name__iexact='Old customer').first()
            if old:
                initial['source'] = old.pk
        form = LeadForm(initial=initial)
        contacts = LeadContactFormSet(prefix='contacts')
        emails = LeadEmailFormSet(prefix='emails')
    return render(request, 'erp/leads/lead_form.html', {
        'form': form, 'contacts': contacts, 'emails': emails, 'title': 'New lead',
        'can_add': request.erp_permission != UserProfile.VIEW,
        'customer_names': Customer.objects.values_list('name', flat=True),
    })


def _with_sets(post):
    """A lead posted without the contact / e-mail boxes (old page, script) still saves: no rows."""
    if 'contacts-TOTAL_FORMS' in post and 'emails-TOTAL_FORMS' in post:
        return post
    data = post.copy()
    for prefix in ('contacts', 'emails'):
        data.setdefault(f'{prefix}-TOTAL_FORMS', '0')
        data.setdefault(f'{prefix}-INITIAL_FORMS', '0')
    return data


def _save_sets(lead, contacts, emails):
    """Save secondary contacts / e-mails; rows left fully empty are skipped."""
    for formset in (contacts, emails):
        formset.instance = lead
        formset.save()



@staff_required
def lead_edit(request, pk):
    lead = get_object_or_404(Lead, pk=pk)
    form = LeadForm(request.POST or None, instance=lead)
    data = _with_sets(request.POST) if request.method == 'POST' else None
    contacts = LeadContactFormSet(data, instance=lead, prefix='contacts')
    emails = LeadEmailFormSet(data, instance=lead, prefix='emails')
    if request.method == 'POST' and form.is_valid() and contacts.is_valid() and emails.is_valid():
        with transaction.atomic():
            form.save()
            _save_sets(lead, contacts, emails)
        messages.success(request, f'Lead {lead.name} updated.')
        return redirect('erp:lead_list')
    # Repeat customer: earlier enquiries with the same name ("Apna Bazaar", "Apna Bazaar (2)" ...)
    base = re.sub(r'\s*\(\d+\)$', '', lead.name).strip()
    history = Lead.objects.filter(Q(name__iexact=base) | Q(name__istartswith=base + ' (')).exclude(pk=lead.pk)
    customer = lead.customer or Customer.objects.filter(name__iexact=base).first()
    return render(request, 'erp/leads/lead_form.html', {
        'form': form, 'contacts': contacts, 'emails': emails, 'title': f'Edit lead · {lead.name}', 'lead': lead,
        'can_add': request.erp_permission != UserProfile.VIEW,
        'customer_names': Customer.objects.values_list('name', flat=True),
        'history': history.select_related('wants')[:10],
        'customer': customer, 'customer_jobs': customer.jobs.count() if customer else 0,
    })


@staff_required
def lead_delete(request, pk):
    lead = get_object_or_404(Lead, pk=pk)
    return _confirm_delete(request, lead, f'Lead {lead.name} ({lead.date:%d-%b-%Y})',
                           reverse('erp:lead_edit', args=[pk]), reverse('erp:lead_list'))


@staff_required
def lead_stage(request, pk):
    """Change only the stage, straight from the Leads list (POST). Won / Lost clears the next date."""
    if request.method != 'POST':
        return redirect('erp:lead_list')
    lead = get_object_or_404(Lead, pk=pk)
    wants_json = request.headers.get('Accept') == 'application/json'
    new_stage = request.POST.get('status', '')
    if new_stage not in dict(Lead.STAGE_CHOICES):
        if wants_json:
            return JsonResponse({'ok': False, 'error': 'Unknown stage.'}, status=400)
        messages.error(request, 'Unknown stage.')
        return redirect('erp:lead_list')
    lead.stage = new_stage
    if new_stage in Lead.CLOSED:
        lead.next_follow_up = None
    with transaction.atomic():
        lead.save(update_fields=['stage', 'next_follow_up', 'updated_at'])
        customer, created = lead.make_customer() if new_stage == Lead.WON else (None, False)
    note = ''
    if customer:
        note = f'{customer.name} {"added to" if created else "is in"} your customer list.'
    if wants_json:
        s = calc.summary()
        calc.annotate([lead], s['today'])
        return JsonResponse({
            'ok': True, 'status': lead.stage, 'label': lead.get_stage_display(), 'kpis': _kpi_json(s),
            'cells': {
                'follow': {'text': lead.follow_up, 'cls': f'badge fu-{lead.follow_css}'},
                'days': {'text': str(lead.days_open)},
                'next': {'text': lead.next_follow_up.strftime('%d-%b-%Y') if lead.next_follow_up else '-'},
                'customer': {'text': '· customer' if lead.customer_id else ''},
            },
            'message': note,
        })
    messages.success(request, f'Lead {lead.name} is now {lead.get_stage_display()}. {note}'.strip())
    next_url = request.POST.get('next', '')
    return redirect(next_url if next_url.startswith('/') and not next_url.startswith('//') else 'erp:lead_list')


@staff_required
def lead_detail(request, pk):
    """One enquiry, laid out to read: stage, value, follow-up, every detail, extra contacts, past enquiries."""
    from ..models import JobOrder
    lead = get_object_or_404(Lead.objects.select_related(
        'city', 'source', 'wants', 'handled_by', 'position', 'business_category', 'industry', 'country', 'state',
        'district', 'region', 'customer'), pk=pk)
    today = BusinessSettings.load().today
    follow = calc.follow_up(lead, today)
    days_to_call = (lead.next_follow_up - today).days if lead.next_follow_up else None
    order = [Lead.NEW, Lead.CONTACTED, Lead.NEGOTIATION]
    last = 'Lost' if lead.stage == Lead.LOST else 'Won'
    labels = dict(Lead.STAGE_CHOICES)
    reached = order.index(lead.stage) if lead.stage in order else len(order)
    steps = [{'label': labels[s], 'on': i <= reached, 'now': i == reached} for i, s in enumerate(order)]
    steps.append({'label': last, 'on': reached == len(order), 'now': reached == len(order)})

    def row(label, value, icon):
        return (label, value, icon)
    details = [
        ('Person and company', [row('Name', lead.name, 'user'), row('Company', lead.company, 'customers'),
                                row('Position', lead.position, 'card'), row('Business category', lead.business_category, 'box'),
                                row('Industry sector', lead.industry, 'gear'), row('GSTIN', lead.gstin, 'file')]),
        ('Contact', [row('Phone', lead.phone, 'phone'), row('Email', lead.email, 'mail')]),
        ('Address', [row('Address', lead.address, 'pin'), row('City', lead.city, 'pin'), row('District', lead.district, 'pin'),
                     row('State', lead.state, 'pin'), row('Country', lead.country, 'pin'), row('Region', lead.region, 'pin'),
                     row('Zip code', lead.zip_code, 'pin')]),
    ]
    related = Lead.objects.exclude(pk=lead.pk).select_related('wants')
    cond = Q(customer=lead.customer_id) if lead.customer_id else Q(pk__in=[])
    if lead.phone:
        cond |= Q(phone=lead.phone)
    if lead.company or lead.name:
        cond |= Q(company__iexact=lead.customer_name) | Q(name__iexact=lead.customer_name)
    # Win chances: how leads like this one have ended (closed leads only)
    from django.db.models import Avg
    from django.utils import timezone

    def rate(qs):
        won = qs.filter(stage=Lead.WON).count()
        lost = qs.filter(stage=Lead.LOST).count()
        return {'pct': round(float(calc.win_rate(won, lost))), 'won': won, 'closed': won + lost}
    others = Lead.objects.exclude(pk=lead.pk)
    by_source = rate(others.filter(source=lead.source_id))
    by_handler = rate(others.filter(handled_by=lead.handled_by_id)) if lead.handled_by_id else None
    overall = rate(others)
    avg_won = others.filter(stage=Lead.WON).aggregate(v=Avg('expected_value'))['v']
    vs_avg = round(float(lead.expected_value / avg_won * 100)) if avg_won and lead.expected_value else None
    won_days = [(x.updated_at.date() - x.date).days for x in others.filter(stage=Lead.WON).only('date', 'updated_at')]
    avg_days_to_win = round(sum(won_days) / len(won_days)) if won_days else None

    # Timeline of this enquiry
    when = lambda dt: timezone.localtime(dt).date() if dt else None  # noqa: E731
    timeline = [{'date': lead.date, 'kind': 'job', 'icon': 'phone', 'title': 'Enquiry received',
                 'text': f'{lead.source}{" · wants " + str(lead.wants) if lead.wants else ""}'}]
    if lead.handled_by:
        timeline.append({'date': lead.date, 'kind': 'job', 'icon': 'user', 'title': f'Given to {lead.handled_by}',
                         'text': 'handles this enquiry'})
    if when(lead.updated_at) and when(lead.updated_at) > lead.date:
        timeline.append({'date': when(lead.updated_at), 'kind': 'pay' if lead.stage == Lead.WON else
                         ('card' if lead.stage == Lead.LOST else 'job'), 'icon': 'trend',
                         'title': f'Now {lead.get_stage_display()}', 'text': 'last change to this enquiry'})
    if lead.customer and lead.customer.created_at:
        timeline.append({'date': when(lead.customer.created_at), 'kind': 'pay', 'icon': 'customers',
                         'title': f'Became customer {lead.customer.code}', 'text': lead.customer.name,
                         'url': reverse('erp:customer_detail', args=[lead.customer_id])})
    if lead.customer_id:
        from ..models import JobOrder as _J
        for j in _J.objects.filter(customer=lead.customer_id, date__gte=lead.date).order_by('date')[:4]:
            timeline.append({'date': j.date, 'kind': 'pay', 'icon': 'orders', 'title': f'Quotation {j.job_no}',
                             'text': j.job, 'url': reverse('erp:job_detail', args=[j.pk])})
    if lead.is_open and lead.next_follow_up:
        timeline.append({'date': lead.next_follow_up, 'kind': 'card', 'icon': 'clock', 'title': 'Next call',
                         'text': follow, 'future': lead.next_follow_up > today})
    timeline.sort(key=lambda e: e['date'])

    from ..phones import phones_visible
    digits = re.sub(r'\D', '', lead.phone or '') if phones_visible() else ''
    whatsapp = ('91' + digits if len(digits) == 10 else digits) if digits else ''
    return render(request, 'erp/leads/lead_detail.html', {
        'insight': {'source': by_source, 'handler': by_handler, 'overall': overall, 'avg_won': avg_won,
                    'vs_avg': vs_avg, 'days_to_win': avg_days_to_win},
        'timeline': timeline, 'whatsapp': whatsapp,
        'lead': lead, 'initials': ''.join(w[0] for w in lead.customer_name.split()[:2]).upper() or '?',
        'follow': follow, 'follow_code': calc.FU_CSS.get(follow, ''), 'days_to_call': days_to_call,
        'days_open': calc.days_open(lead, today), 'age': (today - lead.date).days,
        'steps': steps, 'step_pct': round(reached * 100 / len(order)), 'details': details,
        'contacts': [c for c in lead.contacts.all() if c.name or c.phone],
        'emails': [e for e in lead.emails.all() if e.name or e.email],
        'related': related.filter(cond).order_by('-date')[:8],
        'jobs': (JobOrder.objects.filter(customer=lead.customer_id).order_by('-number')[:5] if lead.customer_id else []),
        'can_edit': request.erp_permission != UserProfile.VIEW,
    })


@staff_required
def lead_to_job(request, pk):
    """Won lead -> customer (found by name, or added) -> new job order form, pre-filled (POST)."""
    lead = get_object_or_404(Lead.objects.select_related('wants'), pk=pk)
    if request.method != 'POST':
        return redirect('erp:lead_edit', pk=pk)
    customer, created = lead.make_customer()
    if created:
        messages.success(request, f'Customer {customer.name} added.')
    params = {'customer': customer.pk}
    if lead.wants:
        params['job'] = lead.wants.name
    return redirect(reverse('erp:job_create') + '?' + urlencode(params))


# --------------------------------------------------------------------------
# Source Board and Leads dashboard
# --------------------------------------------------------------------------
@staff_required
def source_board(request):
    s = calc.summary()
    return render(request, 'erp/leads/source_board.html', {
        's': s, 'b': calc.source_board(s['leads'], s['today']),
    })


@staff_required
def leads_dashboard(request):
    settings = BusinessSettings.load()
    s = calc.summary(settings)
    leads = s['leads']
    months, month_totals, peak = calc.last_six_months(leads, s['today'])
    stages, stage_totals = calc.by_stage(leads)
    fy_start, fy_rows, fy_totals, fy_peak = calc.financial_year(leads, s['today'], settings.fy_start_month)
    board = calc.source_board(leads, s['today'])['rows']
    return render(request, 'erp/leads/dashboard.html', {
        's': s, 'months': months, 'month_totals': month_totals,
        'axis': [round(peak * f, 1) for f in (1, 0.75, 0.5, 0.25)],
        'stages': stages, 'stage_totals': stage_totals,
        'fy_start': fy_start, 'fy_end': fy_rows[-1]['month'], 'fy_rows': fy_rows, 'fy_totals': fy_totals,
        'fy_axis': [round(fy_peak * f, 1) for f in (1, 0.75, 0.5, 0.25)],
        'best_source': max((r for r in board if r['won']), key=lambda r: r['won_value'], default=None),
        'worst_source': min((r for r in board if r['won'] + r['lost'] >= 3), key=lambda r: r['win_rate'], default=None),
    })
