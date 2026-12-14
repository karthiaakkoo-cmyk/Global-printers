"""Master Data: customers, business settings, app users."""
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.models import User
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode

from ..calc import reports
from ..forms.jobs import CustomerForm, CustomerRateFormSet
from ..forms.settings import SettingsForm
from ..forms.users import UserForm
from ..models import BusinessSettings, Customer, UserProfile, erp_permission
from .common import _confirm_delete, _page, staff_required


# --------------------------------------------------------------------------
# Customers
# --------------------------------------------------------------------------
@staff_required
def customer_list(request):
    q = request.GET.get('q', '').strip()
    show = request.GET.get('show', '')
    ctype = request.GET.get('type', '')
    qs = Customer.objects.all()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(code__icontains=q) | Q(city__name__icontains=q) | Q(phone__icontains=q)
                       | Q(alt_phone__icontains=q) | Q(contact_person__icontains=q) | Q(gstin__icontains=q))
    if ctype in dict(Customer.TYPES):
        qs = qs.filter(customer_type=ctype)
    if show in ('active', 'hidden'):
        qs = qs.filter(is_active=(show == 'active'))
    dues_by_customer = {r['customer'].id: r for r in reports.customer_dues()['rows']}
    page = _page(request, qs)
    for c in page:
        c.dues = dues_by_customer.get(c.id)
    params = {k: v for k, v in {'q': q, 'show': show, 'type': ctype}.items() if v}
    from ..utils import format_inr
    today = timezone.localdate()
    owing = [r for r in dues_by_customer.values() if r['balance'] > 0]
    cards = [
        {'label': 'Total customers', 'value': Customer.objects.count(), 'note': 'all records', 'tone': 'blue',
         'icon': 'customers', 'href': request.path},
        {'label': 'Active', 'value': Customer.objects.filter(is_active=True).count(), 'note': 'in use',
         'tone': 'green', 'icon': 'trend', 'href': f'{request.path}?show=active'},
        {'label': 'Balance to collect', 'value': '₹' + format_inr(sum(r['balance'] for r in owing)),
         'note': f'from {len(owing)} customer{"s" if len(owing) != 1 else ""}', 'tone': 'orange', 'icon': 'rupee'},
        {'label': 'New this month', 'value': Customer.objects.filter(
            created_at__year=today.year, created_at__month=today.month).count(), 'note': today.strftime('%B %Y'),
         'tone': 'purple', 'icon': 'plus'},
    ]
    return render(request, 'erp/master/customer_list.html', {
        'cards': cards, 'page': page, 'q': q, 'show': show, 'ctype': ctype, 'types': Customer.TYPES,
        'querystring': urlencode(params), 'can_edit': request.erp_permission != UserProfile.VIEW})


