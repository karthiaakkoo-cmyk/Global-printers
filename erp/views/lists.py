"""Master Data lists: one list page + one create / edit page for every small list
(machines, operators, items, item categories, places, lead sources, products, team,
suppliers, extra components ...).

Every list is described once in LISTS below. The four views and the two templates
(templates/erp/lists/) are shared by all of them. Full access users only.
"""
from dataclasses import dataclass, field

from django.contrib import messages
from django.db.models import Count, Max, Q, ProtectedError
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode

from ..forms import lists as list_forms
from ..models import (JobCardLayout, CoverPaper, CoverRoute, CoverSize, CutSize, BusinessCategory, City, CostComponent, Finish, Product, ProductCategory, PaperType, ProductType, ProductSection, ProductSubCategory, Country, Department, District, IndustrySector, LeadProduct, LeadSource,
                      ItemCategory, ItemSection, ItemSubCategory, JobType, Machine, MachineType, Operator, OperatorType, OutsourceWorkType, Position, Region, State,
                      StockItem, StockPlace, Supplier,
                      TeamMember)
from ..phones import show_phone
from ..utils import format_inr
from .common import _page, staff_required


@dataclass
class Column:
    name: str            # model field
    label: str
    kind: str = 'text'   # text | num | money | yesno | choice | status (dropdown on the list page)


@dataclass
class MasterList:
    slug: str
    model: type
    form: type
    title: str           # "Machines"
    one: str             # "machine"
    icon: str
    hint: str
    columns: list
    search: tuple = ('name',)
    used_by: str = ''    # related name of the records that use a row (for the "Used on" count)
    used_label: str = ''  # "job cards"
    used_url: str = ''   # list page that filters by this row ...
    used_param: str = ''  # ... with this GET parameter
    label_field: str = 'name'
    extra: dict = field(default_factory=dict)
    template: str = 'erp/lists/form.html'  # create / edit page
    related: tuple = ()  # select_related on the list page
    prefetch: tuple = ()  # prefetch_related on the list page


NAME_COLS = [Column('name', 'Name'), Column('order', 'Order', 'num'), Column('is_active', 'Active', 'yesno')]

