"""Job types: a job card skips the desks that are Inactive for its job type."""
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from ..models import JobCard, JobType, UserProfile


class JobTypeTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('ravi', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45124', permission=UserProfile.FULL)
        self.client.force_login(self.user)
        JobCard.objects.filter(stage=JobCard.INWARD).update(stage=JobCard.DESIGNING)   # material approved
        self.card = JobCard.objects.filter(status=JobCard.PLANNED, stage=JobCard.DESIGNING).first()

    def test_list_and_create_page(self):
        page = self.client.get(reverse('erp:master_list', args=['job-types']))
        self.assertContains(page, 'Bill book / Pad')
        self.client.post(reverse('erp:master_create', args=['job-types']), {
            'name': 'Test leaflet', 'design': 'True', 'printing': 'True', 'cutting': 'True',
            'binding': 'False', 'packing': 'True'})
        t = JobType.objects.get(name='Test leaflet')
        self.assertEqual((t.design, t.binding, t.packing), (True, False, True))

    def test_no_design_job_goes_straight_to_printing(self):
        self.card.job_kind = JobType.objects.get(name='Repeat job (old design)')      # design Inactive
        self.card.save()
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.design_status), (JobCard.DESIGNED, JobCard.D_APPROVED))

    def test_cut_card_skips_binding_and_packing(self):
        jt = JobType.objects.create(name='Loose sheets', binding=False, packing=False)
        self.card.job_kind = jt
        self.card.stage, self.card.status, self.card.good_qty = JobCard.PRINTED, JobCard.DONE, 500
        self.card.save()
        self.assertEqual(self.card.stage, JobCard.PRINTED)          # cutting is still used
        url = reverse('erp:cutting_action', args=[self.card.pk])
        self.client.post(url, {'action': 'start'})
        self.client.post(url, {'action': 'done', 'cut_qty': '500'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.no_packing), (JobCard.PACKED, True))

    def test_going_back_is_not_skipped(self):
        self.card.job_kind = JobType.objects.get(name='Repeat job (old design)')
        self.card.save()                                             # -> Ready to print
        self.card.stage = JobCard.DESIGNING                          # "Back to design"
        self.card.save(update_fields=['stage'])
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.DESIGNING)


class ProductTypeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('ravi', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45124', permission=UserProfile.FULL)
        self.client.force_login(self.user)

    def test_list_and_create(self):
        from ..models import ProductType
        self.assertContains(self.client.get(reverse('erp:master_list', args=['product-types'])), 'Multi colour offset')
        self.client.post(reverse('erp:master_create', args=['product-types']),
                         {'name': 'Laser cut', 'description': 'Acrylic and MDF', 'is_active': 'False'})
        t = ProductType.objects.get(name='Laser cut')
        self.assertEqual((t.description, t.is_active), ('Acrylic and MDF', False))
        self.assertEqual(t.hidden_job_sections(), [])     # not sent = every job card section shown

    def test_job_card_sections_per_product_type(self):
        from ..models import ProductType
        self.client.post(reverse('erp:master_create', args=['product-types']),
                         {'name': 'Banner', 'is_active': 'True', 'jc_paper': 'True', 'jc_materials': 'True',
                          'jc_plates': 'False', 'jc_binding': 'False'})
        t = ProductType.objects.get(name='Banner')
        self.assertEqual(t.hidden_job_sections(), ['plates', 'binding'])
        listed = self.client.get(reverse('erp:master_list', args=['product-types'])).content.decode()
        self.assertIn('Hide', listed)
        page = self.client.get(reverse('erp:jobcard_create'))
        self.assertEqual(page.context['form'].section_map()[str(t.pk)], ['plates', 'binding'])
        html = page.content.decode()
        for code in ('paper', 'binding'):
            self.assertIn(f'data-jc-section="{code}"', html)
        self.assertNotIn('data-jc-section="materials"', html)        # Materials needed card removed
        self.assertNotIn('data-jc-section="plates"', html)          # Paper and plates section removed
        self.assertIn('id="jcSections"', html)

    def test_multicolour_offset_shows_paper_form_boxes(self):
        from ..models import ProductType
        multi = ProductType.objects.get(name='Multi colour offset')
        single = ProductType.objects.get(name='Single colour offset')
        self.assertTrue(multi.jc_paper_form and single.jc_paper_form)    # set by the migrations
        self.assertFalse(ProductType.objects.get(name='Digital print').jc_paper_form)
        page = self.client.get(reverse('erp:jobcard_create'))
        self.assertEqual(sorted(page.context['form'].paper_form_types()), sorted([str(multi.pk), str(single.pk)]))
        html = page.content.decode()
        self.assertIn('id="jcPaperTypes"', html)
        self.assertEqual(html.count('data-jc-multi hidden'), 1)       # shown by the page script for Multi colour offset
        for name in ('copy_1', 'copy_4', 'binding_set'):
            self.assertIn(f'name="{name}"', html)
        # Print colour column of Paper details: hidden for Multi colour offset only
        layout = page.context['form'].layout_map()     # "<type>:" = All job types (Master > Job card layout)
        self.assertIn(['colour', 'Print colour', False], layout[f'{multi.pk}:']['cols'])
        self.assertIn(['colour', 'Print colour', True], layout.get(f'{single.pk}:', layout[''])['cols'])
        self.assertIn('<th data-jc-col="colour">Print colour</th>', html)
        for name in ('plates', 'matter', 'job_type'):
            self.assertNotIn(f'name="{name}"', html)
        self.assertNotIn('{#', html)                                  # no template comment shown as text
        self.assertIn('id="jcPrev" data-url=', html)
        self.assertRegex(html, r'id="jcPrev"[^>]*hidden')             # Previous job card: only for Existing plate
        sent_back = self.client.post(reverse('erp:jobcard_create'), {'plate_type': 'old'}).content.decode()   # errors
        self.assertNotRegex(sent_back, r'id="jcPrev"[^>]*hidden')     # Existing plate picked: shown
        self.assertNotIn('jcPaperForm', html)                         # same job card layout as before
        # Master > Product types: Show / Hide per type
        self.client.post(reverse('erp:master_edit', args=['product-types', multi.pk]),
                         {'name': multi.name, 'is_active': 'True', 'jc_paper_form': 'False'})
        multi.refresh_from_db()
        self.assertFalse(multi.jc_paper_form)
        self.assertEqual(self.client.get(reverse('erp:jobcard_create')).context['form'].paper_form_types(), [str(single.pk)])

    def test_cover_shows_cover_form_boxes(self):
        from ..models import ProductType
        cover = ProductType.objects.get(name='Cover')
        self.assertTrue(cover.jc_cover_form)                             # set by the migration
        self.assertFalse(cover.jc_binding)                               # paper Cover form has no binding
        self.assertFalse(cover.jc_paper_form)
        page = self.client.get(reverse('erp:jobcard_create'))
        self.assertEqual(page.context['form'].cover_form_types(), [str(cover.pk)])
        html = page.content.decode()
        self.assertIn('id="jcCoverTypes"', html)
        self.assertEqual(html.count('data-jc-cover hidden'), 1)          # Cover details
        self.assertEqual(html.count('data-jc-route hidden'), 1)          # Work order
        self.assertIn('<option value="multi">Multi colour</option>', html)
        self.assertIn('<option value="none">Without print</option>', html)
        # Materials needed and Paper details are not on the job card
        self.assertNotIn('id="matTable"', html)
        self.assertNotIn('name="paper_details"', html)
        self.assertNotIn('name="sheets"', html)
        self.assertNotIn('mat-TOTAL_FORMS', html)
        # Cutting: Die cutting tick is in the page (shown only for a Cover by the script)
        self.assertIn('data-jc-cut="die" title', html)
        self.assertIn('name="die_cut"', html)

    def test_cover_has_only_die_cutting(self):
        from ..forms.production import JobCardForm
        from ..models import ProductType
        cover, other = ProductType.objects.get(name='Cover'), ProductType.objects.filter(jc_cover_form=False).first()
        form = JobCardForm()
        form.cleaned_data = {'product_type': cover, 'cut_before': True, 'cut_after': True, 'die_cut': True}
        data = form.clean()
        self.assertEqual((data['cut_before'], data['cut_after'], data['die_cut']), (False, False, True))
        form = JobCardForm()
        form.cleaned_data = {'product_type': other, 'cut_before': False, 'cut_after': True, 'die_cut': True}
        data = form.clean()
        self.assertEqual((data['cut_before'], data['cut_after'], data['die_cut']), (False, True, False))

    def test_cover_without_print_has_no_plate(self):
        from ..forms.production import JobCardForm
        from ..models import ProductType
        cover, other = ProductType.objects.get(name='Cover'), ProductType.objects.filter(jc_cover_form=False).first()
        for ptype, colour, plate in ((cover, 'none', ''), (cover, 'single', 'old'), (other, 'none', 'old')):
            form = JobCardForm()
            form.cleaned_data = {'product_type': ptype, 'print_colour': colour, 'plate_type': 'old'}
            self.assertEqual(form.clean()['plate_type'], plate)

class JobOrderTypeTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('ravi', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45124', permission=UserProfile.FULL)
        self.client.force_login(self.user)

    def test_job_order_types_flow_to_job_card(self):
        from ..models import JobOrder, ProductType
        job = JobOrder.objects.order_by('pk').first()
        jt = JobType.objects.get(name='Visiting card')
        job.product_type, job.job_kind = ProductType.objects.get(name='Digital print'), jt
        job.save()
        page = self.client.get(reverse('erp:job_detail', args=[job.pk]))
        self.assertContains(page, 'Digital print')
        new = self.client.get(reverse('erp:jobcard_create') + f'?job={job.pk}')
        self.assertEqual(new.context['form'].initial['job_kind'], jt.pk)
        self.assertEqual(new.context['form'].initial['product_type'], job.product_type_id)
        self.assertContains(new, 'Product type')
        from ..models import Customer, Machine, Operator
        card = JobCard.objects.create(customer=job.customer, job_order=job, job='x', planned_qty=10,
                                      machine=Machine.objects.first(), operator=Operator.objects.first())
        self.assertEqual((card.product_type, card.job_kind), (job.product_type, jt))
        self.assertContains(self.client.get(reverse('erp:jobcard_detail', args=[card.pk])), 'Digital print')
        page = self.client.get(reverse('erp:job_create'))
        self.assertContains(page, 'Product type')
        self.assertContains(page, 'Job type')

    def test_quotation_and_move_to_job_card(self):
        from ..models import Customer, JobOrder, Product
        item, customer = Product.objects.create(name='Test bill book', size='9 x 4'), Customer.objects.first()
        data = {'date': '2026-12-08', 'customer': customer.pk, 'item': item.pk, 'quantity': 100, 'price': '500',
                'gst_percent': '18', 'cost': '300'}
        self.client.post(reverse('erp:job_create'), {**data, 'save_as': 'quote'})
        quote = JobOrder.objects.order_by('-pk').first()
        self.assertEqual(quote.status, JobOrder.QUOTE)
        page = self.client.post(reverse('erp:job_create'), {**data, 'save_as': 'jobcard'})
        job = JobOrder.objects.order_by('-pk').first()
        self.assertEqual(job.status, JobOrder.CONFIRMED)
        self.assertRedirects(page, reverse('erp:jobcard_create') + f'?job={job.pk}', fetch_redirect_response=False)

    def test_list_shows_create_job_card_for_confirmed(self):
        from ..models import JobOrder
        job = JobOrder.objects.filter(job_cards__isnull=True).first()
        job.status = JobOrder.QUOTE
        job.save()
        url = reverse('erp:jobcard_create') + f'?job={job.pk}'
        self.assertNotContains(self.client.get(reverse('erp:job_list') + f'?q={job.job_no}'), url)
        self.client.post(reverse('erp:job_status', args=[job.pk]), {'status': 'confirmed'})
        self.assertContains(self.client.get(reverse('erp:job_list') + f'?q={job.job_no}'), url)


class CustomerRateMasterTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser('ratesboss', 'r@example.com', 'pw'))

    def test_rates_saved_with_new_customer(self):
        from ..models import Customer, CustomerRate, ProductType
        pt = ProductType.objects.filter(is_active=True).first()
        r = self.client.post(reverse('erp:customer_create'), {
            'name': 'Rate Test Traders', 'customer_type': 'business', 'phone': '9876543210',
            'rate-TOTAL_FORMS': '2', 'rate-INITIAL_FORMS': '0', 'rate-MIN_NUM_FORMS': '0', 'rate-MAX_NUM_FORMS': '1000',
            'rate-0-product_type': pt.pk, 'rate-0-rate': '2.500', 'rate-1-product_type': '', 'rate-1-rate': ''})
        self.assertEqual(r.status_code, 302)
        c = Customer.objects.get(name='Rate Test Traders')
        self.assertEqual(list(CustomerRate.objects.filter(customer=c).values_list('product_type_id', flat=True)), [pt.pk])

    def test_form_shows_rate_master(self):
        r = self.client.get(reverse('erp:customer_create'))
        self.assertContains(r, 'Rate master')
        self.assertContains(r, 'rate-TOTAL_FORMS')

    def _rate_post(self, customer=None, rows=(), method='existing', initial=0):
        data = {'name': customer.name if customer else 'Rate Test Traders', 'customer_type': 'business',
                'phone': '9876543210', 'pricing_method': method,
                'rate-TOTAL_FORMS': str(len(rows)), 'rate-INITIAL_FORMS': str(initial),
                'rate-MIN_NUM_FORMS': '0', 'rate-MAX_NUM_FORMS': '1000'}
        for i, row in enumerate(rows):
            for k, v in row.items():
                data[f'rate-{i}-{k}'] = v
        return data

    def test_history_and_pricing_method(self):
        from decimal import Decimal
        from ..models import Customer, CustomerRateHistory, ProductType
        pt = ProductType.objects.filter(is_active=True).first()
        self.client.post(reverse('erp:customer_create'), self._rate_post(rows=[{'product_type': pt.pk, 'rate': '2'}]))
        c = Customer.objects.get(name='Rate Test Traders')
        self.assertEqual(c.pricing_method, Customer.EXISTING)
        rate = c.rates.get()
        r = self.client.post(reverse('erp:customer_edit', args=[c.pk]), self._rate_post(
            c, rows=[{'id': rate.pk, 'customer': c.pk, 'product_type': pt.pk, 'rate': '2.5'}], initial=1))
        self.assertEqual(r.status_code, 302)
        self.assertEqual([h.action for h in CustomerRateHistory.objects.filter(customer=c)], ['Changed', 'Added'])
        page = self.client.get(reverse('erp:customer_edit', args=[c.pk]))
        self.assertContains(page, 'Rate history')
        # Quotation with no price typed: Rate master rate x qty
        from ..forms.jobs import JobOrderForm
        self.assertEqual(JobOrderForm.customer_rate_price({'customer': c, 'product_type': pt, 'quantity': 1000}), Decimal('2500.00'))
        c.pricing_method = Customer.BY_ITEM
        c.save()
        self.assertIsNone(JobOrderForm.customer_rate_price({'customer': c, 'product_type': pt, 'quantity': 1000}))
        self.assertIn(str(c.pk), self.client.get(reverse('erp:job_create')).context['form'].customer_rates())


class PaperTypeTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser('paperboss', 'p@example.com', 'pw'))

    def test_master_list_and_dropdowns(self):
        from ..models import PaperType
        self.assertTrue(PaperType.objects.filter(name='Maplitho').exists())   # seeded from the old list
        self.assertContains(self.client.get(reverse('erp:master_list', args=['paper-types'])), 'Maplitho')
        r = self.client.post(reverse('erp:master_create', args=['paper-types']),
                             {'name': 'Gumming sheet', 'description': 'Label stock', 'is_active': 'True'})
        self.assertEqual(r.status_code, 302)
        PaperType.objects.filter(name='Bond').update(is_active=False)
        choices = [c[0] for c in self.client.get(reverse('erp:job_create')).context['form'].fields['paper'].choices]
        self.assertIn('Gumming sheet', choices)
        self.assertNotIn('Bond', choices)
        self.assertContains(self.client.get(reverse('erp:job_list')), 'Paper types')
