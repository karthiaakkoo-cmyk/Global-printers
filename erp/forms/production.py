"""Job Card & Delivery Kit: job cards, machines, operators."""
import json
import re
from decimal import Decimal

from django import forms
from django.db.models import Q
from django.core.files.uploadedfile import UploadedFile

from .jobs import active_customers
from ..models import (COVER_STEPS, CoverPaper, CoverRoute, CoverSize, CoverStock, CutSize, CustomerInward, JobCard, JobCardLayout, JobMaterial, JobOrder, JobType, ProductType,
                      StockItem)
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
    gsm = f'{job.gsm} gsm' if job.gsm else (f'{item.gsm} {item.gsm_unit or "gsm"}' if item and item.gsm else '')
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
        'processing_type': job.processing_type or '', 'plate_type': job.plate_type or '',
        **({'colour': job.colour} if job.colour else {}), **({'sides': job.sides} if job.sides else {}),
        'paper_size': job.paper_size or '', 'sheets': job.sheets or '',
        'numbering': job.numbering or '', 'binding_note': job.binding_note or '',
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
    JobCard, JobMaterial, form=JobMaterialForm, formset=BaseMaterialFormSet, extra=1, can_delete=True)


class RequirementForm(JobMaterialForm):
    """Material requirement entry row: particulars, material, copies, ups / sheet, wastage % -> total req
    (worked out when copies and ups are given; can be typed instead)."""
    class Meta:
        model = JobMaterial
        fields = ['item', 'copies', 'waste_pct', 'qty']     # Particulars and Ups / sheet are not asked

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['qty'].required = False
        self.fields['qty'].widget.attrs['placeholder'] = 'Auto'
        self.fields['copies'].widget.attrs.update({'min': '1', 'step': '1'})
        self.fields['waste_pct'].widget.attrs.update({'min': '0', 'step': 'any', 'placeholder': '0'})
        if self.instance.pk and self.instance.waste_pct is not None:
            self.initial['waste_pct'] = f'{self.instance.waste_pct.normalize():f}'

    def has_changed(self):
        """A new row counts only when a material, particulars, ups, wastage or total is given: Copies alone is
        filled in from the job card, so a row left like that is skipped."""
        if self.instance.pk or not self.is_bound:
            return super().has_changed()
        return any((self.data.get(self.add_prefix(n)) or '').strip()
                   for n in ('item', 'waste_pct', 'qty'))

    def clean(self):
        data = super().clean()
        if data.get('qty') is None and 'qty' not in self.errors:
            auto = JobMaterial.required(data.get('copies'), 1, data.get('waste_pct'))   # copies + wastage %
            if auto:
                data['qty'] = auto
            elif data.get('item'):
                self.add_error('qty', 'Type the total, or give copies.')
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
TICK_FIELDS = ['order_type', 'paper_size', 'sides', 'matter', 'job_type', 'plate_type', 'numbering', 'print_colour']
PAPER_FORM_FIELDS = ['contact_no', 'colour', 'size', 'gsm', 'plates', 'paper_details', 'sheets',
                     'copy_1', 'copy_2', 'copy_3', 'copy_4', 'binding_set', 'total_amount', 'advance'] + TICK_FIELDS


# Dropdowns of the 1st-4th copy and Set boxes (Binding details)
COPY_COLOURS = ['White', 'Pink', 'Yellow', 'Green', 'Blue', 'Orange', 'Brown']
SET_CHOICES = [f'{n} x {k}' for n in (25, 50, 100) for k in (1, 2, 3, 4)]


GSM_UNITS = ['gsm', 'kg', 'micron']


