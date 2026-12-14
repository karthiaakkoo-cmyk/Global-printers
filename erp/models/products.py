"""Items you make and sell (Master Data -> Items): covers, bill books, notices, invitations, calendars ...
What you buy and use up (paper, ink, plates, chemicals ...) is StockItem, shown as Consumables."""
from decimal import Decimal

from django.db import models

from .base import ZERO, _NamedList


class ProductSection(_NamedList):
    """Top level of the item tree: Covers and envelopes, Bill books and pads, Notices, Calendars ..."""
    class Meta(_NamedList.Meta):
        verbose_name = 'item section'


class ProductCategory(_NamedList):
    """Second level, inside a section: Covers and envelopes -> Kraft cover, White cover, Window cover ..."""
    section = models.ForeignKey(ProductSection, on_delete=models.PROTECT, null=True, blank=True,
                                related_name='categories')

    class Meta(_NamedList.Meta):
        verbose_name = 'item category'
        verbose_name_plural = 'item categories'


class ProductSubCategory(models.Model):
    """Third level, inside a category: Kraft cover -> Plain, Printed; Bill book -> Duplicate, Triplicate.
    The same name may repeat under different categories."""
    category = models.ForeignKey(ProductCategory, on_delete=models.PROTECT, related_name='sub_categories')
    name = models.CharField(max_length=80)
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField('In use', default=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'item sub-category'
        verbose_name_plural = 'item sub-categories'
        constraints = [models.UniqueConstraint(fields=['category', 'name'], name='uniq_product_subcategory')]

    def __str__(self):
        return self.name


class Finish(_NamedList):
    """Finishing types for items: Water coat, Lamination, Die cut, Numbering, Perforation, Binding ..."""
    class Meta(_NamedList.Meta):
        verbose_name = 'finishing type'


class ProductType(_NamedList):
    """How a product is made: Offset print, Digital print, Screen print, Flex / vinyl, Outsourced ...
    Also which job card sections a job of this type needs (the others are hidden on the job card)."""
    # job card section code -> field below; the job card shows a section only when its field is True
    JOB_SECTIONS = [('paper', 'jc_paper', 'Paper size / side / details'), ('materials', 'jc_materials', 'Materials needed'),
                    ('plates', 'jc_plates', 'Paper and plates'), ('binding', 'jc_binding', 'Binding details')]
    description = models.CharField('Description', max_length=200, blank=True)
    jc_paper = models.BooleanField('Paper size / side / details', default=True)
    jc_materials = models.BooleanField('Materials needed', default=True)
    jc_plates = models.BooleanField('Paper and plates', default=True)
    jc_binding = models.BooleanField('Binding details', default=True)
    jc_paper_form = models.BooleanField(
        'Job card: paper form boxes', default=False,
        help_text='On: the job card also asks 1st-4th copy and Set, like the paper Job Order Form (e.g. Multi colour offset)')
    jc_cover_form = models.BooleanField(
        'Job card: cover form boxes', default=False,
        help_text='On: the job card also asks Multi colour / Single colour, like the paper Cover Job Order Form')


    jc_cut_size = models.BooleanField('Job card: Cutting size', default=False,
                                      help_text='On: the job card asks the cutting size (1/2, 1/4, 1/8 ...) and '
                                                'works out the sheets to cut')
    jc_route = models.BooleanField('Job card: Work order', default=False,
                                   help_text='On: the job card asks the departments in order (Designing, Printing, '
                                             'Cutting, Die cutting, Making) and each desk sends the job to the next')
    route_default = models.CharField('Default work order', max_length=60, blank=True)
    job_types = models.ManyToManyField('erp.JobType', blank=True, related_name='product_types',
                                       verbose_name='Job types',
                                       help_text='The job types a job card of this type can pick. None = all job types')

    def hidden_job_sections(self):
        """Codes of the job card sections this product type does not need."""
        return [code for code, field, _ in self.JOB_SECTIONS if not getattr(self, field)]

    class Meta(_NamedList.Meta):
        verbose_name = 'product type'


class JobCardLayout(models.Model):
    """Master > Job card layout: for a Product type + Job type, the order, names and Show / Hide of the job card's
    header boxes and Paper details columns. Job type blank = all job types of the product type (used when the job
    type has no layout of its own); no layout at all = the usual boxes."""
    # The boxes, in their usual order:
    # (code, name on the job card, must show, shown by default)
    JC_HEADER = [('processing_type', 'Processing type', False, True),
                 ('print_colour', 'Print colour', False, False), ('plate_type', 'Plate / master', False, True),
                 ('plate_kind', 'Plate kind', False, True)]
    JC_COLUMNS = [('job', 'Material name', True, True), ('colour', 'Print colour', False, True), ('size', 'Size', False, True),
                  ('paper_size', 'Paper size', False, True), ('sides', 'Side', False, True), ('gsm', 'GSM', False, True),
                  ('planned_qty', 'No. of copies', True, True), ('attachment', 'Attachment', False, True),
                  ('total_amount', 'Total ₹', False, True), ('advance', 'Advance ₹', False, True)]
    JC_GROUPS = [('header', 'Header boxes', JC_HEADER), ('cols', 'Paper details columns', JC_COLUMNS)]

    product_type = models.ForeignKey(ProductType, on_delete=models.CASCADE, related_name='jc_layouts',
                                     verbose_name='Product type')
    job_type = models.ForeignKey('erp.JobType', on_delete=models.CASCADE, null=True, blank=True,
                                 related_name='jc_layouts', verbose_name='Job type')
    layout = models.JSONField('Job card layout', default=dict, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['product_type', 'job_type'], name='uniq_jc_layout'),
                       models.UniqueConstraint(fields=['product_type'], condition=models.Q(job_type__isnull=True),
                                               name='uniq_jc_layout_all_kinds')]

    def __str__(self):
        return f'{self.product_type} · {self.job_type or "All job types"}'

    @classmethod
    def for_card(cls, product_type, job_type=None):
        """The layout a job card uses: Product type + Job type, else the product type's "All job types" one, else
        the usual boxes (unsaved)."""
        if product_type:
            found = {l.job_type_id: l for l in cls.objects.filter(product_type=product_type)}
            if job_type and job_type.pk in found:
                return found[job_type.pk]
            if None in found:
                return found[None]
        return cls(product_type=product_type, job_type=None)

    @classmethod
    def normalize_layout(cls, raw):
        """Any saved / posted layout -> {'header': [{key, label, show}], 'cols': [...]}: every box once, in the saved
        order (new boxes at the end), blank name = the usual name, boxes that must show always shown."""
        raw = raw if isinstance(raw, dict) else {}
        out = {}
        for group, _, boxes in cls.JC_GROUPS:
            known = {code: (name, must, default) for code, name, must, default in boxes}
            rows, seen = [], set()
            for item in raw.get(group) or []:
                code = item.get('key') if isinstance(item, dict) else None
                if code in known and code not in seen:
                    seen.add(code)
                    label = ' '.join(str(item.get('label') or '').split())[:40]
                    rows.append({'key': code, 'label': '' if label == known[code][0] else label,
                                 'show': bool(known[code][1] or item.get('show'))})
            rows += [{'key': code, 'label': '', 'show': default} for code, _, _, default in boxes if code not in seen]
            out[group] = rows
        return out

    def rows(self):
        """The job card layout with names: {'header': [{key, label, name, show, must}], 'cols': [...]}."""
        data, out = self.normalize_layout(self.layout), {}
        for group, _, boxes in self.JC_GROUPS:
            known = {code: (name, must) for code, name, must, _ in boxes}
            out[group] = [{**row, 'name': known[row['key']][0], 'must': known[row['key']][1]} for row in data[group]]
        return out

    def shows(self, code):
        """Is this job card box shown?"""
        return any(row['show'] for group in self.normalize_layout(self.layout).values() for row in group
                   if row['key'] == code)


