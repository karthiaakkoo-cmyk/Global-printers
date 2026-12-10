"""Job Card & Delivery Kit: machines, operators, job cards."""
from decimal import Decimal

from django.db import models
from django.utils import timezone

from .base import ZERO, _NamedList
from .core import BusinessSettings, Customer, JobOrder


# --------------------------------------------------------------------------
# Production (Job Card & Delivery Kit): machines, operators, job cards
# --------------------------------------------------------------------------
class MachineType(_NamedList):
    """Kinds of machines, one per daily plan sheet: Multicolour offset, Single colour offset, Paper cutting,
    Cover making, Punching & numbering ... The work kind and output unit say what a day's output is counted in."""
    PRINTING, CUTTING, COVER, COATING, BINDING, OTHER = 'printing', 'cutting', 'cover', 'coating', 'binding', 'other'
    WORK_KINDS = [(PRINTING, 'Printing'), (CUTTING, 'Cutting / die cutting'), (COVER, 'Cover making'),
                  (COATING, 'Coating / lamination'), (BINDING, 'Binding / finishing'), (OTHER, 'Other')]
    COPIES, SHEETS, COVERS, BOOKS, PADS = 'copies', 'sheets', 'covers', 'books', 'pads'
    OUTPUT_UNITS = [(COPIES, 'Copies (impressions)'), (SHEETS, 'Sheets'), (COVERS, 'Covers'), (BOOKS, 'Books'),
                    (PADS, 'Pads')]

    work_kind = models.CharField('Work kind', max_length=10, choices=WORK_KINDS, default=PRINTING)
    output_unit = models.CharField('Output counted in', max_length=10, choices=OUTPUT_UNITS, default=COPIES)

    class Meta(_NamedList.Meta):
        pass


class Machine(_NamedList):
    """One machine on the floor. Job cards are planned on it; operators are linked to it."""
    WORKING, REPAIR, IDLE = 'working', 'repair', 'idle'
    STATUSES = [(WORKING, 'Working'), (REPAIR, 'Under repair'), (IDLE, 'Idle / standby')]

    code = models.CharField('Machine code', max_length=20, unique=True, blank=True,
                            editable=False,
                            help_text='Given automatically: MC-01, MC-02 ...')
    machine_type = models.ForeignKey(MachineType, on_delete=models.PROTECT, null=True, blank=True,
                                     related_name='machines', verbose_name='Machine type')
    make = models.CharField('Make / brand', max_length=60, blank=True, help_text='Heidelberg, AB Dick, Komori ...')
    model_no = models.CharField('Model', max_length=60, blank=True)
    serial_no = models.CharField('Serial no.', max_length=60, blank=True)
    # ---- what it can do ----
    colours = models.PositiveSmallIntegerField('Colours (print units)', null=True, blank=True,
                                               help_text='4 for multicolour, 1 for single colour')
    coating_unit = models.BooleanField('Water coat unit', default=False,
                                       help_text='Tick if it can water coat in the same run')
    max_sheet_size = models.CharField('Max sheet size', max_length=30, blank=True, help_text='e.g. 20 x 30')
    min_sheet_size = models.CharField('Min sheet size', max_length=30, blank=True, help_text='e.g. 10 x 15')
    min_gsm = models.PositiveSmallIntegerField('Min GSM', null=True, blank=True)
    max_gsm = models.PositiveSmallIntegerField('Max GSM', null=True, blank=True)
    speed_per_hour = models.PositiveIntegerField('Speed per hour', null=True, blank=True,
                                                 help_text='Sheets / copies / covers it runs in an hour')
    day_target = models.PositiveIntegerField('Target per day', null=True, blank=True,
                                             help_text='Output you plan for one day (in the type\'s unit)')
    # ---- upkeep ----
    status = models.CharField(max_length=10, choices=STATUSES, default=WORKING)
    purchase_date = models.DateField('Purchase date', null=True, blank=True)
    last_service = models.DateField('Last service', null=True, blank=True)
    next_service = models.DateField('Next service due', null=True, blank=True)
    service_contact = models.CharField('Service mechanic / phone', max_length=100, blank=True)
    note = models.TextField('Notes', blank=True)

    class Meta(_NamedList.Meta):
        pass

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_machine_code(set(Machine.objects.values_list('code', flat=True)))
        super().save(*args, **kwargs)

    @property
    def output_unit(self):
        return self.machine_type.get_output_unit_display() if self.machine_type_id else ''

    @property
    def service_due(self):
        return bool(self.next_service and self.next_service <= timezone.localdate())


