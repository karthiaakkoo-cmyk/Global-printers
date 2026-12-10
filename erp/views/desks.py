"""Designer, Printing, Cutting, Binding, Packing and Delivery screens: each department sees only its own job cards.

Designing -> (Design done) -> Ready to print -> (Start) -> Printing -> (Done) -> Printed.
Each step keeps who did it and when. Start / Done also move the job card status (Running / Done)."""
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.models import User
from django.core.files.uploadedfile import UploadedFile
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from ..models import BusinessSettings, JobCard, JobOrder, Machine, UserProfile
from ..models.outsource import DESIGN_TYPES, MAX_DESIGN_MB
from .common import _page, staff_required

CARD_FIELDS = ('customer', 'machine', 'operator', 'job_order', 'designer', 'design_by', 'print_by', 'cut_by', 'bind_by', 'pack_by', 'delivered_by')


def _search(qs, q):
    if q:
        qs = qs.filter(Q(card_no__icontains=q) | Q(job__icontains=q) | Q(customer__name__icontains=q))
    return qs


def _due(cards, today):
    """Mark each card late / due today from its Needed by date."""
    for c in cards:
        c.late = bool(c.needed_by and c.needed_by < today)
        c.due_today = c.needed_by == today
    return cards


def _by_need(qs):
    """Nearest Needed by first (cards with no date last), then oldest card."""
    return sorted(qs, key=lambda c: (c.needed_by is None, c.needed_by or c.date, c.number))


def _designers():
    return User.objects.filter(is_active=True).order_by('first_name', 'username')


@staff_required
def designer_desk(request):
    today = BusinessSettings.load().today
    q = request.GET.get('q', '').strip()
    f = {k: request.GET.get(k, '').strip() for k in ('ds', 'designer', 'show')}
    if f['show'] not in ('todo', 'done'):
        f['show'] = ''
    base = JobCard.objects.select_related(*CARD_FIELDS)
    qs = base.filter(stage=JobCard.DESIGNING)
    done_qs = base.filter(design_done_at__isnull=False).exclude(stage=JobCard.DESIGNING)
    if f['ds'] in dict(JobCard.DESIGN_STATUSES):
        qs = qs.filter(design_status=f['ds'])
    else:                                       # cancelled ones only when asked for
        qs = qs.exclude(design_status=JobCard.D_CANCELLED)
    who = {}
    if f['designer'] == 'me':
        who = {'designer': request.user}
    elif f['designer'] == 'none':
        who = {'designer__isnull': True}
    elif f['designer'].isdigit():
        who = {'designer_id': f['designer']}
    waiting = _due(_by_need(_search(qs.filter(**who), q)), today)
    done = list(base.filter(design_done_at__date=timezone.localdate()).order_by('-design_done_at'))
    # One list: jobs to design first (nearest needed-by on top), then designs done (newest first)
    designed = [] if f['ds'] else list(_search(done_qs.filter(**who), q).order_by('-design_done_at'))
    rows = {'todo': waiting, 'done': designed}.get(f['show'], waiting + designed)
    return render(request, 'erp/production/designer_desk.html', {
        'waiting': waiting, 'page': _page(request, rows), 'done': done, 'q': q, 'f': f, 'today': today,
        'late': sum(1 for c in waiting if c.late),
        'proofs_out': sum(1 for c in waiting if c.design_status == JobCard.D_PROOF),
        'design_statuses': JobCard.DESIGN_STATUSES, 'designers': _designers(),
        'can_edit': request.erp_permission != UserProfile.VIEW,
        'proof_types': ', '.join('.' + t for t in DESIGN_TYPES), 'max_mb': MAX_DESIGN_MB,
    })


@staff_required
def printing_desk(request):
    today = BusinessSettings.load().today
    q = request.GET.get('q', '').strip()
    base = JobCard.objects.select_related(*CARD_FIELDS)
    ready = _due(_by_need(_search(base.filter(stage=JobCard.READY), q)), today)
    running = _due(_by_need(_search(base.filter(stage=JobCard.PRINTING), q)), today)
    now = timezone.now()
    for c in running:
        c.secs = c.print_seconds(now)
        c.on_hold = c.status == JobCard.ON_HOLD or not c.print_run_since
    done = list(base.filter(printed_at__date=timezone.localdate()).order_by('-printed_at'))
    # One list: on the machine first, then ready to print, then printed ones (newest first)
    show = request.GET.get('show', '')
    printed = list(_search(base.filter(printed_at__isnull=False).exclude(stage__in=[JobCard.READY, JobCard.PRINTING]), q)
                   .order_by('-printed_at'))
    parts = {'printing': running, 'ready': ready, 'printed': printed}
    if show not in parts:
        show = ''
    rows = parts[show] if show else running + ready + printed
    return render(request, 'erp/production/printing_desk.html', {
        'page': _page(request, rows), 'show': show,
        'ready': ready, 'running': running, 'done': done, 'q': q, 'today': today,
        'designing': JobCard.objects.filter(stage=JobCard.DESIGNING).count(),
        'good_today': sum(c.good_qty for c in done),
        'statuses': PRINT_STATUSES,
        'can_edit': request.erp_permission != UserProfile.VIEW,
    })


