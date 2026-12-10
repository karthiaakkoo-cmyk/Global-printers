"""Dummy job cards to see the Cutting, Binding and Packing screens with every kind of row.

    python manage.py erp_dummy_desks            # add them (old dummy cards are replaced)
    python manage.py erp_dummy_desks --remove   # take them away again

Every dummy card has the remark DUMMY_NOTE, so it is easy to find and remove."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from erp.models import Customer, JobCard, Machine, Operator

DUMMY_NOTE = 'DUMMY: sample card for the Cutting / Binding / Packing screens'

# (job, colour, size, qty, needed in days, stage, binding work, binding note, numbering, set)
CARDS = [
    # Cutting screen
    ('Bill book 2 copy', '1 colour', '1/4 Demy', 5000, -1, 'printed', '', '', 'bind', '50 x 2'),
    ('Visiting cards', '4 colour', '3.5 x 2 inch', 2000, 0, 'printed', '', '', '', ''),
    ('Notice A5', '1 colour', 'A5', 10000, 2, 'cutting', '', '', '', ''),
    # Binding screen
    ('Receipt pad', '1 colour', '1/8 Demy', 3000, 1, 'cut', '', '', 'pad', '100 x 1'),
    ('Delivery challan book', '2 colour', 'A5', 2500, 3, 'cut', '', '', 'attai', '50 x 3'),
    ('Invoice book', '1 colour', 'A4', 4000, -2, 'binding', 'book', '50 x 2 set, numbering 5001-7000', 'bind', '50 x 2'),
    # Packing screen
    ('Wedding cards', '4 colour', '7 x 5', 500, 0, 'finished', 'folding', 'fold + envelope', '', ''),
    ('Letterhead', '2 colour', 'A4', 3000, 4, 'finished', 'none', '', '', ''),
    ('Carry bag print', '2 colour', '12 x 16', 1500, 1, 'packing', 'other', 'handle punching', '', ''),
    # Done rows (they show below on each screen)
    ('Brochure A4', '4 colour', 'A4', 6000, 3, 'packed', 'folding', 'tri-fold', '', ''),
    ('Calendar 2027', '4 colour', '12 x 18', 800, 5, 'packed', 'other', 'wiro binding', '', ''),
]


# Jobs that need more than one binding work (told in advance, on the job card)
WORKS = {
    'Bill book 2 copy': ['numbering', 'perforation', 'book'],
    'Receipt pad': ['numbering', 'pad'],
    'Invoice book': ['numbering', 'perforation', 'stitching', 'book'],
    'Calendar 2027': ['lamination', 'other'],
    'Brochure A4': ['folding'],
}


class Command(BaseCommand):
    help = 'Add (or --remove) dummy job cards for the Cutting, Binding and Packing screens.'

    def add_arguments(self, parser):
        parser.add_argument('--remove', action='store_true', help='Remove the dummy cards.')

    @transaction.atomic
    def handle(self, *args, **opts):
        gone, _ = JobCard.objects.filter(notes=DUMMY_NOTE).delete()
        if opts['remove']:
            self.stdout.write(self.style.SUCCESS(f'Removed {gone} dummy job cards.'))
            return
        customers, machines = list(Customer.objects.all()[:8]), list(Machine.objects.all())
        operators = list(Operator.objects.all())
        if not (customers and machines and operators):
            raise CommandError('Add customers, machines and operators first.')
        user = User.objects.filter(is_superuser=True).first() or User.objects.first()
        now, today = timezone.now(), timezone.localdate()
        order = ['printed', 'cutting', 'cut', 'binding', 'finished', 'packing', 'packed']
        for i, (job, colour, size, qty, days, stage, work, note, numbering, set_) in enumerate(CARDS):
            step = order.index(stage)
            good = qty + 40 * (i % 3)
            card = JobCard(
                customer=customers[i % len(customers)], machine=machines[i % len(machines)],
                operator=operators[i % len(operators)], job=job, colour=colour, size=size, planned_qty=qty,
                good_qty=good, waste_qty=20 + 5 * i, hours=Decimal('1.50'), needed_by=today + timedelta(days=days),
                status=JobCard.DONE, notes=DUMMY_NOTE, numbering=numbering, binding_set=set_,
                paper_details='Maplitho 70 gsm' if i % 2 else 'Art paper 130 gsm',
                stage=stage, design_status=JobCard.D_APPROVED, designer=user, design_by=user,
                design_done_at=now - timedelta(hours=30 - i), print_by=user,
                print_started_at=now - timedelta(hours=26 - i), printed_at=now - timedelta(hours=24 - i),
                print_secs=5400,
            )
            t = now - timedelta(hours=8 - i * 0.5)          # each later step a little after the one before
            if step >= 1:   # cutting started
                card.cut_by, card.cut_started_at = user, t - timedelta(hours=2)
                card.cut_note = '1/4 cut, trim 3 sides' if i % 2 else 'straight cut'
            if step >= 2:   # cut done
                card.cut_at, card.cut_qty = t - timedelta(hours=1), good
            if step >= 3:   # binding started
                card.binding_work, card.binding_note = work or 'book', note
                if card.binding_work != JobCard.NO_BINDING:
                    card.binding_works = WORKS.get(job, [card.binding_work])
                card.bind_by, card.bind_started_at = user, t - timedelta(minutes=50)
            name = user.get_full_name() or user.username
            if step == 3 and card.binding_works:   # in binding for 2 days: done, done, running, pending
                day1, day2 = now - timedelta(days=1, hours=3), now - timedelta(hours=2)
                plan = [{'status': 'done', 'secs': 3 * 3600 + 600, 'started': day1.isoformat(),
                         'at': (day1 + timedelta(hours=4)).isoformat(), 'by': name},
                        {'status': 'done', 'secs': 2 * 3600, 'started': (day1 + timedelta(hours=5)).isoformat(),
                         'at': day2.isoformat(), 'by': name},
                        {'status': 'running', 'secs': 1800, 'started': day2.isoformat(),
                         'since': (now - timedelta(minutes=45)).isoformat(), 'by': name}]
                card.binding_done = dict(zip(card.binding_works, plan))
                card.bind_started_at = day1
            if step >= 4:   # binding done
                card.binding_done = {w: {'status': 'done', 'secs': 5400 + 600 * n, 'by': name, 'at': t.isoformat(),
                                         'started': (t - timedelta(hours=3)).isoformat()}
                                     for n, w in enumerate(card.binding_works)}
                card.bound_at = t - timedelta(minutes=30)
                card.bound_qty = good // 50 if card.binding_work in ('book', 'pad') else good
            if step >= 5:   # packing started
                card.pack_by, card.pack_started_at = user, t - timedelta(minutes=20)
                card.pack_note = 'brown cover, labels' if i % 2 else 'carton box'
            if step >= 6:   # packed
                card.packed_at, card.packets = t - timedelta(minutes=5), 4 + i
            if step < 3 and job in WORKS:   # planned on the job card before binding starts
                card.binding_works = WORKS[job]
            card.save()
        self.stdout.write(self.style.SUCCESS(
            f'Added {len(CARDS)} dummy job cards (remark "DUMMY"). Remove with: python manage.py erp_dummy_desks --remove'))
