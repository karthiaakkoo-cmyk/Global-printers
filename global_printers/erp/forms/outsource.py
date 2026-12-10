"""Outsource work: send-out entry (Production -> Outsource work). No status here: it changes on the list."""
from datetime import timedelta

from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.db.models import Q

from ..models import BusinessSettings, JobOrder, OutsourceWork, OutsourceWorkType, Supplier
from ..models.outsource import MAX_DESIGN_MB
from ..utils import format_inr
from .common import DateInput, FillSelect

VENDOR_TYPES = (Supplier.JOB_WORK, Supplier.SERVICE)   # who takes outside work


class JobOrderChoice(forms.ModelChoiceField):
    def label_from_instance(self, job):
        return f'{job.job_no} · {job.customer.name} · {job.job} · {format_inr(job.quantity)} copies'


def job_details(job):
    """Boxes filled in when a job order is picked."""
    parts = [job.job, job.size, job.paper, f'{format_inr(job.quantity)} copies']
    return {'details': ' · '.join(p for p in parts if p)}


def work_type_details(work, today):
    """Boxes filled in when a work type is picked: unit, usual vendor, rate, expected date."""
    return {'unit': work.unit, 'vendor': work.vendor_id or '',
            'rate': f'{work.rate:.2f}' if work.rate else '',
            'expected_date': (today + timedelta(days=work.usual_days)).isoformat()}


class OutsourceWorkForm(forms.ModelForm):
    job_order = JobOrderChoice(queryset=JobOrder.objects.none(), required=False, label='Job order',
                               widget=FillSelect(),
                               help_text='Pick the job this work is for. Blank = not for one job.')

    class Meta:
        model = OutsourceWork
        fields = ['date', 'job_order', 'work_type', 'vendor', 'qty', 'unit', 'rate', 'gst_percent',
                  'expected_date', 'details', 'sent_material', 'design_file', 'received_qty', 'bill_no', 'note']
        widgets = {
            'date': DateInput(),
            'expected_date': DateInput(),
            'work_type': FillSelect(),
            'details': forms.Textarea(attrs={'rows': 2, 'placeholder': 'e.g. Letterhead A4, 2 colour, 4 plates'}),
            'sent_material': forms.TextInput(attrs={'placeholder': 'e.g. PDF on WhatsApp'}),
            'bill_no': forms.TextInput(attrs={'placeholder': 'When their bill comes'}),
            'note': forms.TextInput(attrs={'placeholder': 'Anything to remember'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        inst = self.instance
        today = BusinessSettings.load().today   # same "today" as the rest of the ERP
        jobs = JobOrder.objects.select_related('customer').filter(
            Q(status__in=JobOrder.OPEN + (JobOrder.QUOTE,)) | Q(pk=inst.job_order_id)).order_by('-number')
        self.fields['job_order'].queryset = jobs
        self.fields['job_order'].empty_label = 'Not for one job'
        self.fields['job_order'].widget.details = {str(j.pk): job_details(j) for j in jobs}

        works = OutsourceWorkType.objects.filter(Q(is_active=True) | Q(pk=inst.work_type_id))
        self.fields['work_type'].queryset = works
        self.fields['work_type'].empty_label = 'Select work'
        self.fields['work_type'].widget.details = {str(w.pk): work_type_details(w, today) for w in works}

        self.fields['vendor'].queryset = Supplier.objects.filter(
            Q(is_active=True, vendor_type__in=VENDOR_TYPES) | Q(pk=inst.vendor_id))
        self.fields['vendor'].empty_label = 'Select vendor'
        self.fields['vendor'].help_text = 'Job work and Service vendors (set the type in Master Data -> Vendors)'

        self.fields['qty'].widget.attrs['min'] = '1'
        self.fields['received_qty'].widget.attrs['min'] = '0'
        for name in ('rate', 'gst_percent'):
            self.fields[name].widget.attrs.update({'step': 'any', 'min': '0'})
        if not inst.pk:
            del self.fields['received_qty']   # only once it has come back
            del self.fields['bill_no']

    def clean_design_file(self):
        f = self.cleaned_data.get('design_file')
        if isinstance(f, UploadedFile) and f.size > MAX_DESIGN_MB * 1024 * 1024:   # only a new upload
            raise forms.ValidationError(f'File is too big. Keep it under {MAX_DESIGN_MB} MB.')
        return f

    def clean(self):
        data = super().clean()
        for name in ('rate', 'gst_percent'):
            if data.get(name) is not None and data[name] < 0:
                self.add_error(name, 'Cannot be below 0.')
        sent, back = data.get('date'), data.get('expected_date')
        if sent and back and back < sent:
            self.add_error('expected_date', 'Cannot be before the day it was sent.')
        qty, got = data.get('qty'), data.get('received_qty')
        if qty and got is not None and got > qty:
            self.add_error('received_qty', f'More than the {qty} sent.')
        return data
