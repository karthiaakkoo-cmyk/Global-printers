"""Purchase & Supplier Ledger Kit: suppliers (with credit days) and purchase bills.
What you bought is picked from the Item master (stock.StockItem)."""
from decimal import Decimal

from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from .base import ZERO, _NamedList
from .leads import City, Country, District, State
from .stock import ItemCategory, StockItem, StockMovement

IMAGE_TYPES = ['jpg', 'jpeg', 'png', 'webp']
DOCUMENT_TYPES = ['pdf', 'jpg', 'jpeg', 'png', 'webp', 'doc', 'docx', 'xls', 'xlsx']
MAX_UPLOAD_MB = 5


class Supplier(_NamedList):
    """A vendor: who you buy from (paper, ink, job work, services). Credit days = days they give you to pay.
    Shown as "Vendors" in Master Data; purchase bills and the supplier ledger use it."""
    MATERIAL = 'material'
    JOB_WORK = 'job_work'
    SERVICE = 'service'
    TYPES = [(MATERIAL, 'Material supplier'), (JOB_WORK, 'Job work'), (SERVICE, 'Service')]

    code = models.CharField('Vendor code', max_length=20, unique=True, blank=True,
                            editable=False,
                            help_text='Given automatically: V-0001, V-0002 ...')
    vendor_type = models.CharField('Vendor type', max_length=10, choices=TYPES, default=MATERIAL)
    category = models.ForeignKey(ItemCategory, on_delete=models.PROTECT, null=True, blank=True,
                                 related_name='vendors', verbose_name='Main supply')
    contact_person = models.CharField('Contact person', max_length=80, blank=True)
    phone = models.CharField('Phone (no +)', max_length=30, blank=True)
    alt_phone = models.CharField('Other phone', max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    city = models.ForeignKey(City, on_delete=models.PROTECT, null=True, blank=True, related_name='vendors')
    district = models.ForeignKey(District, on_delete=models.PROTECT, null=True, blank=True, related_name='vendors')
    state = models.ForeignKey(State, on_delete=models.PROTECT, null=True, blank=True, related_name='vendors')
    country = models.ForeignKey(Country, on_delete=models.PROTECT, null=True, blank=True, related_name='vendors')
    pincode = models.CharField('PIN code', max_length=10, blank=True)
    gstin = models.CharField('GSTIN', max_length=15, blank=True)
    pan = models.CharField('PAN', max_length=10, blank=True)
    credit_days = models.PositiveSmallIntegerField('Credit days', default=0,
                                                   help_text='Days the supplier gives you to pay')
    credit_limit = models.DecimalField('Credit limit ₹', max_digits=12, decimal_places=2, default=ZERO,
                                       help_text='Most you want to owe them at a time (0 = no limit)')
    bank_name = models.CharField('Bank name', max_length=80, blank=True)
    account_name = models.CharField('Account name', max_length=120, blank=True)
    account_no = models.CharField('Account number', max_length=30, blank=True)
    ifsc = models.CharField('IFSC', max_length=11, blank=True)
    upi_id = models.CharField('UPI ID', max_length=80, blank=True)
    note = models.TextField('Notes', blank=True)
    image = models.FileField('Image', upload_to='vendors/images/', blank=True,
                             validators=[FileExtensionValidator(IMAGE_TYPES)],
                             help_text='Shop photo, visiting card or logo (JPG, PNG or WEBP)')
    document = models.FileField('Document', upload_to='vendors/documents/', blank=True,
                                validators=[FileExtensionValidator(DOCUMENT_TYPES)],
                                help_text='GST certificate, agreement, cancelled cheque ... (PDF, image, Word or Excel)')

    class Meta(_NamedList.Meta):
        verbose_name = 'vendor'

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_vendor_code(set(Supplier.objects.values_list('code', flat=True)))
        super().save(*args, **kwargs)


def next_vendor_code(taken):
    """V-0001, V-0002 ... (the first free number after the highest one)."""
    numbers = [int(c[2:]) for c in taken if c and c.startswith('V-') and c[2:].isdigit()]
    n = max(numbers, default=0) + 1
    while f'V-{n:04d}' in taken:
        n += 1
    return f'V-{n:04d}'


class Purchase(models.Model):
    """
    One row per bill line. Only what is typed is stored; amount, bill total, balance,
    pay-by date and status are worked out (see erp/calc/purchase.py).
    """
    bill_no = models.CharField('Bill no.', max_length=40)
    date = models.DateField('Bill date', default=timezone.localdate)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name='purchases')
    item = models.ForeignKey(StockItem, on_delete=models.PROTECT, related_name='purchases')
    qty = models.DecimalField('Qty', max_digits=12, decimal_places=2)
    unit = models.CharField(max_length=20, blank=True)
    rate = models.DecimalField('Rate ₹', max_digits=12, decimal_places=2)
    gst_percent = models.DecimalField('GST %', max_digits=5, decimal_places=2, default=Decimal('18'))
    paid = models.DecimalField('Paid so far ₹', max_digits=12, decimal_places=2, default=ZERO,
                               help_text='Type the total paid on this bill so far')
    note = models.CharField(max_length=200, blank=True)
    stock_move = models.OneToOneField(StockMovement, on_delete=models.SET_NULL, null=True, blank=True,
                                      editable=False, related_name='purchase',
                                      help_text='The Inward row this bill added to the stock register')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f'{self.bill_no} · {self.supplier}'

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self.sync_stock()

    def sync_stock(self):
        """Keep this bill's Inward row in step: added on save, changed on edit, removed if the item keeps no stock."""
        move = self.stock_move
        if not self.item.keep_stock:
            if move:
                self.stock_move = None
                Purchase.objects.filter(pk=self.pk).update(stock_move=None)
                move.delete()
            return
        move = move or StockMovement(movement=StockMovement.INWARD)
        move.date, move.item, move.qty = self.date, self.item, self.qty
        move.party, move.ref = self.supplier.name[:120], f'Bill {self.bill_no}'[:60]
        move.note = 'Added by the purchase bill'
        move.save()
        if self.stock_move_id != move.pk:
            self.stock_move = move
            Purchase.objects.filter(pk=self.pk).update(stock_move=move)

    @property
    def amount(self):
        return self.qty * self.rate

    @property
    def total(self):
        """Bill total with GST."""
        return self.amount * (1 + self.gst_percent / 100)

    @property
    def gst(self):
        return self.total - self.amount

    @property
    def balance(self):
        return self.total - self.paid