LISTS = [
    MasterList('machines', Machine, list_forms.MachineForm, 'Machines', 'machine', 'printer',
               'Every machine in the press. Job cards are planned on these.',
               [Column('code', 'Code'), Column('name', 'Machine'), Column('machine_type', 'Type'),
                Column('make', 'Make'), Column('colours', 'Colours', 'num'), Column('max_sheet_size', 'Max sheet'),
                Column('day_target', 'Target / day', 'num'), Column('status', 'Status', 'status'),
                Column('next_service', 'Next service'), Column('is_active', 'Active', 'yesno')],
               search=('name', 'code', 'make', 'model_no', 'machine_type__name'),
               used_by='job_cards', used_label='job cards', used_url='erp:jobcard_list', used_param='machine',
               template='erp/lists/machine_form.html', related=('machine_type',)),
    MasterList('machine-types', MachineType, list_forms.MachineTypeForm, 'Machine types', 'machine type', 'printer',
               'Multicolour offset, Single colour offset, Paper cutting, Cover making, Punching ...',
               [Column('name', 'Name'), Column('work_kind', 'Work kind', 'choice'),
                Column('output_unit', 'Output in', 'choice'), Column('order', 'Order', 'num'),
                Column('is_active', 'Active', 'yesno')],
               used_by='machines', used_label='machines', used_url='erp:master_list', used_param='type'),
    MasterList('product-types', ProductType, list_forms.ProductTypeForm, 'Product types', 'product type', 'box',
               'How an item is made: Multi colour offset, Single colour offset, Digital print, Screen print ...',
               [Column('name', 'Product type name'), Column('description', 'Description'),
                Column('jc_paper', 'Paper row', 'showhide'), Column('jc_materials', 'Materials', 'showhide'),
                Column('jc_plates', 'Plates', 'showhide'), Column('jc_binding', 'Binding', 'showhide'),
                Column('jc_route', 'Work order', 'showhide'),
                Column('jc_paper_form', 'Paper form boxes', 'showhide'),
                Column('jc_cover_form', 'Cover form boxes', 'showhide'), Column('jc_cut_size', 'Cutting size', 'showhide'),
                Column('is_active', 'Status', 'yesno')], search=('name', 'description'),
               template='erp/lists/product_type_form.html'),
    MasterList('paper-types', PaperType, list_forms.PaperTypeForm, 'Paper types', 'paper type', 'file',
               'Paper / board you print on: Maplitho, Art paper, Art card, Duplex board ... The Paper dropdowns of '
               'Items and Quotations show the Active ones.',
               [Column('name', 'Paper type name'), Column('description', 'Description'),
                Column('is_active', 'Status', 'yesno')], search=('name', 'description')),
    MasterList('cover-sizes', CoverSize, list_forms.CoverSizeForm, 'Cover sizes', 'cover size', 'box',
               'Cover sizes with how many covers one sheet gives (White / Buff sheet 58.5 x 91, Kraft sheet 91 x 117) '
               'and the die size. The Cover job card works out the sheets from these.',
               [Column('name', 'Cover size'), Column('ups_white', 'White / Buff 58.5 x 91 (nos)', 'num'),
                Column('ups_kraft', 'Kraft 91 x 117 (nos)', 'num'), Column('die_size', 'Die size'),
                Column('order', 'Order', 'num'), Column('is_active', 'Status', 'yesno')],
               search=('name', 'die_size'), used_by='job_cards', used_label='job cards'),
    MasterList('cover-papers', CoverPaper, list_forms.CoverPaperForm, 'Cover papers', 'cover paper', 'file',
               'What covers are made of: White 70 gsm, Buff 70 gsm, Kraft 70 gsm, Manila, Window, Vibuthi ... and '
               'the sheet each is cut from.',
               [Column('name', 'Cover paper'), Column('sheet', 'Cut from', 'choice'), Column('order', 'Order', 'num'),
                Column('is_active', 'Status', 'yesno')],
               used_by='job_cards', used_label='job cards'),
    MasterList('cut-sizes', CutSize, list_forms.CutSizeForm, 'Cutting sizes', 'cutting size', 'list',
               'Cutting sizes for the job card (cutting before printing): 1/2, 1/4, 1/8 ... and how many pieces one '
               'full sheet gives. The job card works out the sheets to cut from these.',
               [Column('name', 'Cutting size'), Column('ups', 'Pieces per sheet', 'num'), Column('cols', 'Pieces across', 'num'),
                Column('order', 'Order', 'num'), Column('is_active', 'Status', 'yesno')],
               used_by='job_cards', used_label='job cards'),
    MasterList('cover-routes', CoverRoute, list_forms.CoverRouteForm, 'Work order routes', 'work order route', 'list',
               'Ready-made work orders for job cards (product types with Work order: Show): the departments in the '
               'order the job goes, e.g. Cut first = Cutting → Die cutting → Designing → Printing → Making.',
               [Column('name', 'Route name'), Column('steps_text', 'Work order'), Column('is_default', 'Default', 'yesno'),
                Column('order', 'Order', 'num'), Column('is_active', 'Status', 'yesno')]),
    MasterList('job-types', JobType, list_forms.JobTypeForm, 'Job types', 'job type', 'list',
               'Sticker, Sample, Reprint, Production ... and the production desks each one goes through.',
               [Column('name', 'Job type name'), Column('design', 'Design', 'active'),
                Column('printing', 'Printing', 'active'), Column('cutting', 'Cutting', 'active'),
                Column('binding', 'Binding', 'active'), Column('packing', 'Packing', 'active')],
               used_by='job_cards', used_label='job cards'),
    MasterList('outsource-types', OutsourceWorkType, list_forms.OutsourceWorkTypeForm, 'Outsource work types',
               'outsource work type', 'arrow',
               'Work given outside: Plate (CTP), Lamination, Die cut, Binding ...',
               [Column('name', 'Work'), Column('unit', 'Counted in', 'choice'), Column('usual_days', 'Usual days', 'num'),
                Column('vendor', 'Usual vendor'), Column('rate', 'Usual rate ₹', 'money'),
                Column('order', 'Order', 'num'), Column('is_active', 'Active', 'yesno')],
               search=('name', 'vendor__name', 'note'), related=('vendor',)),
    MasterList('operators', Operator, list_forms.OperatorForm, 'Operators', 'operator', 'user',
               'People who run the machines. Job cards are planned with an operator.',
               [Column('code', 'Code'), Column('name', 'Operator'), Column('operator_type', 'Type'),
                Column('mobile', 'Mobile', 'phone'), Column('machine_names', 'Machines'), Column('shift', 'Shift', 'choice'),
                Column('skill', 'Skill', 'choice'), Column('is_active', 'Active', 'yesno')],
               search=('name', 'code', 'mobile', 'operator_type__name'),
               used_by='job_cards', used_label='job cards', used_url='erp:jobcard_list', used_param='operator',
               template='erp/lists/operator_form.html', related=('operator_type',), prefetch=('machines',)),
    MasterList('operator-types', OperatorType, list_forms.OperatorTypeForm, 'Operator types', 'operator type',
               'user', 'Press operator, Cutting, Binding, Lamination, Designer ...', NAME_COLS,
               used_by='operators', used_label='operators', used_url='erp:master_list', used_param='type'),
    MasterList('items', Product, list_forms.ProductForm, 'Items', 'item', 'box',
               'What you make and sell: covers, bill books, notices, invitations, calendars ...',
               [Column('code', 'Code'), Column('name', 'Item name'), Column('group_path', 'Group'),
                Column('size', 'Size'), Column('paper', 'Paper / board'), Column('colours', 'Printing', 'choice'),
                Column('sides', 'Sides', 'choice'), Column('finishing_names', 'Finishing'), Column('unit', 'Sold per'),
                Column('sale_rate', 'Sale ₹', 'money'), Column('gst_percent', 'GST %', 'num'),
                Column('is_active', 'Active', 'yesno')],
               search=('code', 'name', 'size', 'finishing__name', 'hsn_code', 'section__name', 'category__name',
                       'sub_category__name', 'paper'),
               used_by='jobs', used_label='quotations', used_url='erp:job_list', used_param='item',
               template='erp/lists/product_form.html', related=('section', 'category', 'sub_category'),
               prefetch=('finishing',)),
    MasterList('finishes', Finish, list_forms.FinishForm, 'Finishing types', 'finishing type', 'box',
               'Water coat, lamination, die cut, numbering, perforation, binding ...', NAME_COLS,
               used_by='items', used_label='items', used_url='erp:master_list', used_param='finishing'),
    MasterList('product-sections', ProductSection, list_forms.ProductSectionForm, 'Item sections', 'section',
               'box', 'Top level: Covers and envelopes, Bill books and pads, Notices, Invitations, Calendars ...',
               NAME_COLS, used_by='items', used_label='items', used_url='erp:master_list', used_param='section'),
    MasterList('product-categories', ProductCategory, list_forms.ProductCategoryForm, 'Item categories', 'category',
               'box', 'Inside a section: Covers and envelopes › Kraft cover, White cover, Window cover ...',
               [Column('section', 'Section'), Column('name', 'Category'), Column('order', 'Order', 'num'),
                Column('is_active', 'Active', 'yesno')],
               search=('name', 'section__name'), used_by='items', used_label='items',
               used_url='erp:master_list', used_param='category', related=('section',)),
    MasterList('product-sub-categories', ProductSubCategory, list_forms.ProductSubCategoryForm,
               'Item sub-categories', 'sub-category', 'box', 'Inside a category: Kraft cover › Plain, Printed; '
               'Bill book › Duplicate, Triplicate',
               [Column('category', 'Category'), Column('name', 'Sub-category'), Column('order', 'Order', 'num'),
                Column('is_active', 'Active', 'yesno')],
               search=('name', 'category__name', 'category__section__name'), used_by='items', used_label='items',
               used_url='erp:master_list', used_param='sub_category', related=('category',)),
    MasterList('stock-items', StockItem, list_forms.StockItemForm, 'Consumables', 'consumable', 'box',
               'Everything you buy and use up: paper, board, ink, plates, chemicals, blankets, gum ... '
               'Stock, purchase bills and reorder use these.',
               [Column('code', 'Code'), Column('description', 'Consumable'), Column('group_path', 'Group'),
                Column('gsm', 'GSM', 'num'), Column('size', 'Size'), Column('machine', 'For machine'),
                Column('unit', 'Unit'), Column('hsn_code', 'HSN'), Column('gst_percent', 'GST %', 'num'),
                Column('rate', 'Purchase ₹', 'money'), Column('sale_rate', 'Sale ₹', 'money'),
                Column('reorder_level', 'Reorder level', 'num'), Column('keep_stock', 'Keep stock', 'yesno'),
                Column('is_active', 'Active', 'yesno')],
               search=('code', 'description', 'unit', 'hsn_code', 'brand', 'size', 'colour', 'section__name',
                       'category__name', 'sub_category__name'), label_field='code',
               used_by='movements', used_label='stock movements', used_url='erp:stock_movement_list',
               used_param='item', template='erp/lists/item_form.html',
               related=('section', 'category', 'sub_category', 'machine')),
    MasterList('item-sections', ItemSection, list_forms.ItemSectionForm, 'Consumable sections', 'section',
               'box', 'Top level: Paper, Board, Ink, Plates, Chemicals, Other consumables, Job work', NAME_COLS,
               used_by='items', used_label='consumables', used_url='erp:master_list', used_param='section'),
    MasterList('item-categories', ItemCategory, list_forms.ItemCategoryForm, 'Consumable categories', 'category',
               'box', 'Inside a section: Paper › Copier paper, Maplitho paper, Kraft paper ...',
               [Column('section', 'Section'), Column('name', 'Category'), Column('order', 'Order', 'num'),
                Column('is_active', 'Active', 'yesno')],
               search=('name', 'section__name'), used_by='items', used_label='consumables',
               used_url='erp:master_list', used_param='category', related=('section',)),
    MasterList('item-sub-categories', ItemSubCategory, list_forms.ItemSubCategoryForm, 'Consumable sub-categories',
               'sub-category', 'box', 'Inside a category: Copier paper › A4, Legal; Maplitho › White, Colour',
               [Column('category', 'Category'), Column('name', 'Sub-category'), Column('order', 'Order', 'num'),
                Column('is_active', 'Active', 'yesno')],
               search=('name', 'category__name', 'category__section__name'), used_by='items', used_label='consumables',
               used_url='erp:master_list', used_param='sub_category', related=('category',)),
    MasterList('stock-places', StockPlace, list_forms.StockPlaceForm, 'Stock places', 'place', 'box',
               'Machines and places that paper and ink are issued to.', NAME_COLS,
               used_by='movements', used_label='stock movements', used_url='erp:stock_movement_list',
               used_param='place'),
    MasterList('lead-sources', LeadSource, list_forms.LeadSourceForm, 'Lead sources', 'lead source', 'phone',
               'Where enquiries come from: walk-in, WhatsApp, referral ...', NAME_COLS,
               used_by='leads', used_label='leads', used_url='erp:lead_list', used_param='source'),
    MasterList('lead-products', LeadProduct, list_forms.LeadProductForm, 'Lead products', 'product', 'phone',
               'What customers ask for: visiting cards, brochures, boxes ...', NAME_COLS,
               used_by='leads', used_label='leads'),
    MasterList('team', TeamMember, list_forms.TeamMemberForm, 'Team', 'team member', 'user',
               'People who handle leads and follow-ups.', NAME_COLS,
               used_by='leads', used_label='leads', used_url='erp:lead_list', used_param='handled_by'),
    MasterList('departments', Department, list_forms.DepartmentForm, 'Departments', 'department', 'user',
               'Departments people work in, and what each one may open (rights).',
               [Column('name', 'Name'), Column('rights_summary', 'Rights'), Column('order', 'Order', 'num'),
                Column('is_active', 'Active', 'yesno')],
               used_by='profiles', used_label='users'),
    MasterList('positions', Position, list_forms.PositionForm, 'Positions', 'position', 'user',
               'Contact person position: Owner, Manager, Purchase head ...', NAME_COLS,
               used_by='leads', used_label='leads'),
    MasterList('business-categories', BusinessCategory, list_forms.BusinessCategoryForm, 'Business categories',
               'business category', 'customers', 'Retail, Wholesale, Manufacturer, Service ...', NAME_COLS,
               used_by='leads', used_label='leads'),
    MasterList('industry-sectors', IndustrySector, list_forms.IndustrySectorForm, 'Industry sectors',
               'industry sector', 'customers', 'Textiles, Food, Education, Hospital ...', NAME_COLS,
               used_by='leads', used_label='leads'),
    MasterList('countries', Country, list_forms.CountryForm, 'Countries', 'country', 'database',
               'Countries for lead addresses.', NAME_COLS, used_by='leads', used_label='leads'),
    MasterList('states', State, list_forms.StateForm, 'States', 'state', 'database',
               'States for lead addresses.', NAME_COLS, used_by='leads', used_label='leads'),
    MasterList('districts', District, list_forms.DistrictForm, 'Districts', 'district', 'database',
               'Districts for lead addresses.', NAME_COLS, used_by='leads', used_label='leads'),
    MasterList('cities', City, list_forms.CityForm, 'Cities', 'city', 'database',
               'Towns and cities for addresses: Erode, Perundurai, Coimbatore ...', NAME_COLS,
               used_by='customers', used_label='customers'),
    MasterList('regions', Region, list_forms.RegionForm, 'Regions', 'region', 'database',
               'Your own areas: Erode town, Perundurai, Gobi ...', NAME_COLS, used_by='leads', used_label='leads'),
    MasterList('suppliers', Supplier, list_forms.SupplierForm, 'Vendors', 'vendor', 'cart',
               'Everyone you buy from: paper, ink, job work, services. Credit days = days they give you to pay.',
               [Column('code', 'Code'), Column('name', 'Vendor'), Column('vendor_type', 'Type', 'choice'),
                Column('contact_person', 'Contact'), Column('phone', 'Phone', 'phone'), Column('city', 'City'),
                Column('gstin', 'GSTIN'), Column('credit_days', 'Credit days', 'num'),
                Column('is_active', 'Active', 'yesno')],
               search=('name', 'code', 'city__name', 'phone', 'contact_person', 'gstin', 'email'), related=('city',),
               used_by='purchases', used_label='purchase bills', used_url='erp:purchase_list', used_param='supplier',
               template='erp/lists/vendor_form.html'),
    MasterList('extra-components', CostComponent, list_forms.CostComponentForm, 'Extra components',
               'extra component', 'database',
               'Die cutting, foil, spot UV, embossing ... The first 6 appear on Print Costing.',
               [Column('name', 'Component'), Column('amount', '₹ amount', 'money'),
                Column('charged_per', 'Charged per', 'choice'), Column('order', 'Order', 'num')]),
]
BY_SLUG = {m.slug: m for m in LISTS}
# "Used on" opens this list
LIST_TARGETS = {'machine-types': 'machines', 'operator-types': 'operators', 'finishes': 'items',
                'product-sections': 'items', 'product-categories': 'items', 'product-sub-categories': 'items',
                'item-sections': 'stock-items', 'item-categories': 'stock-items', 'item-sub-categories': 'stock-items'}
