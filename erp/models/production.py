"""Job Card & Delivery Kit: machines, operators, job cards."""
from decimal import Decimal

from django.conf import settings as django_settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone

from .base import ZERO, _NamedList
from .core import BusinessSettings, Customer, JobOrder
from .outsource import DESIGN_TYPES, MAX_DESIGN_MB
from .products import COVER_STEPS, route_steps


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
    PLATE_KINDS = [('plate', 'Plate only'), ('polymaster', 'Polymaster only'), ('both', 'Plate and Polymaster')]
    plate_kinds = models.CharField('Prints from', max_length=12, choices=PLATE_KINDS, blank=True,
                                   help_text='e.g. AB Dick: Plate and Polymaster. Blank = not asked')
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

    def misfit(self, print_colour, plate_kind):
        """Why this machine does not suit a job ('' = it suits): too few colours, or the wrong plate kind."""
        need = JobCard.COLOURS_NEEDED.get(print_colour or '', 0)
        if self.colours and need > self.colours:
            return f'{self.colours} colour only'
        if plate_kind and self.plate_kinds and self.plate_kinds not in (plate_kind, 'both'):
            return f'{self.get_plate_kinds_display()}'
        return ''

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


class JobType(_NamedList):
    """Kinds of job (Sticker, Sample, Reprint, Production ...) and which production
    desks a job of this kind goes through: Design, Printing, Cutting, Binding, Packing."""
    STAGES = ['design', 'printing', 'cutting', 'binding', 'packing']
    design = models.BooleanField('Design', default=True)
    printing = models.BooleanField('Printing', default=True)
    cutting = models.BooleanField('Cutting', default=True)
    binding = models.BooleanField('Binding', default=True)
    packing = models.BooleanField('Packing', default=True)

    class Meta(_NamedList.Meta):
        verbose_name = 'job type'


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
    WITH_MATERIAL = 'with'
    WITHOUT_MATERIAL = 'without'
    PROCESSING_TYPES = [(WITH_MATERIAL, 'With material'), (WITHOUT_MATERIAL, 'Without material')]
    ORDER_TITLES = {B2B: 'OWN JOB ORDER FORM', B2C: 'JOB ORDER FORM'}

    # Tick boxes from the paper Job Order Form (each one is optional)
    PAPER_SIZES = [('dummy', 'Dummy'), ('crown', 'Crown'), ('d_crown', 'D/Crown'), ('un_size', 'Un size')]
    SIDES = [('single', 'Single side'), ('double', 'Double side')]
    MATTERS = [('same', 'Same matter'), ('variety', 'Variety matter')]
    JOB_TYPES = [('new', 'New job'), ('reprint', 'Reprint job')]
    PLATE_TYPES = [('new', 'New plate / master'), ('old', 'Existing plate / master')]
    NUMBERING = [('bind', 'Bind'), ('attai', 'Attai card'), ('pad', 'Pad')]
    PRINT_COLOURS = [('multi', 'Multi colour'), ('double', 'Double colour'), ('single', 'Single colour'),
                     ('none', 'Without print')]
    PLATE_KINDS = [('plate', 'Plate'), ('polymaster', 'Polymaster')]   # e.g. AB Dick prints from either
    COLOURS_NEEDED = {'single': 1, 'double': 2, 'multi': 4}           # print units a job needs (and plates per side)   # Cover Job Order Form

    number = models.PositiveIntegerField(unique=True, editable=False)
    card_no = models.CharField('Job card no.', max_length=20, unique=True, editable=False)
    date = models.DateField(default=timezone.localdate)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name='job_cards')
    job_order = models.ForeignKey(JobOrder, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='job_cards', verbose_name='Job order (optional)')
    job = models.CharField('Job', max_length=200)
    product_type = models.ForeignKey('erp.ProductType', on_delete=models.PROTECT, null=True, blank=True,
                                     related_name='job_cards', verbose_name='Product type')
    job_kind = models.ForeignKey(JobType, on_delete=models.PROTECT, null=True, blank=True, related_name='job_cards',
                                 verbose_name='Job type',
                                 help_text='Desks marked Inactive for this job type are skipped')
    machine = models.ForeignKey(Machine, on_delete=models.PROTECT, related_name='job_cards', null=True, blank=True)   # from the quotation's item, if any
    operator = models.ForeignKey(Operator, on_delete=models.PROTECT, related_name='job_cards', null=True, blank=True)
    planned_qty = models.PositiveIntegerField('Planned qty')
    good_qty = models.PositiveIntegerField('Good copies', default=0, help_text='Type when the job is done')
    waste_qty = models.PositiveIntegerField('Waste qty', default=0)
    hours = models.DecimalField('Machine hours', max_digits=7, decimal_places=2, default=ZERO)
    needed_by = models.DateField('Needed by', null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PLANNED)
    notes = models.TextField('Remarks', blank=True)

    # ---- Same boxes as the paper Job Order Form ----
    order_type = models.CharField('Type', max_length=3, choices=ORDER_TYPES, default=B2C)
    processing_type = models.CharField('Processing type', max_length=10, choices=PROCESSING_TYPES,
                                       default=WITH_MATERIAL,
                                       help_text='With material = we give the paper; Without material = the customer gives it')
    contact_no = models.CharField('Contact no.', max_length=30, blank=True)
    colour = models.CharField(max_length=60, blank=True, help_text='e.g. 4 colour, Royal blue')
    size = models.CharField(max_length=60, blank=True, help_text='e.g. A4, 1/4 Demy')
    gsm = models.CharField('GSM', max_length=40, blank=True, help_text='e.g. 80 gsm, 21 kg')
    paper_size = models.CharField('Paper size', max_length=10, choices=PAPER_SIZES, blank=True)
    sides = models.CharField('Side', max_length=10, choices=SIDES, blank=True)
    matter = models.CharField('Matter', max_length=10, choices=MATTERS, blank=True)
    job_type = models.CharField('New / reprint', max_length=10, choices=JOB_TYPES, blank=True)
    plate_type = models.CharField('Plate / master', max_length=10, choices=PLATE_TYPES, blank=True)
    plate_kind = models.CharField('Plate kind', max_length=12, choices=PLATE_KINDS, blank=True)
    plates = models.PositiveSmallIntegerField('No. of plates / master', null=True, blank=True)
    attachment = models.FileField('Attachment', upload_to='jobcards/', blank=True,
                                  validators=[FileExtensionValidator(DESIGN_TYPES)],
                                  help_text=f'Paper sample photo, matter or layout: PDF, image, CDR, AI, PSD or ZIP, up to {MAX_DESIGN_MB} MB')
    # Bill: after delivery the card waits on the To-bill screen until it is marked billed
    billed_at = models.DateTimeField('Billed on', null=True, blank=True)
    billed_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='+', verbose_name='Billed by')
    bill_no = models.CharField('Bill no.', max_length=40, blank=True)
    paper_details = models.TextField('Paper details', blank=True, help_text='e.g. Royal blue, 30 pad, Vasavi 80 gsm')
    sheets = models.CharField('No. of sheets', max_length=60, blank=True, help_text='e.g. 6 pkt')
    copy_1 = models.CharField('1st copy', max_length=40, blank=True, help_text='Paper / colour of each copy')
    copy_2 = models.CharField('2nd copy', max_length=40, blank=True)
    copy_3 = models.CharField('3rd copy', max_length=40, blank=True)
    copy_4 = models.CharField('4th copy', max_length=40, blank=True)
    binding_set = models.CharField('Set', max_length=40, blank=True, help_text='e.g. 50 x 2')
    numbering = models.CharField('Number details', max_length=10, choices=NUMBERING, blank=True)
    print_colour = models.CharField('Print colour', max_length=10, choices=PRINT_COLOURS, blank=True)
    # Cover job card: size and paper -> covers per sheet, sheets needed and die size (Master > Cover sizes)
    cover_size = models.ForeignKey('erp.CoverSize', on_delete=models.PROTECT, null=True, blank=True,
                                   related_name='job_cards', verbose_name='Cover size')
    cover_paper = models.ForeignKey('erp.CoverPaper', on_delete=models.PROTECT, null=True, blank=True,
                                    related_name='job_cards', verbose_name='Cover paper')
    cut_size = models.ForeignKey('erp.CutSize', on_delete=models.PROTECT, null=True, blank=True,
                                 related_name='job_cards', verbose_name='Cutting size')
    # Cover "Work order": departments in order (e.g. 'cut,diecut,design,print,making'), and the step it is on now
    route = models.CharField('Work order', max_length=60, blank=True)
    route_pos = models.PositiveSmallIntegerField('Work order step', default=0)
    total_amount = models.DecimalField('Total amount ₹', max_digits=12, decimal_places=2, default=ZERO)
    advance = models.DecimalField('Advance ₹', max_digits=12, decimal_places=2, default=ZERO)

    # ---- Designer and Printing screens: Designing -> Ready to print -> Printing -> Printed ----
    # Flow: Without material -> Waiting for customer material (Inward entry, mapping and approval) -> Designing;
    #       With material    -> Waiting for material (Inward page: requirement + issue) -> Material issued, waiting
    #       approval -> Approve -> Designing -> Design approved -> "Send to printing" (Job cards list) -> Ready to print.
    #       Then Printing -> Cutting -> Binding -> Packing -> Delivered (dispatch) -> billed (billed_at).
    DESIGNING, READY, PRINTING, PRINTED, CUTTING, CUT, BINDING, FINISHED, PACKING, PACKED, DELIVERED = (
        'designing', 'ready', 'printing', 'printed', 'cutting', 'cut', 'binding', 'finished', 'packing', 'packed',
        'delivered')
    INWARD, ISSUE, DESIGNED = 'inward', 'issue', 'designed'
    PRECUT, PRECUTTING = 'precut', 'precutting'          # cutting before printing (job card tick "Before printing")
    DIECUT, DIECUTTING = 'diecut', 'diecutting'          # die cutting after printing (job card tick "Die cutting")
    MAKE, MAKING = 'make', 'making'                      # Cover making (work order step "Cover making")
    STAGES = [(INWARD, 'Waiting for material'), (ISSUE, 'Material issued, waiting approval'),
              (DESIGNING, 'Designing'), (DESIGNED, 'Design approved, send to printing'),
              (PRECUT, 'Waiting for cutting before printing'), (PRECUTTING, 'Cutting before printing'),
              (READY, 'Ready to print'), (PRINTING, 'Printing'),
              (PRINTED, 'Printed, waiting for cutting'),
              (DIECUT, 'Waiting for die cutting'), (DIECUTTING, 'Die cutting'), (CUTTING, 'Cutting'),
              (CUT, 'Cut, waiting for binding'), (BINDING, 'Binding'),
              (MAKE, 'Waiting for cover making'), (MAKING, 'Cover making'),
              (FINISHED, 'Finished, waiting for packing'),
              (PACKING, 'Packing'), (PACKED, 'Packed, waiting for delivery'), (DELIVERED, 'Delivered')]
    stage = models.CharField('Stage', max_length=10, choices=STAGES, default=DESIGNING)
    # Design status, like the "Design status" column of the job sheet. Approved / Re-print send it to Printing.
    D_PENDING, D_DESIGNING, D_PROOF, D_APPROVED, D_REPRINT, D_NO_REPLY, D_CANCELLED = (
        'pending', 'designing', 'proof', 'approved', 'reprint', 'no_reply', 'cancelled')
    DESIGN_STATUSES = [(D_PENDING, 'Pending'), (D_DESIGNING, 'Designing'), (D_PROOF, 'Proof sent'),
                       (D_APPROVED, 'Approved'), (D_REPRINT, 'Re-print (old design)'),
                       (D_NO_REPLY, 'Customer no response'), (D_CANCELLED, 'Cancelled')]
    DESIGN_OK = (D_APPROVED, D_REPRINT)
    design_status = models.CharField('Design status', max_length=10, choices=DESIGN_STATUSES, default=D_PENDING)
    designer = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name='+', verbose_name='Designer')
    material_ok_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                       blank=True, related_name='+', verbose_name='Material approved by')
    material_ok_at = models.DateTimeField('Material approved on', null=True, blank=True)
    proof = models.FileField('Design proof', upload_to='proofs/', blank=True,
                             validators=[FileExtensionValidator(DESIGN_TYPES)],
                             help_text=f'PDF, image, CDR, AI, PSD or ZIP, up to {MAX_DESIGN_MB} MB')
    design_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='+', verbose_name='Designed by')
    design_done_at = models.DateTimeField('Design done on', null=True, blank=True)
    print_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name='+', verbose_name='Printed by')
    print_started_at = models.DateTimeField('Printing started', null=True, blank=True)
    printed_at = models.DateTimeField('Printed on', null=True, blank=True)
    # Machine timer: seconds run so far + the start of the run going on now (empty while on hold)
    print_secs = models.PositiveIntegerField('Machine time so far (seconds)', default=0)
    print_run_since = models.DateTimeField('Running since', null=True, blank=True)
    hold_reason = models.CharField('Hold remarks', max_length=200, blank=True,
                                   help_text='Why printing is on hold, e.g. paper not come, machine repair')
    # ---- Cutting screen, 2 tabs ----
    # Before printing (cut_before ticked): Design approved -> "Send to printing" -> Precut -> Precutting -> Ready to print
    # After printing  (cut_after ticked):  Printed -> Cutting -> Cut (or "No cutting" straight to Cut)
    cut_before = models.BooleanField('Cutting before printing', default=False,
                                     help_text='Sheets are cut to size first, then printed')
    cut_after = models.BooleanField('Cutting after printing', default=True,
                                    help_text='Untick when the printed job needs no cutting')
    pre_cut_note = models.CharField('Cutting notes (before printing)', max_length=200, blank=True)
    pre_cut_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+', verbose_name='Cut before printing by')
    pre_cut_started_at = models.DateTimeField('Cutting before printing started', null=True, blank=True)
    pre_cut_at = models.DateTimeField('Cutting before printing done on', null=True, blank=True)
    pre_cut_qty = models.PositiveIntegerField('Cut qty (before printing)', null=True, blank=True,
                                              help_text='Sheets after cutting, ready for the press')
    # Die cutting (e.g. Cover): Printed -> Diecut -> Diecutting -> Cut (Binding), in place of the After printing cutting
    die_cut = models.BooleanField('Die cutting', default=False,
                                  help_text='Printed sheets go to die cutting (not the normal cutting), then to binding')
    die_cut_note = models.CharField('Die cutting notes', max_length=200, blank=True)
    die_cut_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+', verbose_name='Die cut by')
    die_cut_started_at = models.DateTimeField('Die cutting started', null=True, blank=True)
    die_cut_at = models.DateTimeField('Die cutting done on', null=True, blank=True)
    die_cut_qty = models.PositiveIntegerField('Die cut qty', null=True, blank=True, help_text='Pieces after die cutting')
    # Cover making (Cover making screen): Make -> Making -> next department / Packing
    make_note = models.CharField('Cover making notes', max_length=200, blank=True)
    make_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='+', verbose_name='Cover made by')
    make_started_at = models.DateTimeField('Cover making started', null=True, blank=True)
    make_at = models.DateTimeField('Cover making done on', null=True, blank=True)
    make_qty = models.PositiveIntegerField('Covers made', null=True, blank=True)
    no_cutting = models.BooleanField('No cutting', default=False)
    cut_note = models.CharField('Cutting notes', max_length=200, blank=True,
                                help_text='e.g. 1/4 cut, trim 3 sides, 2 up')
    cut_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name='+', verbose_name='Cut by')
    cut_started_at = models.DateTimeField('Cutting started', null=True, blank=True)
    cut_at = models.DateTimeField('Cutting done on', null=True, blank=True)
    cut_on_hold = models.BooleanField('Cutting on hold', default=False,
                                      help_text='The why is in Hold remarks')
    cut_qty = models.PositiveIntegerField('Cut qty', null=True, blank=True, help_text='Pieces / sheets after cutting')
    # ---- Binding screen: Cut -> Binding -> Finished (or "No binding" straight to Finished) ----
    NO_BINDING = 'none'
    BINDING_WORKS = [('pad', 'Pad making'), ('book', 'Book binding'), ('numbering', 'Numbering'),
                     ('cutting', 'Cutting / trimming'), ('folding', 'Folding'), ('perforation', 'Perforation'),
                     ('stitching', 'Stitching / pinning'), ('gumming', 'Gumming'), ('lamination', 'Lamination'),
                     ('cover', 'Cover making'), ('other', 'Other'), (NO_BINDING, 'No binding')]
    binding_work = models.CharField('Binding work', max_length=12, choices=BINDING_WORKS, blank=True)   # 'none' = No binding
    binding_works = models.JSONField('Binding works', default=list, blank=True,
                                    help_text='All the work this job needs, e.g. numbering + perforation + book binding')
    binding_done = models.JSONField('Binding work status', default=dict, blank=True,
                                    help_text='{work: {status, secs, since, started, by, at}}: each work has its own '
                                              'status and timer (a job can take 2-3 days)')
    W_PENDING, W_RUNNING, W_HOLD, W_DONE = 'pending', 'running', 'on_hold', 'done'
    WORK_STATUSES = [(W_PENDING, 'Pending'), (W_RUNNING, 'Running ▶'), (W_HOLD, 'On hold'), (W_DONE, 'Done ✓')]
    binding_note = models.CharField('Binding notes', max_length=200, blank=True,
                                    help_text='e.g. 50 x 2 set, numbering 1001-2000, tag holes')
    bind_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='+', verbose_name='Bound by')
    bind_started_at = models.DateTimeField('Binding started', null=True, blank=True)
    bound_at = models.DateTimeField('Binding done on', null=True, blank=True)
    bound_qty = models.PositiveIntegerField('Finished qty', null=True, blank=True,
                                            help_text='Books / pads / copies ready')
    # ---- Packing screen: Finished -> Packing -> Packed (or "No packing" straight to Packed) ----
    no_packing = models.BooleanField('No packing', default=False)
    packets = models.PositiveIntegerField('Boxes / bundles', null=True, blank=True)
    pack_note = models.CharField('Packing notes', max_length=200, blank=True,
                                 help_text='e.g. 10 boxes of 500, brown cover, labels')
    pack_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='+', verbose_name='Packed by')
    pack_started_at = models.DateTimeField('Packing started', null=True, blank=True)
    packed_at = models.DateTimeField('Packing done on', null=True, blank=True)
    # ---- Delivery screen: Packed -> Delivered, with a Delivery Challan (D/C) ----
    DC_PREFIX = 'DC-'
    DELIVERY_MODES = [('person', 'In person'), ('courier', 'Courier'),
                      ('vehicle', 'Our vehicle'), ('other', 'Other')]
    dc_number = models.PositiveIntegerField(unique=True, null=True, blank=True, editable=False)
    dc_no = models.CharField('D/C no.', max_length=20, blank=True, editable=False)
    delivered_at = models.DateTimeField('Delivered on', null=True, blank=True)
    delivered_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                     blank=True, related_name='+', verbose_name='Delivered by')
    delivered_qty = models.PositiveIntegerField('Delivered qty', null=True, blank=True)
    delivery_mode = models.CharField('Sent by', max_length=10, choices=DELIVERY_MODES, blank=True)
    received_by = models.CharField('Received by', max_length=80, blank=True)
    delivery_note = models.CharField('Delivery notes', max_length=200, blank=True,
                                     help_text='Courier name and LR no., vehicle no., packets ...')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-number']

    def __str__(self):
        return f'{self.card_no} · {self.customer}'

    def print_seconds(self, now=None):
        """Machine time of this job so far: the runs before + the run going on now (holds are not counted)."""
        secs = self.print_secs or 0
        if self.print_run_since:
            secs += max(0, int(((now or timezone.now()) - self.print_run_since).total_seconds()))
        return secs

    @property
    def works_display(self):
        """The binding works as text: "Numbering, Perforation, Book binding" (or "No binding")."""
        if self.binding_work == self.NO_BINDING:
            return 'No binding'
        labels = dict(self.BINDING_WORKS)
        codes = self.binding_works or ([self.binding_work] if self.binding_work else [])
        return ', '.join(labels.get(c, c) for c in codes)

    def work_state(self, code):
        """One binding work's record (old records with only by / at count as done)."""
        info = dict((self.binding_done or {}).get(code) or {})
        info.setdefault('status', self.W_DONE if info.get('at') else self.W_PENDING)
        info.setdefault('secs', 0)
        return info

    @property
    def works_progress(self):
        """Each planned binding work: [{code, label, status, done, secs, running, by, at, started}, ...]."""
        from django.utils.dateparse import parse_datetime
        labels, now = dict(self.BINDING_WORKS), timezone.now()
        rows = []
        for code in self.binding_works or []:
            info = self.work_state(code)
            secs = info['secs']
            since = parse_datetime(info['since']) if info.get('since') else None
            if since:
                secs += max(0, int((now - since).total_seconds()))
            rows.append({'code': code, 'label': labels.get(code, code), 'status': info['status'],
                         'done': info['status'] == self.W_DONE, 'running': info['status'] == self.W_RUNNING,
                         'secs': secs, 'by': info.get('by', ''),
                         'at': parse_datetime(info['at']) if info.get('at') else None,
                         'started': parse_datetime(info['started']) if info.get('started') else None})
        return rows

    @property
    def works_done_count(self):
        return sum(1 for code in self.binding_works or [] if self.work_state(code)['status'] == self.W_DONE)

    @property
    def works_running(self):
        return [w['label'] for w in self.works_progress if w['running']]

    @property
    def binding_secs(self):
        return sum(w['secs'] for w in self.works_progress)

    @property
    def works_display_list(self):
        return [w for w in self.works_display.split(', ') if w]

    @property
    def cover_ups(self):
        """Cover job card: covers one sheet gives for the picked size and paper (e.g. 8 for 1/8)."""
        return self.cover_size.ups_for(self.cover_paper) if self.cover_size_id else None

    @property
    def cover_sheets(self):
        """Sheets needed for the copies: copies / covers per sheet, rounded up."""
        ups = self.cover_ups
        return -(-int(self.planned_qty or 0) // ups) if ups and self.planned_qty else None

    @property
    def cut_sheets(self):
        """Full sheets to cut for the copies with the job card's cutting size (1/8 -> copies / 8, rounded up)."""
        if not (self.cut_size_id and self.cut_size.ups and self.planned_qty):
            return None
        return -(-int(self.planned_qty) // self.cut_size.ups)

    @property
    def cover_sheet_name(self):
        from .products import CoverPaper
        return dict(CoverPaper.SHEETS).get(self.cover_paper.sheet, '') if self.cover_paper_id else ''

    def give_dc_no(self):
        """Next free D/C number: DC-0001, DC-0002 ..."""
        last = JobCard.objects.exclude(dc_number=None).order_by('-dc_number').values_list('dc_number', flat=True).first()
        self.dc_number = (last or 0) + 1
        self.dc_no = f'{self.DC_PREFIX}{self.dc_number:04d}'

    # Job type: a desk that is Inactive for the card's job type is skipped (its waiting stage -> its done stage)
    STAGE_ORDER = [INWARD, ISSUE, DESIGNING, DESIGNED, PRECUT, PRECUTTING, READY, PRINTING, PRINTED, DIECUT, DIECUTTING,
                   CUTTING, CUT, BINDING, MAKE, MAKING, FINISHED, PACKING, PACKED,
                   DELIVERED]
    SKIP_DESK = {DESIGNING: ('design', DESIGNED), READY: ('printing', PRINTED), PRINTED: ('cutting', CUT),
                 CUT: ('binding', FINISHED), FINISHED: ('packing', PACKED)}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._orig_stage = self.__dict__.get('stage')
        self._orig_job_type = self.__dict__.get('job_kind_id')
        self._orig_route = self.__dict__.get('route')

    def skip_off_desks(self):
        """Move past the desks this job type does not use. Returns the changed field names."""
        changed = set()
        job_type = self.job_kind if self.job_kind_id else None
        while True:
            # The job card's own Cutting ticks: no cutting before / after printing -> that queue is skipped
            if self.stage == self.PRECUT and not self.cut_before:
                self.stage = self.READY
                changed.add('stage')
                continue
            if self.stage == self.PRINTED and self.die_cut:           # Cover: die cutting, not the normal cutting
                self.stage = self.DIECUT
                changed.add('stage')
                continue
            if self.stage == self.PRINTED and not self.cut_after:
                self.stage, self.no_cutting = self.CUT, True
                changed |= {'stage', 'no_cutting'}
                continue
            if not (job_type and self.stage in self.SKIP_DESK and not getattr(job_type, self.SKIP_DESK[self.stage][0])):
                break
            if self.stage == self.DESIGNING and self.design_status not in self.DESIGN_OK:
                self.design_status = self.D_APPROVED
                changed.add('design_status')
            elif self.stage == self.READY:
                self.status = self.DONE
                changed.add('status')
            elif self.stage == self.PRINTED:
                self.no_cutting = True
                changed.add('no_cutting')
            elif self.stage == self.FINISHED:
                self.no_packing = True
                changed.add('no_packing')
            self.stage = self.SKIP_DESK[self.stage][1]
            changed.add('stage')
        return changed

    # Cover "Work order": each department step = (its waiting stage, the stages it is on that desk, the stage its
    # Done gives). Cutting before printing uses the Cutting screen's "Before printing" tab, after it "After printing".
    ROUTE_STAGES = {'design': (DESIGNING, (DESIGNING,), DESIGNED),
                    'print': (READY, (READY, PRINTING), PRINTED),
                    'cut_pre': (PRECUT, (PRECUT, PRECUTTING), READY),
                    'cut_post': (PRINTED, (PRINTED, CUTTING), CUT),
                    'diecut': (DIECUT, (DIECUT, DIECUTTING), CUT),
                    'making': (MAKE, (MAKE, MAKING), FINISHED)}
    ROUTE_END = (FINISHED, PACKING, PACKED, DELIVERED)
    ROUTE_RUNNING = (PRINTING, PRECUTTING, CUTTING, DIECUTTING, BINDING, MAKING)

    @property
    def route_list(self):
        """Work order codes, e.g. ['cut', 'diecut', 'design', 'print', 'making'] ([] = the normal flow)."""
        return route_steps(self.route)

    def _route_defs(self):
        steps, out = self.route_list, []
        for i, code in enumerate(steps):
            if code == 'cut':
                code = 'cut_post' if 'print' in steps[:i] else 'cut_pre'
            out.append(self.ROUTE_STAGES[code])
        return out

    def follow_route(self):
        """Cover Work order: a step done -> the next department's queue; after the last one -> Packing.
        A step sent back (e.g. "Back to design") moves the work order back to that step. Returns changed fields."""
        defs = self._route_defs()
        if not defs or self.stage in (self.INWARD, self.ISSUE):
            return set()
        before = (self.stage, self.route_pos, self.status)
        pos = min(self.route_pos, len(defs))
        if (self.pk and self.route != self._orig_route and pos < len(defs)
                and self.stage not in self.ROUTE_RUNNING + self.ROUTE_END):
            self.stage = defs[pos][0]                      # Work order changed: the queue of its current department
        for _ in range(len(defs) + 2):
            if pos < len(defs):
                wait, on, done = defs[pos]
                if self.stage in on:
                    break
                if self.stage == done:                    # this department is done: on to the next one
                    pos += 1
                    if pos < len(defs):
                        self.stage = defs[pos][0]
                    continue
            if self.stage in self.ROUTE_END:
                pos = len(defs)
                break
            if pos >= len(defs):
                self.stage = self.FINISHED
                break
            back = [j for j in range(pos) if self.stage in defs[j][1]]
            if back:                                       # sent back to an earlier department
                pos = back[-1]
                break
            self.stage = wait                              # e.g. material ready (Designing) -> first department
        self.route_pos = pos
        if pos >= len(defs) and 'print' not in self.route_list and self.status != self.DONE:
            self.status = self.DONE                        # Without print: nothing to print, the job is done
        return {f for f, old, new in zip(('stage', 'route_pos', 'status'), before,
                                         (self.stage, self.route_pos, self.status)) if old != new}

    STAGE_DESK = {DESIGNING: 'designing', READY: 'printing', PRECUT: 'cutting', PRINTED: 'cutting',
                  DIECUT: 'die cutting', CUT: 'binding', MAKE: 'cover making', FINISHED: 'packing'}

    @property
    def next_desk(self):
        """Where the card waits now, for messages: 'printing', 'die cutting', 'packing' ..."""
        return self.STAGE_DESK.get(self.stage, self.get_stage_display().lower())

    @property
    def route_chips(self):
        """Work order for the job card pages: [(label, 'done' / 'now' / 'todo')]."""
        labels, steps = dict(COVER_STEPS), self.route_list
        pos = len(steps) if self.stage in self.ROUTE_END else self.route_pos
        started = self.stage not in (self.INWARD, self.ISSUE)
        return [(labels[c], 'done' if i < pos else ('now' if i == pos and started else 'todo'))
                for i, c in enumerate(steps)]

    def pending_materials(self):
        """Materials needed with something still to issue (only a saved card has any)."""
        if not self.pk:
            return []
        return [m for m in self.materials.select_related('issue') if m.balance > 0]

    def waiting_for_issue(self):
        """With material: no requirement entered yet, or something still to issue."""
        if self.processing_type != self.WITH_MATERIAL:
            return None
        return not self.pk or not self.materials.exists() or bool(self.pending_materials())

    def flow_gates(self):
        """Material gates. Returns the changed field names.
          - With material: requirement entered and fully issued -> Designing (issuing is the approval);
            an issue undone before the design starts -> back to waiting for material.
          - Without material: an approved inward mapping (Inward mapping -> Mapping approval) -> Designing."""
        before, changed = self.stage, set()
        with_material = self.processing_type == self.WITH_MATERIAL
        if self.stage in (self.INWARD, self.ISSUE) and with_material and not self.waiting_for_issue():
            self.stage = self.DESIGNING
            if not self.material_ok_at:
                self.material_ok_at = timezone.now()
                changed.add('material_ok_at')
        elif self.stage == self.ISSUE:                         # old "waiting approval" step
            self.stage = self.INWARD
        elif (self.stage == self.DESIGNING and with_material and self.design_status == self.D_PENDING
              and self.pending_materials()):
            self.stage = self.INWARD
        elif self.processing_type == self.WITHOUT_MATERIAL and self.pk:
            # Without material: an approved inward mapping -> Designing (and back when the last one is undone)
            maps = self.inward_maps.all()
            approved = maps.filter(approved_at__isnull=False).exists()
            if self.stage == self.INWARD and approved:
                self.stage = self.DESIGNING
                if not self.material_ok_at:
                    self.material_ok_at = timezone.now()
                    changed.add('material_ok_at')
            elif (self.stage == self.DESIGNING and self.design_status == self.D_PENDING and not approved
                  and maps.exists()):
                self.stage = self.INWARD
        if self.stage != before:
            changed.add('stage')
        return changed

    def approve_material(self, user):
        """Inward page: material issued -> approved -> Designing."""
        self.stage, self.material_ok_by, self.material_ok_at = self.DESIGNING, user, timezone.now()
        self.save(update_fields=['stage', 'material_ok_by', 'material_ok_at', 'updated_at'])

    def send_to_printing(self):
        """Job cards list: design approved -> Ready to print, or first to the Cutting screen's "Before printing"
        tab when the card has "Cutting before printing" ticked."""
        self.stage = self.PRECUT if self.cut_before else self.READY
        self.save(update_fields=['stage', 'updated_at'])

    def _moved_forward(self):
        order = self.STAGE_ORDER
        if self._state.adding or self._orig_stage not in order or self.job_kind_id != self._orig_job_type:
            return True
        return self.stage in order and order.index(self.stage) > order.index(self._orig_stage)

    def save(self, *args, **kwargs):
        if self._state.adding and self.stage == self.DESIGNING:   # a card typed in already running / done
            self.stage = {self.RUNNING: self.PRINTING, self.DONE: self.PACKED}.get(self.status, self.DESIGNING)
            if self.stage != self.DESIGNING and self.design_status == self.D_PENDING:
                self.design_status = self.D_APPROVED
        if not self.number:
            last = JobCard.objects.order_by('-number').values_list('number', flat=True).first()
            self.number = (last or 0) + 1
        if not self.card_no:
            self.card_no = f'{BusinessSettings.load().jobcard_prefix}{self.number:04d}'
        if self.job_order_id and self._state.adding:          # same types as its job order, unless picked
            self.job_kind_id = self.job_kind_id or self.job_order.job_kind_id
            self.product_type_id = self.product_type_id or self.job_order.product_type_id
        changed = set()
        if self._state.adding and self.stage == self.DESIGNING:
            self.stage = self.INWARD          # every new card starts on the Inward page
        if self.route_list:                # Cover with a Work order: the departments go in that order
            changed |= self.follow_route()
            gates = self.flow_gates()
            if gates:
                gates |= self.follow_route()
            changed |= gates
        else:
            if self._moved_forward():          # going back (e.g. "Back to design") is never skipped
                changed |= self.skip_off_desks()
            gates = self.flow_gates()
            if gates and self._moved_forward():   # e.g. issued -> Ready to print: skip the desks this job type skips
                gates |= self.skip_off_desks()
            changed |= gates
        if changed and kwargs.get('update_fields') is not None:
            kwargs['update_fields'] = list(dict.fromkeys(list(kwargs['update_fields']) + sorted(changed)))
        super().save(*args, **kwargs)
        self._orig_stage, self._orig_job_type, self._orig_route = self.stage, self.job_kind_id, self.route

    def _past(self, stage):
        order = self.STAGE_ORDER
        return self.stage in order and order.index(self.stage) > order.index(stage)

    @property
    def material_state(self):
        """Job cards list, Material column: (label, tone)."""
        done = self._past(self.ISSUE)
        if self.processing_type == self.WITHOUT_MATERIAL:
            if done:
                return 'Approved', 'ok'
            if self.pk and self.inward_maps.exists():
                return 'Mapped, waiting approval', 'wait'
            return 'Waiting for customer material', 'todo'
        return ('Issued', 'ok') if done else ('To issue', 'todo')

    @property
    def design_state(self):
        """Job cards list, Design column: (label, tone)."""
        steps = self.route_list
        if steps:                                  # Cover Work order: design may come after other departments
            if 'design' not in steps:
                return 'No design', 'none'
            if self.stage == self.DESIGNING:
                return self.get_design_status_display(), 'wait'
            done = self.stage in self.ROUTE_END or self.route_pos > steps.index('design')
            return ('Approved', 'ok') if done else ('Not started', 'none')
        if self._past(self.DESIGNING):
            return 'Approved', 'ok'
        if self.stage == self.DESIGNING:
            return self.get_design_status_display(), 'wait'
        return 'Not started', 'none'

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
    def suggested_plates(self):
        """Plates / masters the job needs: colours x sides (Double colour, double side = 4). None = can't tell.
        Multi colour takes the machine's colours, else 4."""
        colours = self.COLOURS_NEEDED.get(self.print_colour or '')
        if not colours:
            return None
        if self.print_colour == 'multi' and self.machine_id and self.machine.colours:
            colours = self.machine.colours
        return colours * (2 if self.sides == 'double' else 1)

    @property
    def output_per_hour(self):
        """Good copies per machine hour."""
        return output_rate(self.good_qty, self.hours)


class CustomerInward(models.Model):
    """Material the customer brings for a "Without material" job (paper, board ...): the Inward entry.
    It is then mapped (part or all) to job cards on the Inward mapping page, and each mapping approved."""
    UNIT_SUGGESTIONS = ['sheets', 'reams', 'kg', 'pkt', 'rolls', 'nos']

    number = models.PositiveIntegerField(unique=True, editable=False)
    inward_no = models.CharField('Inward no.', max_length=20, unique=True, editable=False)
    date = models.DateField('Date', default=timezone.localdate)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name='inwards', verbose_name='Customer')
    dc_no = models.CharField('Party DC no.', max_length=40, blank=True)
    material = models.CharField('Material', max_length=150, help_text='e.g. Maplitho 70 gsm 23 x 36')
    qty = models.DecimalField('Qty', max_digits=12, decimal_places=3)
    unit = models.CharField('Unit', max_length=20, default='sheets')
    note = models.CharField('Note', max_length=200, blank=True)
    received_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='+', verbose_name='Received by')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-number']
        verbose_name = 'customer inward'

    def __str__(self):
        return f'{self.inward_no} · {self.customer} · {self.material}'

    def save(self, *args, **kwargs):
        if not self.number:
            last = CustomerInward.objects.order_by('-number').values_list('number', flat=True).first()
            self.number = (last or 0) + 1
            self.inward_no = f'IN-{self.number:04d}'
        super().save(*args, **kwargs)

    # Mapped / approved / balance: from annotate() on lists (_mapped, _approved), else counted here
    @property
    def mapped_qty(self):
        if '_mapped' in self.__dict__:
            return self.__dict__['_mapped'] or ZERO
        return self.mappings.aggregate(t=models.Sum('qty'))['t'] or ZERO

    @property
    def approved_qty(self):
        if '_approved' in self.__dict__:
            return self.__dict__['_approved'] or ZERO
        return self.mappings.filter(approved_at__isnull=False).aggregate(t=models.Sum('qty'))['t'] or ZERO

    @property
    def balance(self):
        return max(self.qty - self.mapped_qty, ZERO)

    @classmethod
    def with_totals(cls, qs=None):
        qs = cls.objects.all() if qs is None else qs
        return qs.annotate(_mapped=models.Sum('mappings__qty'),
                           _approved=models.Sum('mappings__qty', filter=models.Q(mappings__approved_at__isnull=False)))


