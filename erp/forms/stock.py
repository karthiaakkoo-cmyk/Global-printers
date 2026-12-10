"""Paper & Ink Stock Kit: Inward & Issue, Item List, Machine / place list."""
from django import forms
from django.db.models import Q

from ..models import JobCard, Operator, StockItem, StockMovement, StockPlace, Supplier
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
        self._party_dropdown()

    def _party_dropdown(self):
        """Supplier / issued to: pick a vendor (Inward) or an operator (Issue / Return). The name is kept as text."""
        suppliers = list(Supplier.objects.filter(is_active=True).values_list('name', flat=True))
        operators = list(Operator.objects.filter(is_active=True).values_list('name', flat=True))
        choices = [('', '- Select an option -'),
                   ('Suppliers', [(n, n) for n in suppliers]),
                   ('Operators (issued to)', [(n, n) for n in operators])]
        current = (self.data.get(self.add_prefix('party')) if self.is_bound else None) or self.instance.party
        if current and current not in suppliers and current not in operators:
            choices.append(('Other', [(current, current)]))     # a name typed before this was a dropdown
        old = self.fields['party']
        self.fields['party'] = forms.ChoiceField(label=old.label, required=False, choices=choices,
                                                 help_text='Inward: the supplier. Issue / Return: who took it.')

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


class ConsumptionForm(forms.Form):
    """Consuming entry: a consumable given to a job card (adds an Issue row and the job card's material line)."""
    card = forms.ModelChoiceField(queryset=JobCard.objects.none(), label='Job card')
    date = forms.DateField(widget=DateInput())
    item = StockItemChoiceField(queryset=StockItem.objects.none(), label='Consumable')
    qty = forms.DecimalField(label='Issue qty', max_digits=12, decimal_places=3,
                             widget=forms.NumberInput(attrs={'step': 'any', 'min': '0'}))
    place = forms.ModelChoiceField(queryset=StockPlace.objects.none(), label='Machine / place', required=False)
    note = forms.CharField(max_length=200, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['card'].queryset = (JobCard.objects.exclude(stage=JobCard.DELIVERED)
                                        .select_related('customer').order_by('-number'))
        self.fields['card'].label_from_instance = lambda c: f'{c.card_no} · {c.job} · {c.customer.name}'
        self.fields['item'].queryset = StockItem.objects.filter(is_active=True, keep_stock=True)
        self.fields['place'].queryset = StockPlace.objects.filter(is_active=True)

    def clean_qty(self):
        qty = self.cleaned_data['qty']
        if qty is not None and qty <= 0:
            raise forms.ValidationError('Type a quantity more than 0.')
        return qty
