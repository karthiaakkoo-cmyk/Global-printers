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
from ..forms.jobs import CustomerForm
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
    return render(request, 'erp/master/customer_list.html', {
        'page': page, 'q': q, 'show': show, 'ctype': ctype, 'types': Customer.TYPES,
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
    events = [{'date': j.date, 'kind': 'job', 'title': f'Job order {j.job_no}', 'text': j.job,
               'amount': j.total, 'badge': j.get_status_display(), 'code': j.status,
               'url': reverse('erp:job_detail', args=[j.pk])} for j in jobs]
    events += [{'date': p.date, 'kind': 'pay', 'title': f'Payment received · {p.mode}',
                'text': f'{p.job.job_no}{" · " + p.note if p.note else ""}', 'amount': p.amount,
                'url': reverse('erp:job_detail', args=[p.job_id])} for p in payments]
    events += [{'date': k.date, 'kind': 'card', 'title': f'Job card {k.card_no}', 'text': f'{k.job} · {k.machine}',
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
        'counts': {'jobs': len(jobs), 'payments': len(payments), 'cards': len(cards), 'leads': len(leads)},
        'can_edit': request.erp_permission != UserProfile.VIEW,
    })


@staff_required
def customer_active(request, pk):
    """Active / Inactive from the Customers list (not on the form)."""
    from .lists import set_active
    customer = get_object_or_404(Customer, pk=pk)
    return set_active(request, customer, reverse('erp:customer_list'), f'Customer {customer.name}')


@staff_required
def customer_create(request):
    form = CustomerForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        customer = form.save()
        messages.success(request, f'Customer {customer.name} ({customer.code}) added.')
        if request.POST.get('add_another'):
            return redirect('erp:customer_create')
        return redirect('erp:customer_list')
    return render(request, 'erp/master/customer_form.html', {
        'form': form, 'title': 'New customer', 'can_add': request.erp_permission != UserProfile.VIEW})


@staff_required
def customer_edit(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    form = CustomerForm(request.POST or None, instance=customer)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'Customer {customer.name} updated.')
        return redirect('erp:customer_list')
    jobs = reports.jobs_with_received().filter(customer=customer).order_by('-number')
    return render(request, 'erp/master/customer_form.html', {
        'form': form, 'title': customer.name, 'customer': customer, 'jobs': jobs,
        'lead': customer.leads.order_by('date', 'id').first(),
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
    return render(request, 'erp/master/user_list.html', {
        'page': page, 'rows': rows, 'q': q, 'permission': permission,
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
