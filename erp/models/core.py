"""Main toolkit: business settings, users, costing components, customers, job orders, payments.

Only the things you TYPE are stored. Everything the toolkit calculates
(amount, GST, total, profit, received, balance) is computed from these
fields, so the numbers can never go out of sync.
"""
from decimal import Decimal

from django.conf import settings as django_settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.templatetags.static import static
from django.db.models import Sum
from django.utils import timezone

from .. import rights as access
from .base import ZERO, _NamedList

LOGO_TYPES = ['png', 'jpg', 'jpeg', 'webp']
MAX_LOGO_MB = 2
DEFAULT_LOGO = 'assets/images/logo.png'   # static file used until a logo is uploaded


# --------------------------------------------------------------------------
# Business settings (one row only), "Home" tab of the toolkit
# --------------------------------------------------------------------------
class BusinessSettings(models.Model):
    business_name = models.CharField(max_length=150, default='GLOBAL PRINTERS')
    logo = models.FileField('Logo', upload_to='business/', blank=True,
                            validators=[FileExtensionValidator(LOGO_TYPES)],
                            help_text='PNG, JPG or WEBP, up to 2 MB. Shows on the header and on printed bills.')
    phone = models.CharField('Phone (no +)', max_length=30, blank=True)
    address = models.CharField(max_length=255, blank=True)
    gstin = models.CharField('GSTIN', max_length=20, blank=True, help_text='Leave blank if none. Check with your CA.')
    as_on_date = models.DateField(
        'As-on date', null=True, blank=True,
        help_text='Leave blank to use today. Type an earlier date to look back.',
    )
    gst_percent = models.DecimalField('GST %', max_digits=5, decimal_places=2, default=Decimal('18'))
    job_prefix = models.CharField('Job no. prefix', max_length=10, default='PR-')
    jobcard_prefix = models.CharField('Job card no. prefix', max_length=10, default='JC-')
    fy_start_month = models.PositiveSmallIntegerField(
        'Financial year starts in month', default=4,
        help_text='4 = April (India). Used by the Production dashboard.',
    )
    print_note_1 = models.CharField(max_length=255, blank=True,
                                    default='Printing starts after the proof is approved. Quantity may vary by 3% either side.')
    print_note_2 = models.CharField(max_length=255, blank=True,
                                    default='50% advance with the order, balance before delivery.')
    print_note_3 = models.CharField(max_length=255, blank=True,
                                    default='Colours may vary slightly from the screen or the earlier print.')

    # Default rates for Print Costing (sample rates: set your own)
    paper_rate_per_kg = models.DecimalField('Paper ₹ per kg', max_digits=10, decimal_places=2, default=Decimal('92'))
    wastage_percent = models.DecimalField('Wastage %', max_digits=5, decimal_places=2, default=Decimal('6'))
    plate_cost = models.DecimalField('Plate ₹ each', max_digits=10, decimal_places=2, default=Decimal('350'))
    printing_rate = models.DecimalField('Printing ₹ per 1,000 impressions per colour', max_digits=10,
                                        decimal_places=2, default=Decimal('180'))
    make_ready = models.DecimalField('Make-ready ₹ per job', max_digits=10, decimal_places=2, default=Decimal('600'))
    lamination_rate = models.DecimalField('Lamination ₹ per sheet side', max_digits=10, decimal_places=2,
                                          default=Decimal('1.80'))
    cutting_rate = models.DecimalField('Cutting ₹ per 1,000 copies', max_digits=10, decimal_places=2,
                                       default=Decimal('120'))
    folding_rate = models.DecimalField('Folding / creasing ₹ per 1,000 copies', max_digits=10, decimal_places=2,
                                       default=Decimal('250'))
    binding_rate = models.DecimalField('Binding / pinning ₹ per copy', max_digits=10, decimal_places=2,
                                       default=Decimal('0'))
    design_cost = models.DecimalField('Design ₹', max_digits=10, decimal_places=2, default=Decimal('500'))
    delivery_cost = models.DecimalField('Packing + delivery ₹', max_digits=10, decimal_places=2, default=Decimal('300'))
    overhead_percent = models.DecimalField('Overhead %', max_digits=5, decimal_places=2, default=Decimal('10'))
    profit_percent = models.DecimalField('Profit % on cost', max_digits=5, decimal_places=2, default=Decimal('30'))

    class Meta:
        verbose_name = 'Business settings'
        verbose_name_plural = 'Business settings'

    def __str__(self):
        return self.business_name

    @classmethod
    def load(cls):
        """Always return the single settings row (created on first use)."""
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def today(self):
        """The 'as-on' date used for 'this month' figures."""
        return self.as_on_date or timezone.localdate()

    @property
    def logo_url(self):
        """The uploaded logo, or the GLOBAL PRINTERS logo that came with the ERP."""
        return self.logo.url if self.logo else static(DEFAULT_LOGO)

    @property
    def print_notes(self):
        return [n for n in (self.print_note_1, self.print_note_2, self.print_note_3) if n]

