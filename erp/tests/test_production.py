"""Job Card & Delivery Kit (production)."""
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from ..calc import production
from ..models import BusinessSettings, Customer, JobCard, JobOrder, Machine, Operator, Product, UserProfile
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
        for name in ('Seed notice', 'Second'):     # Job name is picked from Items
            Product.objects.create(name=name)
        data = {'date': '2026-11-30', 'customer': self.card.customer_id, 'job': 'Seed notice',
                'machine': machine.pk, 'operator': operator.pk, 'planned_qty': 1000, 'good_qty': 0,
                'waste_qty': 0, 'hours': '0', 'status': 'planned', 'contact_no': '98420 00000',
                'gsm_0': '21', 'gsm_1': 'kg', 'plates': '4', 'paper_size': 'dummy', 'sides': 'double', 'matter': 'variety',
                'job_type': 'new', 'plate_type': 'new', 'paper_details': 'Royal blue, 30 pad',
                'copy_1': 'White', 'copy_2': 'Pink', 'binding_set': '50 x 2', 'numbering': 'pad',
                'total_amount': '2500', 'advance': '1000'}
        response = self.client.post(reverse('erp:jobcard_create'), data)
        self.assertRedirects(response, reverse('erp:jobcard_list'))
        card = JobCard.objects.get(job='Seed notice')
        self.assertEqual((card.paper_size, card.sides, card.plates, card.numbering), ('dummy', 'double', None, 'pad'))   # plates not on the form
        # 1st-4th copy and Set (paper form boxes) are saved; matter / new-reprint are not on the form
        self.assertEqual((card.copy_1, card.copy_2, card.binding_set, card.matter), ('White', 'Pink', '50 x 2', ''))
        self.assertEqual(card.balance, 1500)
        self.assertEqual(card.order_type, JobCard.B2C)   # nothing picked = B to C
        card.order_type = JobCard.B2B
        card.save()
        self.assertIn('OWN JOB ORDER FORM', self.client.get(reverse('erp:jobcard_print', args=[card.pk])).content.decode())
        listed = self.client.get(reverse('erp:jobcard_list') + '?type=b2b').context['page']
        self.assertEqual([c.pk for c in listed], [card.pk])
        html = self.client.get(reverse('erp:jobcard_print', args=[card.pk])).content.decode()
        for text in ['Seed notice', '98420 00000', '21 kg', '₹1,500.00',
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
        # Quotation is not a dropdown on the form any more, only a hidden link
        self.assertNotContains(page, 'data-fill-select')
        self.assertContains(page, 'type="hidden" name="job_order"')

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
        Product.objects.create(name='Test')            # Job name is picked from Items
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



    def test_plates_and_machine_fit(self):
        """No. of plates = colours x sides (until changed); Printing desk lists the machines that suit the job first."""
        Product.objects.create(name='AB job')
        data = {'date': '2026-11-30', 'customer': self.card.customer_id, 'job': 'AB job', 'planned_qty': 1000,
                'sides': 'double', 'print_colour': 'double', 'plate_type': 'new', 'plate_kind': 'polymaster',
                'total_amount': '0', 'advance': '0'}
        self.assertRedirects(self.client.post(reverse('erp:jobcard_create'), data), reverse('erp:jobcard_list'))
        card = JobCard.objects.get(job='AB job')
        self.assertEqual((card.print_colour, card.plate_kind, card.plates), ('double', 'polymaster', 4))
        data.update({'sides': 'single', 'good_qty': 0, 'waste_qty': 0, 'hours': '0'})   # still the auto count: follows
        r = self.client.post(reverse('erp:jobcard_edit', args=[card.pk]), data)
        self.assertEqual(r.status_code, 302, getattr(r.context and r.context.get('form'), 'errors', ''))
        card.refresh_from_db()
        self.assertEqual(card.plates, 2)
        card.plates = 3                                # the designer's count stays
        card.save()
        data['print_colour'] = 'single'
        self.client.post(reverse('erp:jobcard_edit', args=[card.pk]), data)
        card.refresh_from_db()
        self.assertEqual((card.print_colour, card.plates), ('single', 3))
        # Machines: AB Dick (2 colour, Plate and Polymaster) suits; a 1 colour plate-only machine does not
        ab = Machine.objects.create(name='AB Dick test', colours=2, plate_kinds='both')
        one = Machine.objects.create(name='Plate only test', colours=1, plate_kinds='plate')
        self.assertEqual(ab.misfit('double', 'polymaster'), '')
        self.assertEqual(one.misfit('double', ''), '1 colour only')
        self.assertEqual(one.misfit('single', 'polymaster'), 'Plate only')
        card.print_colour, card.stage, card.machine = 'double', JobCard.READY, None
        card.plate_kind = 'polymaster'
        card.save()
        page = self.client.get(reverse('erp:printing_desk') + '?show=ready')
        row = next(c for c in page.context['page'] if c.pk == card.pk)
        fits = [m.name for m, why in row.machine_opts if not why]
        self.assertIn('AB Dick test', fits)
        self.assertNotIn('Plate only test', fits)
        self.assertContains(page, 'Plate only test ✕ 1 colour only')
        self.client.post(reverse('erp:printing_action', args=[card.pk]), {'action': 'start', 'machine': ab.pk})
        card.refresh_from_db()
        self.assertEqual((card.stage, card.machine_id), (JobCard.PRINTING, ab.pk))


    def test_job_type_hides_desk_boxes(self):
        """A job type that skips a desk: its boxes are hidden on the job card and not saved."""
        from ..models import JobType
        Product.objects.create(name='Cut only job')
        kind = JobType.objects.create(name='No print test', printing=False, cutting=False, binding=False)
        page = self.client.get(reverse('erp:jobcard_create'))
        self.assertEqual(page.context['form'].job_kind_map()[str(kind.pk)], ['printing', 'cutting', 'binding'])
        self.assertContains(page, 'id="jcKindDesks"')
        data = {'date': '2026-11-30', 'customer': self.card.customer_id, 'job': 'Cut only job', 'planned_qty': 500,
                'job_kind': kind.pk, 'print_colour': 'double', 'plate_type': 'new', 'plate_kind': 'plate',
                'cut_before': 'on', 'numbering': 'pad', 'binding_note': '50 x 2', 'total_amount': '0', 'advance': '0'}
        self.assertRedirects(self.client.post(reverse('erp:jobcard_create'), data), reverse('erp:jobcard_list'))
        card = JobCard.objects.get(job='Cut only job')
        self.assertEqual((card.print_colour, card.plate_type, card.plate_kind, card.plates), ('', '', '', None))
        self.assertEqual((card.cut_before, card.numbering, card.binding_note), (False, '', ''))


    def test_product_type_job_types(self):
        """Master > Product types > Job types: the job card lists only those (none = all) and refuses another."""
        from ..models import JobType, ProductType
        ptype = ProductType.objects.create(name='Cover test')
        mine, other = JobType.objects.create(name='Envelope test'), JobType.objects.create(name='Bill test')
        r = self.client.post(reverse('erp:master_create', args=['product-types']),
                             {'name': 'Pad test', 'is_active': 'True', 'job_types': [other.pk]})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(list(ProductType.objects.get(name='Pad test').job_types.all()), [other])
        ptype.job_types.add(mine)
        form = self.client.get(reverse('erp:jobcard_create')).context['form']
        self.assertEqual(form.kind_types_map()[str(ptype.pk)], [str(mine.pk)])
        Product.objects.create(name='Env job')
        data = {'date': '2026-11-30', 'customer': self.card.customer_id, 'job': 'Env job', 'planned_qty': 100,
                'product_type': ptype.pk, 'job_kind': other.pk, 'total_amount': '0', 'advance': '0'}
        r = self.client.post(reverse('erp:jobcard_create'), data)
        self.assertIn('job_kind', r.context['form'].errors)
        data['job_kind'] = mine.pk
        self.assertRedirects(self.client.post(reverse('erp:jobcard_create'), data), reverse('erp:jobcard_list'))


class JobCardAttachmentTests(TestCase):
    """Paper details on the job card take one attachment (photo / PDF of the paper or matter)."""
    def setUp(self):
        import tempfile
        from django.test import override_settings
        call_command('erp_sample', '--load', verbosity=0)
        self.media = override_settings(MEDIA_ROOT=tempfile.mkdtemp())
        self.media.enable()
        self.addCleanup(self.media.disable)
        self.user = User.objects.create_user('owner', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45123', permission=UserProfile.FULL)
        self.client.force_login(self.user)
        self.card = JobCard.objects.get(card_no='JC-0249')

    def _data(self, name):
        Product.objects.create(name=name)
        return {'date': '2026-11-30', 'customer': self.card.customer_id, 'job': name, 'planned_qty': 500,
                'status': 'planned', 'total_amount': '100', 'advance': '0'}

    def test_attachment_saved_and_shown(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        page = self.client.get(reverse('erp:jobcard_create')).content.decode()
        self.assertIn('multipart/form-data', page)
        self.assertIn('name="attachment"', page)
        data = self._data('Attach notice')
        data['attachment'] = SimpleUploadedFile('paper.pdf', b'%PDF-1.4 test', content_type='application/pdf')
        response = self.client.post(reverse('erp:jobcard_create'), data)
        self.assertRedirects(response, reverse('erp:jobcard_list'))
        card = JobCard.objects.get(job='Attach notice')
        self.assertTrue(card.attachment.name.startswith('jobcards/paper'))
        self.assertIn('paper', self.client.get(reverse('erp:jobcard_edit', args=[card.pk])).content.decode())

    def test_wrong_file_type_refused(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        data = self._data('Bad attach')
        data['attachment'] = SimpleUploadedFile('run.exe', b'MZ', content_type='application/octet-stream')
        response = self.client.post(reverse('erp:jobcard_create'), data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(JobCard.objects.filter(job='Bad attach').exists())


class ProcessingTypeTests(TestCase):
    """Job card header: Processing type = With material / Without material."""
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('owner', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45123', permission=UserProfile.FULL)
        self.client.force_login(self.user)
        self.customer = JobCard.objects.first().customer

    def _post(self, name, **extra):
        Product.objects.create(name=name)
        data = {'date': '2026-11-30', 'customer': self.customer.pk, 'job': name, 'planned_qty': 500,
                'total_amount': '100', 'advance': '0', **extra}
        return self.client.post(reverse('erp:jobcard_create'), data)

    def test_field_on_form_and_saved(self):
        page = self.client.get(reverse('erp:jobcard_create')).content.decode()
        for text in ('Processing type', 'With material', 'Without material'):
            self.assertIn(text, page)
        self.assertRedirects(self._post('PT one', processing_type='without'), reverse('erp:jobcard_list'))
        card = JobCard.objects.get(job='PT one')
        self.assertEqual(card.processing_type, JobCard.WITHOUT_MATERIAL)
        self.assertIn('Without material', self.client.get(reverse('erp:jobcard_detail', args=[card.pk])).content.decode())

    def test_blank_means_with_material(self):
        self._post('PT two')
        self.assertEqual(JobCard.objects.get(job='PT two').processing_type, JobCard.WITH_MATERIAL)


class PlateFieldTests(TestCase):
    """Plate (New / Existing) is picked on the job card; the No. of plates is given by the designer."""
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('owner', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45123', permission=UserProfile.FULL)
        self.client.force_login(self.user)

    def test_plate_picked_on_designer_page(self):
        page = self.client.get(reverse('erp:jobcard_create')).content.decode()
        self.assertIn('name="plate_type"', page)                    # New / Existing plate on the job card
        self.assertIn('Existing plate / master', page)
        Product.objects.create(name='Plate job')
        customer = JobCard.objects.first().customer
        self.client.post(reverse('erp:jobcard_create'), {
            'date': '2026-11-30', 'customer': customer.pk, 'job': 'Plate job', 'planned_qty': 100,
            'total_amount': '10', 'advance': '0', 'plate_type': 'old'})
        card = JobCard.objects.get(job='Plate job')
        self.assertEqual(card.plate_type, 'old')                      # saved from the job card
        JobCard.objects.filter(pk=card.pk).update(stage=JobCard.DESIGNING)   # now on the Designer page
        desk = self.client.get(reverse('erp:designer_desk') + '?q=Plate+job').content.decode()
        self.assertIn(f'name="plates" form="ds-{card.pk}"', desk)
        self.assertNotIn('name="plate_type"', desk)
        url = reverse('erp:designer_action', args=[card.pk])
        self.client.post(url, {'action': 'save', 'plates': '4', 'design_status': card.design_status})
        card.refresh_from_db()
        self.assertEqual(card.plates, 4)
        self.client.post(url, {'action': 'save', 'plates': 'abc', 'design_status': card.design_status})
        card.refresh_from_db()
        self.assertEqual(card.plates, 4)                              # not a number: kept
        self.client.post(url, {'action': 'save', 'plates': '', 'design_status': card.design_status})
        card.refresh_from_db()
        self.assertIsNone(card.plates)
        self.assertIn('Existing plate', self.client.get(reverse('erp:jobcard_print', args=[card.pk])).content.decode())


class ReprintTests(TestCase):
    """Job card form: picking a customer lists their earlier cards; Reprint fills the form from one."""
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('owner', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45123', permission=UserProfile.FULL)
        self.client.force_login(self.user)
        self.card = JobCard.objects.get(card_no='JC-0249')

    def test_form_has_history_box(self):
        html = self.client.get(reverse('erp:jobcard_create')).content.decode()
        self.assertIn('id="jcPrev"', html)
        self.assertIn('Previous job card', html)
        self.assertNotIn('id="jcHistory"', html)
        self.assertNotIn('name="contact_no"', html)                 # Contact no. comes from the customer
        self.assertNotIn('id="jcPrev"', self.client.get(reverse('erp:jobcard_edit', args=[self.card.pk])).content.decode())

    def test_customer_jobs_with_reprint_fill(self):
        data = self.client.get(reverse('erp:jobcard_customer_jobs', args=[self.card.customer_id])).json()
        self.assertEqual(data['customer'], self.card.customer.name)
        nos = [c['card_no'] for c in data['cards']]
        self.assertIn(self.card.card_no, nos)
        self.assertEqual(nos, sorted(nos, reverse=True))          # newest first
        row = next(c for c in data['cards'] if c['card_no'] == self.card.card_no)
        fill = row['fill']
        self.assertEqual((fill['job'], fill['size'], fill['planned_qty']), (self.card.job, self.card.size, self.card.planned_qty))
        self.assertEqual((fill['job_type'], fill['plate_type'], fill['notes']), ('reprint', 'old', f'Reprint of {self.card.card_no}'))
        self.assertNotIn('advance', fill)
        other = Customer.objects.exclude(pk=self.card.customer_id).exclude(job_cards__isnull=False).first()
        if other:
            self.assertEqual(self.client.get(reverse('erp:jobcard_customer_jobs', args=[other.pk])).json()['cards'], [])


class JobFlowTests(TestCase):
    """Flow: Without material -> Inward entry -> mapping + approval -> Designing;
    With material -> Material issue -> Designing -> Printing; Delivered -> To bill -> billed."""
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('owner', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45123', permission=UserProfile.FULL)
        self.client.force_login(self.user)
        self.customer = Customer.objects.filter(job_cards__isnull=False).first()

    def _card(self, name, processing, **extra):
        Product.objects.get_or_create(name=name)
        data = {'date': '2026-11-30', 'customer': self.customer.pk, 'job': name, 'planned_qty': 100,
                'total_amount': '500', 'advance': '0', 'processing_type': processing, **extra}
        self.client.post(reverse('erp:jobcard_create'), data)
        return JobCard.objects.get(job=name)

    def test_without_material_inward_mapping_approval(self):
        from ..models import CustomerInward, InwardMapping
        card = self._card('Flow A', 'without')
        card2 = self._card('Flow A2', 'without')
        self.assertEqual(card.stage, JobCard.INWARD)
        self.assertIn(card.card_no, self.client.get(reverse('erp:material_waiting')).content.decode())
        # inward entry: no card on it now
        self.client.post(reverse('erp:inward_create'), {'date': '2026-12-01', 'customer': self.customer.pk,
                                                         'dc_no': 'DC-9', 'material': 'Maplitho 70 gsm',
                                                         'qty': '500', 'unit': 'sheets'})
        inward = CustomerInward.objects.get(material='Maplitho 70 gsm')
        self.assertEqual((inward.inward_no, inward.balance), ('IN-0001', 500))
        # mapping page: the party's inward rows and Without material cards
        url = reverse('erp:inward_mapping')
        page = self.client.get(url + f'?customer={self.customer.pk}')
        self.assertIn(inward, page.context['inwards'])
        self.assertIn(card, page.context['cards'])
        # more than the balance: refused
        self.client.post(url, {'customer': self.customer.pk, 'inwards': [inward.pk], 'cards': [card.pk],
                               f'qty_{card.pk}': '600'})
        self.assertFalse(InwardMapping.objects.exists())
        # 300 + 150 -> two mappings, balance 50
        self.client.post(url, {'customer': self.customer.pk, 'inwards': [inward.pk], 'cards': [card.pk, card2.pk],
                               f'qty_{card.pk}': '300', f'qty_{card2.pk}': '150'})
        self.assertEqual(InwardMapping.objects.count(), 2)
        self.assertEqual((inward.mapped_qty, inward.approved_qty, inward.balance), (450, 0, 50))
        card.refresh_from_db()
        self.assertEqual(card.stage, JobCard.INWARD)                 # mapped, not approved yet
        self.assertContains(self.client.get(reverse('erp:jobcard_list')), 'Mapped, waiting approval')
        # approval page: inward on the left, its mappings on the right
        approval = self.client.get(reverse('erp:material_approval') + f'?inward={inward.pk}')
        self.assertEqual(approval.context['sel'], inward)
        self.assertEqual(len(approval.context['rows']), 2)
        m = InwardMapping.objects.get(card=card)
        self.client.post(reverse('erp:mapping_action', args=[m.pk]), {'action': 'approve'})
        card.refresh_from_db()
        self.assertEqual(card.stage, JobCard.DESIGNING)              # approved -> Designer
        self.assertIn(m, list(self.client.get(reverse('erp:inward_mapped_list')).context['page']))
        list_html = self.client.get(reverse('erp:inward_list')).content.decode()
        for text in ('IN-0001', 'DC-9', card.card_no, '✓ Approved'):
            self.assertIn(text, list_html)
        # undo -> waits again; delete the other (unapproved) mapping
        self.client.post(reverse('erp:mapping_action', args=[m.pk]), {'action': 'undo'})
        card.refresh_from_db()
        self.assertEqual(card.stage, JobCard.INWARD)
        m2 = InwardMapping.objects.get(card=card2)
        self.client.post(reverse('erp:mapping_action', args=[m2.pk]), {'action': 'delete'})
        self.assertFalse(InwardMapping.objects.filter(pk=m2.pk).exists())
        # approve all of an inward
        self.client.post(reverse('erp:mapping_approve_all', args=[inward.pk]))
        card.refresh_from_db()
        self.assertEqual(card.stage, JobCard.DESIGNING)
        # an inward with mappings cannot be deleted; qty cannot go below the mapped qty
        self.client.post(reverse('erp:inward_delete', args=[inward.pk]))
        self.assertTrue(CustomerInward.objects.filter(pk=inward.pk).exists())
        r = self.client.post(reverse('erp:inward_edit', args=[inward.pk]), {
            'date': '2026-12-01', 'customer': self.customer.pk, 'material': 'Maplitho 70 gsm', 'qty': '100',
            'unit': 'sheets'})
        self.assertEqual(r.status_code, 200)

    def test_with_material_inward_issue_approve_design_send(self):
        from ..models import JobMaterial, StockItem, StockMovement
        card = self._card('Flow C', 'with')
        self.assertEqual(card.stage, JobCard.INWARD)                # every new card: Inward page first
        self.assertIn(card.card_no, self.client.get(reverse('erp:material_waiting')).content.decode())
        self.assertNotIn(card.card_no, self.client.get(reverse('erp:inward_list')).content.decode())
        self.assertNotIn(card, list(self.client.get(reverse('erp:designer_desk')).context['page']))
        item = StockItem.objects.filter(keep_stock=True).first()
        StockMovement.objects.create(date=date(2026, 11, 1), movement=StockMovement.INWARD, item=item, qty=1000)
        m = JobMaterial.objects.create(card=card, item=item, qty=5)
        self.assertIn(card.card_no, self.client.get(reverse('erp:issue_desk')).content.decode())
        back = reverse('erp:issue_desk')
        response = self.client.post(reverse('erp:jobcard_material', args=[card.pk, m.pk]), {'action': 'issue', 'next': back})
        self.assertRedirects(response, back, fetch_redirect_response=False)
        card.refresh_from_db()
        self.assertEqual(card.stage, JobCard.DESIGNING)             # With material: issued = no approval needed
        self.assertIsNotNone(card.material_ok_at)
        self.assertContains(self.client.get(reverse('erp:jobcard_list')), '✓ Issued')
        # undo the issue (design not started) -> waits again
        self.client.post(reverse('erp:jobcard_material', args=[card.pk, m.pk]), {'action': 'undo'})
        card.refresh_from_db()
        self.assertEqual(card.stage, JobCard.INWARD)
        # issue again -> Designer
        self.client.post(reverse('erp:jobcard_material', args=[card.pk, m.pk]), {'action': 'issue'})
        card.refresh_from_db()
        self.assertEqual(card.stage, JobCard.DESIGNING)
        self.assertIn(card, list(self.client.get(reverse('erp:designer_desk')).context['page']))
        # design approved -> list shows it + Send to printing
        self.client.post(reverse('erp:designer_action', args=[card.pk]), {'action': 'done'})
        card.refresh_from_db()
        self.assertEqual(card.stage, JobCard.DESIGNED)
        page = self.client.get(reverse('erp:jobcard_list')).content.decode()
        self.assertIn('Send to printing', page)
        self.assertIn(reverse('erp:jobcard_send_printing', args=[card.pk]), page)
        self.client.post(reverse('erp:jobcard_send_printing', args=[card.pk]))
        card.refresh_from_db()
        self.assertEqual(card.stage, JobCard.READY)

    def test_with_material_waits_until_requirement_entered(self):
        card = self._card('Flow D', 'with')
        card.save()
        card.refresh_from_db()
        self.assertEqual(card.stage, JobCard.INWARD)                # no requirement yet -> still waiting
        self.client.post(reverse('erp:jobcard_send_printing', args=[card.pk]))   # not designed: refused
        card.refresh_from_db()
        self.assertEqual(card.stage, JobCard.INWARD)

    def test_to_bill(self):
        card = self._card('Flow E', 'with')
        JobCard.objects.filter(pk=card.pk).update(stage=JobCard.DELIVERED)
        self.assertIn(card.card_no, self.client.get(reverse('erp:bill_desk')).content.decode())
        self.client.post(reverse('erp:bill_action', args=[card.pk]), {'bill_no': 'INV-77'})
        card.refresh_from_db()
        self.assertEqual(card.bill_no, 'INV-77')
        self.assertIsNotNone(card.billed_at)
        self.assertNotIn(card, list(self.client.get(reverse('erp:bill_desk')).context['page']))
        self.assertIn(card, list(self.client.get(reverse('erp:bill_desk') + '?show=billed').context['page']))
        self.client.post(reverse('erp:bill_action', args=[card.pk]), {'action': 'undo'})
        card.refresh_from_db()
        self.assertIsNone(card.billed_at)

    def test_menu_links(self):
        html = self.client.get(reverse('erp:jobcard_list')).content.decode()
        for url in ('erp:material_waiting', 'erp:inward_list', 'erp:inward_mapping', 'erp:issue_desk', 'erp:material_approval', 'erp:material_issues',
                    'erp:bill_desk'):
            self.assertIn(reverse(url), html)


class MaterialRequirementIssueTests(TestCase):
    """Material requirement entry (copies / ups + wastage -> total req) and the Material issue form
    (several cards, part / excess issue, MIS no., stock rows, undo)."""
    def setUp(self):
        from ..models import StockItem, StockMovement
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('owner', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45123', permission=UserProfile.FULL)
        self.client.force_login(self.user)
        self.item = StockItem.objects.filter(keep_stock=True).first()
        StockMovement.objects.create(date=date(2026, 11, 1), movement=StockMovement.INWARD, item=self.item, qty=5000)
        customer = Customer.objects.filter(job_cards__isnull=False).first()
        self.cards = []
        for name in ('Req A', 'Req B'):
            Product.objects.get_or_create(name=name)
            self.client.post(reverse('erp:jobcard_create'), {
                'date': '2026-11-30', 'customer': customer.pk, 'job': name, 'planned_qty': 1000,
                'total_amount': '100', 'advance': '0', 'processing_type': 'with'})
            self.cards.append(JobCard.objects.get(job=name))

    def _req(self, card, rows):
        data = {'req-TOTAL_FORMS': str(len(rows)), 'req-INITIAL_FORMS': '0', 'req-MIN_NUM_FORMS': '0',
                'req-MAX_NUM_FORMS': '1000'}
        for i, row in enumerate(rows):
            data.update({f'req-{i}-{k}': v for k, v in row.items()})
        return self.client.post(reverse('erp:requirement_entry', args=[card.pk]), data)

    def test_requirement_auto_total(self):
        from ..models import JobMaterial
        self.assertEqual(JobMaterial.required(1000, 4, 10), Decimal('275'))     # 250 sheets + 10 % = 275
        self.assertEqual(JobMaterial.required(1001, 4, 0), Decimal('251'))
        self.assertIsNone(JobMaterial.required(None, 4, 0))
        self._req(self.cards[0], [{'item': self.item.pk, 'copies': '1000', 'waste_pct': '10', 'qty': ''}])
        m = self.cards[0].materials.get()
        self.assertEqual(m.qty, Decimal('1100'))             # no Ups / sheet: 1000 copies + 10 %
        page = self.client.get(reverse('erp:requirement_entry', args=[self.cards[0].pk])).content.decode()
        self.assertNotIn('Ups / sheet', page)
        self.assertNotIn('Particulars', page)
        page = self.client.get(reverse('erp:requirement_entry', args=[self.cards[0].pk])).content.decode()
        for text in ('Material requirement entry', 'Requirement summary', self.item.description):
            self.assertIn(text, page)
        # no qty and no copies / ups -> error
        r = self._req(self.cards[1], [{'item': self.item.pk, 'copies': '', 'qty': ''}])
        self.assertEqual(r.status_code, 200)
        self.assertFalse(self.cards[1].materials.exists())

    def test_requirement_rows_fetched(self):
        """Copies come from the job card; a repeat job gets the last same-job card's rows."""
        a, b = self.cards
        url = reverse('erp:requirement_entry', args=[a.pk])
        form = self.client.get(url).context['formset'].forms[0]
        self.assertEqual(form.initial.get('copies'), 1000)
        # a row with only the fetched copies is skipped, not an error
        r = self._req(a, [{'copies': '1000', 'item': '', 'qty': ''}])
        self.assertEqual(r.status_code, 302)
        self.assertFalse(a.materials.exists())
        self._req(a, [{'item': self.item.pk, 'copies': '1000', 'waste_pct': '10'}])
        b.job = a.job
        b.save()
        page = self.client.get(reverse('erp:requirement_entry', args=[b.pk]))
        rows = page.context['formset'].forms
        self.assertEqual((rows[0].initial['item'], rows[0].initial['waste_pct'], rows[0].initial['copies']),
                         (self.item.pk, '10', 1000))
        self.assertContains(page, 'Rows filled from the last job')
        self.assertContains(page, 'data-copies="1000"')

    def test_issue_several_cards_part_and_excess(self):
        from ..models import MaterialIssue, StockMovement
        from ..calc.stock import stock_now
        a, b = self.cards
        self._req(a, [{'item': self.item.pk, 'qty': '100'}])
        self._req(b, [{'item': self.item.pk, 'qty': '50'}])
        for c in (a, b):     # waiting for issue
            c.refresh_from_db()
            self.assertEqual(c.stage, JobCard.INWARD)
        ma, mb = a.materials.get(), b.materials.get()
        url = reverse('erp:material_issue_create')
        page = self.client.get(url + f'?cards={a.pk},{b.pk}').content.decode()
        self.assertIn(a.card_no, page)
        self.assertIn(b.card_no, page)
        before = stock_now(self.item)
        r = self.client.post(url, {'cards': f'{a.pk},{b.pk}', f'qty_{ma.pk}': '60', f'qty_{mb.pk}': '55'})
        self.assertRedirects(r, reverse('erp:issue_desk'))
        issue = MaterialIssue.objects.get()
        self.assertContains(self.client.get(reverse('erp:material_issues')), issue.issue_no)
        self.assertNotContains(self.client.get(reverse('erp:issue_desk')), issue.issue_no)
        self.assertTrue(issue.issue_no.startswith('MIS-'))
        self.assertEqual(issue.lines.count(), 2)
        self.assertEqual(stock_now(self.item), before - 115)
        ma.refresh_from_db(); mb.refresh_from_db()
        self.assertEqual((ma.balance, mb.balance, mb.excess), (Decimal('40'), 0, Decimal('5')))
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual((a.stage, b.stage), (JobCard.INWARD, JobCard.DESIGNING))   # b fully given -> Designer
        # rest of a
        self.client.post(url, {'cards': f'{a.pk}', f'qty_{ma.pk}': '40'})
        a.refresh_from_db()
        self.assertEqual(a.stage, JobCard.DESIGNING)
        # undo the first issue -> stock back, cards wait again
        self.client.post(reverse('erp:material_issue_delete', args=[issue.pk]))
        self.assertEqual(stock_now(self.item), before - 40)
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual((a.stage, b.stage), (JobCard.INWARD, JobCard.INWARD))
        self.assertEqual(MaterialIssue.objects.count(), 1)
        self.assertFalse(StockMovement.objects.filter(ref__contains=issue.issue_no).exists())

    def test_issue_more_than_stock_refused(self):
        from ..models import MaterialIssue
        from ..calc.stock import stock_now
        a = self.cards[0]
        self._req(a, [{'item': self.item.pk, 'qty': '10'}])
        m = a.materials.get()
        r = self.client.post(reverse('erp:material_issue_create'),
                             {'cards': f'{a.pk}', f'qty_{m.pk}': str(stock_now(self.item) + 1)})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(MaterialIssue.objects.exists())

    def test_screens(self):
        for url in ('erp:requirement_list', 'erp:issue_desk', 'erp:material_issue_create'):
            self.assertEqual(self.client.get(reverse(url)).status_code, 200)
