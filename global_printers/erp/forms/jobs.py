"""Customers, Job Orders, Payments and the Print Desk."""
from django import forms
from django.db.models import Q

from ..models import Customer, JobOrder, Payment
from ..utils import format_inr
from ..phones import protect_phones
from .common import DateInput, FillSelect, PartyChecksMixin, paper_dropdown


# --------------------------------------------------------------------------
# Customers, Job Orders, Payments
# --------------------------------------------------------------------------
class CustomerForm(PartyChecksMixin, forms.ModelForm):
    """Customer creation: basic, contact, address, tax, credit terms. The code (C-0001) is given on save."""
    LIST_FIELDS = {'city': 'Select city', 'business_category': 'Select business category', 'industry': 'Select industry sector',
                   'source': 'Select how they came', 'district': 'Select district', 'state': 'Select state',
                   'country': 'Select country', 'region': 'Select region'}

    class Meta:
        model = Customer
        fields = ['name', 'customer_type', 'business_category', 'industry', 'source',
                  'contact_person', 'phone', 'alt_phone', 'email',
                  'address', 'city', 'district', 'state', 'country', 'region', 'pincode',
                  'gstin', 'pan', 'credit_days', 'credit_limit', 'note']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Anand Sweets'}),
            'contact_person': forms.TextInput(attrs={'placeholder': 'Who you talk to'}),
            'phone': forms.TextInput(attrs={'placeholder': '98765 43210', 'inputmode': 'tel'}),
            'alt_phone': forms.TextInput(attrs={'placeholder': 'Optional', 'inputmode': 'tel'}),
            'email': forms.EmailInput(attrs={'placeholder': 'accounts@customer.com'}),
            'address': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Door no., street, area'}),
            'pincode': forms.TextInput(attrs={'placeholder': '6 digits', 'inputmode': 'numeric'}),
            'gstin': forms.TextInput(attrs={'placeholder': '33ABCDE1234F1Z5', 'style': 'text-transform: uppercase'}),
            'pan': forms.TextInput(attrs={'placeholder': 'Filled from GSTIN', 'style': 'text-transform: uppercase'}),
            'note': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Anything to remember about this customer'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, empty in self.LIST_FIELDS.items():
            field = self.fields[name]
            current = getattr(self.instance, f'{name}_id', None)
            field.queryset = field.queryset.model.objects.filter(Q(is_active=True) | Q(pk=current))
            field.empty_label = empty
        self.fields['credit_limit'].widget.attrs.update({'step': 'any', 'min': '0'})
        for name in ('customer_type', 'credit_limit', 'credit_days'):
            self.fields[name].required = False
        protect_phones(self, 'phone', 'alt_phone')

    def clean_customer_type(self):
        return self.cleaned_data.get('customer_type') or Customer.BUSINESS

    def clean_credit_days(self):
        return self.cleaned_data.get('credit_days') or 0

    def clean_name(self):
        name = ' '.join(self.cleaned_data['name'].split())
        if Customer.objects.filter(name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(f'{name} is already in your customer list.')
        return name

    def clean(self):
        return self.check_gstin_pan(super().clean())


def active_customers(form, name='customer'):
    """Only customers "In use" in a dropdown (plus the one already on the record)."""
    current = getattr(form.instance, f'{name}_id', None)
    form.fields[name].queryset = Customer.objects.filter(Q(is_active=True) | Q(pk=current))


def item_details(item):
    """Job order boxes filled in when this item is picked (blank values are left alone)."""
    return {'size': item.size, 'paper': item.paper,
            'gsm': item.gsm or '',
            'rate': f'{item.sale_rate:.2f}' if item.sale_rate else '',
            'gst_percent': f'{item.gst_percent:.2f}'}


class JobOrderForm(forms.ModelForm):
    class Meta:
        model = JobOrder
        fields = ['date', 'customer', 'item', 'size', 'paper', 'gsm', 'quantity', 'rate', 'gst_percent', 'cost',
                  'delivery_date', 'notes']
        widgets = {
            'date': DateInput(),
            'delivery_date': DateInput(),
            'notes': forms.Textarea(attrs={'rows': 3}),
            'item': FillSelect(),
            'size': forms.TextInput(attrs={'placeholder': 'e.g. 3.5 x 2 inch, A4'}),
            'gsm': forms.NumberInput(attrs={'placeholder': 'e.g. 300', 'min': '1'}),
        }
        help_texts = {'item': 'Pick from Items. Size, paper, GSM, rate and GST fill in from the item.'}
    # No status here: a new job starts as Confirmed (the model default) and the status
    # is changed only from the Job Orders list.
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active_customers(self)
        paper_dropdown(self)
        from ..models import Product
        field = self.fields['item']
        current = self.instance.item_id
        items = Product.objects.filter(Q(is_active=True) | Q(pk=current))
        field.queryset = items
        field.widget.details = {str(p.pk): item_details(p) for p in items}
        if self.instance.pk and not current:
            # An old job typed before Items: keep its text unless an item is picked now
            field.required = False
            field.empty_label = f'{self.instance.job} (old job, not linked to an item)'
        else:
            field.required = True
            field.empty_label = 'Select item'
        if not self.is_bound and not current:
            # From Print Costing / a won lead: ?item=<id> or ?job=<item name>
            wanted = self.initial.get('item') or ''
            name = (self.initial.get('job') or '').strip()
            match = (items.filter(pk=wanted).first() if str(wanted).isdigit() else None) or \
                    (items.filter(name__iexact=name).first() if name else None)
            self.initial['item'] = match.pk if match else None

    def clean(self):
        data = super().clean()
        item = data.get('item')
        if item:
            self.instance.job = item.name  # the job's name is always the item's name
        return data


class JobChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, job):
        return f'{job.job_no} · {job.customer.name} · {job.job} · balance ₹{format_inr(job.balance)}'


class PaymentForm(forms.ModelForm):
    job = JobChoiceField(queryset=JobOrder.objects.none(), label='Job no.')

    class Meta:
        model = Payment
        fields = ['date', 'job', 'amount', 'mode', 'reference', 'note']
        widgets = {'date': DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from ..calc.reports import jobs_with_received
        self.fields['job'].queryset = jobs_with_received().order_by('-number')
        self.fields['amount'].widget.attrs['min'] = '0.01'

    def clean_amount(self):
        amount = self.cleaned_data['amount']
        if amount <= 0:
            raise forms.ValidationError('Amount must be more than 0.')
        return amount


class PrintDeskForm(forms.Form):
    DOCS = [
        ('quotation', 'Quotation'),
        ('invoice', 'Tax Invoice'),
        ('challan', 'Delivery Challan'),
        ('jobcard', 'Job Card'),
    ]
    job = JobChoiceField(queryset=JobOrder.objects.none(), label='Job no.')
    doc = forms.ChoiceField(choices=DOCS, label='Print')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from ..calc.reports import jobs_with_received
        self.fields['job'].queryset = jobs_with_received().order_by('-number')
