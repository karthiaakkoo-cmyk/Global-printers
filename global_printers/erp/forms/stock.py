"""Paper & Ink Stock Kit: Inward & Issue, Item List, Machine / place list."""
from django import forms
from django.db.models import Q

from ..models import StockItem, StockMovement, StockPlace
from ..utils import format_inr
from .common import DateInput


# --------------------------------------------------------------------------
# Paper & Ink Stock Kit: Inward & Issue, Item List, Machine / place list
# --------------------------------------------------------------------------
class StockItemChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, item):
        return f'{item.code} · {item.description} ({item.unit} @ ₹{format_inr(item.rate, 2)})'


class StockMovementForm(forms.ModelForm):
    item = StockItemChoiceField(queryset=StockItem.objects.none(), label='Item')

    class Meta:
        model = StockMovement
        fields = ['date', 'movement', 'item', 'qty', 'place', 'party', 'ref', 'note']
        widgets = {
            'date': DateInput(),
            'party': forms.TextInput(attrs={'placeholder': 'e.g. supplier name, or the person who took it'}),
            'ref': forms.TextInput(attrs={'placeholder': 'e.g. bill 4521 or PR-0144'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only items / places "in use" (plus the one already on this row)
        current_item = getattr(self.instance, 'item_id', None)
        self.fields['item'].queryset = StockItem.objects.filter(
            Q(is_active=True, keep_stock=True) | Q(pk=current_item))
        current_place = getattr(self.instance, 'place_id', None)
        self.fields['place'].queryset = StockPlace.objects.filter(Q(is_active=True) | Q(pk=current_place))
        self.fields['qty'].widget.attrs.update({'step': 'any', 'min': '0'})

    def clean_qty(self):
        qty = self.cleaned_data['qty']
        if qty is not None and qty <= 0:
            raise forms.ValidationError('Type a quantity more than 0.')
        return qty

    def clean(self):
        data = super().clean()
        if data.get('movement') in (StockMovement.ISSUE, StockMovement.RETURN) and not data.get('place'):
            self.add_error('place', 'Pick the machine / place it was issued to or returned from.')
        return data
