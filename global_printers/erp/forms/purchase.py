"""Purchase & Supplier Ledger Kit: purchase bill form. Items come from the Item master."""
from decimal import Decimal

from django import forms
from django.db.models import Q

from ..models import Purchase, StockItem, Supplier
from .common import DateInput

UNITS = ['kg', 'ream', 'sheet', 'pcs', 'litre', 'box', 'roll', 'set']


class PurchaseForm(forms.ModelForm):
    class Meta:
        model = Purchase
        fields = ['bill_no', 'date', 'supplier', 'item', 'qty', 'unit', 'rate', 'gst_percent', 'paid', 'note']
        widgets = {
            'date': DateInput(),
            'bill_no': forms.TextInput(attrs={'placeholder': 'e.g. B-8149'}),
            'unit': forms.TextInput(attrs={'placeholder': 'kg', 'list': 'unitNames'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only list entries "in use" (plus the one already on this bill)
        for name, model in (('supplier', Supplier), ('item', StockItem)):
            current = getattr(self.instance, f'{name}_id', None)
            self.fields[name].queryset = model.objects.filter(Q(is_active=True) | Q(pk=current))
        self.fields['item'].label_from_instance = lambda x: f'{x.code} · {x.description}'
        for name in ('qty', 'rate', 'gst_percent', 'paid'):
            self.fields[name].widget.attrs.update({'step': 'any', 'min': '0'})

    def clean(self):
        data = super().clean()
        for name in ('qty', 'rate'):
            if data.get(name) is not None and data[name] <= 0:
                self.add_error(name, 'Must be more than 0.')
        for name in ('gst_percent', 'paid'):
            if data.get(name) is not None and data[name] < 0:
                self.add_error(name, 'Cannot be below 0.')
        qty, rate, gst, paid = (data.get(k) for k in ('qty', 'rate', 'gst_percent', 'paid'))
        if None not in (qty, rate, gst, paid) and not self.errors:
            total = qty * rate * (1 + gst / 100)
            if paid > total + 1:
                self.add_error('paid', f'More than the bill total (₹{total.quantize(Decimal("0.01"))}).')
        return data