def _back(request, default):
    url = request.POST.get('next', '')
    return redirect(url if url.startswith('/') and not url.startswith('//') else default)


def _check_proof(f):
    if not isinstance(f, UploadedFile):
        return None
    ext = f.name.rsplit('.', 1)[-1].lower() if '.' in f.name else ''
    if ext not in DESIGN_TYPES:
        return 'This file type is not allowed for a proof. Use PDF, image, CDR, AI, PSD or ZIP.'
    if f.size > MAX_DESIGN_MB * 1024 * 1024:
        return f'Proof file is too big. Keep it under {MAX_DESIGN_MB} MB.'
    return None


@staff_required
def designer_action(request, pk):
    """POST action=save (design status, designer, proof) / done (Approved).
    Approved or Re-print -> Design approved: the Job cards list then shows "Send to printing"."""
    if request.method != 'POST':
        return redirect('erp:designer_desk')
    card = get_object_or_404(JobCard, pk=pk)
    action = request.POST.get('action', '')
    if card.stage != JobCard.DESIGNING:
        messages.error(request, f'{card.card_no} is not in Designing any more ({card.get_stage_display()}).')
        return _back(request, 'erp:designer_desk')
    proof = request.FILES.get('proof')
    error = _check_proof(proof)
    if error:
        messages.error(request, f'{card.card_no}: {error}')
        return _back(request, 'erp:designer_desk')
    fields = ['updated_at']
    if proof:
        card.proof = proof
        fields.append('proof')
    if action == 'save':
        designer = request.POST.get('designer', '')
        if 'designer' in request.POST:
            card.designer = _designers().filter(pk=designer).first() if designer.isdigit() else None
            fields.append('designer')
        status = request.POST.get('design_status', '')
        if status in dict(JobCard.DESIGN_STATUSES):
            card.design_status = status
            fields.append('design_status')
    elif action == 'done':
        if card.design_status not in JobCard.DESIGN_OK:
            card.design_status = JobCard.D_APPROVED
            fields.append('design_status')
    else:
        messages.error(request, 'Unknown action.')
        return _back(request, 'erp:designer_desk')
    if card.design_status in JobCard.DESIGN_OK:
        card.stage = JobCard.DESIGNED
        card.design_by = request.user
        card.design_done_at = timezone.now()
        if not card.designer_id:
            card.designer = request.user
        fields += ['stage', 'design_by', 'design_done_at', 'designer']
    else:
        messages.success(request, f'{card.card_no}: saved ({card.get_design_status_display()}).')
    card.save(update_fields=list(dict.fromkeys(fields)))
    if card.design_status in JobCard.DESIGN_OK:
        messages.success(request, f'{card.card_no}: design {card.get_design_status_display().lower()}. '
                                  f'Send it to printing from the Job cards list.')
    return _back(request, 'erp:designer_desk')


def _number(raw, kind=int):
    raw = (raw or '').strip().replace(',', '')
    if not raw:
        return kind(0)
    try:
        value = kind(raw)
    except (ValueError, InvalidOperation):
        raise ValidationError('Type numbers only.')
    if value < 0:
        raise ValidationError('Numbers cannot be below 0.')
    return value


PRINT_STATUSES = [('ready', 'Ready to print'), ('running', 'Running'), ('on_hold', 'On hold'), ('printed', 'Printed ✓')]


def _hours(secs):
    return (Decimal(secs) / 3600).quantize(Decimal('0.01'))