class InwardMapping(models.Model):
    """Inward mapping: part (or all) of a customer inward given to one job card, then approved.
    An approved mapping sends a "Without material" card waiting for material on to Designing."""
    inward = models.ForeignKey(CustomerInward, on_delete=models.CASCADE, related_name='mappings',
                               verbose_name='Inward')
    card = models.ForeignKey(JobCard, on_delete=models.CASCADE, related_name='inward_maps', verbose_name='Job card')
    qty = models.DecimalField('Mapped qty', max_digits=12, decimal_places=3)
    mapped_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='+', verbose_name='Mapped by')
    mapped_at = models.DateTimeField('Mapped on', default=timezone.now)
    approved_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                    blank=True, related_name='+', verbose_name='Approved by')
    approved_at = models.DateTimeField('Approved on', null=True, blank=True)

    class Meta:
        ordering = ['-mapped_at', '-pk']
        verbose_name = 'inward mapping'

    def __str__(self):
        return f'{self.inward.inward_no} -> {self.card.card_no}: {self.qty}'

    @property
    def is_approved(self):
        return self.approved_at is not None

    def approve(self, user):
        self.approved_by, self.approved_at = user, timezone.now()
        self.save(update_fields=['approved_by', 'approved_at'])
        self.card.save(update_fields=['updated_at'])          # the material gate moves the card on

    def undo(self):
        self.approved_by, self.approved_at = None, None
        self.save(update_fields=['approved_by', 'approved_at'])
        self.card.save(update_fields=['updated_at'])