# --------------------------------------------------------------------------
# ERP users: extra details for each login (Users page)
# --------------------------------------------------------------------------
class Department(_NamedList):
    """Departments people work in: Production, Pre-press, Accounts ...

    `rights` = what its users may do, {page_key: [actions]} (see erp/rights.py).
    Empty = not set yet: everything except Master Data. Users with Full access ignore rights.
    """
    rights = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)
    created_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+', editable=False)
    updated_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+', editable=False)

    class Meta(_NamedList.Meta):
        pass

    @property
    def rights_summary(self):
        if not self.rights:
            return 'Not set (all except Master Data)'
        return f'{access.count_enabled(self.rights)}/{access.TOTAL_ACTIONS} enabled'


class Section(models.Model):
    """A section (team / role) inside a department: Sales & CRM -> Manager, CRM coordinator ...
    Added from Master Data -> Departments (the Sections pop-up)."""
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name='sections')
    name = models.CharField('Section', max_length=80)
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField('In use', default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+', editable=False)
    updated_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+', editable=False)

    class Meta:
        ordering = ['department', 'order', 'id']
        constraints = [models.UniqueConstraint(fields=['department', 'name'], name='uniq_department_section')]

    def __str__(self):
        return self.name


class UserProfile(models.Model):
    FULL = 'full'
    STAFF = 'staff'
    VIEW = 'view'
    PERMISSION_CHOICES = [
        (FULL, 'Full access (incl. Users & Settings)'),
        (STAFF, 'Staff (everything except Users & Settings)'),
        (VIEW, 'View only (cannot add, edit or delete)'),
    ]
    ROLE_CHOICES = [
        ('Owner', 'Owner'),
        ('Manager', 'Manager'),
        ('Accounts', 'Accounts'),
        ('Sales', 'Sales'),
        ('Designer', 'Designer'),
        ('Press Operator', 'Press Operator'),
        ('Finishing', 'Finishing'),
        ('Delivery', 'Delivery'),
    ]
    LIVE_TRACK_CHOICES = [('enabled', 'Enabled'), ('disabled', 'Disabled')]
    CHECKIN_CHOICES = [('office', 'Office'), ('field', 'Field'), ('both', 'Office + Field')]

    user = models.OneToOneField(django_settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='erp_profile')
    emp_no = models.CharField('Emp No', max_length=30, blank=True)
    mobile = models.CharField('Mobile Number', max_length=20)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, null=True, blank=True,
                                   related_name='profiles')
    section = models.CharField(max_length=80, blank=True)
    role = models.CharField(max_length=30, choices=ROLE_CHOICES, blank=True)
    permission = models.CharField(max_length=10, choices=PERMISSION_CHOICES, default=STAFF)
    live_track = models.CharField(max_length=10, choices=LIVE_TRACK_CHOICES, blank=True)
    checkin_type = models.CharField('Checkin Type', max_length=10, choices=CHECKIN_CHOICES, blank=True)
    see_phones = models.BooleanField('See full mobile numbers', default=False,
                                     help_text='Everyone else sees 98••• ••403. Also given by Department rights -> Security.')
    # This user's own rights (overrides the department's). None = use the department's rights.
    rights = models.JSONField(null=True, blank=True)

    def __str__(self):
        return self.user.get_username()


def base_rights(profile):
    """Rights a profile gets before the Full / View only permission: own, else department, else default."""
    if profile is not None and profile.rights is not None:
        return profile.rights
    department = profile.department if profile is not None else None
    if department is not None and department.rights:
        return department.rights
    return access.default_rights()


