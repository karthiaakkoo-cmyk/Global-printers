"""Job Orders."""
from django.contrib import messages
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode

from ..calc import reports
from ..forms.jobs import JobOrderForm, PrintDeskForm
from ..models import ZERO, BusinessSettings, Customer, JobOrder, UserProfile
from ..utils import format_inr
from .common import _confirm_delete, _page, staff_required


# --------------------------------------------------------------------------
# Job Orders
# --------------------------------------------------------------------------

@staff_required
def job_list(request):
    s = reports.summary()
    qs = reports.jobs_with_received().order_by('-number')
    status = request.GET.get('status', '')
    customer = request.GET.get('customer', '')
    item = request.GET.get('item', '')
    q = request.GET.get('q', '').strip()
    if status:
        qs = qs.filter(status=status)
    if customer:
        qs = qs.filter(customer_id=customer)
    if item.isdigit():
        qs = qs.filter(item_id=item)
    if q:
        qs = qs.filter(Q(job_no__icontains=q) | Q(job__icontains=q) | Q(customer__name__icontains=q)
                       | Q(paper__icontains=q) | Q(size__icontains=q))
    return render(request, 'erp/jobs/job_list.html', {
        's': s, 'page': _page(request, qs), 'status': status, 'customer': customer, 'q': q,
        'statuses': JobOrder.STATUS_CHOICES, 'customers': Customer.objects.all(),
        'can_edit': request.erp_permission != UserProfile.VIEW,
        'querystring': urlencode({k: v for k, v in {'status': status, 'customer': customer, 'item': item,
                                                    'q': q}.items() if v}),
    })


@staff_required
def job_create(request):
    settings = BusinessSettings.load()
    if request.method == 'POST':
        form = JobOrderForm(request.POST)
        if form.is_valid():
            job = form.save()
            messages.success(request, f'Job {job.job_no} saved.')
            return redirect('erp:job_detail', pk=job.pk)
    else:
        # Pre-fill from Print Costing ("Create job order") or the customer page
        initial = {'gst_percent': settings.gst_percent, 'date': settings.today}
        for key in ('item', 'job', 'quantity', 'rate', 'cost', 'paper', 'gsm', 'size', 'gst_percent', 'customer'):
            if request.GET.get(key):
                initial[key] = request.GET[key]
        form = JobOrderForm(initial=initial)
    return render(request, 'erp/jobs/job_form.html', {'form': form, 'title': 'New job order'})


@staff_required
def job_edit(request, pk):
    job = get_object_or_404(JobOrder, pk=pk)
    form = JobOrderForm(request.POST or None, instance=job)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'Job {job.job_no} updated.')
        return redirect('erp:job_detail', pk=job.pk)
    return render(request, 'erp/jobs/job_form.html', {'form': form, 'title': f'Edit {job.job_no}', 'job': job})


@staff_required
def job_detail(request, pk):
    job = get_object_or_404(reports.jobs_with_received(), pk=pk)
    today = BusinessSettings.load().today
    outside = list(job.outsource_works.select_related('work_type', 'vendor'))
    for w in outside:
        w.late = w.is_late(today)
    return render(request, 'erp/jobs/job_detail.html', {
        'job': job, 'payments': job.payments.all(), 'docs': PrintDeskForm.DOCS,
        'outside': outside, 'outside_cost': sum((w.cost for w in outside), ZERO),
    })


@staff_required
def job_status(request, pk):
    """Change only the status of a job, straight from the Job Orders list (POST)."""
    if request.method != 'POST':
        return redirect('erp:job_list')
    job = get_object_or_404(JobOrder, pk=pk)
    new_status = request.POST.get('status', '')
    if new_status not in dict(JobOrder.STATUS_CHOICES):
        if request.headers.get('Accept') == 'application/json':
            return JsonResponse({'ok': False, 'error': 'Unknown status.'}, status=400)
        messages.error(request, 'Unknown status.')
        return redirect(request.POST.get('next') or 'erp:job_list')
    job.status = new_status
    job.save(update_fields=['status'])

    if request.headers.get('Accept') == 'application/json':
        job = reports.jobs_with_received().get(pk=pk)
        s = reports.summary()
        return JsonResponse({
            'ok': True, 'job_no': job.job_no, 'status': job.status, 'label': job.get_status_display(),
            'balance': '₹' + format_inr(job.balance),
            'kpis': {
                'orders_this_month': '₹' + format_inr(s['orders_this_month']),
                'open_now': str(s['open_now']),
                'quotes_waiting': str(s['quotes_waiting']),
                'balance_to_collect': '₹' + format_inr(s['balance_to_collect']),
                'profit_this_month': '₹' + format_inr(s['profit_this_month']),
            },
        })
    messages.success(request, f'Job {job.job_no} is now {job.get_status_display()}.')
    next_url = request.POST.get('next', '')
    return redirect(next_url if next_url.startswith('/') and not next_url.startswith('//') else 'erp:job_list')


@staff_required
def job_delete(request, pk):
    job = get_object_or_404(JobOrder, pk=pk)
    return _confirm_delete(request, job, f'Job {job.job_no}',
                           reverse('erp:job_detail', args=[pk]), reverse('erp:job_list'))
