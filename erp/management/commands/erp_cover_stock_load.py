"""Load the "Cover Stock Details" sheet (Sep 2026) into the cover stock register, once.

    python manage.py erp_cover_stock_load          # skipped when the register already has lines
    python manage.py erp_cover_stock_load --force  # load again on top
"""
from datetime import date

from django.core.management.base import BaseCommand

from erp.models import CoverPaper, CoverSize, CoverStock

W70, B70, K70, W32, MAN = 'White 70 gsm', 'Buff 70 gsm', 'Kraft 70 gsm', 'White 32 kg', 'Manila cover'
VW, VP, VY, VB = 'Vibuthi cover White', 'Vibuthi cover Pink', 'Vibuthi cover Yellow', 'Vibuthi cover Blue'

# size: [(day of Sep 2026, {paper: qty}), ...] as on the sheet
SHEET = {
    '6.75 x 4.25': [(2, {W70: 46500, K70: 14500}), (2, {W70: -46500, K70: -14500}),
                    (10, {MAN: 13500}), (10, {MAN: -13500})],
    '9 x 4': [(1, {W70: 2000, K70: 5500}), (2, {W70: -2000, K70: -5500}), (9, {K70: 2250, MAN: 11000}),
              (25, {W70: 9950, K70: 9400})],
    '9.5 x 6.5': [(1, {W70: 5200, B70: 5500}), (1, {W70: -200, B70: 2000}), (2, {W70: -5000, B70: -7500})],
    '9 x 7': [(10, {B70: 3000})],
    '10.5 x 4.5': [(2, {W70: 15000, B70: 15500, K70: 43000}), (2, {W70: -15000, B70: -15500, K70: -43000}),
                   (1, {K70: 13000}), (2, {K70: -13000}),
                   (10, {W70: 70000, W32: 3000, MAN: 10000}), (10, {W70: -70000, W32: -3000, MAN: -10000})],
    '11 x 5': [(2, {W70: 2000, K70: 6500}), (2, {W70: -2000, K70: -6500}), (1, {K70: 7000}), (2, {K70: -7000})],
    '12 x 5': [(1, {K70: 5500}), (2, {K70: -5500})],
    '12 x 10': [(2, {K70: 2750}), (2, {K70: -2750}), (1, {K70: 2000}), (2, {K70: -2000})],
    '14 x 10': [(2, {K70: 2000}), (2, {K70: -2000})],
    '15 x 11': [(12, {K70: 1000})],
    '16 x 12': [(12, {K70: 1000})],
    '15.5 x 12.5': [(2, {K70: 1250}), (2, {K70: -1250})],
    '3.5 x 2.75': [(1, {VP: 5000, VY: 5000, VB: 5000}), (2, {VP: -5000, VY: -5000, VB: -5000}),
                   (17, {VW: 150000, VY: 100000})],
}


class Command(BaseCommand):
    help = 'Load the Cover Stock Details sheet (Sep 2026) into the cover stock register.'

    def add_arguments(self, parser):
        parser.add_argument('--force', action='store_true', help='Load even when the register has lines')

    def handle(self, *args, force=False, **options):
        if CoverStock.objects.exists() and not force:
            self.stdout.write('Cover stock already has lines; nothing loaded (use --force to load again).')
            return
        sizes = {s.name: s for s in CoverSize.objects.all()}
        papers = {p.name: p for p in CoverPaper.objects.all()}
        n = 0
        for size, rows in SHEET.items():
            for day, cells in rows:
                for paper, qty in cells.items():
                    CoverStock.objects.create(date=date(2026, 9, day), size=sizes[size], paper=papers[paper],
                                              qty=qty, note='From the Cover Stock Details sheet')
                    n += 1
        self.stdout.write(self.style.SUCCESS(f'{n} cover stock lines loaded.'))