@staff_required
def printing_action(request, pk):
    """POST action=start (Ready -> Printing) / back (Ready -> Designing) / done (Printing -> Printed)
    / status (the row's Status dropdown: to=designing / ready / running / on_hold / printed).
    The machine timer runs while the job is Running and stops on hold; Done fills the hours from it."""
    if request.method != 'POST':
        return redirect('erp:printing_desk')
    card = get_object_or_404(JobCard, pk=pk)
    action = request.POST.get('action', '')
    now = timezone.now()
    if action == 'status':
        to = request.POST.get('to', '')
        running = card.stage == JobCard.PRINTING
        if to == 'running' and card.stage == JobCard.READY:
            action = 'start'
        elif to == 'designing' and card.stage == JobCard.READY:
            action = 'back'
        elif to == 'printed' and running:
            action = 'done'
        elif to == 'running' and running and card.status == JobCard.ON_HOLD:
            card.status, card.print_run_since, card.hold_reason = JobCard.RUNNING, now, ''
            card.save(update_fields=['status', 'print_run_since', 'hold_reason', 'updated_at'])
            messages.success(request, f'{card.card_no}: running again, the timer goes on.')
            return _back(request, 'erp:printing_desk')
        elif to in ('on_hold', 'ready') and running:
            reason = ' '.join(request.POST.get('hold_reason', '').split())[:200]
            if to == 'on_hold' and not reason:
                messages.error(request, f'{card.card_no}: type the remarks (why on hold) to put it on hold.')
                return _back(request, 'erp:printing_desk')
            card.print_secs, card.print_run_since = card.print_seconds(now), None
            if to == 'on_hold':
                card.status, card.hold_reason = JobCard.ON_HOLD, reason
                text = f'on hold ({reason}), timer stopped at {_hours(card.print_secs)} h'
            else:
                card.stage, card.status, card.hold_reason = JobCard.READY, JobCard.PLANNED, ''
                text = 'moved back to ready to print'
            card.save(update_fields=['stage', 'status', 'print_secs', 'print_run_since', 'hold_reason',
                                     'updated_at'])
            messages.success(request, f'{card.card_no}: {text}.')
            return _back(request, 'erp:printing_desk')
        else:
            return _back(request, 'erp:printing_desk')   # same status picked again: nothing to do
    if action == 'start' and card.stage == JobCard.READY:
        machine = request.POST.get('machine', '')
        if machine.isdigit() and Machine.objects.filter(pk=machine).exists():
            card.machine_id = int(machine)
        card.stage, card.status = JobCard.PRINTING, JobCard.RUNNING
        if not card.print_started_at or not card.print_secs:
            card.print_by, card.print_started_at = request.user, now
        card.print_run_since = now          # the timer starts (or goes on from where it stopped)
        card.save(update_fields=['stage', 'status', 'machine', 'print_by', 'print_started_at', 'print_run_since',
                                 'updated_at'])
        messages.success(request, f'{card.card_no}: printing started' + (f' on {card.machine}.' if card.machine_id else '.'))
    elif action == 'back' and card.stage == JobCard.READY:
        card.stage, card.design_status = JobCard.DESIGNING, JobCard.D_DESIGNING
        card.save(update_fields=['stage', 'design_status', 'updated_at'])
        messages.success(request, f'{card.card_no}: sent back to the designer.')
    elif action == 'done' and card.stage == JobCard.PRINTING:
        try:
            good = _number(request.POST.get('good_qty'))
            waste = _number(request.POST.get('waste_qty'))
            hours = _number(request.POST.get('hours'), Decimal)
        except ValidationError as e:
            messages.error(request, f'{card.card_no}: {e.messages[0]}')
            return _back(request, 'erp:printing_desk')
        if not good:
            messages.error(request, f'{card.card_no}: type the good copies before Done.')
            return _back(request, 'erp:printing_desk')
        card.good_qty, card.waste_qty = good, waste
        card.print_secs, card.print_run_since = card.print_seconds(now), None
        card.hours = hours or _hours(card.print_secs)      # typed hours win; else the machine timer
        card.stage, card.status, card.printed_at = JobCard.PRINTED, JobCard.DONE, now
        if not card.print_by_id:
            card.print_by = request.user
        card.save(update_fields=['good_qty', 'waste_qty', 'hours', 'stage', 'status', 'printed_at', 'print_by',
                                 'print_secs', 'print_run_since', 'updated_at'])
        messages.success(request, f'{card.card_no}: printed, {good} good copies, {card.hours} h on the machine.')
    else:
        messages.error(request, f'{card.card_no} is {card.get_stage_display()} now; that step is not possible.')
    return _back(request, 'erp:printing_desk')