def next_machine_code(taken):
    """MC-01, MC-02 ... (the first free number after the highest one)."""
    numbers = [int(c[3:]) for c in taken if c and c.startswith('MC-') and c[3:].isdigit()]
    n = max(numbers, default=0) + 1
    while f'MC-{n:02d}' in taken:
        n += 1
    return f'MC-{n:02d}'


class OperatorType(_NamedList):
    """Kinds of operators: Press operator, Cutting, Binding, Lamination, Designer ..."""
    class Meta(_NamedList.Meta):
        pass


class Operator(_NamedList):
    """A person on the floor. Job cards are planned with an operator."""
    DAY, NIGHT, GENERAL = 'day', 'night', 'general'
    SHIFTS = [(GENERAL, 'General'), (DAY, 'Day'), (NIGHT, 'Night')]
    TRAINEE, SKILLED, EXPERT = 'trainee', 'skilled', 'expert'
    SKILLS = [(TRAINEE, 'Trainee'), (SKILLED, 'Skilled'), (EXPERT, 'Expert')]
    DAILY, MONTHLY, PIECE = 'daily', 'monthly', 'piece'
    WAGE_TYPES = [(DAILY, 'Per day'), (MONTHLY, 'Per month'), (PIECE, 'Per piece / job')]

    code = models.CharField('Operator code', max_length=20, unique=True, blank=True,
                            editable=False,
                            help_text='Given automatically: OP-001, OP-002 ...')
    operator_type = models.ForeignKey(OperatorType, on_delete=models.PROTECT, null=True, blank=True,
                                      related_name='operators', verbose_name='Operator type')
    mobile = models.CharField('Mobile', max_length=20, blank=True)
    alt_mobile = models.CharField('Other mobile', max_length=20, blank=True)
    machines = models.ManyToManyField(Machine, blank=True, related_name='operators',
                                      help_text='Machines this person can run')
    shift = models.CharField(max_length=10, choices=SHIFTS, default=GENERAL)
    skill = models.CharField('Skill level', max_length=10, choices=SKILLS, default=SKILLED)
    joining_date = models.DateField('Joining date', null=True, blank=True)
    experience_years = models.DecimalField('Experience (years)', max_digits=4, decimal_places=1, default=ZERO)
    wage_type = models.CharField('Wage type', max_length=10, choices=WAGE_TYPES, default=DAILY)
    wage_rate = models.DecimalField('Wage ₹', max_digits=10, decimal_places=2, default=ZERO)
    address = models.TextField(blank=True)
    emergency_name = models.CharField('Emergency contact name', max_length=80, blank=True)
    emergency_phone = models.CharField('Emergency contact phone', max_length=20, blank=True)
    note = models.TextField('Notes', blank=True)

    class Meta(_NamedList.Meta):
        pass

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_operator_code(set(Operator.objects.values_list('code', flat=True)))
        super().save(*args, **kwargs)

    @property
    def machine_names(self):
        return ', '.join(m.name for m in self.machines.all()) or '-'


def next_operator_code(taken):
    """OP-001, OP-002 ... (the first free number after the highest one)."""
    numbers = [int(c[3:]) for c in taken if c and c.startswith('OP-') and c[3:].isdigit()]
    n = max(numbers, default=0) + 1
    while f'OP-{n:03d}' in taken:
        n += 1
    return f'OP-{n:03d}'


