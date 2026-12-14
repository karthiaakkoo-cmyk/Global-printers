"""Cover job card Work order: the departments go in the order picked on the job card (Master > Cover routes)."""
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from ..forms.production import JobCardForm
from ..models import CoverRoute, JobCard, ProductType, UserProfile


class CoverRouteTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('ravi', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45124', permission=UserProfile.FULL)
        self.client.force_login(self.user)
        self.cover = ProductType.objects.get(name='Cover')
        self.customer = JobCard.objects.first().customer

    def card(self, route):
        card = JobCard.objects.create(customer=self.customer, job='Cover 9 x 4', planned_qty=1000,
                                      product_type=self.cover, print_colour='single', route=route)
        card.stage = JobCard.DESIGNING                  # material approved
        card.save()
        return card

    def post(self, name, card, data):
        self.client.post(reverse(name, args=[card.pk]), data)
        card.refresh_from_db()
        return card.stage

    def test_routes_in_master(self):
        self.assertEqual(list(CoverRoute.objects.values_list('name', 'steps', 'is_default')),
                         [('Print first', 'design,print,cut,diecut,making', True),
                          ('Cut first', 'cut,diecut,design,print,making', False)])
        page = self.client.get(reverse('erp:master_list', args=['cover-routes']))
        self.assertContains(page, 'Cutting → Die cutting → Designing → Printing → Cover making')
        self.client.post(reverse('erp:master_create', args=['cover-routes']),
                         {'name': 'Die first', 'steps': 'diecut,print,bogus,making', 'is_default': 'on', 'order': '3',
                          'is_active': 'True'})
        new = CoverRoute.objects.get(name='Die first')
        self.assertEqual((new.steps, new.is_default), ('diecut,print,making', True))
        self.assertFalse(CoverRoute.objects.get(name='Print first').is_default)     # one default only

    def test_cut_first_goes_through_the_desks(self):
        card = self.card('cut,diecut,design,print,making')
        self.assertEqual((card.stage, card.route_pos), (JobCard.PRECUT, 0))          # Cutting, Before printing tab
        cut = 'erp:cutting_action'
        self.post(cut, card, {'action': 'status', 'to': 'running'})
        self.assertEqual(self.post(cut, card, {'action': 'status', 'to': 'cut', 'cut_qty': '1000'}), JobCard.DIECUT)
        self.post(cut, card, {'action': 'status', 'to': 'running'})
        self.assertEqual(self.post(cut, card, {'action': 'status', 'to': 'cut'}), JobCard.DESIGNING)
        self.assertEqual(card.design_state[0], 'Pending')
        self.assertIn(card, self.client.get(reverse('erp:designer_desk')).context['page'])
        self.assertEqual(self.post('erp:designer_action', card, {'action': 'done'}), JobCard.READY)
        self.post('erp:printing_action', card, {'action': 'start'})
        self.assertEqual(self.post('erp:printing_action', card, {'action': 'done', 'good_qty': '1000'}), JobCard.MAKE)
        self.assertEqual(card.route_pos, 4)                                           # Cover making screen
        page = self.client.get(reverse('erp:making_desk'))
        self.assertEqual(page.context['waiting'], [card])
        self.assertEqual(self.post('erp:making_action', card, {'action': 'start', 'make_note': 'Gumming'}), JobCard.MAKING)
        self.assertEqual(self.post('erp:making_action', card, {'action': 'back'}), JobCard.MAKE)
        self.post('erp:making_action', card, {'action': 'start'})
        self.assertEqual(self.post('erp:making_action', card, {'action': 'done', 'make_qty': '990'}), JobCard.FINISHED)
        self.assertEqual((card.make_qty, card.make_note, card.make_by), (990, 'Gumming', self.user))
        self.assertIn(card, self.client.get(reverse('erp:making_desk') + '?show=made').context['page'])
        self.assertEqual([s for _, s in card.route_chips], ['done'] * 5)

    def test_print_first_and_back_to_design(self):
        card = self.card('design,print,cut,diecut,making')
        self.assertEqual(card.stage, JobCard.DESIGNING)
        self.assertEqual(self.post('erp:designer_action', card, {'action': 'done'}), JobCard.READY)
        self.assertEqual(self.post('erp:printing_action', card, {'action': 'back'}), JobCard.DESIGNING)
        self.assertEqual(card.route_pos, 0)                                           # back on the design step
        self.post('erp:designer_action', card, {'action': 'done'})
        self.post('erp:printing_action', card, {'action': 'start'})
        self.assertEqual(self.post('erp:printing_action', card, {'action': 'done', 'good_qty': '900'}), JobCard.PRINTED)
        self.assertEqual(card.route_pos, 2)                                           # Cutting, After printing tab
        self.assertEqual(self.post('erp:cutting_action', card, {'action': 'skip'}), JobCard.DIECUT)
        self.assertEqual(self.post('erp:cutting_action', card, {'action': 'skip'}), JobCard.MAKE)
        self.assertEqual([s for _, s in card.route_chips], ['done', 'done', 'done', 'done', 'now'])

    def test_without_print_fixed_order(self):
        card = self.card('cut,diecut,making')
        self.post('erp:cutting_action', card, {'action': 'skip'})
        self.post('erp:cutting_action', card, {'action': 'skip'})
        self.post('erp:making_action', card, {'action': 'start'})
        self.assertEqual(self.post('erp:making_action', card, {'action': 'done'}), JobCard.FINISHED)
        self.assertEqual(card.status, JobCard.DONE)                                  # nothing to print

    def test_making_in_the_middle(self):
        card = self.card('cut,making,design')
        self.post('erp:cutting_action', card, {'action': 'skip'})
        self.post('erp:making_action', card, {'action': 'start'})
        self.assertEqual(self.post('erp:making_action', card, {'action': 'done'}), JobCard.DESIGNING)
        self.assertEqual(card.route_pos, 2)

    def form(self, card=None, **data):
        form = JobCardForm(instance=card or JobCard())
        form.cleaned_data = {'product_type': self.cover, **data}
        return form, form.clean()

    def test_form_work_order(self):
        _, data = self.form(print_colour='none', route='design,print')
        self.assertEqual((data['route'], data['die_cut'], data['plate_type'] if 'plate_type' in data else ''),
                         ('cut,diecut,making', True, ''))
        _, data = self.form(print_colour='multi', route='print,design,print,x')
        self.assertEqual((data['route'], data['die_cut']), ('print,design', False))
        form, _ = self.form(print_colour='single', route='')
        self.assertIn('route', form.errors)
        form, _ = self.form(route='design')
        self.assertIn('print_colour', form.errors)
        other = ProductType.objects.filter(jc_cover_form=False).first()
        form = JobCardForm()
        form.cleaned_data = {'product_type': other, 'route': 'design'}
        self.assertEqual(form.clean()['route'], '')
        self.assertEqual(JobCardForm().initial['route'], 'design,print,cut,diecut,making')   # default route

    def test_done_steps_cannot_change(self):
        card = self.card('cut,diecut,design,print,making')
        self.post('erp:cutting_action', card, {'action': 'skip'})                    # cutting done
        form, _ = self.form(card, print_colour='single', route='design,print,cut,diecut,making')
        self.assertIn('route', form.errors)
        form, data = self.form(card, print_colour='single', route='cut,design,print,diecut,making')
        self.assertFalse(form.errors)
        card.route = data['route']
        card.save()
        self.assertEqual((card.stage, card.route_pos), (JobCard.DESIGNING, 1))       # now waiting for design

    def test_job_card_page(self):
        page = self.client.get(reverse('erp:jobcard_create'))
        self.assertContains(page, 'id="jcRoute"')
        self.assertContains(page, 'data-route-pick')
        self.assertContains(page, '<option value="cut,diecut,design,print,making">Cut first</option>', html=True)
        card = self.card('cut,diecut,design,print,making')
        self.assertContains(self.client.get(reverse('erp:jobcard_detail', args=[card.pk])), 'rt-chip now')
        self.assertContains(self.client.get(reverse('erp:jobcard_print', args=[card.pk])),
                            '1. Cutting → 2. Die cutting → 3. Designing → 4. Printing → 5. Cover making')
        self.assertContains(page, 'Cover making')                       # nav bar


class JobCardLayoutTests(TestCase):
    """Master > Product types: job card layout (order, names, Show / Hide) and Work order for any type."""
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('ravi', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45124', permission=UserProfile.FULL)
        self.client.force_login(self.user)

    def test_layout_saved_from_master(self):
        """Master > Job card layout: per Product type + Job type, else the type's All job types layout."""
        import json
        from ..models import JobCardLayout, JobType
        multi = ProductType.objects.get(name='Multi colour offset')
        kind, other = JobType.objects.get(name='Bill book / Pad'), JobType.objects.get(name='Calendar')
        JobCardLayout.objects.filter(product_type=multi).delete()       # start with no saved layout
        layout = {'header': {'rows': [{'key': 'plate_type', 'label': 'Plate', 'show': True},
                                      {'key': 'print_colour', 'label': '', 'show': True},
                                      {'key': 'bogus', 'show': True}]},
                  'cols': {'rows': [{'key': 'size', 'label': ' Cut size ', 'show': True},
                                    {'key': 'job', 'label': '', 'show': False},          # must show
                                    {'key': 'gsm', 'label': 'GSM', 'show': False}]}}
        url = reverse('erp:jc_layout')
        self.assertContains(self.client.get(url), 'Pick the <b>Product type</b>')
        page = self.client.get(url, {'type': multi.pk, 'kind': kind.pk})
        self.assertContains(page, 'data-jc-layout')
        self.assertContains(page, 'showing the usual boxes')
        self.client.post(url, {'type': multi.pk, 'kind': kind.pk, 'layout': json.dumps(layout)})
        lay = JobCardLayout.objects.get(product_type=multi, job_type=kind).rows()
        self.assertEqual([r['key'] for r in lay['header']], ['plate_type', 'print_colour', 'processing_type', 'plate_kind'])
        self.assertEqual(lay['header'][0]['label'], 'Plate')
        self.assertEqual([(r['key'], r['label'], r['show']) for r in lay['cols'][:3]],
                         [('size', 'Cut size', True), ('job', '', True), ('gsm', '', False)])
        # All job types of the product type: used by a job type with no layout of its own
        self.client.post(url, {'type': multi.pk, 'layout': json.dumps({'cols': {'rows': [{'key': 'gsm', 'show': False}]}})})
        self.assertFalse(JobCardLayout.for_card(multi, other).shows('gsm'))
        self.assertTrue(JobCardLayout.for_card(multi, kind).shows('print_colour'))
        self.assertContains(self.client.get(url, {'type': multi.pk, 'kind': other.pk}), 'All job types. Save to give')
        form = self.client.get(reverse('erp:jobcard_create')).context['form']
        self.assertEqual(form.layout_map()[f'{multi.pk}:{kind.pk}']['cols'][0], ['size', 'Cut size', True])
        self.assertIn(f'{multi.pk}:', form.layout_map())
        form = JobCardForm()                                  # Print colour shown for this pair only
        form.cleaned_data = {'product_type': multi, 'job_kind': kind, 'print_colour': 'double'}
        self.assertEqual(form.clean()['print_colour'], 'double')
        form.cleaned_data = {'product_type': multi, 'job_kind': other, 'print_colour': 'double'}
        self.assertEqual(form.clean()['print_colour'], '')
        self.client.post(url, {'type': multi.pk, 'kind': kind.pk, 'reset': '1'})   # back to All job types
        self.assertFalse(JobCardLayout.objects.filter(product_type=multi, job_type=kind).exists())
        # Product type page: no layout editor; Work order still there
        page = self.client.get(reverse('erp:master_edit', args=['product-types', multi.pk]))
        self.assertNotContains(page, 'data-jc-layout')
        data = {f.html_name: f.value() for f in page.context['form'] if f.value() is not None}
        data.update({'jc_route': 'True', 'route_default': 'print,cut,making'})
        self.client.post(reverse('erp:master_edit', args=['product-types', multi.pk]), data)
        multi.refresh_from_db()
        self.assertEqual((multi.jc_route, multi.route_default), (True, 'print,cut,making'))
        self.assertEqual(self.client.get(reverse('erp:jobcard_create')).context['form'].route_types()[str(multi.pk)],
                         'print,cut,making')

    def test_work_order_for_offset(self):
        multi = ProductType.objects.get(name='Multi colour offset')
        multi.jc_route = True
        multi.save()
        form = JobCardForm()
        form.cleaned_data = {'product_type': multi, 'route': 'print,cut', 'cut_after': True, 'print_colour': 'none'}
        data = form.clean()
        self.assertEqual((data['route'], data['cut_after'], data['print_colour']), ('print,cut', False, ''))
        card = JobCard.objects.create(customer=JobCard.objects.first().customer, job='Bill book', planned_qty=10,
                                      product_type=multi, route='print,cut')
        card.stage = JobCard.DESIGNING
        card.save()
        self.assertEqual(card.stage, JobCard.READY)                 # no design step: straight to printing


class CutSizeTests(TestCase):
    """Master > Cutting sizes and the job card's Cutting size (Multi / Single colour offset)."""
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('ravi', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45124', permission=UserProfile.FULL)
        self.client.force_login(self.user)

    def test_cutting_sizes(self):
        from ..models import CutSize
        self.assertEqual(list(CutSize.objects.values_list('name', 'ups'))[:3], [('1/1', 1), ('1/2', 2), ('1/3', 3)])
        self.assertTrue(CutSize.objects.filter(name='1/6 wall size', ups=6).exists())
        self.assertContains(self.client.get(reverse('erp:master_list', args=['cut-sizes']) + '?q=1/32'), '1/32')
        multi, cover = ProductType.objects.get(name='Multi colour offset'), ProductType.objects.get(name='Cover')
        self.assertTrue(multi.jc_cut_size and not cover.jc_cut_size)
        eighth = CutSize.objects.get(name='1/8')
        page = self.client.get(reverse('erp:jobcard_create'))
        self.assertContains(page, 'id="jcCutCalc"')
        self.assertEqual(page.context['form'].cut_size_map()[str(eighth.pk)], [8, 2])
        form = JobCardForm()
        form.cleaned_data = {'product_type': cover, 'cut_size': eighth, 'print_colour': 'none'}
        self.assertIsNone(form.clean()['cut_size'])                 # Cover: no cutting size
        form.cleaned_data = {'product_type': multi, 'cut_size': eighth, 'cut_after': True}
        self.assertIsNone(form.clean()['cut_size'])                 # only for cutting before printing
        form.cleaned_data = {'product_type': multi, 'cut_size': eighth, 'cut_before': True}
        self.assertEqual(form.clean()['cut_size'], eighth)
        card = JobCard.objects.create(customer=JobCard.objects.first().customer, job='Bill book', planned_qty=1001,
                                      product_type=multi, cut_size=eighth)
        self.assertEqual(card.cut_sheets, 126)
        self.assertContains(self.client.get(reverse('erp:jobcard_print', args=[card.pk])), '1/8 (8 pieces / sheet)')


class GsmUnitTests(TestCase):
    """Paper details GSM: number + unit (gsm / kg / micron), saved as one text."""
    def test_gsm_widget(self):
        from ..forms.production import GsmWidget
        w = GsmWidget()
        self.assertEqual(w.value_from_datadict({'gsm_0': '80', 'gsm_1': 'gsm'}, {}, 'gsm'), '80 gsm')
        self.assertEqual(w.value_from_datadict({'gsm_0': '21', 'gsm_1': 'kg'}, {}, 'gsm'), '21 kg')
        self.assertEqual(w.value_from_datadict({'gsm_0': '', 'gsm_1': 'kg'}, {}, 'gsm'), '')
        self.assertEqual(w.decompress('21 kg'), ['21', 'kg'])
        self.assertEqual(w.decompress('80'), ['80', 'gsm'])
        self.assertEqual(w.decompress('60 gsm + carbonless'), ['60 gsm + carbonless', 'gsm'])   # old text kept
