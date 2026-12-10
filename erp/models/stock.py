"""Paper & Ink Stock Kit: items (the Item master), machine / place list, stock movements."""
import re
from decimal import Decimal

from django.db import models
from django.utils import timezone

from .base import ZERO, _NamedList


# --------------------------------------------------------------------------
# Paper & Ink Stock Kit: items, machine / place list, stock movements
# --------------------------------------------------------------------------
class StockPlace(_NamedList):
    """Machine / place that stock is issued to (or returned from), e.g. Offset 4 colour, Store."""
    class Meta(_NamedList.Meta):
        pass


class ItemSection(_NamedList):
    """Top level of the consumable tree: Paper, Board, Ink, Plates, Chemicals, Other consumables, Job work."""
    class Meta(_NamedList.Meta):
        pass


class ItemCategory(_NamedList):
    """Second level, inside a section: Paper -> Copier paper, Maplitho paper, Kraft paper ..."""
    section = models.ForeignKey(ItemSection, on_delete=models.PROTECT, null=True, blank=True,
                                related_name='categories')

    class Meta(_NamedList.Meta):
        verbose_name_plural = 'item categories'


class ItemSubCategory(models.Model):
    """Third level, inside a category: Copier paper -> A4, Legal; Maplitho paper -> White, Colour.
    The same name may repeat under different categories (A4 under Copier and Bond)."""
    category = models.ForeignKey(ItemCategory, on_delete=models.PROTECT, related_name='sub_categories')
    name = models.CharField(max_length=80)
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField('In use', default=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'item sub-category'
        verbose_name_plural = 'item sub-categories'
        constraints = [models.UniqueConstraint(fields=['category', 'name'], name='uniq_item_subcategory')]

    def __str__(self):
        return self.name


def make_item_code(name, taken):
    """Short unique code from a name: "Binding job work" -> "BIN-JOB" (then BIN-JOB-2 ...)."""
    words = re.findall(r'[A-Za-z0-9]+', name) or ['ITEM']
    base = '-'.join(w[:3] for w in words[:2]).upper()
    code, n = base, 2
    while code in taken:
        code, n = f'{base}-{n}', n + 1
    return code


class StockItem(models.Model):
    """One consumable: paper, board, ink, plate, chemical, blanket, gum ... or a service you buy.
    Shown as Master Data -> Consumables (what you make and sell is Product, shown as Items).
    Stock pages show only items with "Keep stock" ticked; purchase bills can use any item."""
    UNIT_SUGGESTIONS = ['kg', 'ream', 'pcs', 'sheets', 'mt', 'litre', 'packet', 'roll', 'box', 'bundle']   # mt = metre
    # Paper & Board Stock Register: what the store keeper writes in the item name
    BRAND_SUGGESTIONS = ['TNPL', 'SPB', 'Spectrum', 'Wesco', 'JK', 'Andhra', 'DFC', 'ITC', 'BILT']
    SIZE_SUGGESTIONS = ['A4', 'Legal', 'F/S', 'Demy', 'D/Demy', 'Crown', 'D/Crown', '23 x 36', '25 x 36', '22 x 28']
    COLOUR_SUGGESTIONS = ['White', 'Yellow', 'Pink', 'Green', 'Blue', 'Buff', 'Manila', 'Brown']
    PACK_SUGGESTIONS = ['packet', 'ream', 'bundle', 'box']

    code = models.CharField('Item code', max_length=20, unique=True)
    description = models.CharField('Item name', max_length=150)
    section = models.ForeignKey(ItemSection, on_delete=models.PROTECT, null=True, blank=True,
                                related_name='items')
    category = models.ForeignKey(ItemCategory, on_delete=models.PROTECT, null=True, blank=True,
                                 related_name='items')
    sub_category = models.ForeignKey(ItemSubCategory, on_delete=models.PROTECT, null=True, blank=True,
                                     related_name='items', verbose_name='Sub-category')
    unit = models.CharField(max_length=20, default='kg')
    # ---- paper / board details (blank for ink, plates, services ...) ----
    brand = models.CharField('Brand / mill', max_length=60, blank=True)
    gsm = models.PositiveSmallIntegerField('GSM', null=True, blank=True)
    size = models.CharField('Size', max_length=30, blank=True)
    colour = models.CharField('Colour', max_length=30, blank=True)
    weight_kg = models.DecimalField('Ream weight (kg)', max_digits=7, decimal_places=2, null=True, blank=True,
                                    help_text='The number in the name, e.g. 18.6 in "SPB 18.6 Yellow"')
    pack_unit = models.CharField('Pack', max_length=20, blank=True, help_text='How it comes: packet, ream, bundle')
    sheets_per_pack = models.PositiveIntegerField('Sheets per pack', null=True, blank=True,
                                                  help_text='A4 packet / ream = 500 sheets')
    # ---- consumables: blanket, roller, gum ... can belong to one machine ----
    machine = models.ForeignKey('erp.Machine', on_delete=models.PROTECT, null=True, blank=True,
                                related_name='consumables', verbose_name='For machine',
                                help_text='Leave blank if any machine uses it')
    hsn_code = models.CharField('HSN / SAC code', max_length=20, blank=True)
    gst_percent = models.DecimalField('GST %', max_digits=5, decimal_places=2, default=Decimal('18'))
    opening_stock = models.DecimalField('Opening stock', max_digits=12, decimal_places=3, default=ZERO)
    reorder_level = models.DecimalField('Reorder level', max_digits=12, decimal_places=3, default=ZERO,
                                        help_text='The stock at which you buy again')
    rate = models.DecimalField('Purchase rate ₹', max_digits=12, decimal_places=2, default=ZERO,
                               help_text='Your list rate per unit. Stock values use this rate.')
    sale_rate = models.DecimalField('Sale rate ₹', max_digits=12, decimal_places=2, default=ZERO,
                                    help_text='If you also sell this item as it is')
    keep_stock = models.BooleanField('Keep stock', default=True,
                                     help_text='Untick for services like binding job work')
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField('In use', default=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'consumable'

    def __str__(self):
        return f'{self.code} · {self.description}'

    @property
    def group_path(self):
        """"Paper › Copier paper › A4" for lists."""
        return ' › '.join(str(x) for x in (self.section, self.category, self.sub_category) if x) or '-'


class StockMovement(models.Model):
    """One row of the Inward & Issue register. Value = qty × the item's list rate."""
    INWARD = 'inward'
    ISSUE = 'issue'
    RETURN = 'return'
    MOVEMENT_CHOICES = [(INWARD, 'Inward'), (ISSUE, 'Issue'), (RETURN, 'Return')]

    date = models.DateField(default=timezone.localdate)
    movement = models.CharField(max_length=10, choices=MOVEMENT_CHOICES, default=ISSUE)
    item = models.ForeignKey(StockItem, on_delete=models.PROTECT, related_name='movements')
    qty = models.DecimalField('Qty', max_digits=12, decimal_places=3)
    place = models.ForeignKey(StockPlace, on_delete=models.PROTECT, null=True, blank=True, related_name='movements',
                              verbose_name='Machine / place', help_text='Where it was issued to or returned from')
    party = models.CharField('Supplier / issued to', max_length=120, blank=True)
    ref = models.CharField('Bill / job no.', max_length=60, blank=True, help_text='Type it to trace the row later')
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f'{self.date} · {self.get_movement_display()} · {self.item.code} · {self.qty}'

    # ---- calculated columns (white cells in the kit) ----
    @property
    def rate(self):
        return self.item.rate

    @property
    def value(self):
        return self.qty * self.item.rate

    @property
    def signed_qty(self):
        """Stock +/-: issue takes stock out, inward and return bring it in."""
        return -self.qty if self.movement == self.ISSUE else self.qty
