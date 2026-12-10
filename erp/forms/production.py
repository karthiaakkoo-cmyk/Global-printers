"""Job Card & Delivery Kit: job cards, machines, operators."""
import re
from decimal import Decimal

from django import forms
from django.db.models import Q
from django.core.files.uploadedfile import UploadedFile

from .jobs import active_customers
from ..models import CustomerInward, JobCard, JobMaterial, JobOrder, JobType, ProductType, StockItem
from ..models.outsource import MAX_DESIGN_MB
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
        'machine': item.machine_id if item and item.machine_id else '',   # the item's usual machine
        'job_kind': job.job_kind_id or '', 'product_type': job.product_type_id or '',
    }


class JobMaterialForm(forms.ModelForm):
    """One row of "Materials needed" on the job card: consumable + qty."""
    class Meta:
        model = JobMaterial
        fields = ['item', 'qty']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        current = self.instance.item_id
        self.fields['item'].queryset = StockItem.objects.filter(Q(is_active=True) | Q(pk=current))
        self.fields['item'].label_from_instance = lambda x: f'{x.description} ({x.unit})'
        self.fields['item'].empty_label = 'Pick material'
        self.fields['qty'].widget.attrs.update({'step': 'any', 'min': '0', 'placeholder': 'Qty'})
        if self.instance.pk:          # 120 not 120.000
            self.initial['qty'] = f'{self.instance.qty.normalize():f}'
        if self.instance.pk and self.instance.is_issued_any:   # already given out: undo the issue first
            for f in self.fields.values():
                f.disabled = True

    def clean_qty(self):
        qty = self.cleaned_data.get('qty')
        if qty is not None and qty <= 0:
            raise forms.ValidationError('Must be more than 0.')
        return qty


class BaseMaterialFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        for f in self.forms:
            if self.can_delete and self._should_delete_form(f) and f.instance.pk and f.instance.is_issued_any:
                f.add_error(None, f'{f.instance.item.description} is already issued. Undo the issue first.')


JobMaterialFormSet = forms.inlineformset_factory(
    JobCard, JobMaterial, form=JobMaterialForm, formset=BaseMaterialFormSet, extra=3, can_delete=True)


class RequirementForm(JobMaterialForm):
    """Material requirement entry row: particulars, material, copies, ups / sheet, wastage % -> total req
    (worked out when copies and ups are given; can be typed instead)."""
    class Meta:
        model = JobMaterial
        fields = ['particulars', 'item', 'copies', 'ups', 'waste_pct', 'qty']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['qty'].required = False
        self.fields['qty'].widget.attrs['placeholder'] = 'Auto'
        self.fields['particulars'].widget.attrs['placeholder'] = 'e.g. Inner pages'
        for name in ('copies', 'ups'):
            self.fields[name].widget.attrs.update({'min': '1', 'step': '1'})
        self.fields['waste_pct'].widget.attrs.update({'min': '0', 'step': 'any', 'placeholder': '0'})
        if self.instance.pk and self.instance.waste_pct is not None:
            self.initial['waste_pct'] = f'{self.instance.waste_pct.normalize():f}'

    def clean(self):
        data = super().clean()
        if data.get('qty') is None and 'qty' not in self.errors:
            auto = JobMaterial.required(data.get('copies'), data.get('ups'), data.get('waste_pct'))
            if auto:
                data['qty'] = auto
            elif data.get('item'):
                self.add_error('qty', 'Type the total, or give copies and ups.')
        if data.get('waste_pct') is not None and data['waste_pct'] < 0:
            self.add_error('waste_pct', 'Cannot be below 0.')
        return data

    def clean_qty(self):
        qty = self.cleaned_data.get('qty')
        if qty is not None and qty <= 0:
            raise forms.ValidationError('Must be more than 0.')
        return qty


RequirementFormSet = forms.inlineformset_factory(
    JobCard, JobMaterial, form=RequirementForm, formset=BaseMaterialFormSet, extra=1, can_delete=True)


