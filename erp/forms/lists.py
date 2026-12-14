"""Forms for the small Master Data lists (machines, operators, suppliers, ...).
One form per list. Each one is used by the generic list / create / edit pages in views/lists.py.
"""
import re
import json
from decimal import Decimal

from django.utils.html import format_html, format_html_join
from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.db.models import Q

from ..phones import protect_phones
from .common import PartyChecksMixin, paper_dropdown
from ..models import (CoverPaper, CoverRoute, CoverSize, CutSize, BusinessCategory, City, CostComponent, Finish, Product, ProductCategory, PaperType, ProductType, ProductSection, ProductSubCategory, Country, Department, District, IndustrySector, LeadProduct, LeadSource,
                      ItemCategory, ItemSection, ItemSubCategory, JobCardLayout, JobType, Machine, MachineType, Operator, OperatorType, OutsourceWorkType, Position, Region, State, StockItem, StockPlace, Supplier,
                      TeamMember)
from ..models import ZERO
from ..models.purchase import MAX_UPLOAD_MB

NAMED_FIELDS = ['name', 'order']   # Active / Inactive is changed on the list


def _named_form(model_class):
    """Form for a list that only has a name, an order and "In use"."""
    class Form(forms.ModelForm):
        class Meta:
            model = model_class
            fields = NAMED_FIELDS
    Form.__name__ = f'{model_class.__name__}Form'
    return Form


ACTIVE_CHOICES = [(True, 'Active'), (False, 'Inactive')]


class ProductTypeForm(forms.ModelForm):
    """Product type: name, description and Active / Inactive."""
    is_active = forms.TypedChoiceField(label='Status', choices=ACTIVE_CHOICES, initial=True,
                                       coerce=lambda v: v in (True, 'True'))

    class Meta:
        model = ProductType
        fields = ['name', 'description', 'is_active'] + [f for _, f, _ in ProductType.JOB_SECTIONS] + [
            'jc_paper_form', 'jc_cover_form', 'jc_cut_size', 'jc_route', 'route_default', 'job_types']
        labels = {'name': 'Product type name'}
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'Enter product type name'}),
                   'description': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Enter description'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Job types the job card's Job type dropdown lists for this type (none picked = all of them)
        from ..models import JobType
        jt = self.fields['job_types']
        jt.queryset = JobType.objects.filter(Q(is_active=True) | Q(pk__in=self.instance.job_types.all() if self.instance.pk else []))
        jt.widget = forms.SelectMultiple(attrs={'data-placeholder': 'All job types (pick to limit)'})
        jt.widget.choices = jt.choices
        # Which job card sections this type needs: Show / Hide
        for _, name, label in ProductType.JOB_SECTIONS:
            self.fields[name] = forms.TypedChoiceField(
                label=f'Job card: {label}', choices=[(True, 'Show'), (False, 'Hide')],
                coerce=lambda v: v in (True, 'True'), initial=True, required=False, empty_value=True)
        # Extra boxes from the paper Job Order Form (1st-4th copy, set)
        self.fields['jc_paper_form'] = forms.TypedChoiceField(
            label='Job card: paper form boxes', choices=[(False, 'Hide'), (True, 'Show')],
            coerce=lambda v: v in (True, 'True'), initial=False, required=False, empty_value=False,
            help_text='Show = the job card also asks 1st-4th copy and Set (Binding details)')
        # Extra box from the paper Cover Job Order Form (Multi / Single colour)
        self.fields['jc_cover_form'] = forms.TypedChoiceField(
            label='Job card: cover form boxes', choices=[(False, 'Hide'), (True, 'Show')],
            coerce=lambda v: v in (True, 'True'), initial=False, required=False, empty_value=False,
            help_text='Show = the job card also shows Cover details (size, paper, sheets, die)')
        # Cutting size (1/2, 1/4, 1/8 ...): the job card works out the full sheets to cut
        self.fields['jc_cut_size'] = forms.TypedChoiceField(
            label='Job card: Cutting size', choices=[(False, 'Hide'), (True, 'Show')],
            coerce=lambda v: v in (True, 'True'), initial=False, required=False, empty_value=False,
            help_text='Show = the job card asks the cutting size (Master > Cutting sizes) and shows the sheets to cut')
        # Work order: the departments in order, each desk's Done sends the job to the next
        self.fields['jc_route'] = forms.TypedChoiceField(
            label='Job card: Work order', choices=[(False, 'Hide'), (True, 'Show')],
            coerce=lambda v: v in (True, 'True'), initial=False, required=False, empty_value=False,
            help_text='Show = the job card asks the departments in order (instead of the Cutting ticks)')
        from ..models.products import COVER_STEPS
        self.fields['route_default'].widget = forms.TextInput(attrs={'data-route-pick': '1', 'data-steps': json.dumps(COVER_STEPS)})
        self.fields['route_default'].help_text = 'Filled in on a new job card of this type (it can be changed there)'

    def clean_route_default(self):
        from ..models.products import route_steps
        return ','.join(route_steps(self.cleaned_data.get('route_default')))


