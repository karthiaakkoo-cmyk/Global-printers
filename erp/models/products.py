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

    def hidden_job_sections(self):
        """Codes of the job card sections this product type does not need."""
        return [code for code, field, _ in self.JOB_SECTIONS if not getattr(self, field)]

    class Meta(_NamedList.Meta):
        verbose_name = 'product type'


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
    name = models.CharField('Item name', max_length=150, unique=True)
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

    def __str__(self):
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