# --------------------------------------------------------------------------
# Cutting: Printed -> Cutting -> Cut ("No cutting" goes straight to Cut, then Binding)
# --------------------------------------------------------------------------
@staff_required
def cutting_desk(request):
    """One list: on the cutter first, then waiting for cutting, then cut ones (newest first)."""
    today = BusinessSettings.load().today
    q = request.GET.get('q', '').strip()
    base = JobCard.objects.select_related(*CARD_FIELDS)
    waiting = _due(_by_need(_search(base.filter(stage=JobCard.PRINTED), q)), today)
    running = _due(_by_need(_search(base.filter(stage=JobCard.CUTTING), q)), today)
    done = list(base.filter(cut_at__date=timezone.localdate()).order_by('-cut_at'))
    show = request.GET.get('show', '')
    cut = list(_search(base.filter(cut_at__isnull=False).exclude(stage__in=[JobCard.PRINTED, JobCard.CUTTING]), q)
               .order_by('-cut_at'))
    parts = {'cutting': running, 'waiting': waiting, 'cut': cut}
    if show not in parts:
        show = ''
    rows = parts[show] if show else running + waiting + cut
    return render(request, 'erp/production/cutting_desk.html', {
        'page': _page(request, rows), 'show': show,
        'waiting': waiting, 'running': running, 'done': done, 'q': q, 'today': today,
        'printing': JobCard.objects.filter(stage__in=[JobCard.READY, JobCard.PRINTING]).count(),
        'wait_statuses': CUT_WAIT_STATUSES, 'statuses': CUT_STATUSES,
        'can_edit': request.erp_permission != UserProfile.VIEW,
    })


# The Status dropdown of each row on the Cutting screen
CUT_WAIT_STATUSES = [('waiting', 'Waiting'), ('running', 'Running ▶'), ('skip', 'No cutting →'),
                     ('printing', '← Send back to printing')]
CUT_STATUSES = [('running', 'Running'), ('on_hold', 'On hold'), ('cut', 'Cut ✓'), ('waiting', '← Back to waiting')]
CUT_STATUS_ACTIONS = {('printed', 'running'): 'start', ('printed', 'skip'): 'skip', ('printed', 'printing'): 'reprint',
                      ('cutting', 'cut'): 'done', ('cutting', 'waiting'): 'back'}


@staff_required
def cutting_action(request, pk):
    """POST action=start (Printed -> Cutting) / skip (No cutting -> Cut) / back (Cutting -> Printed)
    / reprint (Printed -> back to Printing, on hold) / done (Cutting -> Cut)
    / status (the row's Status dropdown: to=waiting / running / skip / printing / on_hold / cut).
    Cut jobs go to the Binding screen."""
    if request.method != 'POST':
        return redirect('erp:cutting_desk')
    card = get_object_or_404(JobCard, pk=pk)
    action = request.POST.get('action', '')
    now = timezone.now()
    note = request.POST.get('cut_note', '').strip()[:200]
    if action == 'status':
        to = request.POST.get('to', '')
        action = CUT_STATUS_ACTIONS.get((card.stage, to), '')
        if card.stage == JobCard.CUTTING and to == 'on_hold':
            reason = ' '.join(request.POST.get('hold_reason', '').split())[:200]
            if not reason:
                messages.error(request, f'{card.card_no}: type the remarks (why on hold) to put it on hold.')
                return _back(request, 'erp:cutting_desk')
            card.cut_on_hold, card.hold_reason = True, reason
            if note:
                card.cut_note = note
            card.save(update_fields=['cut_on_hold', 'hold_reason', 'cut_note', 'updated_at'])
            messages.success(request, f'{card.card_no}: cutting on hold ({reason}).')
            return _back(request, 'erp:cutting_desk')
        if card.stage == JobCard.CUTTING and to == 'running' and card.cut_on_hold:
            card.cut_on_hold, card.hold_reason = False, ''
            card.save(update_fields=['cut_on_hold', 'hold_reason', 'updated_at'])
            messages.success(request, f'{card.card_no}: cutting running again.')
            return _back(request, 'erp:cutting_desk')
        if not action:
            return _back(request, 'erp:cutting_desk')   # same status picked again: nothing to do
    if action == 'start' and card.stage == JobCard.PRINTED:
        card.stage, card.cut_note, card.no_cutting = JobCard.CUTTING, note, False
        card.cut_by, card.cut_started_at = request.user, now
        card.save(update_fields=['stage', 'cut_note', 'no_cutting', 'cut_by', 'cut_started_at', 'updated_at'])
        messages.success(request, f'{card.card_no}: cutting started.')
    elif action == 'skip' and card.stage == JobCard.PRINTED:
        card.stage, card.no_cutting, card.cut_by, card.cut_at = JobCard.CUT, True, request.user, now
        card.save(update_fields=['stage', 'no_cutting', 'cut_by', 'cut_at', 'updated_at'])
        messages.success(request, f'{card.card_no}: no cutting needed, sent to binding.')
    elif action == 'back' and card.stage == JobCard.CUTTING:
        card.stage, card.cut_on_hold, card.hold_reason = JobCard.PRINTED, False, ''
        card.save(update_fields=['stage', 'cut_on_hold', 'hold_reason', 'updated_at'])
        messages.success(request, f'{card.card_no}: moved back to waiting for cutting.')
    elif action == 'reprint' and card.stage == JobCard.PRINTED:
        # Back on the Printing screen, on hold (timer stopped): the printer sets Running or Printed again
        card.stage, card.status, card.print_run_since, card.printed_at = JobCard.PRINTING, JobCard.ON_HOLD, None, None
        card.hold_reason = 'Sent back from cutting'
        card.save(update_fields=['stage', 'status', 'print_run_since', 'printed_at', 'hold_reason', 'updated_at'])
        messages.success(request, f'{card.card_no}: sent back to printing (on hold there).')
    elif action == 'done' and card.stage == JobCard.CUTTING:
        try:
            qty = _number(request.POST.get('cut_qty'))
        except ValidationError as e:
            messages.error(request, f'{card.card_no}: {e.messages[0]}')
            return _back(request, 'erp:cutting_desk')
        card.stage, card.cut_at, card.cut_qty = JobCard.CUT, now, qty or None
        card.cut_on_hold, card.hold_reason = False, ''
        if note:
            card.cut_note = note
        if not card.cut_by_id:
            card.cut_by = request.user
        card.save(update_fields=['stage', 'cut_at', 'cut_qty', 'cut_note', 'cut_by', 'cut_on_hold', 'hold_reason',
                                 'updated_at'])
        messages.success(request, f'{card.card_no}: cutting done, sent to binding.')
    else:
        messages.error(request, f'{card.card_no} is {card.get_stage_display()} now; that step is not possible.')
    return _back(request, 'erp:cutting_desk')


