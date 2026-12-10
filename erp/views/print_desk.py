"""Print Desk: Quotation, Tax Invoice, Delivery Challan, Job Card (A4)."""
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from ..calc import reports
from ..forms.jobs import PrintDeskForm
from ..models import BusinessSettings
from ..utils import amount_in_words
from .common import staff_required


# --------------------------------------------------------------------------
# Print Desk: Quotation, Tax Invoice, Delivery Challan, Job Card (A4)
# --------------------------------------------------------------------------
@staff_required
def print_desk(request):
    form = PrintDeskForm(request.GET or None)
    if request.GET and form.is_valid():
        return redirect('erp:print_doc', pk=form.cleaned_data['job'].pk, doc=form.cleaned_data['doc'])
    recent = reports.jobs_with_received().order_by('-number')[:15]
    return render(request, 'erp/print/print_desk.html', {'form': form, 'recent': recent, 'docs': PrintDeskForm.DOCS})


@staff_required
def print_doc(request, pk, doc):
    titles = dict(PrintDeskForm.DOCS)
    if doc not in titles:
        raise Http404('Unknown document')
    job = get_object_or_404(reports.jobs_with_received(), pk=pk)
    return render(request, 'erp/print/document.html', {
        'job': job, 'doc': doc, 'doc_title': titles[doc].upper(), 'biz': BusinessSettings.load(),
        'words': amount_in_words(job.total),
    })