def user_rights(user):
    """{page_key: set(actions)} for a user, or None = may do everything (Full access)."""
    cached = getattr(user, '_erp_rights', False)
    if cached is not False:
        return cached
    permission = erp_permission(user)
    if permission is None:
        result = {}
    elif permission == UserProfile.FULL:
        result = None
    else:
        result = {k: set(v) for k, v in access.clean_rights(base_rights(getattr(user, 'erp_profile', None))).items()}
        if permission == UserProfile.VIEW:  # View only permission: never more than View
            result = {k: {access.VIEW} for k, v in result.items() if access.VIEW in v}
    user._erp_rights = result
    return result


def can(user, page_key, action=access.VIEW):
    rights = user_rights(user)
    return rights is None or action in rights.get(page_key, ())


def erp_permission(user):
    """FULL / STAFF / VIEW for a user with ERP access, or None if no access."""
    if not user.is_authenticated or not user.is_active:
        return None
    if user.is_superuser:
        return UserProfile.FULL
    if not user.is_staff:
        return None
    profile = getattr(user, 'erp_profile', None)
    return profile.permission if profile else UserProfile.STAFF

# --------------------------------------------------------------------------
# Extra costing components (die cutting, foil, spot UV, ...)
# --------------------------------------------------------------------------
class CostComponent(models.Model):
    PER_COPY = 'copy'
    PER_SHEET = 'sheet'
    PER_1000 = '1000'
    PER_JOB = 'job'
    CHARGED_PER = [
        (PER_1000, 'per 1,000 copies'),
        (PER_COPY, 'per copy'),
        (PER_SHEET, 'per sheet'),
        (PER_JOB, 'per job'),
    ]

    name = models.CharField(max_length=60)
    amount = models.DecimalField('₹ amount', max_digits=10, decimal_places=2, default=ZERO)
    charged_per = models.CharField(max_length=10, choices=CHARGED_PER, default=PER_JOB)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.name

# --------------------------------------------------------------------------
# Customers
# --------------------------------------------------------------------------
class Customer(models.Model):
    """Someone you print for. Added here, or automatically when a lead is Won (Lead.make_customer)."""
    BUSINESS, INDIVIDUAL, PRINTER, INSTITUTION = 'business', 'individual', 'printer', 'institution'
    TYPES = [(BUSINESS, 'Business / shop'), (INDIVIDUAL, 'Individual'), (PRINTER, 'Printer / agency (trade)'),
             (INSTITUTION, 'School / hospital / temple / govt')]

    code = models.CharField('Customer code', max_length=20, unique=True, blank=True, editable=False,
                            help_text='Given automatically: C-0001, C-0002 ...')
    name = models.CharField('Customer name', max_length=150, unique=True)
    customer_type = models.CharField('Customer type', max_length=12, choices=TYPES, default=BUSINESS)
    business_category = models.ForeignKey('erp.BusinessCategory', on_delete=models.PROTECT, null=True, blank=True,
                                          related_name='customers', verbose_name='Business category')
    industry = models.ForeignKey('erp.IndustrySector', on_delete=models.PROTECT, null=True, blank=True,
                                 related_name='customers', verbose_name='Industry sector')
    source = models.ForeignKey('erp.LeadSource', on_delete=models.PROTECT, null=True, blank=True,
                               related_name='customers', verbose_name='How they came',
                               help_text='Walk-in, WhatsApp, referral ...')
    # ---- contact ----
    contact_person = models.CharField('Contact person', max_length=80, blank=True)
    phone = models.CharField('Phone (no +)', max_length=30, blank=True)
    alt_phone = models.CharField('Other phone', max_length=30, blank=True)
    email = models.EmailField(blank=True)
    # ---- address ----
    address = models.TextField(blank=True)
    city = models.ForeignKey('erp.City', on_delete=models.PROTECT, null=True, blank=True, related_name='customers')
    district = models.ForeignKey('erp.District', on_delete=models.PROTECT, null=True, blank=True,
                                 related_name='customers')
    state = models.ForeignKey('erp.State', on_delete=models.PROTECT, null=True, blank=True, related_name='customers')
    country = models.ForeignKey('erp.Country', on_delete=models.PROTECT, null=True, blank=True,
                                related_name='customers')
    region = models.ForeignKey('erp.Region', on_delete=models.PROTECT, null=True, blank=True, related_name='customers',
                               help_text='Your own area: Erode town, Perundurai ...')
    pincode = models.CharField('PIN code', max_length=10, blank=True)
    # ---- tax and credit ----
    gstin = models.CharField('GSTIN', max_length=20, blank=True)
    pan = models.CharField('PAN', max_length=10, blank=True)
    credit_days = models.PositiveSmallIntegerField('Credit days', default=0,
                                                   help_text='Days you give them to pay (0 = cash)')
    credit_limit = models.DecimalField('Credit limit ₹', max_digits=12, decimal_places=2, default=Decimal('0'),
                                       help_text='Most they may owe you at a time (0 = no limit)')
    EXISTING, BY_ITEM = 'existing', 'item'
    PRICING = [(EXISTING, 'By existing'), (BY_ITEM, 'By item')]
    pricing_method = models.CharField('Pricing method', max_length=10, choices=PRICING, default=EXISTING,
                                      help_text='By existing: quotation price = Rate master rate x qty. '
                                                'By item: price from the item price list.')
    note = models.TextField('Notes', blank=True)
    is_active = models.BooleanField('In use', default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_customer_code(set(Customer.objects.values_list('code', flat=True)))
        super().save(*args, **kwargs)



class CustomerRate(models.Model):
    """Rate master: this customer's agreed rate for a product type (Multi colour offset ₹2.40 ...)."""
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='rates')
    product_type = models.ForeignKey('erp.ProductType', on_delete=models.PROTECT, related_name='customer_rates',
                                     verbose_name='Product type')
    rate = models.DecimalField('Confirm rate ₹', max_digits=12, decimal_places=3, default=Decimal('0'))

    class Meta:
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['customer', 'product_type'], name='one_rate_per_product_type')]

    def __str__(self):
        return f'{self.customer} · {self.product_type}: {self.rate}'