# --------------------------------------------------------------------------
# Binding: Cut -> Binding -> Finished ("No binding" goes straight to Finished)
# --------------------------------------------------------------------------
NUMBERING_TO_WORK = {'bind': 'book', 'pad': 'pad', 'attai': 'numbering'}   # guess from the job card's Number details


@staff_required
def binding_desk(request):
    today = BusinessSettings.load().today
    q = request.GET.get('q', '').strip()
    base = JobCard.objects.select_related(*CARD_FIELDS)
    waiting = _due(_by_need(_search(base.filter(stage=JobCard.CUT), q)), today)
    for c in waiting:
        guess = NUMBERING_TO_WORK.get(c.numbering, '')
        c.work_guess = c.binding_works or ([guess] if guess else [])
    running = _due(_by_need(_search(base.filter(stage=JobCard.BINDING), q)), today)
    done = list(base.filter(bound_at__date=timezone.localdate()).order_by('-bound_at'))
    # One list: in binding first, then waiting for binding, then finished ones (newest first)
    show = request.GET.get('show', '')
    finished = list(_search(base.filter(bound_at__isnull=False, stage__in=[JobCard.FINISHED, JobCard.PACKING, JobCard.PACKED, JobCard.DELIVERED]), q)
                    .order_by('-bound_at'))
    parts = {'binding': running, 'waiting': waiting, 'finished': finished}
    if show not in parts:
        show = ''
    rows = parts[show] if show else running + waiting + finished
    return render(request, 'erp/production/binding_desk.html', {
        'page': _page(request, rows), 'show': show,
        'waiting': waiting, 'running': running, 'done': done, 'q': q, 'today': today,
        'cutting': JobCard.objects.filter(stage__in=[JobCard.PRINTED, JobCard.CUTTING]).count(),
        'works': [w for w in JobCard.BINDING_WORKS if w[0] != JobCard.NO_BINDING],
        'work_statuses': JobCard.WORK_STATUSES,
        'can_edit': request.erp_permission != UserProfile.VIEW,
    })


