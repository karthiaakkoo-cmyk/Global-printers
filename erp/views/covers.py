"""Cover stock: made covers kept ready, per cover size and paper (the "Cover Stock Details" sheet).

Cover stock page   = one row per size, one column per paper, the balance in each cell.
Size register page = every In (+) / Out (-) line of one size, by date, with the totals; add or delete lines.
Sizes and papers are Master Data (Cover sizes / Cover papers)."""
from django import forms
from django.contrib import messages
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from ..models import BusinessSettings, CoverPaper, CoverSize, CoverStock, JobCard, UserProfile
from .common import staff_required
from ..forms.common import DateInput


class CoverStockForm(forms.ModelForm):
    """One register line: date, paper, In / Out and how many covers."""
    IN, OUT = 'in', 'out'
    way = forms.ChoiceField(label='In / Out', choices=[(IN, 'In (+)'), (OUT, 'Out (−)')], initial=IN)
    count = forms.IntegerField(label='Qty (nos)', min_value=1)

    class Meta:
        model = CoverStock
        fields = ['date', 'paper', 'note', 'job_card']
        widgets = {'date': DateInput(), 'note': forms.TextInput(attrs={'placeholder': 'e.g. Made, Sold to ..., Used for JC-0123'})}

    def __init__(self, *args, size=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.size = size
        self.fields['paper'].queryset = CoverPaper.objects.filter(is_active=True)
        self.fields['job_card'].required = False
        self.fields['job_card'].queryset = JobCard.objects.filter(cover_size=size).order_by('-number') if size else \
            JobCard.objects.none()
        self.fields['job_card'].label = 'Job card (optional)'

    def clean(self):
        data = super().clean()
        paper, count = data.get('paper'), data.get('count')
        if self.size and paper and count and data.get('way') == self.OUT:
            have = CoverStock.balance(self.size, paper)
            if count > have:
                self.add_error('count', f'Only {have:,} {paper} covers of {self.size} in stock.')
        return data

    def save(self, commit=True):
        line = super().save(commit=False)
        line.size = self.size
        line.qty = self.cleaned_data['count'] * (-1 if self.cleaned_data['way'] == self.OUT else 1)
        if commit:
            line.save()
        return line


def _papers():
    return list(CoverPaper.objects.filter(is_active=True))


@staff_required
def cover_stock(request):
    """All sizes x papers with the balance in each cell (green = in stock)."""
    papers, sizes = _papers(), list(CoverSize.objects.filter(is_active=True))
    totals = {(r['size'], r['paper']): r['n'] for r in CoverStock.objects.values('size', 'paper').annotate(n=Sum('qty'))}
    rows = [{'size': s, 'cells': [totals.get((s.pk, p.pk), 0) for p in papers]} for s in sizes]
    for r in rows:
        r['total'] = sum(r['cells'])
    col_totals = [sum(r['cells'][i] for r in rows) for i in range(len(papers))]
    return render(request, 'erp/covers/cover_stock.html', {
        'papers': papers, 'rows': rows, 'col_totals': col_totals, 'today': BusinessSettings.load().today,
        'grand_total': sum(col_totals),
    })


@staff_required
def cover_stock_size(request, pk):
    """One size: every In / Out line by date (one column per paper) with the totals, and a form to add a line."""
    size = get_object_or_404(CoverSize, pk=pk)
    can_edit = request.erp_permission != UserProfile.VIEW
    form = CoverStockForm(request.POST or None, size=size,
                          initial={'date': BusinessSettings.load().today})
    if request.method == 'POST':
        if not can_edit:
            return redirect('erp:cover_stock_size', pk=pk)
        if form.is_valid():
            line = form.save(commit=False)
            line.created_by = request.user
            line.save()
            messages.success(request, f'{size} {line.paper}: {line.qty:+,} covers saved.')
            return redirect('erp:cover_stock_size', pk=pk)
    papers = _papers()
    lines = list(size.stock.select_related('paper', 'job_card', 'created_by').order_by('date', 'id'))
    for l in lines:
        l.cells = [l.qty if l.paper_id == p.pk else None for p in papers]
    totals = [sum(l.qty for l in lines if l.paper_id == p.pk) for p in papers]
    return render(request, 'erp/covers/cover_stock_size.html', {
        'size': size, 'papers': papers, 'lines': lines, 'totals': totals, 'form': form, 'can_edit': can_edit,
        'sizes': CoverSize.objects.filter(is_active=True),
    })


@staff_required
def cover_stock_delete(request, pk):
    """Delete one register line (POST)."""
    line = get_object_or_404(CoverStock.objects.select_related('size', 'paper'), pk=pk)
    if request.method == 'POST':
        line.delete()
        messages.success(request, f'{line.size} {line.paper}: line of {line.qty:+,} deleted.')
    return redirect(reverse('erp:cover_stock_size', args=[line.size_id]))