class JobCardLayoutForm(forms.Form):
    """Master > Job card layout: the order, names and Show / Hide of the job card's header boxes and Paper details
    columns for one Product type + Job type (erp.js editor on the hidden box)."""
    layout = forms.CharField(label='Job card layout', required=False,
                             widget=forms.HiddenInput(attrs={'data-jc-layout': '1'}),
                             help_text='Use ↑ ↓ to change the order, type a new name, untick to hide. '
                                       'Blank name = the usual name.')

    def __init__(self, *args, layout=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial['layout'] = json.dumps(self.editor_rows(layout))

    @staticmethod
    def editor_rows(raw):
        """Layout with the usual names and which boxes must show, for the editor."""
        data, out = JobCardLayout.normalize_layout(raw), {}
        for group, title, boxes in JobCardLayout.JC_GROUPS:
            known = {code: (name, must) for code, name, must, _ in boxes}
            out[group] = {'title': title, 'rows': [{**r, 'name': known[r['key']][0], 'must': known[r['key']][1]}
                                                   for r in data[group]]}
        return out

    def clean_layout(self):
        raw = self.cleaned_data.get('layout') or ''
        try:
            data = json.loads(raw) if raw else {}
        except ValueError:
            data = {}
        if isinstance(data, dict):        # the editor sends {group: {'rows': [...]}}
            data = {g: (v.get('rows') if isinstance(v, dict) else v) for g, v in data.items()}
        return JobCardLayout.normalize_layout(data)


class PaperTypeForm(forms.ModelForm):
    """Paper type: name, description and Active / Inactive."""
    is_active = forms.TypedChoiceField(label='Status', choices=ACTIVE_CHOICES, initial=True,
                                       coerce=lambda v: v in (True, 'True'))

    class Meta:
        model = PaperType
        fields = ['name', 'description', 'is_active']
        labels = {'name': 'Paper type name'}
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'e.g. Maplitho, Art card, Duplex board'}),
                   'description': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Enter description (GSM range, use ...)'})}


class CoverSizeForm(forms.ModelForm):
    """Cover size: how many covers one White / Buff and one Kraft sheet gives, and the die size."""
    is_active = forms.TypedChoiceField(label='Status', choices=ACTIVE_CHOICES, initial=True,
                                       coerce=lambda v: v in (True, 'True'))

    class Meta:
        model = CoverSize
        fields = ['name', 'ups_white', 'ups_kraft', 'die_size', 'order', 'is_active']
        labels = {'name': 'Cover size', 'ups_white': 'White / Buff sheet 58.5 x 91: covers per sheet',
                  'ups_kraft': 'Kraft sheet 91 x 117: covers per sheet'}
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'e.g. 9 x 4'}),
                   'die_size': forms.TextInput(attrs={'placeholder': 'e.g. 10.5 x 8.5'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ('ups_white', 'ups_kraft'):
            self.fields[name].widget.attrs.update({'min': '1', 'placeholder': 'e.g. 8 for 1/8'})


class CutSizeForm(forms.ModelForm):
    """Cutting size: name (1/8), pieces from one full sheet, and pieces across for the job card picture."""
    is_active = forms.TypedChoiceField(label='Status', choices=ACTIVE_CHOICES, initial=True,
                                       coerce=lambda v: v in (True, 'True'))

    class Meta:
        model = CutSize
        fields = ['name', 'ups', 'cols', 'order', 'is_active']
        labels = {'name': 'Cutting size'}
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'e.g. 1/8'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['ups'].widget.attrs.update({'min': '1', 'placeholder': 'e.g. 8'})
        self.fields['cols'].widget.attrs.update({'min': '1', 'placeholder': 'Auto'})

    def clean(self):
        data = super().clean()
        if data.get('ups') and data.get('cols') and data['cols'] > data['ups']:
            self.add_error('cols', 'Cannot be more than the pieces per sheet.')
        return data


class CoverRouteForm(forms.ModelForm):
    """Cover route: a ready-made Work order for Cover job cards (click the departments in order)."""
    is_active = forms.TypedChoiceField(label='Status', choices=ACTIVE_CHOICES, initial=True,
                                       coerce=lambda v: v in (True, 'True'))

    class Meta:
        model = CoverRoute
        fields = ['name', 'steps', 'is_default', 'order', 'is_active']
        labels = {'name': 'Route name'}
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'e.g. Cut first'}),
                   'steps': forms.TextInput(attrs={'data-route-pick': '1'})}

    def clean_steps(self):
        from ..models.products import route_steps
        steps = route_steps(self.cleaned_data.get('steps'))
        if not steps:
            raise forms.ValidationError('Click at least one department.')
        return ','.join(steps)