@staff_required
def customer_detail(request, pk):
    """Customer profile: about card, payment ring, and tabs (overview with 12-month trend and activity,
    job orders, payments, job cards, enquiries)."""
    from decimal import Decimal
    from ..models import JobCard, JobOrder, Lead, Payment, ZERO
    from ..utils import last_months, month_range

    customer = get_object_or_404(Customer.objects.select_related('city', 'district', 'state', 'country', 'region',
                                                                 'business_category', 'industry', 'source'), pk=pk)
    today = BusinessSettings.load().today
    jobs = list(reports.jobs_with_received().filter(customer=customer).order_by('-number'))
    billed = [j for j in jobs if j.is_billed]
    total = sum((j.total for j in billed), ZERO)
    received = sum((j.received for j in billed), ZERO)
    balance = total - received
    payments = list(Payment.objects.filter(job__customer=customer).select_related('job'))
    cards = list(JobCard.objects.filter(customer=customer).select_related('machine', 'operator').order_by('-number'))
    leads = list(Lead.objects.filter(customer=customer).select_related('wants', 'source').order_by('-date'))

    # 12-month trend as an SVG line / area (viewBox 0 0 W H)
    W, H, PAD = 600, 180, 12
    months = []
    for first in last_months(today, 12):
        start, end = month_range(first)
        mine = [j for j in billed if start <= j.date < end]
        months.append({'month': first, 'value': sum((j.total for j in mine), ZERO), 'jobs': len(mine)})
    peak = max([m['value'] for m in months] + [Decimal('1')])
    step = (W - 2 * PAD) / (len(months) - 1)
    for i, m in enumerate(months):
        m['x'] = round(PAD + i * step, 1)
        m['y'] = round(H - PAD - float(m['value'] / peak) * (H - 2 * PAD), 1)
        m['left'], m['top'] = round(m['x'] / W * 100, 2), round(m['y'] / H * 100, 2)
    line = 'M' + ' L'.join(f"{m['x']},{m['y']}" for m in months)
    area = f"{line} L{months[-1]['x']},{H - PAD} L{months[0]['x']},{H - PAD} Z"

    # Activity: jobs, payments and job cards, newest first
    events = [{'date': j.date, 'kind': 'job', 'title': f'Quotation {j.job_no}', 'text': j.job,
               'amount': j.total, 'badge': j.get_status_display(), 'code': j.status,
               'url': reverse('erp:job_detail', args=[j.pk])} for j in jobs]
    events += [{'date': p.date, 'kind': 'pay', 'title': f'Payment received · {p.mode}',
                'text': f'{p.job.job_no}{" · " + p.note if p.note else ""}', 'amount': p.amount,
                'url': reverse('erp:job_detail', args=[p.job_id])} for p in payments]
    events += [{'date': k.date, 'kind': 'card', 'title': f'Job card {k.card_no}', 'text': f'{k.job} · {k.machine}' if k.machine_id else k.job,
                'badge': k.get_status_display(), 'code': k.status,
                'url': reverse('erp:jobcard_detail', args=[k.pk])} for k in cards]
    events.sort(key=lambda e: e['date'], reverse=True)

    paid_pct = float(received / total * 100) if total else 0
    # Every detail from the customer form, in the form's sections (blank shows as "-")
    def money(v):
        from ..utils import format_inr
        return f'₹{format_inr(v)}' if v else ''
    c = customer
    details = [
        ('Basic information', 'info', [('Customer name', c.name), ('Customer code', c.code),
                                       ('Customer type', c.get_customer_type_display()),
                                       ('Business category', c.business_category), ('Industry sector', c.industry),
                                       ('Came from (source)', c.source),
                                       ('Status', 'Active' if c.is_active else 'Inactive')]),
        ('Contact details', 'phone', [('Contact person', c.contact_person), ('Phone', c.phone),
                                      ('Other phone', c.alt_phone), ('Email', c.email)]),
        ('Address', 'pin', [('Address', c.address), ('City', c.city), ('District', c.district), ('State', c.state),
                            ('Country', c.country), ('Region', c.region), ('PIN code', c.pincode)]),
        ('Tax and credit', 'wallet', [('GSTIN', c.gstin), ('PAN', c.pan),
                                      ('Credit days', f'{c.credit_days} days' if c.credit_days else 'Cash (0 days)'),
                                      ('Credit limit', money(c.credit_limit) or 'No limit')]),
        ('Other details', 'list', [('Notes', c.note),
                                   ('Added on', timezone.localtime(c.created_at).strftime('%d %b %Y') if c.created_at else '')]),
    ]
    skip = {'Customer name', 'Customer code', 'Status', 'Added on', 'Customer type', 'Credit days', 'Credit limit'}
    ICONS = {'Customer name': 'customers', 'Customer code': 'list', 'Customer type': 'info', 'Business category': 'box',
             'Industry sector': 'gear', 'Came from (source)': 'trend', 'Status': 'info', 'Contact person': 'user',
             'Phone': 'phone', 'Other phone': 'phone', 'Email': 'mail', 'Address': 'pin', 'City': 'pin',
             'District': 'pin', 'State': 'pin', 'Country': 'pin', 'Region': 'pin', 'PIN code': 'pin', 'GSTIN': 'file',
             'PAN': 'card', 'Credit days': 'clock', 'Credit limit': 'wallet', 'Notes': 'list', 'Added on': 'clock'}
    details = [(title, icon, [(label, value, ICONS.get(label, 'info')) for label, value in rows])
               for title, icon, rows in details]
    asked = [v for _, _, rows in details for label, v, _ in rows if label not in skip]
    fields, filled = len(asked), sum(1 for v in asked if v)
    limit = customer.credit_limit or ZERO
    name = customer.name
    rates = list(customer.rates.select_related('product_type'))     # Rate master (set on the customer form)
    return render(request, 'erp/master/customer_detail.html', {
        'c': customer, 'initials': ''.join(w[0] for w in name.split()[:2]).upper() or '?',
        'kpi': {'total': total, 'received': received, 'balance': balance, 'jobs': len(billed),
                'open': sum(1 for j in jobs if j.status in JobOrder.OPEN),
                'avg': total / len(billed) if billed else ZERO, 'paid_pct': paid_pct},
        'ring': {'dash': round(paid_pct * 3.0159, 1), 'gap': round(301.59 - paid_pct * 3.0159, 1)},  # r=48
        'first_job': min((j.date for j in jobs), default=None), 'last_job': max((j.date for j in jobs), default=None),
        'credit_pct': min(float(balance / limit * 100), 100) if limit > 0 and balance > 0 else 0,
        'over_limit': limit > 0 and balance > limit,
        'chart': {'w': W, 'h': H, 'base': H - PAD, 'line': line, 'area': area, 'months': months,
                  'peak': peak, 'total': sum((m['value'] for m in months), ZERO)},
        'details': details,
        'filled': filled, 'fields': fields, 'filled_pct': round(filled / fields * 100) if fields else 0,
        'complete_dash': round((filled / fields if fields else 0) * 113.1, 1),
        'events': events[:12], 'jobs': jobs[:50], 'payments': payments[:50], 'cards': cards[:30], 'leads': leads[:30],
        'counts': {'jobs': len(jobs), 'payments': len(payments), 'cards': len(cards), 'leads': len(leads),
                   'rates': len(rates)},
        'rates': rates, 'rate_history': customer.rate_history.select_related('product_type', 'changed_by')[:20],
        'can_edit': request.erp_permission != UserProfile.VIEW,
    })