# The "+" on a child dropdown sends the parent's id: a category goes under the picked section ...
QUICK_ADD_PARENT = {'item-categories': 'section', 'item-sub-categories': 'category',
                    'product-categories': 'section', 'product-sub-categories': 'category'}
SUB_CATEGORY_MODELS = (ItemSubCategory, ProductSubCategory)  # names repeat across categories
MACHINE_MAKES = ['Heidelberg', 'AB Dick', 'Komori', 'Ryobi', 'Shinohara', 'Polar', 'Hamada', 'Dominant']
SHEET_SIZES = ['30 x 40', '20 x 30', '23 x 36', '18 x 23', '15 x 20', '10 x 15']
ITEM_FILTERS = ('section', 'category', 'sub_category')  # ?section=3 on the Consumables and Items lists
PRODUCT_FILTERS = ITEM_FILTERS + ('finishing',)  # Items list only: ?finishing=2 ("Used on" from Finishing types)


def _get(kind):
    try:
        return BY_SLUG[kind]
    except KeyError:
        raise Http404('No such list')


def _has_active(m):
    return any(f.name == 'is_active' for f in m.model._meta.fields)


def _label(m, obj):
    return getattr(obj, m.label_field)


def _cell(obj, col):
    value = getattr(obj, col.name)
    if value is None or value == '':
        return '-'
    if col.kind == 'yesno':
        return 'Yes' if value else 'No'
    if col.kind == 'active':
        return 'Active' if value else 'Inactive'
    if col.kind == 'showhide':
        return 'Show' if value else 'Hide'
    if col.kind == 'phone':
        return show_phone(value)
    if col.kind == 'choice':
        return getattr(obj, f'get_{col.name}_display')()
    if col.kind == 'status':
        return value
    if col.kind == 'money':
        return format_inr(value, 2)
    if col.kind == 'num':
        text = format_inr(value, 3)
        return text.rstrip('0').rstrip('.') if '.' in text else text
    return value


