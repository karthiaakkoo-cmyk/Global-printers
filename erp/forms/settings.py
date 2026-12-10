"""Business settings and rates."""
from django import forms
from django.core.files.uploadedfile import UploadedFile

from ..models import BusinessSettings
from ..models.core import MAX_LOGO_MB
from .common import DateInput


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
BUSINESS_FIELDS = ['business_name', 'phone', 'address', 'gstin', 'as_on_date', 'gst_percent', 'job_prefix',
                   'jobcard_prefix', 'fy_start_month', 'print_note_1', 'print_note_2', 'print_note_3']
RATE_FIELDS = ['paper_rate_per_kg', 'wastage_percent', 'plate_cost', 'printing_rate', 'make_ready',
               'lamination_rate', 'cutting_rate', 'folding_rate', 'binding_rate', 'design_cost', 'delivery_cost',
               'overhead_percent', 'profit_percent']


class SettingsForm(forms.ModelForm):
    class Meta:
        model = BusinessSettings
        fields = ['logo'] + BUSINESS_FIELDS + RATE_FIELDS
        widgets = {'as_on_date': DateInput()}

    def clean_logo(self):
        f = self.cleaned_data.get('logo')
        if isinstance(f, UploadedFile) and f.size > MAX_LOGO_MB * 1024 * 1024:   # only a new upload
            raise forms.ValidationError(f'Logo is too big. Keep it under {MAX_LOGO_MB} MB.')
        return f

    def business_fields(self):
        return [self[f] for f in BUSINESS_FIELDS]

    def rate_fields(self):
        return [self[f] for f in RATE_FIELDS]