@staff_required
def customer_active(request, pk):
    """Active / Inactive from the Customers list (not on the form)."""
    from .lists import set_active
    customer = get_object_or_404(Customer, pk=pk)
    return set_active(request, customer, reverse('erp:customer_list'), f'Customer {customer.name}')


def _rate_rows(request, customer=None):
    """Rate master rows of the customer form (None when a POST does not carry them)."""
    if request.method != 'POST':
        return CustomerRateFormSet(instance=customer, prefix='rate')
    if 'rate-TOTAL_FORMS' not in request.POST:
        return None
    return CustomerRateFormSet(request.POST, instance=customer, prefix='rate')


def _rate_snapshot(customer):
    return {r.product_type_id: (r.rate, r.product_type.name) for r in customer.rates.select_related('product_type')}


def _log_rate_changes(customer, before, user):
    """Write a History line for every rate added, changed or removed in this save."""
    from ..models import CustomerRateHistory
    after = _rate_snapshot(customer)
    for pt in list(before) + [k for k in after if k not in before]:
        old, new = before.get(pt, (None, ''))[0], after.get(pt, (None, ''))[0]
        if old != new:
            CustomerRateHistory.objects.create(
                customer=customer, product_type_id=pt, product_name=(after.get(pt) or before.get(pt))[1],
                old_rate=old, new_rate=new, changed_by=user if user.is_authenticated else None)


@staff_required
def customer_create(request):
    form = CustomerForm(request.POST or None)
    rates = _rate_rows(request)
    if request.method == 'POST' and form.is_valid() and (rates is None or rates.is_valid()):
        customer = form.save()
        if rates is not None:
            rates.instance = customer
            rates.save()
            _log_rate_changes(customer, {}, request.user)
        messages.success(request, f'Customer {customer.name} ({customer.code}) added.')
        if request.POST.get('add_another'):
            return redirect('erp:customer_create')
        return redirect('erp:customer_list')
    return render(request, 'erp/master/customer_form.html', {
        'form': form, 'rates': rates, 'title': 'New customer', 'can_add': request.erp_permission != UserProfile.VIEW})