def _form_extra(m):
    """Extra context for a list's own create / edit page."""
    if m.model is Product:
        return {'can_add': True, 'units': Product.UNIT_SUGGESTIONS, 'sizes': Product.SIZE_SUGGESTIONS}
    if m.model is StockItem:
        return {'can_add': True, 'units': StockItem.UNIT_SUGGESTIONS, 'brands': StockItem.BRAND_SUGGESTIONS,
                'sizes': StockItem.SIZE_SUGGESTIONS, 'colours': StockItem.COLOUR_SUGGESTIONS,
                'packs': StockItem.PACK_SUGGESTIONS}
    if m.model is Machine:
        return {'can_add': True, 'makes': MACHINE_MAKES, 'sheet_sizes': SHEET_SIZES}
    if m.model in (Supplier, Operator):
        return {'can_add': True}
    return {}


# --------------------------------------------------------------------------
# Views
# --------------------------------------------------------------------------
def _list_cards(request, m, has_active):
    """Small summary cards over a master list: total, active / inactive, in use, added this month."""
    from django.utils import timezone
    everything = m.model.objects.all()
    base = request.path
    cards = [{'label': f'Total {m.title.lower()}', 'value': everything.count(), 'note': 'all records',
              'tone': 'blue', 'icon': 'list', 'href': base}]
    if has_active:
        active = everything.filter(is_active=True).count()
        cards.append({'label': 'Active', 'value': active, 'note': 'shown in dropdowns', 'tone': 'green',
                      'icon': 'trend', 'href': f'{base}?show=active'})
        cards.append({'label': 'Inactive', 'value': everything.count() - active, 'note': 'hidden from dropdowns',
                      'tone': 'red', 'icon': 'alert', 'href': f'{base}?show=hidden'})
    if m.used_by:
        used = everything.annotate(n=Count(m.used_by)).filter(n__gt=0).count()
        cards.append({'label': 'In use', 'value': used, 'note': f'on {m.used_label or "records"}',
                      'tone': 'purple', 'icon': 'box'})
    elif any(f.name == 'created_at' for f in m.model._meta.get_fields()):
        today = timezone.localdate()
        cards.append({'label': 'Added this month', 'value': everything.filter(
            created_at__year=today.year, created_at__month=today.month).count(), 'note': today.strftime('%B %Y'),
            'tone': 'purple', 'icon': 'plus'})
    return cards[:4]


