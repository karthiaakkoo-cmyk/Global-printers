"""
Load or clear the sample data from the Printing Press Toolkit.

    python manage.py erp_sample --load          # 12 customers, 46 jobs, 53 payments + production + stock + leads + purchase samples
    python manage.py erp_sample --production    # only 6 machines, 5 operators, 52 job cards
    python manage.py erp_sample --stock         # only 19 stock items, 7 places, 70 stock movements
    python manage.py erp_sample --leads         # only 7 sources, 8 products, 3 team members, 44 leads
    python manage.py erp_sample --purchase      # only 7 suppliers, 10 items you buy, 48 purchase bills
    python manage.py erp_sample --clear --yes   # delete ALL data (purchases, leads, stock, job cards, payments, jobs, customers)

"Clear the samples to start": run --clear before typing your real data.
Business settings and default rates are never touched.
"""
import re
from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from erp.models.base import PAPER_TYPES
from erp.models import (BusinessSettings, City, CostComponent, Customer, JobCard, JobOrder, Machine, MachineType, Operator,
                        Lead, LeadProduct, LeadSource, Payment, Purchase, StockItem, StockMovement, make_item_code, StockPlace, Supplier, TeamMember)

from erp.sample_data.core import COMPONENTS, CUSTOMERS, JOBS, PAYMENTS
from erp.sample_data.leads import LEAD_PRODUCTS, LEAD_SOURCES, LEADS, LEADS_AS_ON, TEAM
from erp.sample_data.purchase import PURCHASE_AS_ON, PURCHASE_ITEMS, PURCHASES, SUPPLIERS
from erp.sample_data.production import JOB_CARDS, MACHINE_TYPE_OF, MACHINES, OPERATORS
from erp.sample_data.stock import IN, STOCK_AS_ON, STOCK_ITEMS, STOCK_MOVES, STOCK_PLACES


def _paper_name(text):
    """'art card' -> 'Art card' (the spelling in the paper list), else as typed."""
    names = {p.lower(): p for p in PAPER_TYPES}
    names.update({'duplex': 'Duplex board'})
    return names.get(text.strip().lower(), text.strip())


def _paper_gsm(text):
    """'300 gsm art card' -> paper 'art card', gsm 300 (job orders have their own GSM box)."""
    lead = re.match(r'^\s*(\d{2,4})\s*gsm\s+(?=[A-Za-z])(.*)$', text or '', re.I)
    if lead:
        return {'paper': _paper_name(lead.group(2)), 'gsm': int(lead.group(1))}
    found = re.search(r'(\d{2,4})\s*gsm', text or '', re.I)
    return {'paper': text, 'gsm': int(found.group(1)) if found else None}


def _city(name):
    """Sample city name -> the City list entry (added once)."""
    if not name:
        return None
    return City.objects.filter(name__iexact=name).first() or City.objects.create(name=name)


def d(month_day, year=2026):
    return date(year, *month_day)