class GsmWidget(forms.MultiWidget):
    """GSM box: the number and its unit (gsm / kg / micron), saved as one text, e.g. "80 gsm"."""
    template_name = 'erp/widgets/gsm.html'

    def __init__(self, attrs=None):
        super().__init__([forms.TextInput(attrs={'inputmode': 'decimal', 'placeholder': 'e.g. 80', 'class': 'gsm-num'}),
                          forms.Select(choices=[(u, u) for u in GSM_UNITS],
                                       attrs={'data-no-search': '', 'class': 'gsm-unit', 'aria-label': 'Unit'})], attrs)

    def decompress(self, value):
        m = re.match(r'^\s*([\d.]+)\s*([a-zA-Z]*)\s*$', value or '')
        if m and (not m.group(2) or m.group(2).lower() in GSM_UNITS):
            return [m.group(1), (m.group(2) or 'gsm').lower()]
        return [value or '', 'gsm']                       # old free text stays as typed

    def value_from_datadict(self, data, files, name):
        num, unit = super().value_from_datadict(data, files, name)
        num = (num or '').strip()
        if not num:
            return ''
        return f'{num} {unit or "gsm"}' if re.fullmatch(r'[\d.]+', num) else num


def item_base_name(name, size):
    """'Kraft cover 9 x 6' with size '9 x 6' -> 'Kraft cover' (the size goes in its own Size box)."""
    name = name or ''
    want = re.sub(r'\s+', '', size or '').lower()
    if not want or not re.sub(r'\s+', '', name).lower().endswith(want):
        return name
    left, i = len(want), len(name)
    while left and i:                        # walk back over the size, spaces not counted
        i -= 1
        if not name[i].isspace():
            left -= 1
    return name[:i].rstrip(' -,') or name


def material_choices():
    """Material name dropdown: the active Items without their size, and {name: [sizes]} of each, plus all sizes."""
    from ..models import Product
    names, sizes = [], {}
    for name, size in Product.objects.filter(is_active=True).order_by('name').values_list('name', 'size'):
        base = item_base_name(name, size)
        if base not in sizes:
            names.append(base)
            sizes[base] = []
        if size and size not in sizes[base]:
            sizes[base].append(size)
    every = list(dict.fromkeys([z for zs in sizes.values() for z in zs] + Product.SIZE_SUGGESTIONS))
    return names, sizes, every


