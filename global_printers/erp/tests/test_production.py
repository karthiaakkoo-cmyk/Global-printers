"""Job Card & Delivery Kit (production)."""
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from ..calc import production
from ..models import BusinessSettings, Customer, JobCard, JobOrder, Machine, Operator, UserProfile
from ..utils import format_inr
from .helpers import AS_ON


# --------------------------------------------------------------------------
# Job Card & Delivery Kit (production)
# --------------------------------------------------------------------------


class ProductionTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        s = BusinessSettings.load()
        s.as_on_date = AS_ON
        s.save()
        self.cards = production.all_cards()

    def test_counts(self):
        self.assertEqual(Machine.objects.count(), 6)
        self.assertEqual(Operator.objects.count(), 5)
        self.assertEqual(JobCard.objects.count(), 52)
        self.assertEqual(Customer.objects.count(), 12)  # job cards reuse the same customers

    def test_job_card_columns(self):
        c = JobCard.objects.get(card_no='JC-0201')
        self.assertEqual(format_inr(c.waste_pct, 1), '6.0')
        self.assertEqual(format_inr(c.output_per_hour), '2,973')
        c = JobCard.objects.get(card_no='JC-0249')
        self.assertEqual(format_inr(c.waste_pct, 1), '2.4')
        self.assertEqual(format_inr(c.output_per_hour), '4,347')
        c = JobCard.objects.get(card_no='JC-0235')  # on hold, nothing made yet
        self.assertEqual(c.waste_pct, 0)
        self.assertEqual(c.output_per_hour, 0)

    def test_kpis(self):
        s = production.summary()
        self.assertEqual(s['cards_this_month'], 3)
        self.assertEqual(s['good_this_month'], 0)
        self.assertEqual(s['waste_pct_this_month'], 0)
        self.assertEqual(s['hours_this_month'], 0)
        self.assertEqual(s['running_now'], 3)

    def test_machine_board(self):
        b = production.machine_board(self.cards, AS_ON)
        rows = {r['machine'].name: r for r in b['rows']}
        o4 = rows['Offset 4 colour']
        self.assertEqual((o4['cards'], o4['good'], o4['waste']), (13, 129554, 5453))
        self.assertEqual(format_inr(o4['waste_pct'], 1), '4.0')
        self.assertEqual(format_inr(o4['hours'], 1), '57.3')
        self.assertEqual(format_inr(o4['output_per_hour']), '2,261')
        self.assertEqual(o4['monthly'], [32122, 4993, 5879, 498, 86062, 0])
        lam = rows['Lamination machine']
        self.assertEqual((lam['cards'], lam['good'], lam['waste'], format_inr(lam['output_per_hour'])),
                         (5, 7081, 277, '219'))
        t = b['totals']
        self.assertEqual((t['cards'], t['good'], t['waste'], format_inr(t['hours'], 1)), (52, 244263, 10633, '181.9'))
        self.assertEqual(t['monthly'], [41958, 29540, 15099, 48510, 109156, 0])

    def test_dashboard_tables(self):
        rows, totals, _ = production.last_six_months(self.cards, AS_ON)
        self.assertEqual([(r['good'], r['waste'], format_inr(r['hours'], 1)) for r in rows], [
            (41958, 2335, '34.8'), (29540, 1392, '13.4'), (15099, 648, '45.2'),
            (48510, 1736, '40.5'), (109156, 4522, '48.0'), (0, 0, '0.0')])
        ops, op_totals = production.by_operator(self.cards)
        self.assertEqual([(r['operator'].name, r['good'], r['waste']) for r in ops], [
            ('Mahesh', 39268, 1467), ('Irfan', 10588, 455), ('Santosh', 74952, 4104),
            ('Gopal', 67418, 1688), ('Ajay', 52037, 2919)])
        fy_start, fy_rows, fy_totals, _ = production.financial_year(self.cards, AS_ON, 4)
        self.assertEqual(fy_start, date(2026, 4, 1))
        self.assertEqual(len(fy_rows), 12)
        self.assertEqual((fy_totals['good'], fy_totals['waste']), (244263, 10633))


class ProductionScreenTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('owner', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45123', permission=UserProfile.FULL,
                                   see_phones=True)   # numbers in full for these screens
        self.client.force_login(self.user)
        self.card = JobCard.objects.get(card_no='JC-0249')

    def test_screens(self):
        for url in [reverse('erp:production_dashboard'), reverse('erp:jobcard_list'),
                    reverse('erp:jobcard_list') + '?status=running&machine=1&q=hospital',
                    reverse('erp:jobcard_create'), reverse('erp:jobcard_create') + '?job=1',
                    reverse('erp:jobcard_edit', args=[self.card.pk]), reverse('erp:jobcard_delete', args=[self.card.pk]),
                    reverse('erp:machine_board'), reverse('erp:master_list', args=['machines'])]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_job_card_page(self):
        url = reverse('erp:jobcard_detail', args=[self.card.pk])
        self.assertContains(self.client.get(reverse('erp:jobcard_list')), f'href="{url}"')   # card no opens it
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        c = self.card
        expected = min(round(c.good_qty / c.planned_qty * 100), 100) if c.planned_qty else 0
        self.assertEqual(page.context['done_pct'], expected)
        self.assertEqual([t['label'] for t in page.context['ticks']][:2], ['Paper size', 'Side'])
        for text in (c.card_no, c.job, 'Production', 'Money', 'Paper and plates', 'jc-steps',
                     reverse('erp:jobcard_edit', args=[c.pk]), reverse('erp:jobcard_print', args=[c.pk])):
            self.assertContains(page, text)

    def test_print(self):
        html = self.client.get(reverse('erp:jobcard_print', args=[self.card.pk])).content.decode()
        for text in ['JOB ORDER FORM', 'JC-0249', 'City Care Hospital', 'Screen printing table', 'Ajay', '4,600',
                     '3,043', '2.4%', '4,347']:
            self.assertIn(text, html)

    def test_paper_form_boxes(self):
        machine, operator = Machine.objects.first(), Operator.objects.first()
        data = {'date': '2026-11-30', 'customer': self.card.customer_id, 'job': 'Seed notice',
                'machine': machine.pk, 'operator': operator.pk, 'planned_qty': 1000, 'good_qty': 0,
                'waste_qty': 0, 'hours': '0', 'status': 'planned', 'contact_no': '98420 00000',
                'gsm': '21 kg', 'plates': '4', 'paper_size': 'dummy', 'sides': 'double', 'matter': 'variety',
                'job_type': 'new', 'plate_type': 'new', 'paper_details': 'Royal blue, 30 pad', 'sheets': '6 pkt',
                'copy_1': 'White', 'copy_2': 'Pink', 'binding_set': '50 x 2', 'numbering': 'pad',
                'total_amount': '2500', 'advance': '1000'}
        response = self.client.post(reverse('erp:jobcard_create'), data)
        self.assertRedirects(response, reverse('erp:jobcard_list'))
        card = JobCard.objects.get(job='Seed notice')
        self.assertEqual((card.paper_size, card.sides, card.plates, card.numbering), ('dummy', 'double', 4, 'pad'))
        self.assertEqual(card.balance, 1500)
        self.assertEqual(card.order_type, JobCard.B2C)   # nothing picked = B to C
        card.order_type = JobCard.B2B
        card.save()
        self.assertIn('OWN JOB ORDER FORM', self.client.get(reverse('erp:jobcard_print', args=[card.pk])).content.decode())
        listed = self.client.get(reverse('erp:jobcard_list') + '?type=b2b').context['page']
        self.assertEqual([c.pk for c in listed], [card.pk])
        html = self.client.get(reverse('erp:jobcard_print', args=[card.pk])).content.decode()
        for text in ['Seed notice', '98420 00000', '21 kg', '6 pkt', 'Pink', '50 x 2', '₹1,500.00',
                     'tick on"><i></i>Dummy', 'tick on"><i></i>Double Side', 'tick on"><i></i>Pad']:
            self.assertIn(text, html)
        # Nothing ticked is fine; advance above the total is not
        data.update({'paper_size': '', 'sides': '', 'advance': '3000', 'job': 'Second'})
        response = self.client.post(reverse('erp:jobcard_create'), data)
        self.assertEqual(response.status_code, 200)
        self.assertIn('advance', response.context['form'].errors)

    def test_prefill_from_job_order(self):
        job = JobOrder.objects.get(job_no='PR-0146')
        initial = self.client.get(reverse('erp:jobcard_create') + f'?job={job.pk}').context['form'].initial
        self.assertEqual(initial['total_amount'], job.total.quantize(Decimal('0.01')))
        self.assertEqual(initial['contact_no'], job.customer.phone)

    def test_picking_job_order_fills_card(self):
        job = JobOrder.objects.get(job_no='PR-0146')
        page = self.client.get(reverse('erp:jobcard_create'))
        details = page.context['form'].fields['job_order'].widget.details[str(job.pk)]
        self.assertEqual((details['customer'], details['job'], details['planned_qty'], details['contact_no']),
                         (job.customer_id, job.job, job.quantity, job.customer.phone))
        self.assertEqual((details['size'], details['paper_details'], details['total_amount']),
                         (job.size, job.paper, f'{job.total:.2f}'))
        self.assertContains(page, 'data-fill-select')
        self.assertContains(page, 'data-fill="{&quot;customer&quot;')

    def test_create_from_job_order_and_change_status(self):
        job = JobOrder.objects.get(job_no='PR-0146')
        form = self.client.get(reverse('erp:jobcard_create') + f'?job={job.pk}').context['form']
        self.assertEqual(form.initial['planned_qty'], 4000)
        machine, operator = Machine.objects.first(), Operator.objects.first()
        response = self.client.post(reverse('erp:jobcard_create'), {
            'date': '2026-12-01', 'customer': job.customer_id, 'job_order': job.pk, 'job': job.job,
            'machine': machine.pk, 'operator': operator.pk, 'planned_qty': 4000, 'good_qty': 0,
            'waste_qty': 0, 'hours': '0', 'status': 'planned',
        })
        self.assertRedirects(response, reverse('erp:jobcard_list'))
        card = JobCard.objects.get(card_no='JC-0253')  # next number after the samples
        self.assertEqual(card.job_order, job)

        data = self.client.post(reverse('erp:jobcard_status', args=[card.pk]), {'status': 'running'},
                                HTTP_ACCEPT='application/json').json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['kpis']['running_now'], '4')

    def test_done_needs_good_qty(self):
        """Status is not on the card form; it is changed on the Job Cards list, and Done needs a good qty."""
        form_data = {'date': '2026-12-01', 'customer': self.card.customer_id, 'job': 'Test',
                     'machine': self.card.machine_id, 'operator': self.card.operator_id, 'planned_qty': 100,
                     'good_qty': 0, 'waste_qty': 0, 'hours': '1', 'status': 'done'}
        self.assertNotIn('status', self.client.get(reverse('erp:jobcard_create')).context['form'].fields)
        self.client.post(reverse('erp:jobcard_create'), form_data)
        card = JobCard.objects.get(job='Test')
        self.assertEqual(card.status, JobCard.PLANNED)  # a posted status is ignored
        url = reverse('erp:jobcard_status', args=[card.pk])
        r = self.client.post(url, {'status': 'done'}, HTTP_ACCEPT='application/json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('good quantity', r.json()['error'])
        card.good_qty = 95
        card.save()
        self.assertTrue(self.client.post(url, {'status': 'done'}, HTTP_ACCEPT='application/json').json()['ok'])
        # a Done card cannot be edited back to good qty 0
        form_data['good_qty'] = 0
        r = self.client.post(reverse('erp:jobcard_edit', args=[card.pk]), form_data)
        self.assertIn('good_qty', r.context['form'].errors)

    def test_machine_with_cards_is_protected(self):
        machine = self.card.machine
        with self.assertRaises(Exception):
            machine.delete()