@staff_required
def binding_action(request, pk):
    """POST action=save (tick each binding work done; the first tick starts binding, the last one finishes the job)
    / skip (No binding -> Finished) / start (Cut -> Binding) / back (Binding -> Cut) / done (all works done -> Finished)."""
    if request.method != 'POST':
        return redirect('erp:binding_desk')
    card = get_object_or_404(JobCard, pk=pk)
    action = request.POST.get('action', '')
    now = timezone.now()
    note = request.POST.get('binding_note', '').strip()[:200]
    if action == 'save' and card.stage in (JobCard.CUT, JobCard.BINDING):
        return _save_ticks(request, card, note, now)
    if action == 'start' and card.stage == JobCard.CUT:
        valid = dict(JobCard.BINDING_WORKS)
        works = [w for w in dict.fromkeys(request.POST.getlist('binding_works')) if w in valid and w != JobCard.NO_BINDING]
        works = works or card.binding_works          # nothing picked here: the work given on the job card
        if not works:
            messages.error(request, f'{card.card_no}: choose the binding work first.')
            return _back(request, 'erp:binding_desk')
        card.stage, card.binding_works, card.binding_work = JobCard.BINDING, works, works[0]
        if note:
            card.binding_note = note
        card.bind_by, card.bind_started_at = request.user, now
        card.save(update_fields=['stage', 'binding_works', 'binding_work', 'binding_note', 'bind_by', 'bind_started_at',
                                 'updated_at'])
        messages.success(request, f'{card.card_no}: binding started ({card.works_display}).')
    elif action == 'skip' and card.stage == JobCard.CUT:
        card.stage, card.binding_work = JobCard.FINISHED, JobCard.NO_BINDING
        card.bind_by, card.bound_at = request.user, now
        card.save(update_fields=['stage', 'binding_work', 'bind_by', 'bound_at', 'updated_at'])
        messages.success(request, f'{card.card_no}: no binding needed, job finished.')
    elif action == 'back' and card.stage == JobCard.BINDING:
        card.stage = JobCard.CUT
        card.save(update_fields=['stage', 'updated_at'])
        messages.success(request, f'{card.card_no}: moved back to waiting for binding.')
    elif action == 'done' and card.stage == JobCard.BINDING:
        try:
            qty = _number(request.POST.get('bound_qty'))
        except ValidationError as e:
            messages.error(request, f'{card.card_no}: {e.messages[0]}')
            return _back(request, 'erp:binding_desk')
        card.stage, card.bound_at, card.bound_qty = JobCard.FINISHED, now, qty or None
        if note:
            card.binding_note = note
        if not card.bind_by_id:
            card.bind_by = request.user
        for w in card.binding_works:                     # every work done, timers stopped
            _set_work(card, w, JobCard.W_DONE, request.user, now)
        card.save(update_fields=['stage', 'bound_at', 'bound_qty', 'binding_note', 'bind_by', 'binding_done',
                                 'updated_at'])
        messages.success(request, f'{card.card_no}: binding done, job finished.')
    else:
        messages.error(request, f'{card.card_no} is {card.get_stage_display()} now; that step is not possible.')
    return _back(request, 'erp:binding_desk')


def _who(user):
    return user.get_full_name() or user.username


def _set_work(card, code, new, user, now):
    """Move one binding work to a new status, keeping its timer: Running counts, On hold / Done stop it."""
    info = card.work_state(code)
    old = info['status']
    if new == old:
        return False
    since = parse_datetime(info['since']) if info.get('since') else None
    if since:                                            # stop the clock, keep the time
        info['secs'] = info['secs'] + max(0, int((now - since).total_seconds()))
        info['since'] = None
    if new == JobCard.W_RUNNING:
        info['since'] = now.isoformat()
        info.setdefault('started', now.isoformat())
        info.pop('at', None)
    if new == JobCard.W_DONE:
        info['at'] = now.isoformat()
    else:
        info.pop('at', None)
    info['status'], info['by'] = new, _who(user)
    card.binding_done = {**(card.binding_done or {}), code: info}
    return True


def _save_ticks(request, card, note, now):
    """Binding screen Save: plan the works (when none were given on the job card), set each work's status.
    Each work has its own timer (Running counts, On hold stops). The first work started moves the job to
    In binding; when every work is Done the job is Finished (to Packing). A job can take 2-3 days."""
    valid = {w for w, _ in JobCard.BINDING_WORKS if w != JobCard.NO_BINDING}
    picked = [w for w in dict.fromkeys(request.POST.getlist('binding_works')) if w in valid]
    if picked and not card.binding_works:
        card.binding_works = picked
    if not card.binding_works:
        messages.error(request, f'{card.card_no}: choose the binding work first.')
        return _back(request, 'erp:binding_desk')
    card.binding_work = card.binding_works[0]
    statuses = dict(JobCard.WORK_STATUSES)
    changed = []
    for code in card.binding_works:
        new = request.POST.get(f'st_{code}', '')
        if new in statuses and _set_work(card, code, new, request.user, now):
            changed.append(f'{dict(JobCard.BINDING_WORKS).get(code, code)} {statuses[new].rstrip(" ▶✓").lower()}')
    if note:
        card.binding_note = note
    try:
        qty = _number(request.POST.get('bound_qty'))
    except ValidationError as e:
        messages.error(request, f'{card.card_no}: {e.messages[0]}')
        return _back(request, 'erp:binding_desk')
    if qty:
        card.bound_qty = qty
    progress = card.works_progress
    done, total = card.works_done_count, len(card.binding_works)
    started = any(w['status'] != JobCard.W_PENDING for w in progress)
    if started and card.stage == JobCard.CUT:
        card.stage, card.bind_by, card.bind_started_at = JobCard.BINDING, request.user, now
    elif not started and card.stage == JobCard.BINDING:
        card.stage = JobCard.CUT                       # every work back to Pending: waiting again
    if done == total:
        card.stage, card.bound_at = JobCard.FINISHED, now
        card.bind_by = card.bind_by or request.user
        text = f'all {total} works done, job finished and sent to packing'
    else:
        text = (', '.join(changed) + f' ({done} of {total} done)') if changed else 'saved'
    card.save(update_fields=['stage', 'binding_works', 'binding_work', 'binding_done', 'binding_note', 'bound_qty',
                             'bound_at', 'bind_by', 'bind_started_at', 'updated_at'])
    messages.success(request, f'{card.card_no}: {text}.')
    return _back(request, 'erp:binding_desk')


