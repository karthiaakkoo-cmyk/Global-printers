"""Accounts: payments and customer dues."""
from decimal import Decimal

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode

from ..calc import reports
from ..forms.jobs import PaymentForm
from ..models import BusinessSettings, Payment
from ..utils import format_inr
from .common import _confirm_delete, _page, staff_required


# --------------------------------------------------------------------------
# Payments
# --------------------------------------------------------------------------
@staff_required
def payment_list(request):
    s = reports.summary()
    qs = Payment.objects.select_related('job', 'job__customer')
    q = request.GET.get('q', '').strip()
    mode = request.GET.get('mode', '')
    if q:
        qs = qs.filter(Q(job__job_no__icontains=q) | Q(job__customer__name__icontains=q)
                       | Q(reference__icontains=q) | Q(note__icontains=q))
    if mode:
        qs = qs.filter(mode=mode)

    page = _page(request, qs)
    # Job total and "balance now" for the jobs on this page (one query)
    job_ids = {p.job_id for p in page}
    jobs = {j.id: j for j in reports.jobs_with_received().filter(id__in=job_ids)}
    for p in page:
        p.job_info = jobs.get(p.job_id)
    return render(request, 'erp/accounts/payment_list.html', {
        's': s, 'page': page, 'q': q, 'mode': mode, 'modes': Payment.MODE_CHOICES,
        'querystring': urlencode({k: v for k, v in {'q': q, 'mode': mode}.items() if v}),
    })


@staff_required
def payment_create(request):
    settings = BusinessSettings.load()
    if request.method == 'POST':
        form = PaymentForm(request.POST)
        if form.is_valid():
            payment = form.save()
            messages.success(request, f'₹{format_inr(payment.amount, 2)} received against {payment.job.job_no}.')
            if request.POST.get('next') == 'job':
                return redirect('erp:job_detail', pk=payment.job_id)
            return redirect('erp:payment_list')
    else:
        initial = {'date': settings.today}
        job_id = request.GET.get('job')
        if job_id:
            job = reports.jobs_with_received().filter(pk=job_id).first()
            if job:
                initial['job'] = job.pk
                if job.balance > 0:
                    initial['amount'] = job.balance.quantize(Decimal('0.01'))
        form = PaymentForm(initial=initial)
    return render(request, 'erp/accounts/payment_form.html', {
        'form': form, 'title': 'Add payment', 'next': 'job' if request.GET.get('job') else '',
    })


@staff_required
def payment_edit(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    form = PaymentForm(request.POST or None, instance=payment)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Payment updated.')
        return redirect('erp:payment_list')
    return render(request, 'erp/accounts/payment_form.html', {'form': form, 'title': 'Edit payment', 'payment': payment})


@staff_required
def payment_delete(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    return _confirm_delete(request, payment, f'Payment of ₹{format_inr(payment.amount, 2)} ({payment.job.job_no})',
                           reverse('erp:payment_edit', args=[pk]), reverse('erp:payment_list'))

# --------------------------------------------------------------------------
# Customer Dues
# --------------------------------------------------------------------------
@staff_required
def dues(request):
    return render(request, 'erp/accounts/dues.html', {'d': reports.customer_dues()})