class CoverPaperForm(forms.ModelForm):
    """Cover paper: name and the sheet it is cut from (White / Buff 58.5 x 91 or Kraft 91 x 117)."""
    is_active = forms.TypedChoiceField(label='Status', choices=ACTIVE_CHOICES, initial=True,
                                       coerce=lambda v: v in (True, 'True'))

    class Meta:
        model = CoverPaper
        fields = ['name', 'sheet', 'order', 'is_active']
        labels = {'name': 'Cover paper'}
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'e.g. Kraft 70 gsm, Manila cover'})}


class JobTypeForm(forms.ModelForm):
    """Job type: name + Active / Inactive for each production desk it goes through."""
    class Meta:
        model = JobType
        fields = ['name'] + JobType.STAGES
        labels = {'name': 'Job type'}
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'Enter job type name'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in JobType.STAGES:
            self.fields[name] = forms.TypedChoiceField(
                label=self.fields[name].label, choices=ACTIVE_CHOICES, coerce=lambda v: v in (True, 'True'),
                initial=True, required=True)


class MachineTypeForm(forms.ModelForm):
    """Machine type: Multicolour offset, Paper cutting, Cover making ... and what its output is counted in."""
    class Meta:
        model = MachineType
        fields = ['name', 'work_kind', 'output_unit', 'order']
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'e.g. Single colour offset'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ('work_kind', 'output_unit'):
            self.fields[name].required = False

    def clean(self):
        data = super().clean()
        data['work_kind'] = data.get('work_kind') or MachineType.PRINTING  # the "+" sends only a name
        data['output_unit'] = data.get('output_unit') or MachineType.COPIES
        return data