class CustomerRateHistory(models.Model):
    """Every change in a customer's Rate master (added / changed / removed), for the History button."""
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='rate_history')
    product_type = models.ForeignKey('erp.ProductType', on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name='+')
    product_name = models.CharField(max_length=100, blank=True)
    old_rate = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    new_rate = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    changed_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-changed_at', '-id']

    @property
    def action(self):
        return 'Added' if self.old_rate is None else 'Removed' if self.new_rate is None else 'Changed'

def next_customer_code(taken):
    """C-0001, C-0002 ... (the first free number after the highest one)."""
    numbers = [int(c[2:]) for c in taken if c and c.startswith('C-') and c[2:].isdigit()]
    n = max(numbers, default=0) + 1
    while f'C-{n:04d}' in taken:
        n += 1
    return f'C-{n:04d}'

# --------------------------------------------------------------------------
# Job orders: one row per job
# --------------------------------------------------------------------------
class JobOrder(models.Model):
    QUOTE = 'quote'
    CONFIRMED = 'confirmed'
    IN_WORK = 'in_work'
    READY = 'ready'
    DELIVERED = 'delivered'
    CANCELLED = 'cancelled'
    STATUS_CHOICES = [
        (QUOTE, 'Quote'),
        (CONFIRMED, 'Confirmed'),
        (IN_WORK, 'In work'),
        (READY, 'Ready'),
        (DELIVERED, 'Delivered'),
        (CANCELLED, 'Cancelled'),
    ]
    # Quotes and cancelled jobs are not "billed": they don't count in
    # orders, profit or balance to collect.
    NOT_BILLED = (QUOTE, CANCELLED)
    OPEN = (CONFIRMED, IN_WORK, READY)

    number = models.PositiveIntegerField(unique=True, editable=False)
    job_no = models.CharField('Job no.', max_length=20, unique=True, editable=False)
    date = models.DateField(default=timezone.localdate)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name='jobs')
    item = models.ForeignKey('erp.Product', on_delete=models.PROTECT, null=True, blank=True, related_name='jobs',
                             verbose_name='Job', help_text='Picked from Master Data -> Items')
    product_type = models.ForeignKey('erp.ProductType', on_delete=models.PROTECT, null=True, blank=True,
                                     related_name='jobs', verbose_name='Product type')
    job_kind = models.ForeignKey('erp.JobType', on_delete=models.PROTECT, null=True, blank=True,
                                 related_name='jobs', verbose_name='Job type',
                                 help_text='Its job cards skip the desks marked Inactive for this job type')
    # Same as on the job card: "Move to job card" carries them over
    processing_type = models.CharField('Processing type', max_length=10, blank=True, default='with',
                                       choices=[('with', 'With material'), ('without', 'Without material')])
    plate_type = models.CharField('Plate', max_length=10, blank=True,
                                  choices=[('new', 'New plate'), ('old', 'Existing plate')])
    job = models.CharField('Job', max_length=200)  # the item's name (kept as text for lists, bills and old jobs)
    # The job card's boxes, so a quotation carries everything to its job card
    colour = models.CharField(max_length=60, blank=True)
    paper_size = models.CharField('Paper size', max_length=10, blank=True,
                                  choices=[('dummy', 'Dummy'), ('crown', 'Crown'), ('d_crown', 'D/Crown'), ('un_size', 'Un size')])
    sides = models.CharField('Side', max_length=10, blank=True,
                             choices=[('single', 'Single side'), ('double', 'Double side')])
    sheets = models.CharField('No. of sheets', max_length=60, blank=True)
    paper_details = models.TextField('Paper details', blank=True)
    numbering = models.CharField('Number details', max_length=10, blank=True,
                                 choices=[('bind', 'Bind'), ('attai', 'Attai card'), ('pad', 'Pad')])
    binding_works = models.JSONField('Binding works', default=list, blank=True)
    binding_note = models.CharField('Binding notes', max_length=200, blank=True)
    size = models.CharField(max_length=60, blank=True)
    paper = models.CharField(max_length=80, blank=True)
    gsm = models.PositiveSmallIntegerField('GSM', null=True, blank=True)
    quantity = models.PositiveIntegerField('Qty (copies)')
    price = models.DecimalField('Price ₹ (for all copies)', max_digits=12, decimal_places=2, default=ZERO,
                                help_text='The price for the whole quantity. Fills in from the item\'s price list.')
    rate = models.DecimalField('Rate ₹ / copy', max_digits=12, decimal_places=2, default=ZERO, editable=False,
                               help_text='Worked out: price ÷ qty')
    gst_percent = models.DecimalField('GST %', max_digits=5, decimal_places=2, default=Decimal('18'))
    cost = models.DecimalField('Your cost ₹', max_digits=12, decimal_places=2, default=ZERO,
                               help_text='Total cost from Print Costing. Used for profit.')
    delivery_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=CONFIRMED)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-number']

    def __str__(self):
        return f'{self.job_no} · {self.customer}'

    def save(self, *args, **kwargs):
        # Give new jobs the next number: PR-0001, PR-0002, ...
        if not self.number:
            last = JobOrder.objects.order_by('-number').values_list('number', flat=True).first()
            self.number = (last or 0) + 1
        if not self.job_no:
            prefix = BusinessSettings.load().job_prefix
            self.job_no = f'{prefix}{self.number:04d}'
        self.rate = (self.price / self.quantity).quantize(Decimal('0.01')) if self.quantity else ZERO
        super().save(*args, **kwargs)

    # ---- calculated columns (the blue / white cells in the toolkit) ----
    @property
    def is_billed(self):
        return self.status not in self.NOT_BILLED

    @property
    def amount(self):
        return self.price

    @property
    def gst_amount(self):
        return self.amount * self.gst_percent / 100

    @property
    def total(self):
        return self.amount + self.gst_amount

    @property
    def profit(self):
        return self.amount - self.cost

    @property
    def received(self):
        # Views annotate `received_amt` to avoid one query per row.
        annotated = getattr(self, 'received_amt', None)
        if annotated is not None:
            return annotated
        return self.payments.aggregate(s=Sum('amount'))['s'] or ZERO

    @property
    def balance(self):
        """What the customer still owes. Quotes and cancelled jobs owe nothing."""
        if not self.is_billed:
            return ZERO
        return self.total - self.received

# --------------------------------------------------------------------------
# Payments: every rupee received, against a job no.
# --------------------------------------------------------------------------
class Payment(models.Model):
    MODE_CHOICES = [
        ('Cash', 'Cash'),
        ('UPI', 'UPI'),
        ('Bank transfer', 'Bank transfer'),
        ('Cheque', 'Cheque'),
        ('Card', 'Card'),
        ('Other', 'Other'),
    ]

    date = models.DateField(default=timezone.localdate)
    job = models.ForeignKey(JobOrder, on_delete=models.PROTECT, related_name='payments')
    amount = models.DecimalField('Amount ₹', max_digits=12, decimal_places=2)
    mode = models.CharField(max_length=20, choices=MODE_CHOICES, default='Cash')
    reference = models.CharField('Ref / UTR / cheque no.', max_length=80, blank=True)
    note = models.CharField(max_length=120, blank=True, help_text='e.g. Advance, Balance')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f'{self.date} · {self.job.job_no} · ₹{self.amount}'