@staff_required(full_access=True)
def master_list(request, kind):
    m = _get(kind)
    if m.slug == 'departments':
        from .departments import department_list
        return department_list(request, m)
    q = request.GET.get('q', '').strip()
    show = request.GET.get('show', '')
    qs = m.model.objects.select_related(*m.related).prefetch_related(*m.prefetch).order_by(*m.model._meta.ordering)  # keep order after annotate()
    if m.used_by:
        qs = qs.annotate(used=Count(m.used_by, distinct=True))   # distinct: many-to-many search joins
    if q:
        cond = Q()
        for name in m.search:
            cond |= Q(**{f'{name}__icontains': q})
        qs = qs.filter(cond).distinct()
    if m.slug in ('stock-items', 'items'):
        for name in (PRODUCT_FILTERS if m.slug == 'items' else ITEM_FILTERS):
            if request.GET.get(name, '').isdigit():
                qs = qs.filter(**{name: request.GET[name]}).distinct()
    if m.slug == 'machines' and request.GET.get('type', '').isdigit():
        qs = qs.filter(machine_type_id=request.GET['type'])
    if m.slug == 'operators' and request.GET.get('type', '').isdigit():
        qs = qs.filter(operator_type_id=request.GET['type'])
    has_active = _has_active(m)
    if has_active and show in ('active', 'hidden'):
        qs = qs.filter(is_active=(show == 'active'))

    page = _page(request, qs)
    rows = []
    for obj in page:
        used_link = ''
        if m.used_url and getattr(obj, 'used', 0):
            base = (reverse(m.used_url, args=[LIST_TARGETS[m.slug]]) if m.used_url == 'erp:master_list'
                    else reverse(m.used_url))
            used_link = f"{base}?{urlencode({m.used_param: obj.pk})}"
        rows.append({'obj': obj, 'cells': [(c, _cell(obj, c)) for c in m.columns],
                     'used': getattr(obj, 'used', None), 'used_link': used_link})
    params = {k: v for k, v in {'q': q, 'show': show}.items() if v}
    status_col = next((c for c in m.columns if c.kind == 'status'), None)
    cards = _list_cards(request, m, has_active)
    return render(request, 'erp/lists/list.html', {
        'cards': cards,
        'statuses': m.model._meta.get_field(status_col.name).choices if status_col else [],
        'm': m, 'page': page, 'rows': rows, 'q': q, 'show': show, 'has_active': has_active,
        'querystring': urlencode(params),
    })