class JobCard(models.Model):
    """One job card per job on the floor: machine, operator, planned and good quantity, waste and hours."""
    PLANNED = 'planned'
    RUNNING = 'running'
    ON_HOLD = 'on_hold'
    DONE = 'done'
    STATUS_CHOICES = [
        (PLANNED, 'Planned'),
        (RUNNING, 'Running'),
        (ON_HOLD, 'On hold'),
        (DONE, 'Done'),
    ]

    # Two kinds of job order
    B2B = 'b2b'
    B2C = 'b2c'
    ORDER_TYPES = [(B2B, 'Own job order (B to B)'), (B2C, 'Job order (B to C)')]
    ORDER_TITLES = {B2B: 'OWN JOB ORDER FORM', B2C: 'JOB ORDER FORM'}

    # Tick boxes from the paper Job Order Form (each one is optional)
    PAPER_SIZES = [('dummy', 'Dummy'), ('crown', 'Crown'), ('d_crown', 'D/Crown'), ('un_size', 'Un size')]
    SIDES = [('single', 'Single side'), ('double', 'Double side')]
    MATTERS = [('same', 'Same matter'), ('variety', 'Variety matter')]
    JOB_TYPES = [('new', 'New job'), ('reprint', 'Reprint job')]
    PLATE_TYPES = [('new', 'New plate / master'), ('old', 'Old plate / master')]
    NUMBERING = [('bind', 'Bind'), ('attai', 'Attai card'), ('pad', 'Pad')]

    number = models.PositiveIntegerField(unique=True, editable=False)
    card_no = models.CharField('Job card no.', max_length=20, unique=True, editable=False)
    date = models.DateField(default=timezone.localdate)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name='job_cards')
    job_order = models.ForeignKey(JobOrder, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='job_cards', verbose_name='Job order (optional)')
    job = models.CharField('Job', max_length=200)
    machine = models.ForeignKey(Machine, on_delete=models.PROTECT, related_name='job_cards')
    operator = models.ForeignKey(Operator, on_delete=models.PROTECT, related_name='job_cards')
    planned_qty = models.PositiveIntegerField('Planned qty')
    good_qty = models.PositiveIntegerField('Good copies', default=0, help_text='Type when the job is done')
    waste_qty = models.PositiveIntegerField('Waste qty', default=0)
    hours = models.DecimalField('Machine hours', max_digits=7, decimal_places=2, default=ZERO)
    needed_by = models.DateField('Needed by', null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PLANNED)
    notes = models.TextField('Remarks', blank=True)

    # ---- Same boxes as the paper Job Order Form ----
    order_type = models.CharField('Type', max_length=3, choices=ORDER_TYPES, default=B2C)
    contact_no = models.CharField('Contact no.', max_length=30, blank=True)
    colour = models.CharField(max_length=60, blank=True, help_text='e.g. 4 colour, Royal blue')
    size = models.CharField(max_length=60, blank=True, help_text='e.g. A4, 1/4 Demy')
    gsm = models.CharField('GSM', max_length=40, blank=True, help_text='e.g. 80 gsm, 21 kg')
    paper_size = models.CharField('Paper size', max_length=10, choices=PAPER_SIZES, blank=True)
    sides = models.CharField('Side', max_length=10, choices=SIDES, blank=True)
    matter = models.CharField('Matter', max_length=10, choices=MATTERS, blank=True)
    job_type = models.CharField('New / reprint', max_length=10, choices=JOB_TYPES, blank=True)
    plate_type = models.CharField('Plate / master', max_length=10, choices=PLATE_TYPES, blank=True)
    plates = models.PositiveSmallIntegerField('No. of plates / master', null=True, blank=True)
    paper_details = models.TextField('Paper details', blank=True, help_text='e.g. Royal blue, 30 pad, Vasavi 80 gsm')
    sheets = models.CharField('No. of sheets', max_length=60, blank=True, help_text='e.g. 6 pkt')
    copy_1 = models.CharField('1st copy', max_length=40, blank=True, help_text='Paper / colour of each copy')
    copy_2 = models.CharField('2nd copy', max_length=40, blank=True)
    copy_3 = models.CharField('3rd copy', max_length=40, blank=True)
    copy_4 = models.CharField('4th copy', max_length=40, blank=True)
    binding_set = models.CharField('Set', max_length=40, blank=True, help_text='e.g. 50 x 2')
    numbering = models.CharField('Number details', max_length=10, choices=NUMBERING, blank=True)
    total_amount = models.DecimalField('Total amount ₹', max_digits=12, decimal_places=2, default=ZERO)
    advance = models.DecimalField('Advance ₹', max_digits=12, decimal_places=2, default=ZERO)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-number']

    def __str__(self):
        return f'{self.card_no} · {self.customer}'

    def save(self, *args, **kwargs):
        if not self.number:
            last = JobCard.objects.order_by('-number').values_list('number', flat=True).first()
            self.number = (last or 0) + 1
        if not self.card_no:
            self.card_no = f'{BusinessSettings.load().jobcard_prefix}{self.number:04d}'
        super().save(*args, **kwargs)

    @property
    def order_title(self):
        return self.ORDER_TITLES.get(self.order_type, 'JOB ORDER FORM')

    @property
    def order_short(self):
        return 'B to B' if self.order_type == self.B2B else 'B to C'

    # ---- calculated columns ----
    @property
    def balance(self):
        """Total amount − advance (from the paper form's payment box)."""
        return (self.total_amount or ZERO) - (self.advance or ZERO)

    @property
    def waste_pct(self):
        """Waste ÷ (good + waste) × 100."""
        return waste_percent(self.good_qty, self.waste_qty)

    @property
    def output_per_hour(self):
        """Good copies per machine hour."""
        return output_rate(self.good_qty, self.hours)


def waste_percent(good, waste):
    total = (good or 0) + (waste or 0)
    return Decimal(waste or 0) * 100 / total if total else ZERO


def output_rate(good, hours):
    return Decimal(good or 0) / Decimal(hours) if hours else ZERO
