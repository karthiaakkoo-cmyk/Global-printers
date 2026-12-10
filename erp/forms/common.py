"""Small helpers shared by every form module."""
import json
import re

from django import forms


DateInput = lambda: forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')  # noqa: E731


def paper_dropdown(form, empty='Select paper', name='paper'):
    """Paper dropdown from Master > Paper types ("Active" ones). An old value not in the list (renamed or
    made inactive) stays as its own option, so editing that record keeps it."""
    from ..models import PaperType
    current = getattr(form.instance, name, '') or form.initial.get(name) or ''
    names = list(PaperType.objects.filter(is_active=True).values_list('name', flat=True))
    choices = [('', empty)] + [(p, p) for p in names]
    if current and current not in names:
        choices.append((current, current))
    field = form.fields[name]
    if not isinstance(field, forms.ChoiceField):
        form.fields[name] = field = forms.ChoiceField(label=field.label, required=field.required, help_text=field.help_text)
    field.choices = choices


class FillSelect(forms.Select):
    """A dropdown whose options carry data-fill='{"<field name>": value, ...}'. When one is picked,
    erp.js copies those values into the other boxes of the form (item -> job order, job order -> job card).
    Set `details` = {str(pk): {field name: value}} in the form's __init__."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.attrs['data-fill-select'] = '1'
        self.details = {}

    def create_option(self, name, value, *args, **kwargs):
        option = super().create_option(name, value, *args, **kwargs)
        values = self.details.get(str(value))
        if values:
            option['attrs']['data-fill'] = json.dumps(values)
        return option


class PartyChecksMixin:
    """GSTIN / PAN / PIN / phone checks shared by the Customer and Vendor forms.
    GSTIN carries the PAN in characters 3 to 12, so a blank PAN is filled from it."""
    def _pattern(self, name, regex, message):
        value = re.sub(r'\s', '', self.cleaned_data.get(name, '')).upper()
        if value and not re.fullmatch(regex, value):
            raise forms.ValidationError(message)
        return value

    def clean_gstin(self):
        return self._pattern('gstin', r'\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]',
                             'GSTIN is 15 characters, like 33ABCDE1234F1Z5.')

    def clean_pan(self):
        return self._pattern('pan', r'[A-Z]{5}\d{4}[A-Z]', 'PAN is 10 characters, like ABCDE1234F.')

    def clean_pincode(self):
        return self._pattern('pincode', r'\d{6}', 'PIN code is 6 digits.')

    def _phone(self, name):
        value = self.cleaned_data.get(name, '').strip()
        if value and not 10 <= len(re.sub(r'\D', '', value)) <= 13:
            raise forms.ValidationError('Enter a valid phone number (10 digits, country code optional).')
        return value

    def clean_phone(self):
        return self._phone('phone')

    def clean_alt_phone(self):
        return self._phone('alt_phone')

    def clean_credit_limit(self):
        value = self.cleaned_data.get('credit_limit')
        if value is not None and value < 0:
            raise forms.ValidationError('Cannot be below 0.')
        return value or 0

    def check_gstin_pan(self, data):
        gstin, pan = data.get('gstin'), data.get('pan')
        if gstin and not self.errors.get('gstin'):
            if not pan:
                data['pan'] = gstin[2:12]
            elif pan != gstin[2:12]:
                self.add_error('pan', 'Does not match the PAN inside the GSTIN.')
        return data