# --------------------------------------------------------------------------
# Packing: Finished -> Packing -> Packed ("No packing" goes straight to Packed, then Delivery)
# --------------------------------------------------------------------------
@staff_required
def packing_desk(request):
    """One list: being packed first, then waiting for packing, then packed ones (newest first)."""
    today = BusinessSettings.load().today
    q = request.GET.get('q', '').strip()
    base = JobCard.objects.select_related(*CARD_FIELDS)
    waiting = _due(_by_need(_search(base.filter(stage=JobCard.FINISHED), q)), today)
    running = _due(_by_need(_search(base.filter(stage=JobCard.PACKING), q)), today)
    for c in waiting + running:
        c.qty_guess = c.bound_qty or c.cut_qty or c.good_qty
    done = list(base.filter(packed_at__date=timezone.localdate()).order_by('-packed_at'))
    show = request.GET.get('show', '')
    packed = list(_search(base.filter(packed_at__isnull=False).exclude(stage__in=[JobCard.FINISHED, JobCard.PACKING]), q)
                  .order_by('-packed_at'))
    parts = {'packing': running, 'waiting': waiting, 'packed': packed}
    if show not in parts:
        show = ''
    rows = parts[show] if show else running + waiting + packed
    return render(request, 'erp/production/packing_desk.html', {
        'page': _page(request, rows), 'show': show,
        'waiting': waiting, 'running': running, 'done': done, 'q': q, 'today': today,
        'coming': JobCard.objects.filter(stage__in=[JobCard.CUT, JobCard.BINDING]).count(),
        'can_edit': request.erp_permission != UserProfile.VIEW,
    })


@staff_required
def packing_action(request, pk):
    """POST action=start (Finished -> Packing) / skip (No packing -> Packed) / back (Packing -> Finished)
    / done (Packing -> Packed). Packed jobs go to the Delivery screen."""
    if request.method != 'POST':
        return redirect('erp:packing_desk')
    card = get_object_or_404(JobCard, pk=pk)
    action = request.POST.get('action', '')
    now = timezone.now()
    note = request.POST.get('pack_note', '').strip()[:200]
    if action == 'start' and card.stage == JobCard.FINISHED:
        card.stage, card.pack_note, card.no_packing = JobCard.PACKING, note, False
        card.pack_by, card.pack_started_at = request.user, now
        card.save(update_fields=['stage', 'pack_note', 'no_packing', 'pack_by', 'pack_started_at', 'updated_at'])
        messages.success(request, f'{card.card_no}: packing started.')
    elif action == 'skip' and card.stage == JobCard.FINISHED:
        card.stage, card.no_packing, card.pack_by, card.packed_at = JobCard.PACKED, True, request.user, now
        card.save(update_fields=['stage', 'no_packing', 'pack_by', 'packed_at', 'updated_at'])
        messages.success(request, f'{card.card_no}: no packing needed, sent to delivery.')
    elif action == 'back' and card.stage == JobCard.PACKING:
        card.stage = JobCard.FINISHED
        card.save(update_fields=['stage', 'updated_at'])
        messages.success(request, f'{card.card_no}: moved back to waiting for packing.')
    elif action == 'done' and card.stage == JobCard.PACKING:
        try:
            packets = _number(request.POST.get('packets'))
        except ValidationError as e:
            messages.error(request, f'{card.card_no}: {e.messages[0]}')
            return _back(request, 'erp:packing_desk')
        card.stage, card.packed_at, card.packets = JobCard.PACKED, now, packets or None
        if note:
            card.pack_note = note
        if not card.pack_by_id:
            card.pack_by = request.user
        card.save(update_fields=['stage', 'packed_at', 'packets', 'pack_note', 'pack_by', 'updated_at'])
        messages.success(request, f'{card.card_no}: packed, sent to delivery.')
    else:
        messages.error(request, f'{card.card_no} is {card.get_stage_display()} now; that step is not possible.')
    return _back(request, 'erp:packing_desk')