class Command(BaseCommand):
    help = 'Load (--load) or clear (--clear --yes) the Printing Press Toolkit sample data.'

    def add_arguments(self, parser):
        parser.add_argument('--load', action='store_true',
                            help='Add the sample customers, jobs, payments and production job cards.')
        parser.add_argument('--production', action='store_true',
                            help='Add only the production samples (machines, operators, job cards).')
        parser.add_argument('--stock', action='store_true',
                            help='Add only the stock samples (items, places, stock movements).')
        parser.add_argument('--leads', action='store_true',
                            help='Add only the leads samples (sources, products, team, leads).')
        parser.add_argument('--purchase', action='store_true',
                            help='Add only the purchase samples (suppliers, items you buy, purchase bills).')
        parser.add_argument('--clear', action='store_true',
                            help='Delete ALL purchases, leads, stock, job cards, machines, operators, payments, jobs and customers.')
        parser.add_argument('--yes', action='store_true', help='Confirm --clear.')

    def handle(self, *args, **opts):
        if not (opts['load'] or opts['clear'] or opts['production'] or opts['stock'] or opts['leads']
                or opts['purchase']):
            raise CommandError('Use --load, --production, --stock, --leads, --purchase or --clear --yes')
        if opts['clear']:
            if not opts['yes']:
                raise CommandError('This deletes ALL data (purchases, leads, stock, job cards, payments, jobs, customers). '
                                   'Add --yes to confirm.')
            self.clear()
        if opts['load']:
            self.load()
        if opts['load'] or opts['production']:
            self.load_production()
        if opts['load'] or opts['stock']:
            self.load_stock()
        if opts['load'] or opts['leads']:
            self.load_leads()
        if opts['load'] or opts['purchase']:
            self.load_purchase()

    @transaction.atomic
    def clear(self):
        bills = Purchase.objects.all().delete()[0]
        Supplier.objects.all().delete()
        leads = Lead.objects.all().delete()[0]
        for model in (LeadSource, LeadProduct, TeamMember):
            model.objects.all().delete()
        moves = StockMovement.objects.all().delete()[0]
        StockItem.objects.all().delete()
        StockPlace.objects.all().delete()
        cards = JobCard.objects.all().delete()[0]
        Machine.objects.all().delete()
        Operator.objects.all().delete()
        payments = Payment.objects.all().delete()[0]
        jobs = JobOrder.objects.all().delete()[0]
        customers = Customer.objects.all().delete()[0]
        self.stdout.write(self.style.WARNING(
            f'Deleted {bills} purchase bills, suppliers, {leads} leads, {moves} stock movements, stock items, places, {cards} job cards, machines, operators, '
            f'{payments} payments, {jobs} jobs, '
            f'{customers} customers.'))

    @transaction.atomic
    def load_production(self):
        if JobCard.objects.exists():
            raise CommandError('There are job cards already. Run with --clear --yes first (this deletes ALL data).')
        machines = {}
        for i, name in enumerate(MACHINES):
            machine_type = MachineType.objects.filter(name=MACHINE_TYPE_OF.get(name, '')).first()
            machines[name], _ = Machine.objects.get_or_create(
                name=name, defaults={'order': i + 1, 'machine_type': machine_type})
        operators = {}
        for i, name in enumerate(OPERATORS):
            operators[name], _ = Operator.objects.get_or_create(name=name, defaults={'order': i + 1})

        prefix = BusinessSettings.load().jobcard_prefix
        for (number, made, cust, job, machine, operator, planned, good, waste, hours, needed,
             status) in JOB_CARDS:
            customer, _ = Customer.objects.get_or_create(name=cust)
            JobCard.objects.create(
                number=number, card_no=f'{prefix}{number:04d}', date=d(made), customer=customer, job=job,
                machine=machines[machine], operator=operators[operator], planned_qty=planned, good_qty=good,
                waste_qty=waste, hours=Decimal(hours), needed_by=d(needed), status=status,
            )
        self.stdout.write(self.style.SUCCESS(
            f'Loaded {len(MACHINES)} machines, {len(OPERATORS)} operators, {len(JOB_CARDS)} job cards.'))

    @transaction.atomic
    def load_leads(self):
        if Lead.objects.exists():
            raise CommandError('There are leads already. Run with --clear --yes first (this deletes ALL data).')
        lists = {}
        for model, names in ((LeadSource, LEAD_SOURCES), (LeadProduct, LEAD_PRODUCTS), (TeamMember, TEAM)):
            lists[model] = {}
            for i, name in enumerate(names):
                lists[model][name], _ = model.objects.get_or_create(name=name, defaults={'order': i + 1})
        for days, name, phone, city, source, wants, value, stage, handler, follow in LEADS:
            Lead.objects.create(
                date=LEADS_AS_ON - timedelta(days=days), name=name, phone=phone, city=_city(city),
                source=lists[LeadSource][source], wants=lists[LeadProduct][wants], expected_value=Decimal(value),
                stage=stage, handled_by=lists[TeamMember][handler],
                next_follow_up=None if follow is None else LEADS_AS_ON + timedelta(days=follow),
            )
        self.stdout.write(self.style.SUCCESS(
            f'Loaded {len(LEAD_SOURCES)} sources, {len(LEAD_PRODUCTS)} products, {len(TEAM)} team members, '
            f'{len(LEADS)} leads.'))

    @transaction.atomic
    def load_purchase(self):
        if Purchase.objects.exists():
            raise CommandError('There are purchase bills already. Run with --clear --yes first (this deletes ALL data).')
        suppliers = {}
        for i, (name, city, phone, days) in enumerate(SUPPLIERS):
            suppliers[name], _ = Supplier.objects.get_or_create(
                name=name, defaults={'order': i + 1, 'city': _city(city), 'phone': phone, 'credit_days': days})
        items = {}
        for i, name in enumerate(PURCHASE_ITEMS):
            items[name] = StockItem.objects.filter(description__iexact=name).first() or StockItem.objects.create(
                code=make_item_code(name, set(StockItem.objects.values_list('code', flat=True))), description=name,
                unit='kg', keep_stock=False, order=100 + i)
        for days, bill_no, supplier, item, qty, unit, rate, paid in PURCHASES:
            Purchase.objects.create(
                bill_no=bill_no, date=PURCHASE_AS_ON - timedelta(days=days), supplier=suppliers[supplier],
                item=items[item], qty=Decimal(qty), unit=unit, rate=Decimal(rate), gst_percent=Decimal('18'),
                paid=Decimal(paid),
            )
        self.stdout.write(self.style.SUCCESS(
            f'Loaded {len(SUPPLIERS)} suppliers, {len(PURCHASE_ITEMS)} items, {len(PURCHASES)} purchase bills.'))

    @transaction.atomic
    def load_stock(self):
        if StockMovement.objects.exists() or StockItem.objects.filter(keep_stock=True).exists():
            raise CommandError('There are stock items already. Run with --clear --yes first (this deletes ALL data).')
        items = {}
        for i, (code, desc, unit, opening, level, rate) in enumerate(STOCK_ITEMS):
            items[code] = StockItem.objects.create(code=code, description=desc, unit=unit, order=i + 1,
                                                   opening_stock=Decimal(opening), reorder_level=Decimal(level),
                                                   rate=Decimal(rate))
        places = {}
        for i, name in enumerate(STOCK_PLACES):
            places[name], _ = StockPlace.objects.get_or_create(name=name, defaults={'order': i + 1})
        for days, movement, code, qty, where in STOCK_MOVES:
            is_inward = movement == IN
            StockMovement.objects.create(
                date=STOCK_AS_ON - timedelta(days=days), movement=movement, item=items[code], qty=Decimal(qty),
                place=None if is_inward else places[where], party=where if is_inward else '',
            )
        self.stdout.write(self.style.SUCCESS(
            f'Loaded {len(STOCK_ITEMS)} stock items, {len(STOCK_PLACES)} places, {len(STOCK_MOVES)} stock movements.'))

    @transaction.atomic
    def load(self):
        if JobOrder.objects.exists() or Customer.objects.exists():
            raise CommandError('There is already data. Run with --clear --yes first (this deletes it).')

        prefix = BusinessSettings.load().job_prefix
        customers = {}
        for name, city, phone, gstin in CUSTOMERS:
            customers[name] = Customer.objects.create(name=name, city=_city(city), phone=phone, gstin=gstin)

        jobs = {}
        for number, made, cust, (job, size, paper), qty, rate, cost, delivery, status in JOBS:
            jobs[number] = JobOrder.objects.create(
                number=number, job_no=f'{prefix}{number:04d}', date=d(made), customer=customers[cust],
                job=job, size=size, **_paper_gsm(paper), quantity=qty, price=Decimal(rate) * qty, gst_percent=Decimal('18'),
                cost=Decimal(cost), delivery_date=d(delivery), status=status,
            )

        # The PDF shows whole rupees. A payment that clears a job was really the
        # exact remaining amount (e.g. 14,405.44), so use that to leave ₹0.00.
        received = {}
        for paid, number, amount, mode, note in PAYMENTS:
            job = jobs[number]
            amount = Decimal(amount)
            remaining = job.total - received.get(number, Decimal('0'))
            if abs(remaining - amount) < 1:
                amount = remaining.quantize(Decimal('0.01'))
            received[number] = received.get(number, Decimal('0')) + amount
            Payment.objects.create(date=d(paid), job=job, amount=amount, mode=mode, note=note)

        if not CostComponent.objects.exists():
            for i, (name, amount, per) in enumerate(COMPONENTS):
                CostComponent.objects.create(name=name, amount=Decimal(amount), charged_per=per, order=i + 1)

        self.stdout.write(self.style.SUCCESS(
            f'Loaded {len(CUSTOMERS)} customers, {len(JOBS)} jobs, {len(PAYMENTS)} payments.'))