class JobMaterial(models.Model):
    """One material a job card needs (paper, plate, ink ...): the requirement entry.
    Total req = copies / ups (per sheet) + wastage %, or typed. It is issued on the Material issue form
    (part by part: MaterialIssueLine), or in one go from the job card page (issue)."""
    card = models.ForeignKey(JobCard, on_delete=models.CASCADE, related_name='materials')
    particulars = models.CharField('Particulars', max_length=120, blank=True, help_text='e.g. Inner pages, Cover, Plate')
    item = models.ForeignKey('erp.StockItem', on_delete=models.PROTECT, related_name='job_materials',
                             verbose_name='Material')
    copies = models.PositiveIntegerField('Copies', null=True, blank=True)
    ups = models.PositiveSmallIntegerField('Ups / sheet', null=True, blank=True, help_text='Copies from one sheet')
    waste_pct = models.DecimalField('Wastage %', max_digits=5, decimal_places=2, null=True, blank=True)
    qty = models.DecimalField('Total req', max_digits=12, decimal_places=3)
    issue = models.OneToOneField('erp.StockMovement', on_delete=models.SET_NULL, null=True, blank=True,
                                 editable=False, related_name='job_material',
                                 help_text='The Issue row in the stock register, once it is given to the job')

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.card.card_no} · {self.item.description} · {self.qty}'

    @staticmethod
    def required(copies, ups, waste_pct):
        """Sheets needed: copies / ups, rounded up, + wastage %, rounded up. None when copies or ups is missing."""
        if not copies or not ups:
            return None
        sheets = -(-int(copies) // int(ups))
        waste = Decimal(waste_pct or 0)
        return Decimal(sheets + (-(-(sheets * waste) // 100) if waste > 0 else 0))

    @property
    def issued_qty(self):
        """Given out so far: the one-go issue from the job card page + the Material issue form lines."""
        done = self.issue.qty if self.issue_id else ZERO
        lines = self.__dict__.get('_lines_total')
        if lines is None:
            lines = self.issue_lines.aggregate(t=models.Sum('qty'))['t'] or ZERO
        return done + lines

    @property
    def balance(self):
        return max(self.qty - self.issued_qty, ZERO)

    @property
    def excess(self):
        return max(self.issued_qty - self.qty, ZERO)

    @property
    def is_issued_any(self):
        return bool(self.issue_id) or self.issue_lines.exists()


class MaterialIssue(models.Model):
    """Material issue form: one issue (MIS-2612-00001) against one or more job cards; each line is one stock Issue."""
    number = models.PositiveIntegerField(unique=True, editable=False)
    issue_no = models.CharField('Issue no.', max_length=30, unique=True, editable=False)
    issued_at = models.DateTimeField('Date & time', default=timezone.now)
    issued_by = models.ForeignKey(django_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='+', verbose_name='Issued by')
    note = models.CharField('Note', max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-number']

    def __str__(self):
        return self.issue_no

    def save(self, *args, **kwargs):
        if not self.number:
            last = MaterialIssue.objects.order_by('-number').values_list('number', flat=True).first()
            self.number = (last or 0) + 1
            stamp = timezone.localtime(self.issued_at) if timezone.is_aware(self.issued_at) else self.issued_at
            self.issue_no = f'MIS-{stamp:%y%m}-{self.number:05d}'
        super().save(*args, **kwargs)


class MaterialIssueLine(models.Model):
    """One requirement row given out on a Material issue (its stock Issue row in the register)."""
    issue = models.ForeignKey(MaterialIssue, on_delete=models.CASCADE, related_name='lines')
    material = models.ForeignKey(JobMaterial, on_delete=models.PROTECT, related_name='issue_lines')
    qty = models.DecimalField('Qty issued', max_digits=12, decimal_places=3)
    movement = models.OneToOneField('erp.StockMovement', on_delete=models.PROTECT, related_name='issue_line')

    class Meta:
        ordering = ['id']


def waste_percent(good, waste):
    total = (good or 0) + (waste or 0)
    return Decimal(waste or 0) * 100 / total if total else ZERO


def output_rate(good, hours):
    return Decimal(good or 0) / Decimal(hours) if hours else ZERO