class OutsourceWorkTypeForm(forms.ModelForm):
    """Outsource work type: Plate (CTP), Lamination, Binding ... what it is counted in, usual days, vendor, rate."""
    class Meta:
        model = OutsourceWorkType
        fields = ['name', 'unit', 'usual_days', 'vendor', 'rate', 'note', 'order']
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'e.g. Plate (CTP)'}),
                   'note': forms.TextInput(attrs={'placeholder': 'e.g. Send the PDF on WhatsApp'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        current = self.instance.vendor_id
        vendor = self.fields['vendor']
        vendor.queryset = Supplier.objects.filter(
            Q(is_active=True, vendor_type=Supplier.JOB_WORK) | Q(pk=current))
        vendor.empty_label = 'Any job work vendor'
        for name in ('unit', 'usual_days', 'rate'):
            self.fields[name].required = False   # the "+" sends only a name
        self.fields['rate'].widget.attrs.update({'step': 'any', 'min': '0'})
        self.fields['usual_days'].widget.attrs['min'] = '0'

    def clean_name(self):
        name = ' '.join(self.cleaned_data['name'].split())
        if OutsourceWorkType.objects.filter(name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(f'{name} is already in the list.')
        return name

    def clean(self):
        data = super().clean()
        data['unit'] = data.get('unit') or OutsourceWorkType.COPIES
        if data.get('usual_days') is None and 'usual_days' not in self.errors:
            data['usual_days'] = 1
        if data.get('rate') is None and 'rate' not in self.errors:
            data['rate'] = ZERO
        if data.get('rate') is not None and data['rate'] < 0:
            self.add_error('rate', 'Cannot be below 0.')
        return data


class MachineForm(forms.ModelForm):
    """Machine creation: basic, what it can do, capacity, upkeep."""
    class Meta:
        model = Machine
        fields = ['name', 'machine_type', 'make', 'model_no', 'serial_no',
                  'colours', 'plate_kinds', 'coating_unit', 'max_sheet_size', 'min_sheet_size', 'min_gsm', 'max_gsm',
                  'speed_per_hour', 'day_target',
                  'purchase_date', 'last_service', 'next_service', 'service_contact', 'note',
                  'order']
        labels = {'name': 'Machine name'}
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. AB Dick, Multicolour, Cover machine 1'}),
            'make': forms.TextInput(attrs={'placeholder': 'Heidelberg, AB Dick ...', 'list': 'makeNames'}),
            'model_no': forms.TextInput(attrs={'placeholder': 'e.g. SM 74'}),
            'max_sheet_size': forms.TextInput(attrs={'placeholder': 'e.g. 20 x 30', 'list': 'sheetSizes'}),
            'min_sheet_size': forms.TextInput(attrs={'placeholder': 'e.g. 10 x 15', 'list': 'sheetSizes'}),
            'colours': forms.NumberInput(attrs={'min': '1', 'max': '12', 'placeholder': 'e.g. 4'}),
            'min_gsm': forms.NumberInput(attrs={'min': '1', 'placeholder': 'e.g. 57'}),
            'max_gsm': forms.NumberInput(attrs={'min': '1', 'placeholder': 'e.g. 350'}),
            'speed_per_hour': forms.NumberInput(attrs={'min': '0', 'placeholder': 'e.g. 5000'}),
            'day_target': forms.NumberInput(attrs={'min': '0', 'placeholder': 'e.g. 20000'}),
            'purchase_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'last_service': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'next_service': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'service_contact': forms.TextInput(attrs={'placeholder': 'Name and phone'}),
            'note': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Anything to remember about this machine'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['machine_type'].queryset = MachineType.objects.filter(
            Q(is_active=True) | Q(pk=self.instance.machine_type_id))
        self.fields['machine_type'].empty_label = 'Select machine type'

    def clean(self):
        data = super().clean()
        low, high = data.get('min_gsm'), data.get('max_gsm')
        if low and high and low > high:
            self.add_error('max_gsm', 'Max GSM is below min GSM.')
        last, due = data.get('last_service'), data.get('next_service')
        if last and due and due < last:
            self.add_error('next_service', 'Next service is before the last service.')
        return data


OperatorTypeForm = _named_form(OperatorType)
StockPlaceForm = _named_form(StockPlace)
LeadSourceForm = _named_form(LeadSource)
LeadProductForm = _named_form(LeadProduct)
TeamMemberForm = _named_form(TeamMember)
ItemSectionForm = _named_form(ItemSection)
PositionForm = _named_form(Position)
DepartmentForm = _named_form(Department)
BusinessCategoryForm = _named_form(BusinessCategory)
IndustrySectorForm = _named_form(IndustrySector)
CountryForm = _named_form(Country)
StateForm = _named_form(State)
DistrictForm = _named_form(District)
RegionForm = _named_form(Region)
CityForm = _named_form(City)


class OperatorForm(forms.ModelForm):
    """Operator creation: who, type, machines, work and wage, contact."""
    class Meta:
        model = Operator
        fields = ['name', 'operator_type', 'mobile', 'alt_mobile', 'machines', 'shift', 'skill',
                  'joining_date', 'experience_years', 'wage_type', 'wage_rate', 'address', 'emergency_name',
                  'emergency_phone', 'note']
        labels = {'name': 'Operator name'}
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Mahesh'}),
            'mobile': forms.TextInput(attrs={'placeholder': '98765 43210', 'inputmode': 'tel'}),
            'alt_mobile': forms.TextInput(attrs={'placeholder': 'Optional', 'inputmode': 'tel'}),
            'machines': forms.SelectMultiple(attrs={'data-placeholder': 'Select machines (pick one or more)'}),
            'joining_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'address': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Door no., street, area, town'}),
            'emergency_name': forms.TextInput(attrs={'placeholder': 'e.g. wife / father'}),
            'emergency_phone': forms.TextInput(attrs={'inputmode': 'tel'}),
            'note': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Anything to remember'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        current = getattr(self.instance, 'operator_type_id', None)
        self.fields['operator_type'].queryset = OperatorType.objects.filter(Q(is_active=True) | Q(pk=current))
        self.fields['operator_type'].empty_label = 'Select operator type'
        chosen = list(self.instance.machines.values_list('pk', flat=True)) if self.instance.pk else []
        self.fields['machines'].queryset = Machine.objects.filter(Q(is_active=True) | Q(pk__in=chosen))
        for name in ('shift', 'skill', 'wage_type'):
            self.fields[name].required = False
        for name in ('experience_years', 'wage_rate'):
            self.fields[name].required = False
            self.fields[name].widget.attrs.update({'step': 'any', 'min': '0'})
        protect_phones(self, 'mobile', 'alt_mobile', 'emergency_phone')

    def _phone(self, name):
        value = self.cleaned_data.get(name, '').strip()
        if value and not 10 <= len(re.sub(r'\D', '', value)) <= 13:
            raise forms.ValidationError('Enter a valid mobile number (10 digits, country code optional).')
        return value

    def clean_mobile(self):
        return self._phone('mobile')

    def clean_alt_mobile(self):
        return self._phone('alt_mobile')

    def clean_emergency_phone(self):
        return self._phone('emergency_phone')

    def clean(self):
        data = super().clean()
        defaults = {'shift': Operator.GENERAL, 'skill': Operator.SKILLED, 'wage_type': Operator.DAILY,
                    'experience_years': 0, 'wage_rate': 0}
        for name, default in defaults.items():
            if name not in self.errors and not data.get(name):
                data[name] = default
        for name in ('experience_years', 'wage_rate'):
            if data.get(name) is not None and data[name] < 0:
                self.add_error(name, 'Cannot be below 0.')
        return data


