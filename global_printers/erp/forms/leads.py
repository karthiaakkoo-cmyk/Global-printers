"""Leads & Repeat Customer Kit: lead form and the three lists."""
from django import forms
from django.db.models import Q

from django.forms import inlineformset_factory

from ..models import (BusinessCategory, City, Country, District, IndustrySector, Lead, LeadContact, LeadEmail, LeadProduct,
                      LeadSource, Position, Region, State, TeamMember)
from ..phones import protect_phones
from .common import DateInput


# --------------------------------------------------------------------------
# Leads & Repeat Customer Kit
# --------------------------------------------------------------------------
# Dropdowns that come from a Master Data list (field, model). Each has a "+" to add a new entry.
LIST_FIELDS = [('source', LeadSource), ('wants', LeadProduct), ('handled_by', TeamMember), ('position', Position),
               ('business_category', BusinessCategory), ('industry', IndustrySector), ('country', Country),
               ('state', State), ('district', District), ('region', Region), ('city', City)]


class LeadForm(forms.ModelForm):
    class Meta:
        model = Lead
        fields = ['date', 'name', 'company', 'phone', 'email', 'city', 'source', 'wants', 'expected_value',
                  'handled_by', 'next_follow_up', 'note', 'position', 'business_category', 'industry', 'address',
                  'country', 'state', 'district', 'region', 'zip_code', 'gstin', 'description']
        widgets = {
            'date': DateInput(),
            'next_follow_up': DateInput(),
            'name': forms.TextInput(attrs={'placeholder': 'Enter name', 'list': 'customerNames'}),
            'company': forms.TextInput(attrs={'placeholder': 'Enter company name'}),
            'phone': forms.TextInput(attrs={'placeholder': 'Enter phone number', 'inputmode': 'tel'}),
            'email': forms.EmailInput(attrs={'placeholder': 'Enter email'}),
            'address': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Enter address'}),
            'zip_code': forms.TextInput(attrs={'placeholder': 'Enter zip code', 'inputmode': 'numeric'}),
            'gstin': forms.TextInput(attrs={'placeholder': 'Enter GSTIN'}),
            'description': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Enter description'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only list entries "in use" (plus the one already on this lead)
        for name, model in LIST_FIELDS:
            current = getattr(self.instance, f'{name}_id', None)
            self.fields[name].queryset = model.objects.filter(Q(is_active=True) | Q(pk=current))
        self.fields['expected_value'].widget.attrs.update({'step': 'any', 'min': '0'})
        for name, model in LIST_FIELDS:
            self.fields[name].empty_label = f'Select {self.fields[name].label.lower()}'
        protect_phones(self, 'phone')

    def clean_gstin(self):
        return self.cleaned_data['gstin'].strip().upper()

    def clean(self):
        data = super().clean()
        if self.instance.stage in Lead.CLOSED:
            data['next_follow_up'] = None  # closed leads need no call (stage is changed on the Leads list)
        return data


# Secondary contacts and e-mails (added with the "+ Add" button on the lead form)
class LeadContactForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        protect_phones(self, 'phone')


LeadContactFormSet = inlineformset_factory(
    Lead, LeadContact, form=LeadContactForm, fields=['name', 'phone'], extra=0, can_delete=True,
    widgets={'name': forms.TextInput(attrs={'placeholder': 'Name'}),
             'phone': forms.TextInput(attrs={'placeholder': 'Phone number', 'inputmode': 'tel'})})
LeadEmailFormSet = inlineformset_factory(
    Lead, LeadEmail, fields=['name', 'email'], extra=0, can_delete=True,
    widgets={'name': forms.TextInput(attrs={'placeholder': 'Name'}),
             'email': forms.EmailInput(attrs={'placeholder': 'Email'})})
