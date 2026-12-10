"""Job Card & Delivery Kit: job cards, machines, operators."""
import re
from decimal import Decimal

from django import forms
from django.db.models import Q

from .jobs import active_customers
from ..models import JobCard, JobOrder, Machine, Operator
from ..utils import format_inr
from ..phones import phones_visible, protect_phones
from .common import DateInput, FillSelect


# --------------------------------------------------------------------------
# Production: job cards, machines, operators
# --------------------------------------------------------------------------
class JobOrderLinkField(forms.ModelChoiceField):
    def label_from_instance(self, job):
        return f'{job.job_no} · {job.customer.name} · {job.job} · {format_inr(job.quantity)} copies'


ITEM_SIDES = {'single': 'single', 'fb': 'double'}   # Item "Sides" -> job card "Side"


def job_order_details(job):
    """Job card boxes filled in when this job order is picked (blank values are left alone)."""
    item = job.item
    gsm = f'{job.gsm} gsm' if job.gsm else (f'{item.gsm} gsm' if item and item.gsm else '')
    if not gsm:
        found = re.search(r'(\d+)\s*gsm', job.paper, re.I)
        gsm = f'{found.group(1)} gsm' if found else ''
    colour = item.get_colours_display() if item and item.colours != item.NONE else ''
    received = getattr(job, 'received_amt', None) or Decimal('0')
    return {
        'customer': job.customer_id, 'contact_no': job.customer.phone if phones_visible() else '', 'job': job.job,
        'planned_qty': job.quantity, 'size': job.size, 'gsm': gsm, 'colour': colour,
        'sides': ITEM_SIDES.get(item.sides, '') if item else '', 'paper_details': job.paper,
        'total_amount': f'{job.total:.2f}', 'advance': f'{received:.2f}' if received else '',
        'needed_by': job.delivery_date.isoformat() if job.delivery_date else '',
    }


# Boxes from the paper Job Order Form
TICK_FIELDS = ['order_type', 'paper_size', 'sides', 'matter', 'job_type', 'plate_type', 'numbering']
PAPER_FORM_FIELDS = ['contact_no', 'colour', 'size', 'gsm', 'plates', 'paper_details', 'sheets',
                     'copy_1', 'copy_2', 'copy_3', 'copy_4', 'binding_set', 'total_amount', 'advance'] + TICK_FIELDS


class JobCardForm(forms.ModelForm):
    job_order = JobOrderLinkField(queryset=JobOrder.objects.none(), required=False, label='Job order (optional)',
                                  widget=FillSelect(),
                                  help_text='Pick one: customer, job, copies, size, paper and amount fill in from it.')

    class Meta:
        model = JobCard
        fields = ['date', 'customer', 'job_order', 'job', 'machine', 'operator', 'planned_qty', 'good_qty',
                  'waste_qty', 'hours', 'needed_by', 'notes'] + PAPER_FORM_FIELDS
        labels = {'job': 'Job name', 'planned_qty': 'No. of copies', 'customer': 'Name / company name'}
        widgets = {
            'date': DateInput(),
            'needed_by': DateInput(),
            'notes': forms.Textarea(attrs={'rows': 3}),
            'paper_details': forms.Textarea(attrs={'rows': 3}),
            'job': forms.TextInput(attrs={'placeholder': 'e.g. Seed notice, H-4 bill book'}),
            **{name: forms.RadioSelect for name in TICK_FIELDS},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from ..calc.reports import jobs_with_received
        jobs = jobs_with_received().select_related('customer', 'item').order_by('-number')
        self.fields['job_order'].queryset = jobs
        self.fields['job_order'].widget.details = {str(j.pk): job_order_details(j) for j in jobs}
        active_customers(self)
        # Only machines / operators "in use" (plus the one already on this card)
        for name, model in (('machine', Machine), ('operator', Operator)):
            current = getattr(self.instance, f'{name}_id', None)
            self.fields[name].queryset = model.objects.filter(Q(is_active=True) | Q(pk=current))
        self.fields['hours'].widget.attrs.update({'step': '0.1', 'min': '0'})
        for name in ('planned_qty', 'good_qty', 'waste_qty'):
            self.fields[name].widget.attrs['min'] = '0'
        for name in ('total_amount', 'advance'):
            self.fields[name].required = False          # blank = ₹0 (see clean)
            self.fields[name].widget.attrs.update({'step': 'any', 'min': '0'})
        self.fields['plates'].widget.attrs['min'] = '0'
        # Tick boxes: only the real options (no "-------" row); leaving all unticked is fine
        for name in TICK_FIELDS:
            self.fields[name].choices = [c for c in self.fields[name].choices if c[0]]
        self.fields['order_type'].required = False   # blank = B to C (see clean)
        protect_phones(self, 'contact_no')

    def clean(self):
        data = super().clean()
        if self.instance.status == JobCard.DONE and not data.get('good_qty') and 'good_qty' not in self.errors:
            self.add_error('good_qty', 'This card is Done, so it needs the good quantity.')
        if not data.get('order_type'):
            data['order_type'] = JobCard.B2C   # nothing picked = Job order (B to C)
        if not data.get('contact_no') and data.get('customer'):
            data['contact_no'] = data['customer'].phone   # filled here too, for users who cannot see numbers
        for name in ('total_amount', 'advance'):
            if data.get(name) is None and name not in self.errors:
                data[name] = Decimal('0')
        total, advance = data.get('total_amount'), data.get('advance')
        for name, value in (('total_amount', total), ('advance', advance)):
            if value is not None and value < 0:
                self.add_error(name, 'Cannot be below 0.')
        if total is not None and advance is not None and total > 0 and advance > total:
            self.add_error('advance', 'More than the total amount.')
        return data