@staff_required
def customer_edit(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    form = CustomerForm(request.POST or None, instance=customer)
    rates = _rate_rows(request, customer)
    if request.method == 'POST' and form.is_valid() and (rates is None or rates.is_valid()):
        before = _rate_snapshot(customer)
        form.save()
        if rates is not None:
            rates.save()
            _log_rate_changes(customer, before, request.user)
        messages.success(request, f'Customer {customer.name} updated.')
        return redirect('erp:customer_list')
    jobs = reports.jobs_with_received().filter(customer=customer).order_by('-number')
    return render(request, 'erp/master/customer_form.html', {
        'form': form, 'rates': rates, 'title': customer.name, 'customer': customer, 'jobs': jobs,
        'lead': customer.leads.order_by('date', 'id').first(),
        'rate_history': customer.rate_history.select_related('changed_by')[:100],
        'can_add': request.erp_permission != UserProfile.VIEW,
    })


@staff_required
def customer_delete(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    return _confirm_delete(request, customer, f'Customer {customer.name}',
                           reverse('erp:customer_edit', args=[pk]), reverse('erp:customer_list'))

# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
@staff_required(full_access=True)
def settings_view(request):
    settings = BusinessSettings.load()
    form = SettingsForm(request.POST or None, request.FILES or None, instance=settings, prefix='s')
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Settings saved.')
        return redirect('erp:settings')
    return render(request, 'erp/master/settings.html', {'form': form})

# --------------------------------------------------------------------------
# Users (Full access only)
# --------------------------------------------------------------------------
@staff_required(full_access=True)
def user_list(request):
    q = request.GET.get('q', '').strip()
    permission = request.GET.get('permission', '')
    qs = User.objects.select_related('erp_profile').order_by('-is_active', 'first_name', 'username')
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(email__icontains=q)
                       | Q(erp_profile__emp_no__icontains=q) | Q(erp_profile__mobile__icontains=q)
                       | Q(erp_profile__department__name__icontains=q))
    staff = Q(is_active=True, is_superuser=False, is_staff=True)
    perm_filters = {
        UserProfile.FULL: Q(is_active=True) & (Q(is_superuser=True) | (staff & Q(erp_profile__permission='full'))),
        UserProfile.STAFF: staff & (Q(erp_profile__permission='staff') | Q(erp_profile__isnull=True)),
        UserProfile.VIEW: staff & Q(erp_profile__permission='view'),
        'none': Q(is_active=False) | Q(is_superuser=False, is_staff=False),
    }
    if permission in perm_filters:
        qs = qs.filter(perm_filters[permission])
    page = _page(request, qs)
    labels = dict(UserProfile.PERMISSION_CHOICES)
    rows = []
    for u in page:
        perm = erp_permission(u) if u.is_active else None
        rows.append({'user': u, 'profile': getattr(u, 'erp_profile', None), 'perm': perm,
                     'perm_label': labels.get(perm, '').split(' (')[0]})
    everyone = User.objects.all()
    cards = [
        {'label': 'Total users', 'value': everyone.count(), 'note': 'all logins', 'tone': 'blue', 'icon': 'user',
         'href': request.path},
        {'label': 'Full access', 'value': everyone.filter(perm_filters[UserProfile.FULL]).distinct().count(),
         'note': 'owner / admin', 'tone': 'purple', 'icon': 'gear', 'href': f'{request.path}?permission={UserProfile.FULL}'},
        {'label': 'Staff', 'value': everyone.filter(perm_filters[UserProfile.STAFF] | perm_filters[UserProfile.VIEW]).distinct().count(),
         'note': 'staff and view only', 'tone': 'green', 'icon': 'customers'},
        {'label': 'No login', 'value': everyone.filter(perm_filters['none']).distinct().count(),
         'note': 'blocked / inactive', 'tone': 'red', 'icon': 'alert', 'href': f'{request.path}?permission=none'},
    ]
    return render(request, 'erp/master/user_list.html', {
        'cards': cards, 'page': page, 'rows': rows, 'q': q, 'permission': permission,
        'permissions': UserProfile.PERMISSION_CHOICES,
        'querystring': urlencode({k: v for k, v in {'q': q, 'permission': permission}.items() if v}),
    })


@staff_required(full_access=True)
def user_create(request):
    form = UserForm(request.POST or None, current_user=request.user)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        messages.success(request, f'User {user.username} created. They can log in now.')
        return redirect('erp:user_list')
    return render(request, 'erp/master/user_form.html', {'form': form, 'title': 'Create User', 'can_add': True})


@staff_required(full_access=True)
def user_edit(request, pk):
    target = get_object_or_404(User, pk=pk)
    form = UserForm(request.POST or None, instance=target, current_user=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        if target == request.user and form.cleaned_data.get('password'):
            update_session_auth_hash(request, target)  # stay logged in after changing own password
        messages.success(request, f'User {target.username} updated.')
        return redirect('erp:user_list')
    return render(request, 'erp/master/user_form.html', {'form': form, 'title': 'Edit User', 'target': target,
                                                         'can_add': True})