class PaperType(_NamedList):
    """Paper / board kinds for the Paper dropdowns (Items, Quotations): Maplitho, Art paper, Duplex board ..."""
    description = models.CharField('Description', max_length=200, blank=True)

    class Meta(_NamedList.Meta):
        verbose_name = 'paper type'


class Product(models.Model):
    """One item you sell, e.g. "Kraft cover 10.5 x 4.5" or "Bill book 1/8 demy, 50 x 2"."""
    UNIT_SUGGESTIONS = ['pcs', 'book', 'pad', 'box', 'bundle', 'ream', 'set', 'sheet']
    SIZE_SUGGESTIONS = ['10.5 x 4.5', '9 x 4', '9 x 6', '11 x 5', '12 x 5', '12 x 10', '15 x 11', '16 x 12',
                        '3.5 x 2.75', '6.75 x 4.25', 'A4', 'A5', '1/4 demy', '1/8 demy', '1/4 crown']
    NONE, SINGLE, TWO, MULTI = 'none', 'single', 'two', 'multi'
    COLOURS = [(SINGLE, 'Single colour'), (TWO, 'Two colour'), (MULTI, 'Multicolour'), (NONE, 'Plain (no print)')]
    ONE_SIDE, BOTH_SIDES = 'single', 'fb'
    SIDES = [(ONE_SIDE, 'Single side'), (BOTH_SIDES, 'Front and back (F/B)')]

    code = models.CharField('Item code', max_length=20, unique=True, blank=True, editable=False,
                            help_text='Given automatically: IT-0001, IT-0002 ...')
    name = models.CharField('Item name', max_length=150)          # one name, many sizes: name + size is unique
    section = models.ForeignKey(ProductSection, on_delete=models.PROTECT, null=True, blank=True,
                                related_name='items')
    category = models.ForeignKey(ProductCategory, on_delete=models.PROTECT, null=True, blank=True,
                                 related_name='items')
    sub_category = models.ForeignKey(ProductSubCategory, on_delete=models.PROTECT, null=True, blank=True,
                                     related_name='items', verbose_name='Sub-category')
    # ---- how it is made ----
    size = models.CharField(max_length=40, blank=True)
    paper = models.CharField('Paper / board', max_length=80, blank=True)
    gsm = models.PositiveSmallIntegerField('GSM', null=True, blank=True)
    gsm_unit = models.CharField('GSM unit', max_length=10, default='gsm',
                                choices=[('gsm', 'gsm'), ('kg', 'kg'), ('micron', 'micron')])
    colours = models.CharField('Printing', max_length=10, choices=COLOURS, default=SINGLE)
    sides = models.CharField('Sides', max_length=10, choices=SIDES, default=ONE_SIDE)
    finishing = models.ManyToManyField(Finish, blank=True, related_name='items', verbose_name='Finishing',
                                       help_text='Pick all that apply: lamination, die cut, numbering, binding ...')
    machine = models.ForeignKey('erp.Machine', on_delete=models.PROTECT, null=True, blank=True,
                                related_name='products', verbose_name='Machine',
                                help_text='The machine it is usually made on. Leave blank for any machine.')
    # ---- selling ----
    unit = models.CharField('Sold per', max_length=20, default='pcs')
    pack_qty = models.PositiveIntegerField('Pieces per box / bundle', null=True, blank=True,
                                           help_text='e.g. 250 covers in a box')
    hsn_code = models.CharField('HSN / SAC code', max_length=20, blank=True)
    gst_percent = models.DecimalField('GST %', max_digits=5, decimal_places=2, default=Decimal('18'))
    sale_rate = models.DecimalField('Sale rate ₹', max_digits=12, decimal_places=2, default=ZERO,
                                    help_text='Your rate per unit')
    price_list = models.JSONField('Price list', default=list, blank=True,
                                  help_text='[[up to copies, price ₹ for the lot], ...], smallest first')
    extra_qty = models.PositiveIntegerField('Every extra copies', null=True, blank=True,
                                            help_text='After the last row, e.g. every extra 1000 copies')
    extra_price = models.DecimalField('Price ₹ for each extra lot', max_digits=12, decimal_places=2, null=True,
                                      blank=True, help_text='e.g. ₹450 for each extra 1000 copies')
    note = models.TextField('Notes', blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField('In use', default=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'item'
        constraints = [models.UniqueConstraint(fields=['name', 'size'], name='uniq_item_name_size')]

    def __str__(self):
        """'Kraft cover 9 x 6': the name, and the size when the name does not have it already."""
        squash = lambda t: ''.join(t.split()).lower()            # noqa: E731
        if self.size and not squash(self.name).endswith(squash(self.size)):
            return f'{self.name} {self.size}'
        return self.name

    def price_for(self, qty):
        """Price for the whole lot from the price list: the first slab that covers qty.
        Above the biggest slab: + the extra price for every extra lot (a part lot counts as a full lot),
        or the biggest slab's per-copy price when no extra price is set. No list: sale rate x qty."""
        qty = int(qty or 0)
        if qty <= 0:
            return None
        slabs = sorted((int(u), Decimal(str(p))) for u, p in (self.price_list or []))
        for upto, price in slabs:
            if qty <= upto:
                return price
        if slabs:
            upto, price = slabs[-1]
            if self.extra_qty and self.extra_price is not None:
                lots = -(-(qty - upto) // self.extra_qty)          # round up: 1500 copies = 1 extra lot of 1000
                return price + lots * self.extra_price
            return (price * qty / upto).quantize(Decimal('1'))
        if self.sale_rate:
            return (self.sale_rate * qty).quantize(Decimal('0.01'))
        return None

    @property
    def group_path(self):
        """"Covers and envelopes › Kraft cover › Plain" for lists."""
        return ' › '.join(str(x) for x in (self.section, self.category, self.sub_category) if x) or '-'

    @property
    def finishing_names(self):
        """"Lamination matt, Die cut" for lists (prefetch 'finishing' to avoid a query per row)."""
        return ', '.join(f.name for f in self.finishing.all())

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_product_code(set(Product.objects.values_list('code', flat=True)))
        super().save(*args, **kwargs)


def next_product_code(taken):
    """IT-0001, IT-0002 ... (the first free number after the highest one)."""
    numbers = [int(c[3:]) for c in taken if c and c.startswith('IT-') and c[3:].isdigit()]
    n = max(numbers, default=0) + 1
    while f'IT-{n:04d}' in taken:
        n += 1
    return f'IT-{n:04d}'


# --------------------------------------------------------------------------
# Covers: sizes (with how many covers one sheet gives and the die size), the papers covers are made of,
# and the cover stock (made covers kept ready, per size and paper).
# --------------------------------------------------------------------------
class CoverPaper(_NamedList):
    """What a cover is made of: White 70 gsm, Buff 70 gsm, Kraft 70 gsm, Manila, Window, Vibuthi pink ...
    The sheet it is cut from decides how many covers one sheet gives (see CoverSize)."""
    WHITE_SHEET, KRAFT_SHEET = 'white', 'kraft'
    SHEETS = [(WHITE_SHEET, 'White / Buff sheet 58.5 x 91'), (KRAFT_SHEET, 'Kraft sheet 91 x 117')]
    sheet = models.CharField('Cut from', max_length=6, choices=SHEETS, default=WHITE_SHEET)

    class Meta(_NamedList.Meta):
        verbose_name = 'cover paper'


class CoverSize(_NamedList):
    """One cover size, e.g. "9 x 4": covers per sheet (1/8 = 8 covers from one 58.5 x 91 sheet) and die size."""
    ups_white = models.PositiveSmallIntegerField('Covers per White / Buff sheet (58.5 x 91)', null=True, blank=True,
                                                 help_text='e.g. 8 for 1/8')
    ups_kraft = models.PositiveSmallIntegerField('Covers per Kraft sheet (91 x 117)', null=True, blank=True,
                                                 help_text='e.g. 16 for 1/16')
    die_size = models.CharField('Die size', max_length=30, blank=True, help_text='e.g. 10.5 x 8.5')

    class Meta(_NamedList.Meta):
        verbose_name = 'cover size'

    def ups_for(self, paper):
        """Covers one sheet gives for this paper (None when not set)."""
        if paper is None:
            return None
        return self.ups_kraft if paper.sheet == CoverPaper.KRAFT_SHEET else self.ups_white


class CutSize(_NamedList):
    """A cutting size for the job card (cutting before printing): 1/2, 1/4, 1/8 ... = pieces from one full sheet."""
    ups = models.PositiveSmallIntegerField('Pieces per sheet', help_text='e.g. 8 for 1/8')
    cols = models.PositiveSmallIntegerField('Pieces across', null=True, blank=True,
                                            help_text='For the picture only: pieces in one row (blank = worked out)')

    class Meta(_NamedList.Meta):
        verbose_name = 'cutting size'


# Cover job card "Work order": the departments a Cover goes through, in the order picked on the job card
COVER_STEPS = [('design', 'Designing'), ('print', 'Printing'), ('cut', 'Cutting'), ('diecut', 'Die cutting'),
               ('making', 'Cover making')]
COVER_NO_PRINT_ROUTE = 'cut,diecut,making'       # Print colour = Without print: always this order


def route_steps(text):
    """'cut,diecut,design' -> ['cut', 'diecut', 'design'] (unknown or repeated codes dropped)."""
    known, out = dict(COVER_STEPS), []
    for code in (text or '').split(','):
        code = code.strip()
        if code in known and code not in out:
            out.append(code)
    return out


def route_text(text):
    """'cut,diecut' -> 'Cutting → Die cutting'."""
    labels = dict(COVER_STEPS)
    return ' → '.join(labels[c] for c in route_steps(text))


class CoverRoute(_NamedList):
    """A ready-made Cover work order, e.g. "Print first": Designing → Printing → Cutting → Die cutting → Making.
    Picked on the Cover job card to fill its Work order (which can still be changed there)."""
    steps = models.CharField('Work order', max_length=60, help_text='Click the departments in the order the job goes')
    is_default = models.BooleanField('Default', default=False, help_text='Filled in on a new Cover job card')

    class Meta(_NamedList.Meta):
        verbose_name = 'work order route'

    @property
    def steps_text(self):
        return route_text(self.steps)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.is_default:                       # only one default route
            CoverRoute.objects.exclude(pk=self.pk).filter(is_default=True).update(is_default=False)


class CoverStock(models.Model):
    """One line of the cover stock register: covers in (+) or out (-) for a size and paper on a date."""
    date = models.DateField('Date')
    size = models.ForeignKey(CoverSize, on_delete=models.PROTECT, related_name='stock', verbose_name='Cover size')
    paper = models.ForeignKey(CoverPaper, on_delete=models.PROTECT, related_name='stock', verbose_name='Paper')
    qty = models.IntegerField('Qty', help_text='Covers in (+) or out (-)')
    note = models.CharField('Note', max_length=200, blank=True)
    job_card = models.ForeignKey('erp.JobCard', on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name='cover_stock', verbose_name='Job card')
    created_by = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['date', 'id']
        verbose_name = 'cover stock line'

    def __str__(self):
        return f'{self.size} {self.paper}: {self.qty:+d}'

    @staticmethod
    def balance(size, paper):
        return CoverStock.objects.filter(size=size, paper=paper).aggregate(n=models.Sum('qty'))['n'] or 0