@receiver(post_delete, sender=Purchase)
def _purchase_deleted(sender, instance, **kwargs):
    """Bill deleted: its Inward row goes too, so stock comes down again."""
    if instance.stock_move_id:
        StockMovement.objects.filter(pk=instance.stock_move_id).delete()


def next_po_no(taken):
    """PO-0001, PO-0002 ... (the first free number after the highest one)."""
    numbers = [int(c[3:]) for c in taken if c and c.startswith('PO-') and c[3:].isdigit()]
    n = max(numbers, default=0) + 1
    while f'PO-{n:04d}' in taken:
        n += 1
    return f'PO-{n:04d}'


class PurchaseOrder(models.Model):
    """What you ask a supplier to send (before the bill). When the goods come, "Received" opens a
    purchase bill filled from it; saving that bill adds the stock and marks this order Received."""
    OPEN, RECEIVED, CANCELLED = 'open', 'received', 'cancelled'
    STATUSES = [(OPEN, 'Open'), (RECEIVED, 'Received'), (CANCELLED, 'Cancelled')]

    po_no = models.CharField('PO no.', max_length=20, unique=True, blank=True, editable=False,
                             help_text='Given automatically: PO-0001, PO-0002 ...')
    date = models.DateField('PO date', default=timezone.localdate)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name='purchase_orders')
    item = models.ForeignKey(StockItem, on_delete=models.PROTECT, related_name='purchase_orders',
                             verbose_name='Consumable')
    qty = models.DecimalField('Qty', max_digits=12, decimal_places=2)
    unit = models.CharField('UOM', max_length=20, blank=True)
    rate = models.DecimalField('Rate ₹', max_digits=12, decimal_places=2)
    expected_on = models.DateField('Expected on', null=True, blank=True)
    job_card = models.ForeignKey('erp.JobCard', on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name='purchase_orders', verbose_name='For job card',
                                 help_text='The job this material is bought for (leave blank for general stock)')
    status = models.CharField(max_length=10, choices=STATUSES, default=OPEN)
    note = models.CharField(max_length=200, blank=True)
    purchase = models.OneToOneField(Purchase, on_delete=models.SET_NULL, null=True, blank=True, editable=False,
                                    related_name='purchase_order', help_text='The purchase bill made when it came')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', '-id']
        verbose_name = 'purchase order'

    def __str__(self):
        return f'{self.po_no} · {self.supplier}'

    def save(self, *args, **kwargs):
        if not self.po_no:
            self.po_no = next_po_no(set(PurchaseOrder.objects.values_list('po_no', flat=True)))
        super().save(*args, **kwargs)

    @property
    def amount(self):
        return self.qty * self.rate