# Boxes from the paper Job Order Form
TICK_FIELDS = ['order_type', 'paper_size', 'sides', 'matter', 'job_type', 'plate_type', 'numbering']
PAPER_FORM_FIELDS = ['contact_no', 'colour', 'size', 'gsm', 'plates', 'paper_details', 'sheets',
                     'copy_1', 'copy_2', 'copy_3', 'copy_4', 'binding_set', 'total_amount', 'advance'] + TICK_FIELDS


class JobCardForm(forms.ModelForm):
    binding_works = forms.MultipleChoiceField(
        label='Binding work', required=False,
        choices=[w for w in JobCard.BINDING_WORKS if w[0] != JobCard.NO_BINDING],
        widget=forms.SelectMultiple(attrs={'data-placeholder': 'Pick all the work this job needs'}),
        help_text='Pick all that apply, e.g. Numbering + Perforation + Book binding. The Binding screen shows them.')
    job_order = JobOrderLinkField(queryset=JobOrder.objects.none(), required=False, label='Quotation (optional)',
                                  widget=FillSelect(),
                                  help_text='Pick one: customer, job, copies, size, paper and amount fill in from it.')

    class Meta:
        model = JobCard
        fields = ['date', 'customer', 'job_order', 'job', 'product_type', 'job_kind', 'processing_type', 'planned_qty', 'good_qty',
                  'waste_qty', 'hours', 'needed_by', 'notes', 'binding_works', 'binding_note'] + [
                  f for f in PAPER_FORM_FIELDS if f not in ('order_type', 'plates')] + ['attachment']   # not asked: Type (new cards are B to C), plates
        labels = {'job': 'Job name', 'planned_qty': 'No. of copies', 'customer': 'Name / company name'}
        widgets = {
            'date': DateInput(),
            'needed_by': DateInput(),
            'notes': forms.Textarea(attrs={'rows': 3}),
            'paper_details': forms.Textarea(attrs={'rows': 1, 'placeholder': 'e.g. Royal blue, 30 pad, Vasavi 80 gsm'}),
            'binding_note': forms.TextInput(attrs={'placeholder': 'e.g. 50 x 2 set, numbering 5001-7000, tag holes'}),
            **{name: forms.RadioSelect for name in TICK_FIELDS},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from ..calc.reports import jobs_with_received
        jobs = jobs_with_received().select_related('customer', 'item').order_by('-number')
        self.fields['job_order'].queryset = jobs
        self.fields['job_order'].widget.details = {str(j.pk): job_order_details(j) for j in jobs}
        # Quotation is not shown on the form: it stays as a hidden link, set by "Make job card"
        # from a quotation (?job=) or already on the card, so nothing is lost on save.
        details = self.fields['job_order'].widget.details
        self.fields['job_order'].widget = forms.HiddenInput()
        self.fields['job_order'].widget.details = details
        self._job_dropdown(jobs)
        active_customers(self)
        # Only job types / product types "in use" (plus the one already on this card).
        # Machine and operator are not on this form (a card from a quotation takes the item's usual machine, see save).
        for name, model in (('job_kind', JobType), ('product_type', ProductType)):
            current = getattr(self.instance, f'{name}_id', None)
            self.fields[name].queryset = model.objects.filter(Q(is_active=True) | Q(pk=current))
        self.fields['hours'].widget.attrs.update({'step': '0.1', 'min': '0'})
        for name in ('planned_qty', 'good_qty', 'waste_qty'):
            self.fields[name].widget.attrs['min'] = '0'
        for name in ('total_amount', 'advance'):
            self.fields[name].required = False          # blank = ₹0 (see clean)
            self.fields[name].widget.attrs.update({'step': 'any', 'min': '0'})
        # Tick boxes: only the real options (no "-------" row); leaving all unticked is fine
        for name in TICK_FIELDS:
            if name not in self.fields:
                continue
            self.fields[name].choices = [c for c in self.fields[name].choices if c[0]]
        if not self.instance.pk:     # new card: good copies / waste / hours come later, from the Printing screen
            for name in ('good_qty', 'waste_qty', 'hours'):
                del self.fields[name]
        self.fields['processing_type'].required = False   # blank = With material (see clean)
        # Plate: New / Existing, a dropdown in the header (not a tick group)
        self.fields['plate_type'].widget = forms.Select()
        self.fields['plate_type'].choices = [('', '- Select -'), ('new', 'New plate'), ('old', 'Existing plate')]
        self.fields['plate_type'].label = 'Plate'
        protect_phones(self, 'contact_no')

    def section_map(self):
        """{product type id: [job card sections to hide]} for the job card script."""
        return {str(t.pk): t.hidden_job_sections() for t in self.fields['product_type'].queryset}

    def particulars(self):
        """Boxes of the one-line "Paper details" table, in column order."""
        return [self[n] for n in ('job', 'colour', 'size', 'gsm', 'planned_qty', 'sheets', 'attachment',
                                  'total_amount', 'advance')]

    def _job_dropdown(self, jobs):
        """Job name is a dropdown: the active Items, plus the job names of the job orders
        (so picking a job order still fills it) and the name already on this card."""
        from ..models import Product
        names = list(Product.objects.filter(is_active=True).order_by('name').values_list('name', flat=True))
        seen = set(names)
        extra = [j.job for j in jobs] + [self.instance.job or '']
        for name in extra:
            if name and name not in seen:
                seen.add(name)
                names.append(name)
        old = self.fields['job']
        self.fields['job'] = forms.ChoiceField(
            label=old.label, required=True, help_text='Pick from Items. Add new items in Master > Items.',
            choices=[('', '- Select an option -')] + [(n, n) for n in names])

    def clean_attachment(self):
        f = self.cleaned_data.get('attachment')
        if isinstance(f, UploadedFile) and f.size > MAX_DESIGN_MB * 1024 * 1024:   # only a new upload
            raise forms.ValidationError(f'File is too big. Keep it under {MAX_DESIGN_MB} MB.')
        return f

    def save(self, commit=True):
        card = super().save(commit=False)
        if not card.machine_id:          # new card from a quotation: start on the item's usual machine
            job = self.cleaned_data.get('job_order')
            if job and job.item_id and job.item.machine_id:
                card.machine_id = job.item.machine_id
        if commit:
            card.save()
            self.save_m2m()
        return card

    def clean(self):
        data = super().clean()
        if self.instance.status == JobCard.DONE and not data.get('good_qty') and 'good_qty' not in self.errors:
            self.add_error('good_qty', 'This card is Done, so it needs the good quantity.')
        if not data.get('processing_type'):
            data['processing_type'] = JobCard.WITH_MATERIAL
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



class InwardCardField(forms.ModelChoiceField):
    def label_from_instance(self, card):
        return f'{card.card_no} · {card.customer.name} · {card.job}'


class CustomerInwardForm(forms.ModelForm):
    """Inward entry: material the customer brings for a "Without material" job, mapped to its job card."""
    card = InwardCardField(queryset=JobCard.objects.none(), required=False, label='Job card',
                           help_text='Map it to the job card it is for (needed to approve)')

    class Meta:
        model = CustomerInward
        fields = ['date', 'customer', 'card', 'material', 'qty', 'unit', 'note']
        widgets = {
            'date': DateInput(),
            'material': forms.TextInput(attrs={'placeholder': 'e.g. Maplitho 70 gsm 23 x 36'}),
            'unit': forms.TextInput(attrs={'list': 'inwardUnits'}),
            'note': forms.TextInput(attrs={'placeholder': 'e.g. brought by their driver, 2 bundles'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active_customers(self)
        current = self.instance.card_id
        # Job cards waiting for customer material (or any Without material card not delivered), plus the mapped one
        self.fields['card'].queryset = (JobCard.objects.select_related('customer')
                                        .filter(Q(processing_type=JobCard.WITHOUT_MATERIAL) & ~Q(stage=JobCard.DELIVERED)
                                                | Q(pk=current)).order_by('-number'))
        self.fields['qty'].widget.attrs.update({'step': 'any', 'min': '0'})

    def clean(self):
        data = super().clean()
        card, customer = data.get('card'), data.get('customer')
        if card and customer and card.customer_id != customer.pk:
            self.add_error('card', f'{card.card_no} is for {card.customer.name}, not {customer.name}.')
        if data.get('qty') is not None and data['qty'] <= 0:
            self.add_error('qty', 'Must be more than 0.')
        return data