# --------------------------------------------------------------------------
# Delivery: Packed -> Delivered, with a printable Delivery Challan (D/C)
# --------------------------------------------------------------------------
def _sync_job_order(card):
    """The job order turns Delivered when all its job cards are delivered (and back to Ready if one is undone)."""
    job = card.job_order
    if not job or job.status in JobOrder.NOT_BILLED:
        return
    cards = JobCard.objects.filter(job_order=job)
    all_out = not cards.exclude(stage=JobCard.DELIVERED).exists()
    if all_out and job.status != JobOrder.DELIVERED:
        job.status = JobOrder.DELIVERED
    elif not all_out and job.status == JobOrder.DELIVERED:
        job.status = JobOrder.READY
    else:
        return
    job.save(update_fields=['status', 'updated_at'])


@staff_required
def delivery_desk(request):
    """One list: jobs to deliver first (nearest needed-by date on top), then delivered ones (newest first)."""
    today = BusinessSettings.load().today
    q = request.GET.get('q', '').strip()
    show = request.GET.get('show', '')
    base = JobCard.objects.select_related(*CARD_FIELDS)
    waiting = _due(_by_need(_search(base.filter(stage=JobCard.PACKED), q)), today)
    for c in waiting:
        c.qty_guess = c.bound_qty or c.good_qty or c.planned_qty
    delivered = list(_search(base.filter(stage=JobCard.DELIVERED).exclude(dc_no=''), q).order_by('-delivered_at', '-dc_number'))
    rows = (waiting if show != 'delivered' else []) + (delivered if show != 'pending' else [])
    done_today = base.filter(delivered_at__date=timezone.localdate())
    return render(request, 'erp/production/delivery_desk.html', {
        'page': _page(request, rows), 'waiting': waiting, 'done_count': done_today.count(),
        'q': q, 'show': show, 'today': today,
        'late': sum(1 for c in waiting if c.late),
        'coming': JobCard.objects.filter(stage__in=[JobCard.FINISHED, JobCard.PACKING]).count(),
        'modes': JobCard.DELIVERY_MODES,
        'can_edit': request.erp_permission != UserProfile.VIEW,
    })


@staff_required
def delivery_action(request, pk):
    """POST action=deliver (Packed -> Delivered, gives the D/C no.) / undo (Delivered -> Packed, keeps the D/C no.)."""
    if request.method != 'POST':
        return redirect('erp:delivery_desk')
    card = get_object_or_404(JobCard.objects.select_related('job_order'), pk=pk)
    action = request.POST.get('action', '')
    if action == 'deliver' and card.stage == JobCard.PACKED:
        try:
            qty = _number(request.POST.get('delivered_qty'))
        except ValidationError as e:
            messages.error(request, f'{card.card_no}: {e.messages[0]}')
            return _back(request, 'erp:delivery_desk')
        if not qty:
            messages.error(request, f'{card.card_no}: type the delivered qty.')
            return _back(request, 'erp:delivery_desk')
        mode = request.POST.get('delivery_mode', '')
        if not card.dc_number:
            card.give_dc_no()
        card.stage, card.delivered_qty, card.delivered_at, card.delivered_by = (
            JobCard.DELIVERED, qty, timezone.now(), request.user)
        card.delivery_mode = mode if mode in dict(JobCard.DELIVERY_MODES) else ''
        card.received_by = request.POST.get('received_by', '').strip()[:80]
        card.delivery_note = request.POST.get('delivery_note', '').strip()[:200]
        card.save(update_fields=['stage', 'dc_number', 'dc_no', 'delivered_qty', 'delivered_at', 'delivered_by',
                                 'delivery_mode', 'received_by', 'delivery_note', 'updated_at'])
        _sync_job_order(card)
        messages.success(request, f'{card.card_no}: delivered, D/C {card.dc_no}.')
        if request.POST.get('print'):
            return redirect('erp:delivery_challan', pk=card.pk)
    elif action == 'undo' and card.stage == JobCard.DELIVERED:
        card.stage, card.delivered_at = JobCard.PACKED, None
        card.save(update_fields=['stage', 'delivered_at', 'updated_at'])
        _sync_job_order(card)
        messages.success(request, f'{card.card_no}: delivery undone (D/C {card.dc_no} is kept for it).')
    else:
        messages.error(request, f'{card.card_no} is {card.get_stage_display()} now; that step is not possible.')
    return _back(request, 'erp:delivery_desk')


@staff_required
def delivery_challan(request, pk):
    card = get_object_or_404(JobCard.objects.select_related('customer__city', 'job_order', 'delivered_by'), pk=pk)
    if not card.dc_no:
        messages.error(request, f'{card.card_no} is not delivered yet, so it has no D/C.')
        return redirect('erp:delivery_desk')
    return render(request, 'erp/print/delivery_challan.html', {'card': card, 'biz': BusinessSettings.load()})