def _stamp(obj, user):
    """Fill created by / updated by on lists that keep them (Departments, Sections)."""
    if hasattr(obj, 'updated_by_id'):
        if not obj.pk:
            obj.created_by = user
        obj.updated_by = user
    return obj


@staff_required(full_access=True)
def master_create(request, kind):
    m = _get(kind)
    next_order = (m.model.objects.aggregate(top=Max('order'))['top'] or 0) + 1
    form = m.form(request.POST or None, request.FILES or None, initial={'order': next_order})
    if request.method == 'POST' and form.is_valid():
        obj = _stamp(form.save(commit=False), request.user)
        if 'order' not in form.fields and hasattr(obj, 'order'):
            obj.order = next_order   # no Order box on this form: put it at the end of the list
        obj.save()
        form.save_m2m()
        messages.success(request, f'{m.one.capitalize()} {_label(m, obj)} added.')
        if request.POST.get('add_another'):
            return redirect('erp:master_create', kind=m.slug)
        return redirect('erp:master_list', kind=m.slug)
    return render(request, m.template, {'m': m, 'form': form, 'title': f'New {m.one}', **_form_extra(m)})


@staff_required(full_access=True)
def master_edit(request, kind, pk):
    m = _get(kind)
    obj = get_object_or_404(m.model, pk=pk)
    form = m.form(request.POST or None, request.FILES or None, instance=obj)
    if request.method == 'POST' and form.is_valid():
        _stamp(form.save(commit=False), request.user).save()
        form.save_m2m()
        messages.success(request, f'{m.one.capitalize()} {_label(m, obj)} updated.')
        return redirect('erp:master_list', kind=m.slug)
    used = getattr(obj, m.used_by).count() if m.used_by else 0
    return render(request, m.template, {'m': m, 'form': form, 'obj': obj, 'title': f'Edit {_label(m, obj)}',
                                        'used': used, **_form_extra(m)})