class SupplierForm(PartyChecksMixin, forms.ModelForm):
    """Vendor creation: basic, contact, address, tax, bank and terms."""
    LIST_FIELDS = {'category': (ItemCategory, 'Select main supply'), 'city': (City, 'Select city'),
                   'district': (District, 'Select district'),
                   'state': (State, 'Select state'), 'country': (Country, 'Select country')}

    class Meta:
        model = Supplier
        fields = ['name', 'vendor_type', 'category', 'contact_person', 'phone', 'alt_phone', 'email',
                  'address', 'city', 'district', 'state', 'country', 'pincode', 'gstin', 'pan',
                  'credit_days', 'credit_limit', 'bank_name', 'account_name', 'account_no', 'ifsc', 'upi_id',
                  'note', 'image', 'document']
        labels = {'name': 'Vendor name'}
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Paper Mart'}),
            'contact_person': forms.TextInput(attrs={'placeholder': 'Who you talk to'}),
            'phone': forms.TextInput(attrs={'placeholder': '98765 43210', 'inputmode': 'tel'}),
            'alt_phone': forms.TextInput(attrs={'placeholder': 'Optional', 'inputmode': 'tel'}),
            'email': forms.EmailInput(attrs={'placeholder': 'accounts@vendor.com'}),
            'address': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Door no., street, area'}),
            'pincode': forms.TextInput(attrs={'placeholder': '6 digits', 'inputmode': 'numeric'}),
            'gstin': forms.TextInput(attrs={'placeholder': '33ABCDE1234F1Z5', 'style': 'text-transform: uppercase'}),
            'pan': forms.TextInput(attrs={'placeholder': 'Filled from GSTIN', 'style': 'text-transform: uppercase'}),
            'ifsc': forms.TextInput(attrs={'placeholder': 'SBIN0001234', 'style': 'text-transform: uppercase'}),
            'upi_id': forms.TextInput(attrs={'placeholder': 'name@bank'}),
            'note': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Anything to remember about this vendor'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, (model, empty) in self.LIST_FIELDS.items():
            current = getattr(self.instance, f'{name}_id', None)
            self.fields[name].queryset = model.objects.filter(Q(is_active=True) | Q(pk=current))
            self.fields[name].empty_label = empty
        self.fields['credit_limit'].widget.attrs.update({'step': 'any', 'min': '0'})
        self.fields['vendor_type'].required = False
        self.fields['credit_limit'].required = False
        protect_phones(self, 'phone', 'alt_phone')

    def clean_vendor_type(self):
        return self.cleaned_data.get('vendor_type') or Supplier.MATERIAL

    def _small_file(self, name):
        f = self.cleaned_data.get(name)
        if isinstance(f, UploadedFile) and f.size > MAX_UPLOAD_MB * 1024 * 1024:   # only a new upload
            raise forms.ValidationError(f'File is too big. Keep it under {MAX_UPLOAD_MB} MB.')
        return f

    def clean_image(self):
        return self._small_file('image')

    def clean_document(self):
        return self._small_file('document')

    def clean_ifsc(self):
        return self._pattern('ifsc', r'[A-Z]{4}0[A-Z0-9]{6}', 'IFSC is 11 characters, like SBIN0001234.')

    def clean(self):
        return self.check_gstin_pan(super().clean())


class ParentSelect(forms.Select):
    """A dropdown whose options carry data-parent="<id of the row above>", so erp.js can show only
    the categories of the chosen section and the sub-categories of the chosen category."""
    def __init__(self, *args, parent_field='', **kwargs):
        super().__init__(*args, **kwargs)
        self.parent_field = parent_field
        self.parents = {}

    def create_option(self, name, value, *args, **kwargs):
        option = super().create_option(name, value, *args, **kwargs)
        parent = self.parents.get(str(value))
        if parent:
            option['attrs']['data-parent'] = str(parent)
        return option


def _active(model, current):
    return model.objects.filter(Q(is_active=True) | Q(pk=current))