def size_dropdown(form, *extra):
    """Size: a dropdown of the Items' sizes (the page script keeps the picked material's sizes), plus the given
    sizes (this card's, the quotations')."""
    every = list(dict.fromkeys([z for z in extra if z] + form._materials[2]))
    form.fields['size'] = forms.ChoiceField(label='Size', required=False,
                                            choices=[('', '- Select -')] + [(z, z) for z in every])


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
        fields = ['date', 'customer', 'job_order', 'job', 'product_type', 'job_kind', 'processing_type', 'plate_kind', 'planned_qty', 'good_qty',
                  'waste_qty', 'hours', 'needed_by', 'notes', 'binding_works', 'binding_note', 'cut_before', 'cut_after', 'die_cut', 'cover_size', 'cover_paper', 'route', 'cut_size'] + [
                  f for f in PAPER_FORM_FIELDS if f not in ('order_type', 'plates', 'matter', 'job_type', 'paper_details', 'sheets')] + [
                  'attachment']   # not asked: Type (new cards are B to C), plates (the designer gives the count), matter, new / reprint, paper details, sheets
        # 1st-4th copy and Set (from the paper Job Order Form) show only for product types with
        # "Job card: paper form boxes = Show"; for the others they are hidden but stay in the page, so their
        # values are kept.
        labels = {'job': 'Material name', 'planned_qty': 'No. of copies', 'customer': 'Name / company name',
                  'binding_set': 'Set'}
        widgets = {
            'date': DateInput(),
            'needed_by': DateInput(),
            'notes': forms.Textarea(attrs={'rows': 3}),
            'paper_details': forms.Textarea(attrs={'rows': 1, 'placeholder': 'e.g. Royal blue, 30 pad, Vasavi 80 gsm'}),
            'binding_note': forms.TextInput(attrs={'placeholder': 'e.g. 50 x 2 set, numbering 5001-7000, tag holes'}),
            'binding_set': forms.TextInput(attrs={'placeholder': 'e.g. 50 x 2'}),
            'gsm': GsmWidget(),
            **{f'copy_{n}': forms.TextInput(attrs={'placeholder': 'Paper / colour'}) for n in range(1, 5)},
            **{name: forms.RadioSelect for name in TICK_FIELDS},
            'route': forms.TextInput(attrs={'data-route-pick': '1'}),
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
        for name, model in (('job_kind', JobType), ('product_type', ProductType), ('cover_size', CoverSize),
                            ('cover_paper', CoverPaper), ('cut_size', CutSize)):
            current = getattr(self.instance, f'{name}_id', None)
            self.fields[name].queryset = model.objects.filter(Q(is_active=True) | Q(pk=current))
        self._copy_dropdowns()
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
        # Paper size / Side: dropdowns in the Paper details row, next to Size; Plate: New / Existing and Print colour in the header
        for name in ('paper_size', 'sides', 'plate_type', 'plate_kind', 'print_colour'):
            self.fields[name].widget = forms.Select()
            self.fields[name].choices = [('', '- Select -')] + [c for c in self.fields[name].choices if c[0]]
        machine = self.instance.machine if self.instance.machine_id else None
        if machine and machine.colours:      # Multi colour plates = this machine's colours (erp.js hint)
            self.fields['plate_kind'].widget.attrs['data-mc-colours'] = machine.colours
        # Cover Work order: departments clicked in order (erp.js). A card already past the start without one keeps
        # the normal flow; one with a work order can change only the departments not done yet (see clean).
        route = self.fields['route']
        route.label = 'Work order'
        route.widget.attrs['data-steps'] = json.dumps(COVER_STEPS)
        card = self.instance
        self.route_locked = bool(card.pk and not card.route and card.stage not in (JobCard.INWARD, JobCard.ISSUE)
                                 and not (card.stage == JobCard.DESIGNING and card.design_status == JobCard.D_PENDING))
        if self.route_locked:
            route.disabled = True
        elif not card.pk and not self.initial.get('route'):
            default = CoverRoute.objects.filter(is_active=True).order_by('-is_default', 'order', 'id').first()
            self.initial['route'] = default.steps if default else ''
        protect_phones(self, 'contact_no')

    def section_map(self):
        """{product type id: [job card sections to hide]} for the job card script."""
        return {str(t.pk): t.hidden_job_sections() for t in self.fields['product_type'].queryset}

    def kind_types_map(self):
        """{product type id: [job type ids it lists]} (Master > Product types > Job types); a type with none lists all."""
        return {str(t.pk): [str(k) for k in t.job_types.values_list('pk', flat=True)]
                for t in self.fields['product_type'].queryset.prefetch_related('job_types')}

    def job_kind_map(self):
        """{job type id: [desks it skips]} (Master > Job types ticks), so the job card hides the boxes of those desks:
        Printing -> Print colour / Plate, Cutting -> Cutting, Binding -> Binding details, Design -> Attachment."""
        return {str(k.pk): [d for d in JobType.STAGES if not getattr(k, d)] for k in self.fields['job_kind'].queryset}

    def paper_form_types(self):
        """Ids of the product types whose job card also shows the paper Job Order Form boxes."""
        return [str(t.pk) for t in self.fields['product_type'].queryset if t.jc_paper_form]

    def cover_form_types(self):
        """Ids of the product types whose job card also asks Multi / Single colour (the paper Cover form)."""
        return [str(t.pk) for t in self.fields['product_type'].queryset if t.jc_cover_form]

    def cover_map(self):
        """For the Cover job card script: covers per sheet of each size (by sheet), die size, the sheet each
        paper is cut from, and the cover stock of each size + paper."""
        from django.db.models import Sum
        stock = {f'{r["size"]}-{r["paper"]}': r['n'] for r in
                 CoverStock.objects.values('size', 'paper').annotate(n=Sum('qty'))}
        return {
            'sizes': {str(c.pk): {'white': c.ups_white, 'kraft': c.ups_kraft, 'die': c.die_size}
                      for c in self.fields['cover_size'].queryset},
            'papers': {str(p.pk): p.sheet for p in self.fields['cover_paper'].queryset},
            'sheets': dict(CoverPaper.SHEETS), 'stock': stock,
        }

    def cut_size_types(self):
        """Ids of the product types whose job card asks the Cutting size."""
        return [str(t.pk) for t in self.fields['product_type'].queryset if t.jc_cut_size]

    def cut_size_map(self):
        """{cutting size id: [pieces per sheet, pieces across]} for the job card picture."""
        return {str(c.pk): [c.ups, c.cols] for c in self.fields['cut_size'].queryset}

    def layout_map(self):
        """{"<product type id>:<job type id>": {'header': [[box, name, show]], 'cols': [...]}} for the job card script
        (Master > Job card layout; "<id>:" = All job types of that product type, '' = the usual boxes)."""
        def compact(lay):
            return {g: [[r['key'], r['label'] or r['name'], r['show']] for r in rows] for g, rows in lay.items()}
        out = {f'{l.product_type_id}:{l.job_type_id or ""}': compact(l.rows()) for l in JobCardLayout.objects.all()}
        out[''] = compact(JobCardLayout().rows())
        return out

    def route_types(self):
        """{product type id: its default work order} for the types with a Work order."""
        return {str(t.pk): t.route_default for t in self.fields['product_type'].queryset if t.jc_route}

    def cover_routes(self):
        """Master > Work order routes, for the job card's "Quick route" dropdown."""
        return [{'name': r.name, 'steps': r.steps} for r in CoverRoute.objects.filter(is_active=True)]

    def no_print_route(self):
        from ..models.products import COVER_NO_PRINT_ROUTE, route_text
        return route_text(COVER_NO_PRINT_ROUTE)

    def _copy_dropdowns(self):
        """1st-4th copy (paper colour) and Set as dropdowns; a value typed before stays as an option."""
        lists = {f'copy_{n}': COPY_COLOURS for n in range(1, 5)}
        lists['binding_set'] = SET_CHOICES
        for name, options in lists.items():
            old = self.initial.get(name) or getattr(self.instance, name, '') or ''
            choices = [('', '- Select -')] + [(o, o) for o in options]
            if old and old not in options:
                choices.append((old, old))
            field = self.fields[name]
            self.fields[name] = forms.ChoiceField(label=field.label, required=False, choices=choices,
                                                  help_text=field.help_text,
                                                  widget=forms.Select(attrs={'data-no-search': '', 'class': 'jc-copy-pick'}))

    def copy_boxes(self):
        """1st-4th copy and Set, the paper form's Binding table, in column order."""
        return [self[n] for n in ('copy_1', 'copy_2', 'copy_3', 'copy_4', 'binding_set')]

    def particulars(self):
        """Boxes of the one-line "Paper details" table, in column order."""
        return [self[n] for n in ('job', 'colour', 'size', 'paper_size', 'sides', 'gsm', 'planned_qty', 'attachment',
                                  'total_amount', 'advance')]

    def _job_dropdown(self, jobs):
        """Material name is a dropdown: the active Items without their size (the size has its own dropdown),
        plus the job names of the job orders (so picking a job order still fills it) and the name on this card."""
        self._materials = material_choices()
        names = list(self._materials[0])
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
        size_dropdown(self, self.instance.size, *[j.size for j in jobs])

    def size_map(self):
        """{material name: [its sizes]} for the page script."""
        return self._materials[1]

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
        job = self.cleaned_data.get('job_order')
        if job and not card.paper_details:   # Paper details is not on the form: keep the quotation's paper
            card.paper_details = (f'{job.paper} - ' if job.paper else '') + job.paper_details
        if job and not card.sheets:          # Sheets is not on the form either
            card.sheets = job.sheets or ''
        if job and not card.plate_type:      # Plate: the quotation's, until the designer changes it
            card.plate_type = job.plate_type or ''
        # No. of plates: colours x sides, while it is empty or still the old count (the designer can change it)
        old = JobCard.objects.select_related('machine').get(pk=card.pk) if card.pk else None
        if card.plates is None or (old and card.plates == old.suggested_plates):
            card.plates = card.suggested_plates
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
        # Cutting: a Cover (product type with "Cover form boxes") has only Die cutting, no cutting before or
        # after printing; the other product types have Before / After printing and no Die cutting.
        ptype = data.get('product_type')
        kind = data.get('job_kind')
        lay = JobCardLayout.for_card(ptype, kind) if ptype else None   # Master > Job card layout
        if lay and not lay.shows('print_colour'):
            data['print_colour'] = ''                        # hidden in this layout
        if data.get('print_colour') == 'none':               # Without print: no Plate / master
            data['plate_type'] = data['plate_kind'] = ''
        if lay and not lay.shows('plate_kind'):
            data['plate_kind'] = ''                          # hidden in this layout
        # Job type skips a desk -> its boxes are not asked
        if kind and ptype and kind.pk != self.instance.job_kind_id:  # only this type's job types (the card's own stays)
            allowed = set(ptype.job_types.values_list('pk', flat=True))
            if allowed and kind.pk not in allowed:
                self.add_error('job_kind', f'This job type is not for {ptype.name}. Pick one of its job types.')
        if kind and not kind.printing:
            data['print_colour'] = 'none' if ptype and ptype.jc_route else ''   # no printing (Work order: no print route)
            data['plate_type'] = data['plate_kind'] = ''
        if kind and not kind.binding:
            data['numbering'], data['binding_works'], data['binding_note'] = '', [], ''
        if ptype and ptype.jc_route:                         # Work order: the departments go in the order picked
            data['cut_before'] = data['cut_after'] = False
            self._clean_route(data, ptype)
        else:
            data['route'] = '' if not self.route_locked else self.instance.route
            if ptype and ptype.jc_cover_form:                # Cover without a work order: Die cutting only
                data['cut_before'] = data['cut_after'] = False
            else:
                data['die_cut'] = False
        if not (ptype and ptype.jc_cover_form):
            data['cover_size'] = data['cover_paper'] = None      # Cover size / paper: Cover job cards only
        if kind and not kind.cutting and not (ptype and ptype.jc_route):
            data['cut_before'] = data['cut_after'] = data['die_cut'] = False   # no Cutting desk for this job type
            data['cut_size'] = None
        if not (ptype and ptype.jc_cut_size):
            data['cut_size'] = None                          # Cutting size: only the types that ask it
        elif not ptype.jc_route and not data.get('cut_before'):
            data['cut_size'] = None                          # ... and only for cutting before printing
        return data

    def _clean_route(self, data, ptype):
        """Work order: the departments clicked in order; Print colour = Without print -> always
        Cutting -> Die cutting -> Making. Departments already done (or running) cannot change."""
        from ..models.products import COVER_NO_PRINT_ROUTE, route_steps
        card = self.instance
        if self.route_locked:
            data['route'] = card.route
            return
        colour = data.get('print_colour')
        if not colour and JobCardLayout.for_card(ptype, data.get('job_kind')).shows('print_colour'):
            self.add_error('print_colour', 'Pick the print colour: Multi colour, Single colour or Without print.')
            return
        steps = route_steps(COVER_NO_PRINT_ROUTE if colour == 'none' else data.get('route'))
        if not steps:
            self.add_error('route', 'Click the departments in the order this job goes (at least one).')
            return
        if card.pk and card.route:
            old, keep = card.route_list, card.route_pos
            if card.stage in JobCard.ROUTE_RUNNING:
                keep += 1                                     # the department working on it now stays too
            if steps[:keep] != old[:keep]:
                done = ' → '.join(dict(COVER_STEPS)[c] for c in old[:keep])
                self.add_error('route' if colour != 'none' else 'print_colour',
                               f'Already done / running: {done}. Only the departments after it can change.')
                return
        data['route'] = ','.join(steps)
        data['die_cut'] = 'diecut' in steps


# "+ Add" on the job card's Paper details table: one more work for the same customer. Each row becomes its
# own job card (own number) with the same header, binding and remarks, so the Inward mapping screen, the
# desks, print and billing work per job card as before.
LINE_FIELDS = ['job', 'colour', 'size', 'paper_size', 'sides', 'gsm', 'planned_qty', 'attachment', 'total_amount', 'advance']


class JobCardLineForm(forms.ModelForm):
    class Meta:
        model = JobCard
        fields = LINE_FIELDS
        labels = {'job': 'Material name', 'planned_qty': 'No. of copies'}
        widgets = {'gsm': GsmWidget()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._materials = material_choices()
        self.fields['job'] = forms.ChoiceField(label='Material name', choices=[('', '- Select an option -')] +
                                               [(n, n) for n in self._materials[0]])
        size_dropdown(self)
        self.fields['planned_qty'].widget.attrs['min'] = '0'
        for name in ('total_amount', 'advance'):
            self.fields[name].required = False          # blank = ₹0 (see clean)
            self.fields[name].widget.attrs.update({'step': 'any', 'min': '0'})
        for name in ('paper_size', 'sides'):
            self.fields[name].widget = forms.Select()
            self.fields[name].choices = [('', '- Select -')] + [c for c in self.fields[name].choices if c[0]]

    def particulars(self):
        return [self[n] for n in LINE_FIELDS]

    def has_changed(self):
        """A row counts only when something is typed in it (₹0 alone, or a row taken out, is skipped)."""
        if not self.is_bound:
            return False
        for name in LINE_FIELDS:
            key = self.add_prefix(name)
            if name == 'gsm':
                key += '_0'                                  # GSM box: the number (the unit alone is not typing)
            value = self.files.get(key) if name == 'attachment' else (self.data.get(key) or '').strip()
            if value and not (name in ('total_amount', 'advance') and value.replace('.', '', 1).strip('0') == ''):
                return True
        return False

    def clean_attachment(self):
        f = self.cleaned_data.get('attachment')
        if isinstance(f, UploadedFile) and f.size > MAX_DESIGN_MB * 1024 * 1024:
            raise forms.ValidationError(f'File is too big. Keep it under {MAX_DESIGN_MB} MB.')
        return f

    def clean(self):
        data = super().clean()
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

    def save_with(self, main):
        """A new job card: this row's work + everything else from the main card (not its quotation link)."""
        card = self.save(commit=False)
        skip = set(LINE_FIELDS) | {'id', 'number', 'card_no', 'job_order', 'paper_details', 'sheets', 'created_at'}
        for f in JobCard._meta.concrete_fields:
            if f.name not in skip and not f.auto_created:
                setattr(card, f.attname, getattr(main, f.attname))
        card.save()
        return card


JobCardLineFormSet = forms.modelformset_factory(JobCard, form=JobCardLineForm, extra=0, can_delete=False)



class CustomerInwardForm(forms.ModelForm):
    """Inward entry: material the customer brings for a "Without material" job. Mapping to job cards is done
    on the Inward mapping page."""
    class Meta:
        model = CustomerInward
        fields = ['date', 'customer', 'dc_no', 'material', 'qty', 'unit', 'note']
        widgets = {
            'date': DateInput(),
            'dc_no': forms.TextInput(attrs={'placeholder': 'Their delivery challan no.'}),
            'material': forms.TextInput(attrs={'placeholder': 'e.g. Maplitho 70 gsm 23 x 36'}),
            'unit': forms.TextInput(attrs={'list': 'inwardUnits'}),
            'note': forms.TextInput(attrs={'placeholder': 'e.g. brought by their driver, 2 bundles'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active_customers(self)
        self.fields['qty'].widget.attrs.update({'step': 'any', 'min': '0'})

    def clean(self):
        data = super().clean()
        qty = data.get('qty')
        if qty is not None and qty <= 0:
            self.add_error('qty', 'Must be more than 0.')
        elif qty is not None and self.instance.pk:
            mapped = self.instance.mapped_qty
            if qty < mapped:
                self.add_error('qty', f'{mapped.normalize():f} is already mapped to job cards; it cannot be less.')
            if data.get('customer') and data['customer'].pk != self.instance.customer_id and mapped:
                self.add_error('customer', 'It is already mapped to this customer\'s job cards.')
        return data
