"""Customers, Job Orders, Payments and the Print Desk."""
from decimal import Decimal

from django import forms
from django.db.models import Q

from ..models import Customer, CustomerRate, JobOrder, Payment
from ..utils import format_inr
from ..phones import protect_phones
from .common import DateInput, FillSelect, PartyChecksMixin, paper_dropdown


# --------------------------------------------------------------------------
# Customers, Job Orders, Payments
# --------------------------------------------------------------------------
class CustomerForm(PartyChecksMixin, forms.ModelForm):
    """Customer creation: basic, contact, address, tax, credit terms (Country / Region are not asked).
    The code (C-0001) is given on save."""
    LIST_FIELDS = {'city': 'Select city', 'business_category': 'Select business category', 'industry': 'Select industry sector',
                   'source': 'Select how they came', 'district': 'Select district', 'state': 'Select state'}

    class Meta:
        model = Customer
        fields = ['name', 'customer_type', 'business_category', 'industry', 'source',
                  'contact_person', 'phone', 'alt_phone', 'email',
                  'address', 'city', 'district', 'state', 'pincode',
                  'gstin', 'pan', 'note', 'pricing_method']   # credit days / limit: not asked (kept as saved)
        widgets = {
            'pricing_method': forms.RadioSelect,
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
        for name in ('customer_type', 'pricing_method'):
            self.fields[name].required = False
        protect_phones(self, 'phone', 'alt_phone')

    def clean_customer_type(self):
        return self.cleaned_data.get('customer_type') or Customer.BUSINESS

    def clean_pricing_method(self):
        return self.cleaned_data.get('pricing_method') or self.instance.pricing_method or Customer.EXISTING

    def clean_name(self):
        name = ' '.join(self.cleaned_data['name'].split())
        if Customer.objects.filter(name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(f'{name} is already in your customer list.')
        return name

    def clean(self):
        return self.check_gstin_pan(super().clean())


class CustomerRateForm(forms.ModelForm):
    """One row of the Rate master: product type + confirm rate."""
    class Meta:
        model = CustomerRate
        fields = ['product_type', 'rate']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from ..models import ProductType
        current = self.instance.product_type_id
        self.fields['product_type'].queryset = ProductType.objects.filter(Q(is_active=True) | Q(pk=current))
        self.fields['product_type'].empty_label = 'Select'
        self.fields['rate'].required = False
        self.fields['rate'].widget.attrs.update({'step': 'any', 'min': '0', 'placeholder': '0.00'})

    def clean_rate(self):
        return self.cleaned_data.get('rate') or 0

    def has_changed(self):
        # A new row with no product type picked is just an empty line: skip it.
        if not self.instance.pk and not self.data.get(self.add_prefix('product_type')):
            return False
        return super().has_changed()


CustomerRateFormSet = forms.inlineformset_factory(Customer, CustomerRate, form=CustomerRateForm, extra=1,
                                                  can_delete=True)


def active_customers(form, name='customer'):
    """Only customers "In use" in a dropdown (plus the one already on the record)."""
    current = getattr(form.instance, f'{name}_id', None)
    form.fields[name].queryset = Customer.objects.filter(Q(is_active=True) | Q(pk=current))


def item_details(item):
    """Job order boxes filled in when this item is picked (blank values are left alone)."""
    return {'size': item.size, 'paper': item.paper,
            'gsm': item.gsm or '',
            'price_list': item.price_list or [],
            'extra_qty': item.extra_qty or '',
            'extra_price': f'{item.extra_price:.2f}' if item.extra_price is not None else '',
            'sale_rate': f'{item.sale_rate:.2f}' if item.sale_rate else '',
            'gst_percent': f'{item.gst_percent:.2f}'}


class JobOrderForm(forms.ModelForm):
    class Meta:
        model = JobOrder
        fields = ['date', 'customer', 'item', 'product_type', 'job_kind', 'processing_type', 'plate_type',
                  'colour', 'size', 'paper_size', 'sides', 'paper', 'gsm', 'quantity', 'sheets', 'price', 'gst_percent', 'cost',
                  'paper_details', 'delivery_date', 'notes']   # binding is asked on the job card only
        labels = {'item': 'Material name'}
        widgets = {
            'paper_details': forms.Textarea(attrs={'rows': 1, 'placeholder': 'e.g. Royal blue, 30 pad, Vasavi 80 gsm'}),
            'date': DateInput(),
            'delivery_date': DateInput(),
            'notes': forms.Textarea(attrs={'rows': 3}),
            'item': FillSelect(),
            'size': forms.TextInput(attrs={'placeholder': 'e.g. 3.5 x 2 inch, A4'}),
            'gsm': forms.NumberInput(attrs={'placeholder': 'e.g. 300', 'min': '1'}),
        }
        help_texts = {'item': 'Pick from Items. Size, paper, GSM, price and GST fill in from the item.'}
    # No status here: a new job starts as Confirmed (the model default) and the status
    # is changed only from the Job Orders list.
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active_customers(self)
        paper_dropdown(self)
        self.fields['processing_type'].choices = [c for c in self.fields['processing_type'].choices if c[0]]
        self.fields['plate_type'].choices = [('', '- Select -')] + [c for c in self.fields['plate_type'].choices if c[0]]
        for name in ('paper_size', 'sides'):
            self.fields[name].choices = [('', '- Select -')] + [c for c in self.fields[name].choices if c[0]]
        from ..models import JobType, Product, ProductType
        for name, model in (('product_type', ProductType), ('job_kind', JobType)):   # only "Active" ones (+ the saved one)
            current = getattr(self.instance, f'{name}_id', None)
            self.fields[name].queryset = model.objects.filter(Q(is_active=True) | Q(pk=current))
            self.fields[name].empty_label = 'Select'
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
        price = self.fields['price']
        price.required = False
        price.widget.attrs.update({'step': 'any', 'min': '0'})
        if not self.is_bound and not self.instance.pk and not self.initial.get('price'):
            self.initial['price'] = None   # empty box, not 0, so the price list can fill it
        if not self.is_bound and not current:
            # From Print Costing / a won lead: ?item=<id> or ?job=<item name>
            wanted = self.initial.get('item') or ''
            name = (self.initial.get('job') or '').strip()
            match = (items.filter(pk=wanted).first() if str(wanted).isdigit() else None) or \
                    (items.filter(name__iexact=name).first() if name else None)
            self.initial['item'] = match.pk if match else None

    @staticmethod
    def customer_rate_price(data):
        """Customer prices "By existing" and has a Rate master rate for this product type: rate x qty."""
        customer, product_type, qty = data.get('customer'), data.get('product_type'), data.get('quantity')
        if not (customer and product_type and qty) or customer.pricing_method != Customer.EXISTING:
            return None
        rate = customer.rates.filter(product_type=product_type).values_list('rate', flat=True).first()
        return None if rate is None else (rate * qty).quantize(Decimal('0.01'))

    def customer_rates(self):
        """{customer pk: {method, rates: {product type pk: rate}}} for the price box (erp.js)."""
        out = {}
        for r in CustomerRate.objects.filter(customer__in=self.fields['customer'].queryset).values(
                'customer_id', 'customer__pricing_method', 'product_type_id', 'rate'):
            c = out.setdefault(str(r['customer_id']), {'method': r['customer__pricing_method'], 'rates': {}})
            c['rates'][str(r['product_type_id'])] = str(r['rate'])
        return out

    def particulars(self):
        """Boxes of the one-line "Particulars details" table, in column order."""
        return [self[n] for n in ('item', 'colour', 'size', 'paper_size', 'sides', 'paper', 'gsm', 'quantity', 'sheets',
                                  'price', 'gst_percent', 'cost')]

    def clean(self):
        data = super().clean()
        item = data.get('item')
        if item:
            self.instance.job = item.name  # the job's name is always the item's name
        if data.get('price') is None and 'price' not in self.errors:
            found = self.customer_rate_price(data)
            if found is None:
                found = item.price_for(data.get('quantity')) if item else None
            if found is None:
                self.add_error('price', 'Type the price for all copies (this item has no price list).')
            else:
                data['price'] = found
        if data.get('price') is not None and data['price'] < 0:
            self.add_error('price', 'Price cannot be below 0.')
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