class ItemCategoryForm(forms.ModelForm):
    """Category inside a section: Paper -> Copier paper."""
    class Meta:
        model = ItemCategory
        fields = ['section', 'name', 'order']
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'e.g. Copier paper'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields['section']
        field.queryset = _active(field.queryset.model, self.instance.section_id)
        field.empty_label = 'Select section'


class ProductCategoryForm(ItemCategoryForm):
    """Item (what you sell) category inside a section: Covers and envelopes -> Kraft cover."""
    class Meta(ItemCategoryForm.Meta):
        model = ProductCategory
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'e.g. Kraft cover'})}


class ItemSubCategoryForm(forms.ModelForm):
    """Sub-category inside a category: Copier paper -> A4."""
    class Meta:
        model = ItemSubCategory
        fields = ['category', 'name', 'order']
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'e.g. A4'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields['category']
        field.queryset = _active(field.queryset.model, self.instance.category_id).select_related('section')
        field.label_from_instance = lambda c: f'{c.section} › {c.name}' if c.section_id else c.name
        field.empty_label = 'Select category'

    def clean(self):
        data = super().clean()
        name, category = (data.get('name') or '').strip(), data.get('category')
        if name and category:
            clash = self._meta.model.objects.filter(category=category, name__iexact=name).exclude(pk=self.instance.pk)
            if clash.exists():
                self.add_error('name', f'{category} already has "{name}".')
        return data


class ProductSubCategoryForm(ItemSubCategoryForm):
    """Item (what you sell) sub-category inside a category: Kraft cover -> Plain, Printed."""
    class Meta(ItemSubCategoryForm.Meta):
        model = ProductSubCategory
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'e.g. Printed'})}


TREE_WIDGETS = {'section': ParentSelect(), 'category': ParentSelect(parent_field='section'),
                'sub_category': ParentSelect(parent_field='category')}


class TreeFieldsMixin:
    """Section > Category > Sub-category dropdowns that filter each other (erp.js "Linked dropdowns"),
    for consumables and for items. The form needs fields section, category, sub_category."""
    def setup_tree(self):
        inst = self.instance
        fields = {name: self.fields[name] for name in ('section', 'category', 'sub_category')}
        for name, empty in (('section', 'Select section'), ('category', 'Select category'),
                            ('sub_category', 'Select sub-category')):
            field = fields[name]
            field.queryset = _active(field.queryset.model, getattr(inst, f'{name}_id'))
            field.empty_label = empty
        fields['category'].widget.parents = {str(c.pk): c.section_id for c in fields['category'].queryset}
        fields['sub_category'].widget.parents = {str(s.pk): s.category_id for s in fields['sub_category'].queryset}
        for name in ('category', 'sub_category'):
            widget = fields[name].widget
            widget.attrs['data-parent-select'] = f'id_{widget.parent_field}'

    def clean_tree(self, data):
        """Fill the levels above from the one picked, then check they belong together."""
        section, category, sub = data.get('section'), data.get('category'), data.get('sub_category')
        if sub and not category:
            data['category'] = category = sub.category
        if category and not section and category.section_id:
            data['section'] = section = category.section
        if sub and category and sub.category_id != category.pk:
            self.add_error('sub_category', f'"{sub}" is not under {category}.')
        if category and section and category.section_id and category.section_id != section.pk:
            self.add_error('category', f'"{category}" is not under {section}.')
        return data


