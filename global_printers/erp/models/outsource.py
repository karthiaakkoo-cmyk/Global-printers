"""Outsource work: jobs given outside (plate / CTP, lamination, die cut, binding ...).

OutsourceWorkType is the Master Data list. OutsourceWork is one send-out entry (Production -> Outsource work):
what went to which vendor for which job, when it should come back, and what it costs."""
from decimal import Decimal

from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone

from .base import ZERO, _NamedList
from .core import JobOrder
from .purchase import Supplier

DESIGN_TYPES = ['pdf', 'jpg', 'jpeg', 'png', 'webp', 'tif', 'tiff', 'cdr', 'ai', 'psd', 'eps', 'zip']
MAX_DESIGN_MB = 20


class OutsourceWorkType(_NamedList):
    """One kind of work given outside: Plate (CTP), Lamination, Die cut, Binding ...
    Unit, usual days, usual vendor and rate are filled in on a new send-out entry."""
    PLATES, SHEETS, COPIES, BOOKS, PADS, JOBS, SQ_INCH = 'plates', 'sheets', 'copies', 'books', 'pads', 'jobs', 'sq_inch'
    UNITS = [(PLATES, 'Plates'), (SHEETS, 'Sheets'), (COPIES, 'Copies'), (BOOKS, 'Books'), (PADS, 'Pads'),
             (JOBS, 'Jobs (one price)'), (SQ_INCH, 'Square inch')]

    unit = models.CharField('Counted in', max_length=10, choices=UNITS, default=COPIES)
    usual_days = models.PositiveSmallIntegerField('Usually back in (days)', default=1,
                                                  help_text='Days the vendor usually takes. Sets the expected date.')
    vendor = models.ForeignKey(Supplier, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name='outsource_types', verbose_name='Usual vendor',
                               help_text='Who you usually give this work to (Job work vendors)')
    rate = models.DecimalField('Usual rate ₹', max_digits=10, decimal_places=2, default=ZERO,
                               help_text='Per unit. 0 = changes every time')
    note = models.CharField('Notes', max_length=200, blank=True)

    class Meta(_NamedList.Meta):
        verbose_name = 'outsource work type'


class OutsourceWork(models.Model):
    """One piece of work sent outside. Status changes only from the Outsource work list:
    Sent -> Received (date filled in) -> Billed. Cancelled ones cost nothing."""
    SENT, RECEIVED, BILLED, CANCELLED = 'sent', 'received', 'billed', 'cancelled'
    STATUSES = [(SENT, 'Sent'), (RECEIVED, 'Received'), (BILLED, 'Billed'), (CANCELLED, 'Cancelled')]
    OPEN = (SENT,)

    number = models.PositiveIntegerField(unique=True, editable=False)
    out_no = models.CharField('Out no.', max_length=20, unique=True, editable=False)
    date = models.DateField('Sent on', default=timezone.localdate)
    job_order = models.ForeignKey(JobOrder, on_delete=models.PROTECT, null=True, blank=True,
                                  related_name='outsource_works', verbose_name='Job order')
    work_type = models.ForeignKey(OutsourceWorkType, on_delete=models.PROTECT, related_name='works',
                                  verbose_name='Work')
    vendor = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name='outsource_works')
    qty = models.PositiveIntegerField('Qty')
    unit = models.CharField('Counted in', max_length=10, choices=OutsourceWorkType.UNITS,
                            default=OutsourceWorkType.COPIES)
    rate = models.DecimalField('Rate ₹', max_digits=10, decimal_places=2, default=ZERO, help_text='Per unit')
    gst_percent = models.DecimalField('GST %', max_digits=5, decimal_places=2, default=Decimal('18'))
    expected_date = models.DateField('Expected back', null=True, blank=True)
    details = models.TextField('Work details', blank=True, help_text='Size, colours, sides, file name ...')
    sent_material = models.CharField('What we sent', max_length=200, blank=True,
                                     help_text='e.g. PDF on WhatsApp, 4,000 sheets 170 gsm art paper')
    design_file = models.FileField('Design file', upload_to='outsource/', blank=True,
                                   validators=[FileExtensionValidator(DESIGN_TYPES)],
                                   help_text=f'PDF, image, CDR, AI, PSD or ZIP, up to {MAX_DESIGN_MB} MB')
    status = models.CharField(max_length=10, choices=STATUSES, default=SENT)
    received_date = models.DateField('Received on', null=True, blank=True)
    received_qty = models.PositiveIntegerField('Received qty', null=True, blank=True,
                                               help_text='Blank = all of it came back')
    bill_no = models.CharField("Vendor's bill no.", max_length=40, blank=True)
    note = models.CharField('Notes', max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-number']
        verbose_name = 'outsource work'

    def __str__(self):
        return f'{self.out_no} · {self.work_type} · {self.vendor}'

    def save(self, *args, **kwargs):
        if not self.number:
            last = OutsourceWork.objects.order_by('-number').values_list('number', flat=True).first()
            self.number = (last or 0) + 1
        if not self.out_no:
            self.out_no = f'OW-{self.number:04d}'
        super().save(*args, **kwargs)

    def set_status(self, status, today=None):
        """Status from the list. Received fills the date (and keeps it when it goes on to Billed)."""
        self.status = status
        if status in (self.RECEIVED, self.BILLED) and not self.received_date:
            self.received_date = today or timezone.localdate()
        elif status == self.SENT:
            self.received_date = None

    @property
    def amount(self):
        return Decimal(self.qty) * self.rate

    @property
    def gst_amount(self):
        return self.amount * self.gst_percent / 100

    @property
    def total(self):
        return self.amount + self.gst_amount

    @property
    def cost(self):
        """What it costs the job (before GST). Cancelled work costs nothing."""
        return ZERO if self.status == self.CANCELLED else self.amount

    @property
    def short_qty(self):
        """Copies / sheets that did not come back."""
        if self.received_qty is None or self.status in (self.SENT, self.CANCELLED):
            return 0
        return max(self.qty - self.received_qty, 0)

    def is_late(self, today=None):
        today = today or timezone.localdate()
        return self.status == self.SENT and self.expected_date is not None and self.expected_date < today

    def days_out(self, today=None):
        end = self.received_date or today or timezone.localdate()
        return (end - self.date).days
