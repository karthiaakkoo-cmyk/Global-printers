"""Outsource work: what went outside (plate, lamination, binding ...), to whom, and when it came back."""
from django.contrib import messages
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from ..forms.outsource import VENDOR_TYPES, OutsourceWorkForm, job_details
from ..models import BusinessSettings, JobOrder, OutsourceWork, OutsourceWorkType, Supplier, UserProfile, ZERO
from ..utils import format_inr
from .common import _confirm_delete, _page, staff_required

SHOW_LATE = 'late'


def _summary(today):
    works = list(OutsourceWork.objects.exclude(status=OutsourceWork.CANCELLED))
    month = [w for w in works if (w.date.year, w.date.month) == (today.year, today.month)]
    return {
        'outside_now': sum(1 for w in works if w.status == OutsourceWork.SENT),
        'late': sum(1 for w in works if w.is_late(today)),
        'to_bill': sum(1 for w in works if w.status == OutsourceWork.RECEIVED),
        'this_month': sum((w.amount for w in month), ZERO),
    }


def _kpis(s):
    return {'outside_now': str(s['outside_now']), 'late': str(s['late']), 'to_bill': str(s['to_bill']),
            'this_month': '₹' + format_inr(s['this_month'])}


@staff_required
def outsource_list(request):
    today = BusinessSettings.load().today
    qs = OutsourceWork.objects.select_related('job_order__customer', 'work_type', 'vendor')
    f = {k: request.GET.get(k, '').strip() for k in ('q', 'status', 'vendor', 'work', 'job')}
    if f['status'] == SHOW_LATE:
        qs = qs.filter(status=OutsourceWork.SENT, expected_date__lt=today)
    elif f['status'] in dict(OutsourceWork.STATUSES):
        qs = qs.filter(status=f['status'])
    for key, field in (('vendor', 'vendor_id'), ('work', 'work_type_id'), ('job', 'job_order_id')):
        if f[key].isdigit():
            qs = qs.filter(**{field: f[key]})
    if f['q']:
        q = f['q']
        qs = qs.filter(Q(out_no__icontains=q) | Q(vendor__name__icontains=q) | Q(work_type__name__icontains=q)
                       | Q(job_order__job_no__icontains=q) | Q(job_order__customer__name__icontains=q)
                       | Q(details__icontains=q) | Q(bill_no__icontains=q))
    page = _page(request, qs)
    for w in page:
        w.late = w.is_late(today)
        w.days = w.days_out(today)
    return render(request, 'erp/outsource/outsource_list.html', {
        's': _summary(today), 'page': page, 'f': f, 'statuses': OutsourceWork.STATUSES, 'show_late': SHOW_LATE,
        'vendors': Supplier.objects.filter(Q(vendor_type__in=VENDOR_TYPES) | Q(outsource_works__isnull=False)).distinct(),
        'works': OutsourceWorkType.objects.all(),
        'can_edit': request.erp_permission != UserProfile.VIEW,
    })


@staff_required
def outsource_create(request):
    today = BusinessSettings.load().today
    if request.method == 'POST':
        form = OutsourceWorkForm(request.POST, request.FILES)
        if form.is_valid():
            work = form.save()
            messages.success(request, f'{work.out_no} saved: {work.work_type} sent to {work.vendor}.')
            if request.POST.get('add_another'):
                url = reverse('erp:outsource_create')
                return redirect(f'{url}?job={work.job_order_id}' if work.job_order_id else url)
            return redirect('erp:outsource_list')
    else:
        initial = {'date': today}
        job = JobOrder.objects.filter(pk=request.GET.get('job')).first() if request.GET.get('job', '').isdigit() else None
        if job:   # "Send out work" from a job order
            initial.update({'job_order': job.pk, **job_details(job)})
        form = OutsourceWorkForm(initial=initial)
    return render(request, 'erp/outsource/outsource_form.html', {'form': form, 'title': 'Send out work'})


@staff_required
def outsource_edit(request, pk):
    work = get_object_or_404(OutsourceWork, pk=pk)
    form = OutsourceWorkForm(request.POST or None, request.FILES or None, instance=work)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'{work.out_no} updated.')
        return redirect('erp:outsource_list')
    return render(request, 'erp/outsource/outsource_form.html', {'form': form, 'title': f'Edit {work.out_no}',
                                                                 'work': work})


@staff_required
def outsource_delete(request, pk):
    work = get_object_or_404(OutsourceWork, pk=pk)
    return _confirm_delete(request, work, work.out_no, reverse('erp:outsource_edit', args=[pk]),
                           reverse('erp:outsource_list'))


@staff_required
def outsource_status(request, pk):
    """Change only the status, straight from the list (POST). Received fills the received date."""
    if request.method != 'POST':
        return redirect('erp:outsource_list')
    wants_json = request.headers.get('Accept') == 'application/json'
    work = get_object_or_404(OutsourceWork, pk=pk)
    new = request.POST.get('status', '')
    if new not in dict(OutsourceWork.STATUSES):
        if wants_json:
            return JsonResponse({'ok': False, 'error': 'Unknown status.'}, status=400)
        messages.error(request, 'Unknown status.')
        return redirect('erp:outsource_list')
    today = BusinessSettings.load().today
    work.set_status(new, today)
    work.save(update_fields=['status', 'received_date', 'updated_at'])
    if wants_json:
        late = work.is_late(today)
        return JsonResponse({
            'ok': True, 'status': work.status, 'label': work.get_status_display(),
            'cells': {
                'received': {'text': work.received_date.strftime('%d-%b-%Y') if work.received_date else '-'},
                'days': {'text': f'{work.days_out(today)} days', 'cls': 'num nowrap' + (' late-text' if late else '')},
            },
            'kpis': _kpis(_summary(today)),
        })
    messages.success(request, f'{work.out_no} is now {work.get_status_display()}.')
    next_url = request.POST.get('next', '')
    return redirect(next_url if next_url.startswith('/') and not next_url.startswith('//') else 'erp:outsource_list')