@staff_required(full_access=True)
def master_delete(request, kind, pk):
    m = _get(kind)
    obj = get_object_or_404(m.model, pk=pk)
    label = f'{m.one.capitalize()} {_label(m, obj)}'
    back_url = reverse('erp:master_edit', args=[m.slug, pk])
    if request.method == 'POST':
        try:
            obj.delete()
        except ProtectedError:
            hint = ' Set it to Inactive on the list instead.' if _has_active(m) else ''
            messages.error(request, f'{label} is used on {m.used_label or "other records"}, so it cannot be '
                                    f'deleted.{hint}')
            return redirect(back_url)
        messages.success(request, f'{label} deleted.')
        return redirect('erp:master_list', kind=m.slug)
    return render(request, 'erp/partials/confirm_delete.html', {'label': label, 'back_url': back_url})


@staff_required(full_access=True)
def master_status(request, kind, pk):
    """Change only the status of a row, straight from its list page (POST). Status is never on the form."""
    m = _get(kind)
    col = next((c for c in m.columns if c.kind == 'status'), None)
    if col is None:
        raise Http404('This list has no status')
    obj = get_object_or_404(m.model, pk=pk)
    wants_json = request.headers.get('Accept') == 'application/json'
    new = request.POST.get('status', '')
    choices = dict(m.model._meta.get_field(col.name).choices)
    if request.method != 'POST' or new not in choices:
        if wants_json:
            return JsonResponse({'ok': False, 'error': 'Unknown status.'}, status=400)
        messages.error(request, 'Unknown status.')
        return redirect('erp:master_list', kind=m.slug)
    setattr(obj, col.name, new)
    obj.save(update_fields=[col.name])
    if wants_json:
        return JsonResponse({'ok': True, 'status': new, 'label': choices[new], 'kpis': {}})
    messages.success(request, f'{m.one.capitalize()} {_label(m, obj)} is now {choices[new]}.')
    next_url = request.POST.get('next', '')
    return redirect(next_url if next_url.startswith('/') and not next_url.startswith('//')
                    else reverse('erp:master_list', args=[m.slug]))


ACTIVE_CHOICES = [('active', 'Active'), ('inactive', 'Inactive')]


def set_active(request, obj, list_url, label):
    """Active / Inactive from a list's dropdown (POST status=active|inactive). Not on any form."""
    wants_json = request.headers.get('Accept') == 'application/json'
    new = request.POST.get('status', '')
    if request.method != 'POST' or new not in dict(ACTIVE_CHOICES):
        if wants_json:
            return JsonResponse({'ok': False, 'error': 'Unknown status.'}, status=400)
        messages.error(request, 'Unknown status.')
        return redirect(list_url)
    obj.is_active = new == 'active'
    fields = ['is_active']
    if hasattr(obj, 'updated_by_id'):
        obj.updated_by = request.user
        fields += ['updated_by', 'updated_at']
    obj.save(update_fields=fields)
    if wants_json:
        return JsonResponse({'ok': True, 'status': new, 'label': dict(ACTIVE_CHOICES)[new], 'kpis': {}})
    messages.success(request, f'{label} is now {dict(ACTIVE_CHOICES)[new]}.')
    next_url = request.POST.get('next', '')
    return redirect(next_url if next_url.startswith('/') and not next_url.startswith('//') else list_url)


@staff_required(full_access=True)
def master_active(request, kind, pk):
    m = _get(kind)
    if not _has_active(m):
        raise Http404('This list has no Active / Inactive')
    obj = get_object_or_404(m.model, pk=pk)
    return set_active(request, obj, reverse('erp:master_list', args=[m.slug]),
                      f'{m.one.capitalize()} {_label(m, obj)}')