class StockItemForm(TreeFieldsMixin, forms.ModelForm):
    """Consumable creation (paper, board, ink, plate, chemical, blanket, gum ...): details,
    group (section > category > sub-category), paper / board details, tax and rates, stock."""
    class Meta:
        model = StockItem
        fields = ['code', 'description', 'section', 'category', 'sub_category', 'unit', 'machine',
                  'brand', 'gsm', 'size', 'colour', 'weight_kg', 'pack_unit', 'sheets_per_pack',
                  'hsn_code', 'gst_percent', 'rate', 'sale_rate',
                  'keep_stock', 'opening_stock', 'reorder_level', 'order']
        widgets = {
            'code': forms.TextInput(attrs={'placeholder': 'e.g. A4-TNPL-80'}),
            'description': forms.TextInput(attrs={'placeholder': 'e.g. A4 TNPL 80 GSM'}),
            'unit': forms.TextInput(attrs={'placeholder': 'kg, ream, sheets, packet ...', 'list': 'unitNames'}),
            'hsn_code': forms.TextInput(attrs={'placeholder': 'e.g. 4802'}),
            'brand': forms.TextInput(attrs={'placeholder': 'TNPL, SPB, Wesco ...', 'list': 'brandNames'}),
            'gsm': forms.NumberInput(attrs={'placeholder': 'e.g. 80', 'min': '1'}),
            'size': forms.TextInput(attrs={'placeholder': 'A4, Legal, D/Demy ...', 'list': 'sizeNames'}),
            'colour': forms.TextInput(attrs={'placeholder': 'White, Yellow ...', 'list': 'colourNames'}),
            'weight_kg': forms.NumberInput(attrs={'placeholder': 'e.g. 18.6', 'step': 'any', 'min': '0'}),
            'pack_unit': forms.TextInput(attrs={'placeholder': 'packet, ream, bundle', 'list': 'packNames'}),
            'sheets_per_pack': forms.NumberInput(attrs={'placeholder': 'e.g. 500', 'min': '1'}),
            **TREE_WIDGETS,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        inst = self.instance
        self.setup_tree()
        for name in ('opening_stock', 'reorder_level', 'rate', 'sale_rate', 'gst_percent'):
            self.fields[name].widget.attrs.update({'step': 'any', 'min': '0'})
        self.fields['machine'].queryset = Machine.objects.filter(Q(is_active=True) | Q(pk=inst.machine_id))
        self.fields['machine'].empty_label = 'Any machine'

    def clean(self):
        return self.clean_tree(super().clean())

    def clean_brand(self):
        return self.cleaned_data['brand'].strip()

    def clean_gst_percent(self):
        gst = self.cleaned_data['gst_percent']
        if gst is not None and not 0 <= gst <= 100:
            raise forms.ValidationError('GST % must be between 0 and 100.')
        return gst

    def clean_hsn_code(self):
        return self.cleaned_data['hsn_code'].strip().upper()

    def clean_code(self):
        return self.cleaned_data['code'].strip().upper()


ProductSectionForm = _named_form(ProductSection)
FinishForm = _named_form(Finish)


class PriceListWidget(forms.Widget):
    """Rows of "Up to copies" + "Price ₹" boxes (the item's price slabs). Posted as <name>_qty / <name>_price lists."""
    ROWS = 5

    def value_from_datadict(self, data, files, name):
        return list(zip(data.getlist(f'{name}_qty'), data.getlist(f'{name}_price')))

    def value_omitted_from_data(self, data, files, name):
        return f'{name}_qty' not in data

    def render(self, name, value, attrs=None, renderer=None):
        rows = [[str(u), str(p)] for u, p in (value or [])]
        rows += [['', '']] * max(self.ROWS - len(rows), 2)
        cells = format_html_join(
            '', '<div class="pl-row"><input type="number" name="{0}_qty" value="{1}" min="1" placeholder="e.g. 1000" '
                'aria-label="Up to copies, row {3}"><input type="number" name="{0}_price" value="{2}" min="0" step="any" '
                'placeholder="₹ for the lot" aria-label="Price, row {3}"></div>',
            ((name, u, p, n) for n, (u, p) in enumerate(rows, 1)))
        return format_html('<div class="price-list" id="id_{}"><div class="pl-row pl-head"><span>Up to copies</span>'
                           '<span>Price ₹ for the lot</span></div>{}</div>', name, cells)


class PriceListField(forms.Field):
    widget = PriceListWidget

    def prepare_value(self, value):
        return value

    def to_python(self, value):
        slabs, seen = [], set()
        for n, (qty, price) in enumerate(value or [], 1):
            qty, price = str(qty).replace(',', '').strip(), str(price).replace(',', '').strip()
            if not qty and not price:
                continue
            if not qty or not price:
                raise forms.ValidationError(f'Row {n}: type both the copies and the price.')
            try:
                qty, price = int(qty), Decimal(price)
            except (ValueError, ArithmeticError):
                raise forms.ValidationError(f'Row {n}: type numbers only.')
            if qty < 1 or price < 0:
                raise forms.ValidationError(f'Row {n}: copies must be 1 or more and the price 0 or more.')
            if qty in seen:
                raise forms.ValidationError(f'{qty} copies is typed twice.')
            seen.add(qty)
            slabs.append([qty, f'{price:.2f}'])
        return sorted(slabs)


class ProductForm(TreeFieldsMixin, forms.ModelForm):
    """Item creation (what you make and sell): details, group (section > category > sub-category),
    how it is made, selling. The code (IT-0001) is given on save."""
    class Meta:
        model = Product
        fields = ['name', 'section', 'category', 'sub_category', 'size', 'paper', 'gsm', 'gsm_unit', 'colours', 'sides', 'finishing', 'machine',
                  'unit', 'pack_qty', 'hsn_code', 'gst_percent', 'sale_rate',
                  'note', 'order']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Kraft cover'}),
            'size': forms.TextInput(attrs={'placeholder': '10.5 x 4.5, A4, 1/8 demy ...', 'list': 'sizeNames'}),
            'gsm': forms.NumberInput(attrs={'placeholder': 'e.g. 80', 'min': '1'}),
            'gsm_unit': forms.Select(attrs={'data-no-search': '', 'class': 'gsm-unit', 'aria-label': 'GSM unit'}),
            'unit': forms.TextInput(attrs={'placeholder': 'pcs, book, pad, box ...', 'list': 'unitNames'}),
            'pack_qty': forms.NumberInput(attrs={'placeholder': 'e.g. 250', 'min': '1'}),
            'hsn_code': forms.TextInput(attrs={'placeholder': 'e.g. 4817'}),
            'note': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Anything to remember about this item'}),
            **TREE_WIDGETS,
        }

    def clean_gsm_unit(self):
        return self.cleaned_data.get('gsm_unit') or 'gsm'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        inst = self.instance
        self.fields['gsm_unit'].required = False          # blank = gsm
        self.setup_tree()
        paper_dropdown(self, 'Select paper / board')
        self.fields['machine'].queryset = Machine.objects.filter(Q(is_active=True) | Q(pk=inst.machine_id))
        self.fields['machine'].empty_label = 'Any machine'
        ticked = list(inst.finishing.values_list('pk', flat=True)) if inst.pk else []
        self.fields['finishing'].queryset = Finish.objects.filter(Q(is_active=True) | Q(pk__in=ticked))
        self.fields['finishing'].widget.attrs['data-placeholder'] = 'No finishing (pick one or more)'
        for name in ('colours', 'sides', 'gst_percent', 'sale_rate'):
            self.fields[name].required = False
        for name in ('gst_percent', 'sale_rate'):
            self.fields[name].widget.attrs.update({'step': 'any', 'min': '0'})
        self.fields['name'].help_text = 'Without the size (the size has its own box): one name can have many sizes'
        self.fields['order'].required = False            # blank = after the last item
        self.fields['order'].help_text = 'Place in the item lists (blank = at the end)'

    def clean_name(self):
        return ' '.join(self.cleaned_data['name'].split())

    def clean_size(self):
        """'9x4', '9 X 4', '9*4' -> '9 x 4' (one way of writing a size)."""
        size = ' '.join((self.cleaned_data.get('size') or '').split())
        m = re.fullmatch(r'(\d+(?:\.\d+)?)\s*[xX×*]\s*(\d+(?:\.\d+)?)', size)
        return f'{m.group(1)} x {m.group(2)}' if m else size

    def clean_order(self):
        order = self.cleaned_data.get('order')
        if order is None:
            last = Product.objects.exclude(pk=self.instance.pk).order_by('-order').values_list('order', flat=True).first()
            order = (last or 0) + 1
        return order

    def _check_same_item(self, data):
        """Same name + size is the same item, however it is typed ('Kraft cover 9 x 6' with no size =
        'Kraft cover' + size 9 x 6)."""
        name = data.get('name')
        if not name or {'name', 'size'} & set(self.errors):
            return
        key = ''.join(str(Product(name=name, size=data.get('size') or '')).split()).lower()
        for other in Product.objects.exclude(pk=self.instance.pk).only('name', 'size'):
            if ''.join(str(other).split()).lower() == key:
                self.add_error('name', f'{other} is already in your items.')
                return

    def clean(self):
        data = self.clean_tree(super().clean())
        self._check_same_item(data)
        defaults = {'colours': Product.SINGLE, 'sides': Product.ONE_SIDE, 'gst_percent': Decimal('18'),
                    'sale_rate': Decimal('0')}
        for name, default in defaults.items():
            if name not in self.errors and data.get(name) in (None, ''):
                data[name] = default
        gst = data.get('gst_percent')
        if gst is not None and not 0 <= gst <= 100:
            self.add_error('gst_percent', 'GST % must be between 0 and 100.')
        if data.get('sale_rate') is not None and data['sale_rate'] < 0:
            self.add_error('sale_rate', 'Cannot be below 0.')
        return data

    def clean_hsn_code(self):
        return self.cleaned_data['hsn_code'].strip().upper()

class CostComponentForm(forms.ModelForm):
    class Meta:
        model = CostComponent
        fields = ['name', 'amount', 'charged_per', 'order']
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'e.g. Die cutting'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['amount'].widget.attrs.update({'step': 'any', 'min': '0'})

    def clean_amount(self):
        amount = self.cleaned_data['amount']
        if amount is not None and amount < 0:
            raise forms.ValidationError('Cannot be below 0.')
        return amount