@staff_required
def master_quick_add(request, kind):
    """The "+" next to a dropdown: add one name to a list without leaving the form (POST, JSON)."""
    m = _get(kind)
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'POST only.'}, status=405)
    if not any(f.name == 'name' for f in m.model._meta.fields) or m.slug == 'extra-components':
        return JsonResponse({'ok': False, 'error': 'Add this one from its own page.'}, status=400)
    name = request.POST.get('name', '').strip()
    if not name:
        return JsonResponse({'ok': False, 'error': 'Type a name.'}, status=400)
    parent_field = QUICK_ADD_PARENT.get(m.slug)
    parent = request.POST.get('parent', '').strip()
    if parent and not parent.isdigit():
        parent = ''
    if m.model in SUB_CATEGORY_MODELS and not parent:
        return JsonResponse({'ok': False, 'error': 'Choose the category first.'}, status=400)
    lookup = {'name__iexact': name}
    if m.model in SUB_CATEGORY_MODELS:
        lookup['category_id'] = parent
    existing = m.model.objects.filter(**lookup).first()
    if existing:
        if parent_field == 'section' and parent and existing.section_id and str(existing.section_id) != parent:
            return JsonResponse({'ok': False, 'error': f'"{existing.name}" is already under {existing.section}.'},
                                status=400)
        changed = []
        if _has_active(m) and not existing.is_active:
            existing.is_active = True
            changed.append('is_active')
        if parent_field == 'section' and parent and not existing.section_id:
            existing.section_id = int(parent)
            changed.append('section')
        if changed:
            existing.save(update_fields=changed)
        return JsonResponse({'ok': True, 'id': existing.pk, 'name': existing.name, 'existed': True,
                             'parent': parent})
    next_order = (m.model.objects.aggregate(top=Max('order'))['top'] or 0) + 1
    data = {'name': name, 'order': next_order, 'is_active': 'on'}
    if parent_field and parent:
        data[parent_field] = parent
    if m.model is Supplier:
        data['credit_days'] = 0
    form = m.form(data)
    if not form.is_valid():
        error = next(iter(form.errors.values()))[0]
        return JsonResponse({'ok': False, 'error': error}, status=400)
    obj = _stamp(form.save(commit=False), request.user)
    obj.save()
    form.save_m2m()
    return JsonResponse({'ok': True, 'id': obj.pk, 'name': obj.name, 'parent': parent})


@staff_required(full_access=True)
def jc_layout(request):
    """Master > Job card layout: pick a Product type, then a Job type (or All job types), and set which job card
    header boxes and Paper details columns show, their order and names. A Product type + Job type without its own
    layout uses the product type's "All job types" one."""
    src = request.POST if request.method == 'POST' else request.GET
    types = ProductType.objects.filter(is_active=True)
    pick = lambda qs, raw: qs.filter(pk=raw).first() if str(raw or '').isdigit() else None
    ptype = pick(types, src.get('type'))
    kinds = JobType.objects.filter(is_active=True)
    if ptype and ptype.job_types.exists():
        kinds = ptype.job_types.filter(is_active=True)      # only this type's job types (Master > Product types)
    kind = pick(kinds, src.get('kind')) if ptype else None
    own = JobCardLayout.objects.filter(product_type=ptype, job_type=kind).first() if ptype else None
    here = reverse('erp:jc_layout') + ('?' + urlencode({'type': ptype.pk, **({'kind': kind.pk} if kind else {})})
                                       if ptype else '')
    if request.method == 'POST' and ptype:
        if request.POST.get('reset'):
            if own:
                own.delete()
            messages.success(request, f'{ptype} · {kind}: now uses the "All job types" layout.')
            return redirect(here)
        form = list_forms.JobCardLayoutForm(request.POST)
        if form.is_valid():
            JobCardLayout.objects.update_or_create(product_type=ptype, job_type=kind,
                                                   defaults={'layout': form.cleaned_data['layout']})
            messages.success(request, f'Job card layout saved for {ptype} · {kind or "All job types"}.')
            return redirect(here)
    shown = own or (JobCardLayout.for_card(ptype, kind) if ptype else None)
    form = list_forms.JobCardLayoutForm(layout=shown.layout if shown else None)
    if own or not ptype:
        source = ''
    elif shown and shown.pk:
        source = f'No layout of its own yet: showing {ptype} · All job types. Save to give {kind} its own.'
    else:
        source = 'No layout saved yet: showing the usual boxes.'
    saved = list(JobCardLayout.objects.select_related('product_type', 'job_type').order_by(
        'product_type__order', 'product_type__name', 'job_type__name'))
    for l in saved:                                         # the one open now is highlighted
        l.on = bool(ptype) and l.product_type_id == ptype.pk and l.job_type_id == (kind.pk if kind else None)
    return render(request, 'erp/lists/jc_layout.html', {
        'types': types, 'kinds': kinds, 'ptype': ptype, 'kind': kind, 'own': own, 'form': form, 'source': source,
        'saved': saved,
    })
