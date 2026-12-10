"""Main toolkit: the ERP gives the SAME numbers as the Printing Press Toolkit PDF
for its sample data, and every screen loads.
"""
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from ..calc import reports
from ..calc.costing import calculate
from ..forms.costing import CostingForm
from ..models import (BusinessSettings, CostComponent, Customer, Department, JobOrder, Payment, Product, StockItem,
                      UserProfile)
from ..utils import amount_in_words, format_inr
from .helpers import AS_ON


def rupees(value):
    return format_inr(value)


class UtilsTests(TestCase):
    def test_indian_format(self):
        self.assertEqual(format_inr(244740.41), '2,44,740')
        self.assertEqual(format_inr(1070389), '10,70,389')
        self.assertEqual(format_inr(12345678.5), '1,23,45,679')
        self.assertEqual(format_inr(9345.6, 2), '9,345.60')
        self.assertEqual(format_inr(-0.2), '0')

    def test_amount_in_words(self):
        self.assertEqual(amount_in_words(Decimal('9345.60')), 'Rupees Nine Thousand Three Hundred Forty Six Only')
        self.assertEqual(amount_in_words(1187762), 'Rupees Eleven Lakh Eighty Seven Thousand Seven Hundred Sixty Two Only')
        self.assertEqual(amount_in_words(250000000), 'Rupees Twenty Five Crore Only')


class CostingTests(TestCase):
    """The brochure example on the Print Costing page of the PDF."""

    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)  # adds the 4 extra components

    def test_sample_brochure(self):
        form = CostingForm(data=CostingForm.initial_values())
        self.assertTrue(form.is_valid(), form.errors)
        r = calculate(form.calc_input())
        expected = {
            'sheets': '2,650', 'impressions': '5,300', 'paper': '8,465', 'plates': '2,800', 'printing': '4,416',
            'lamination': '0', 'finishing': '1,850', 'design_delivery': '800', 'overhead': '2,746',
            'extras_total': '9,130', 'total_cost': '30,207', 'price': '39,270', 'rate_per_1000': '7,854',
            'gst': '7,069', 'total_with_gst': '46,338', 'profit': '9,062',
        }
        for key, value in expected.items():
            self.assertEqual(rupees(r[key]), value, key)
        self.assertEqual(format_inr(r['paper_kg'], 1), '92.0')
        self.assertEqual(format_inr(r['rate_per_copy'], 2), '7.85')
        self.assertEqual([rupees(e['cost']) for e in r['extras']], ['1,750', '3,000', '3,180', '1,200'])
        self.assertEqual(r['quote_line'], 'Brochure A4, 4 colour both sides: 5,000 copies, 130 gsm, 4 colour, '
                                          'Rs 7.85 per copy, total Rs 39,270 + GST')


class SampleDataTests(TestCase):
    """Dashboard, Payments and Customer Dues match the PDF (as on 01-Dec-2026)."""

    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        s = BusinessSettings.load()
        s.as_on_date = AS_ON
        s.save()

    def test_counts(self):
        self.assertEqual(Customer.objects.count(), 12)
        self.assertEqual(JobOrder.objects.count(), 46)
        self.assertEqual(Payment.objects.count(), 53)

    def test_job_row(self):
        job = reports.jobs_with_received().get(job_no='PR-0101')
        self.assertEqual(rupees(job.amount), '25,160')
        self.assertEqual(rupees(job.total), '29,689')
        self.assertEqual(rupees(job.profit), '8,410')
        self.assertEqual(rupees(job.received), '14,844')
        self.assertEqual(rupees(job.balance), '14,845')
        self.assertEqual(rupees(reports.jobs_with_received().get(job_no='PR-0137').balance), '0')  # quote

    def test_summary(self):
        s = reports.summary()
        self.assertEqual(rupees(s['orders_this_month']), '0')
        self.assertEqual(rupees(s['received_this_month']), '19,062')
        self.assertEqual(rupees(s['received_last_month']), '2,06,343')
        self.assertEqual(rupees(s['balance_to_collect']), '2,44,740')
        self.assertEqual(rupees(s['profit_this_month']), '0')
        self.assertEqual(s['open_now'], 12)
        self.assertEqual(s['quotes_waiting'], 3)
        self.assertEqual(s['receipts_count'], 53)

    def test_last_six_months(self):
        s = reports.summary()
        rows, totals = reports.last_six_months(s['jobs'], s['today'])
        self.assertEqual([rupees(r['orders']) for r in rows],
                         ['1,93,774', '1,01,997', '3,59,174', '62,977', '3,52,467', '0'])
        self.assertEqual([rupees(r['received']) for r in rows],
                         ['1,73,186', '1,01,997', '2,21,553', '1,03,508', '2,06,343', '19,062'])
        self.assertEqual([rupees(r['profit']) for r in rows],
                         ['60,433', '27,862', '96,709', '15,260', '1,07,837', '0'])
        self.assertEqual(rupees(totals['orders']), '10,70,389')
        self.assertEqual(rupees(totals['received']), '8,25,648')
        self.assertEqual(rupees(totals['profit']), '3,08,101')

    def test_jobs_by_status(self):
        rows, totals = reports.jobs_by_status(reports.summary()['jobs'])
        got = {r['label']: (r['count'], rupees(r['value'])) for r in rows}
        self.assertEqual(got['Quote'], (3, '94,211'))
        self.assertEqual(got['Confirmed'], (5, '1,10,545'))
        self.assertEqual(got['In work'], (7, '1,37,942'))
        self.assertEqual(got['Delivered'], (31, '8,21,902'))
        self.assertEqual((totals['count'], rupees(totals['value'])), (46, '11,64,600'))

    def test_customer_dues(self):
        d = reports.customer_dues()
        t = d['totals']
        self.assertEqual(rupees(t['balance']), '2,44,740')
        self.assertEqual(rupees(t['billed']), '10,70,389')
        self.assertEqual(rupees(t['received']), '8,25,648')
        self.assertEqual(t['with_dues'], 6)
        self.assertEqual(t['jobs'], 43)
        rows = {r['customer'].name: r for r in d['rows']}
        deepak = rows['Deepak Medical Agency']
        self.assertEqual((deepak['jobs'], rupees(deepak['billed']), rupees(deepak['received']), rupees(deepak['balance'])),
                         (5, '2,05,090', '1,05,050', '1,00,040'))
        self.assertEqual([rupees(v) for v in deepak['monthly']], ['0', '3,162', '1,87,762', '4,584', '9,582', '0'])
        self.assertFalse(rows['Om Builders']['has_due'])  # paid in full (GST paise ignored)

    def test_invoice_pr0144(self):
        job = reports.jobs_with_received().get(job_no='PR-0144')
        self.assertEqual(format_inr(job.total, 2), '9,345.60')
        self.assertEqual(format_inr(job.balance, 2), '6,541.60')
        self.assertEqual(amount_in_words(job.total), 'Rupees Nine Thousand Three Hundred Forty Six Only')


class ScreenTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.staff = User.objects.create_user('owner', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.staff, mobile='98260 45123', permission=UserProfile.FULL)
        self.client.force_login(self.staff)
        self.job = JobOrder.objects.get(job_no='PR-0144')
        self.customer = self.job.customer
        self.payment = self.job.payments.first()

    def test_every_screen_returns_200(self):
        urls = [
            reverse('erp:dashboard'), reverse('erp:costing'), reverse('erp:job_list'), reverse('erp:job_create'),
            reverse('erp:job_detail', args=[self.job.pk]), reverse('erp:job_edit', args=[self.job.pk]),
            reverse('erp:job_delete', args=[self.job.pk]), reverse('erp:payment_list'),
            reverse('erp:payment_create'), reverse('erp:payment_create') + f'?job={self.job.pk}',
            reverse('erp:payment_edit', args=[self.payment.pk]), reverse('erp:dues'),
            reverse('erp:customer_list'), reverse('erp:customer_create'),
            reverse('erp:customer_edit', args=[self.customer.pk]), reverse('erp:print_desk'),
            reverse('erp:settings'), reverse('erp:job_list') + '?status=quote&q=card&page=1',
            reverse('erp:payment_list') + '?mode=UPI',
        ] + [reverse('erp:print_doc', args=[self.job.pk, doc]) for doc in ('quotation', 'invoice', 'challan', 'jobcard')]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_invoice_content(self):
        html = self.client.get(reverse('erp:print_doc', args=[self.job.pk, 'invoice'])).content.decode()
        for text in ['TAX INVOICE', 'Jain Traders', 'PR-0144', '₹9,345.60', '₹6,541.60',
                     'Rupees Nine Thousand Three Hundred Forty Six Only']:
            self.assertIn(text, html)

    def test_costing_json(self):
        params = CostingForm.initial_values()
        params['format'] = 'json'
        data = self.client.get(reverse('erp:costing'), params).json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['result']['price'], '₹39,270')
        self.assertIn('price=39270', data['result']['job_url'])
        self.assertIn('gsm=130', data['result']['job_url'])          # GSM goes to its own box
        self.assertNotIn('paper=', data['result']['job_url'])
        form = self.client.get(data['result']['job_url']).context['form']
        self.assertEqual(str(form.initial['gsm']), '130')

    def test_create_job_and_payment(self):
        item = Product.objects.create(name='Visiting cards', size='3.5 x 2 inch', sale_rate=Decimal('1.50'))
        response = self.client.post(reverse('erp:job_create'), {
            'date': '2026-12-01', 'customer': self.customer.pk, 'item': item.pk, 'size': '3.5 x 2 inch',
            'paper': 'Art card', 'gsm': '300', 'quantity': 1000, 'price': '1500', 'gst_percent': '18', 'cost': '900',
            'status': 'confirmed',
        })
        job = JobOrder.objects.get(job_no='PR-0147')  # next number after the samples
        self.assertRedirects(response, reverse('erp:job_detail', args=[job.pk]))
        self.assertEqual(job.total, Decimal('1770.00'))
        self.assertEqual((job.item, job.job), (item, 'Visiting cards'))

        self.client.post(reverse('erp:payment_create'), {
            'date': '2026-12-01', 'job': job.pk, 'amount': '770', 'mode': 'UPI', 'note': 'Advance',
        })
        self.assertEqual(reports.jobs_with_received().get(pk=job.pk).balance, Decimal('1000.00'))

    def test_list_footer_view_pages_columns_export(self):
        url = reverse('erp:job_list')
        total = JobOrder.objects.count()
        page = self.client.get(url + '?per_page=10&q=a&page=2')
        p = page.context['page']
        self.assertEqual((len(p.object_list), p.number, p.per_page), (10, 2, '10'))
        html = page.content.decode()
        for text in ('data-list-foot', 'data-per-page', 'data-cols-pop', 'data-export="csv"', 'data-export="print"',
                     'aria-current="page">2<', '<option value="10" selected>', 'name="q" value="a"'):
            self.assertIn(text, html)
        self.assertIn('href="?per_page=10&amp;q=a&amp;page=3"', html)   # page links keep the search and View
        self.assertNotIn('name="page"', html)
        everything = self.client.get(url + '?per_page=all').context['page']
        self.assertEqual((len(everything.object_list), everything.has_other_pages()), (total, False))
        self.assertEqual(self.client.get(url + '?per_page=7').context['page'].per_page, '10')   # unknown -> 10 (the default)
        for name in ('erp:payment_list', 'erp:lead_list', 'erp:customer_list', 'erp:jobcard_list',
                     'erp:purchase_list', 'erp:stock_movement_list'):
            with self.subTest(name=name):
                self.assertContains(self.client.get(reverse(name) + '?per_page=25'), 'data-list-foot')
        self.assertContains(self.client.get(reverse('erp:master_list', args=['machines'])), 'data-list-foot')

    def test_job_is_picked_from_items(self):
        item = Product.objects.create(name='Wedding card', size='7 x 5', paper='Art card', gsm=300,
                                      sale_rate=Decimal('12'), gst_percent=Decimal('12'))
        Product.objects.create(name='Old design', is_active=False)
        page = self.client.get(reverse('erp:job_create') + '?job=wedding card')
        html = page.content.decode()
        self.assertEqual(page.context['form'].initial['item'], item.pk)  # costing / lead name matched
        self.assertIn('data-fill-select', html)
        self.assertIn('<option value="Maplitho">Maplitho</option>', html)     # Paper is a dropdown of the list
        self.assertIn('<option value="" selected>Select paper</option>', html)
        self.assertEqual(page.context['form'].fields['item'].widget.details[str(item.pk)],
                         {'size': '7 x 5', 'paper': 'Art card', 'gsm': 300, 'price_list': [], 'extra_qty': '', 'extra_price': '',
                          'sale_rate': '12.00',
                          'gst_percent': '12.00'})
        self.assertIn('data-fill="{&quot;size&quot;: &quot;7 x 5&quot;', html)
        self.assertNotIn('quickAdd', html)  # no "+" here: items are added from Master Data -> Items
        self.assertNotIn('Old design', html)  # only items "In use"
        data = {'date': '2026-12-01', 'customer': self.customer.pk, 'quantity': 500, 'price': '6000',
                'gst_percent': '12', 'cost': '0'}
        self.assertIn('item', self.client.post(reverse('erp:job_create'), data).context['form'].errors)
        self.client.post(reverse('erp:job_create'), dict(data, item=item.pk))
        job = JobOrder.objects.get(item=item)
        self.assertEqual(job.job, 'Wedding card')
        listing = self.client.get(reverse('erp:job_list') + f'?item={item.pk}')
        self.assertEqual([j.pk for j in listing.context['page']], [job.pk])
        # an old job typed before Items keeps its text when saved without an item
        old = JobOrder.objects.exclude(pk=job.pk).first()
        edit = reverse('erp:job_edit', args=[old.pk])
        self.assertContains(self.client.get(edit), 'old job, not linked to an item')
        self.client.post(edit, {'date': old.date.isoformat(), 'customer': old.customer_id, 'quantity': old.quantity,
                                'price': old.price, 'gst_percent': old.gst_percent, 'cost': old.cost})
        old_job = old.job
        old.refresh_from_db()
        self.assertEqual((old.item, old.job), (None, old_job))

    def test_price_list_on_items(self):
        url = reverse('erp:master_create', args=['items'])
        base = {'name': 'Bill book', 'colours': 'single', 'sides': 'single', 'unit': 'book', 'gst_percent': '18',
                'order': '0'}
        bad = self.client.post(url, dict(base, price_list_qty=['100', ''], price_list_price=['', '']))
        self.assertIn('price_list', bad.context['form'].errors)
        self.client.post(url, dict(base, price_list_qty=['1000', '100', ''], price_list_price=['1000', '450', '']))
        item = Product.objects.get(name='Bill book')
        self.assertEqual(item.price_list, [[100, '450.00'], [1000, '1000.00']])
        self.assertEqual([item.price_for(q) for q in (50, 100, 101, 1000, 2000)],
                         [Decimal('450.00'), Decimal('450.00'), Decimal('1000.00'), Decimal('1000.00'), Decimal('2000')])
        self.assertContains(self.client.get(reverse('erp:master_edit', args=['items', item.pk])), 'value="450.00"')
        # The press's way: first 1000 copies ₹2400, every extra 1000 copies ₹450 (part of 1000 = full 1000)
        press = Product.objects.create(name='Notice', price_list=[[1000, '2400.00']], extra_qty=1000,
                                       extra_price=Decimal('450'))
        self.assertEqual([press.price_for(q) for q in (500, 1000, 1500, 2000, 3000)],
                         [Decimal('2400.00'), Decimal('2400.00'), Decimal('2850.00'), Decimal('2850.00'),
                          Decimal('3300.00')])
        half = self.client.post(url, dict(base, name='Half', extra_qty='1000', price_list_qty=[''], price_list_price=['']))
        self.assertEqual(set(half.context['form'].errors), {'extra_price'})
        # A job order left without a price takes it from the price list
        self.client.post(reverse('erp:job_create'), {'date': '2026-12-01', 'customer': self.customer.pk,
                                                     'item': item.pk, 'quantity': 300, 'price': '',
                                                     'gst_percent': '18', 'cost': '0'})
        job = JobOrder.objects.get(item=item)
        self.assertEqual((job.price, job.amount, job.rate), (Decimal('1000.00'), Decimal('1000.00'), Decimal('3.33')))
        self.assertContains(self.client.get(reverse('erp:job_detail', args=[job.pk])), 'for 300 copies')
        # No price list and no sale rate: the price must be typed
        plain = Product.objects.create(name='Plain job')
        r = self.client.post(reverse('erp:job_create'), {'date': '2026-12-01', 'customer': self.customer.pk,
                                                         'item': plain.pk, 'quantity': 10, 'price': '',
                                                         'gst_percent': '18', 'cost': '0'})
        self.assertIn('price', r.context['form'].errors)

    def test_settings_save(self):
        response = self.client.get(reverse('erp:settings'))
        form = response.context['form']
        data = {}
        for f in form:
            if f.name != 'logo':
                data[f.html_name] = f.value() if f.value() is not None else ''
        data['s-business_name'] = 'GLOBAL PRINTERS'
        data['s-paper_rate_per_kg'] = '95'
        response = self.client.post(reverse('erp:settings'), data)
        self.assertRedirects(response, reverse('erp:settings'))
        self.assertEqual(BusinessSettings.load().paper_rate_per_kg, Decimal('95'))
        self.assertEqual(CostComponent.objects.count(), 4)

    def test_business_logo(self):
        import tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        page = self.client.get(reverse('erp:settings'))
        self.assertContains(page, 'multipart/form-data')
        self.assertContains(page, '/static/assets/images/logo.png')   # built-in logo until one is uploaded
        data = {f.html_name: f.value() if f.value() is not None else '' for f in page.context['form'] if f.name != 'logo'}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as media, override_settings(MEDIA_ROOT=media):
            bad = SimpleUploadedFile('logo.gif', b'GIF89a', content_type='image/gif')
            self.assertIn('logo', self.client.post(reverse('erp:settings'), dict(data, **{'s-logo': bad}))
                          .context['form'].errors)
            png = SimpleUploadedFile('my-logo.png', b'\x89PNG\r\n\x1a\nfake', content_type='image/png')
            self.client.post(reverse('erp:settings'), dict(data, **{'s-logo': png}))
            biz = BusinessSettings.load()
            self.assertTrue(biz.logo.name.startswith('business/my-logo'))
            self.assertContains(self.client.get(reverse('erp:job_list')), biz.logo.url)          # header
            self.assertContains(self.client.get(reverse('erp:print_doc', args=[self.job.pk, 'invoice'])), biz.logo.url)
            # Remove tick puts the built-in logo back
            self.client.post(reverse('erp:settings'), dict(data, **{'s-logo-clear': 'on'}))
            self.assertFalse(BusinessSettings.load().logo)

    def test_customer_with_jobs_cannot_be_deleted(self):
        self.client.post(reverse('erp:customer_delete', args=[self.customer.pk]))
        self.assertTrue(Customer.objects.filter(pk=self.customer.pk).exists())

    def test_change_status_from_list(self):
        url = reverse('erp:job_status', args=[self.job.pk])
        self.assertContains(self.client.get(reverse('erp:job_list')), f'action="{url}"')
        quotes_before = JobOrder.objects.filter(status=JobOrder.QUOTE).count()

        # From the list (JavaScript): JSON answer with the new KPI figures
        data = self.client.post(url, {'status': 'quote'}, HTTP_ACCEPT='application/json').json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['label'], 'Quote')
        self.assertEqual(data['balance'], '₹0')  # a quote is not billed
        self.assertEqual(data['kpis']['quotes_waiting'], str(quotes_before + 1))

        # Without JavaScript: normal form post goes back to the list
        response = self.client.post(url, {'status': 'delivered', 'next': '/erp/jobs/?status=quote'})
        self.assertRedirects(response, '/erp/jobs/?status=quote')
        self.job.refresh_from_db()
        self.assertEqual(self.job.status, 'delivered')

        # Bad status is refused
        self.assertEqual(self.client.post(url, {'status': 'xyz'}, HTTP_ACCEPT='application/json').status_code, 400)


class UserManagementTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser('karthi', 'owner@example.com', 'Str0ng-Pass-123')
        self.client.force_login(self.owner)

    def form_data(self, **overrides):
        self.production, _ = Department.objects.get_or_create(name='Production')
        self.finishing, _ = Department.objects.get_or_create(name='Finishing')
        data = {
            'full_name': 'Ravi Kumar', 'emp_no': 'EMP-001', 'email': 'ravi@example.com', 'mobile': '98765 43210',
            'department': self.production.pk, 'section': 'Offset', 'role': 'Press Operator', 'permission': 'staff',
            'live_track': 'enabled', 'checkin_type': 'office', 'username': 'ravi',
            'password': 'Press-Room-2026', 'confirm_password': 'Press-Room-2026', 'is_active': 'on',
        }
        data.update(overrides)
        return data

    def test_pages_load(self):
        for url in (reverse('erp:user_list'), reverse('erp:user_create'),
                    reverse('erp:user_edit', args=[self.owner.pk]), reverse('erp:user_list') + '?permission=full&q=k'):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_create_user_and_login(self):
        response = self.client.post(reverse('erp:user_create'), self.form_data())
        self.assertRedirects(response, reverse('erp:user_list'))
        ravi = User.objects.get(username='ravi')
        self.assertTrue(ravi.is_staff)
        self.assertEqual(ravi.first_name, 'Ravi Kumar')
        self.assertEqual(ravi.erp_profile.permission, 'staff')
        self.assertEqual(ravi.erp_profile.emp_no, 'EMP-001')
        self.assertContains(self.client.get(reverse('erp:user_list')), 'Ravi Kumar')

        self.client.logout()
        self.assertTrue(self.client.login(username='ravi', password='Press-Room-2026'))
        self.assertEqual(self.client.get(reverse('erp:job_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('erp:user_list')).status_code, 403)  # staff: no Users page
        self.assertEqual(self.client.get(reverse('erp:settings')).status_code, 403)

    def test_validation(self):
        response = self.client.post(reverse('erp:user_create'), self.form_data(
            confirm_password='different', username='karthi', mobile='123', full_name=''))
        errors = response.context['form'].errors
        self.assertIn('confirm_password', errors)
        self.assertIn('username', errors)
        self.assertIn('mobile', errors)
        self.assertIn('full_name', errors)
        self.assertFalse(User.objects.filter(email='ravi@example.com').exists())

    def test_view_only_cannot_save(self):
        self.client.post(reverse('erp:user_create'), self.form_data(permission='view'))
        self.client.logout()
        self.client.login(username='ravi', password='Press-Room-2026')
        self.assertEqual(self.client.get(reverse('erp:customer_list')).status_code, 200)
        response = self.client.post(reverse('erp:customer_create'), {'name': 'Test Co'})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Customer.objects.filter(name='Test Co').exists())

    def test_edit_keeps_password_when_blank(self):
        self.client.post(reverse('erp:user_create'), self.form_data())
        ravi = User.objects.get(username='ravi')
        response = self.client.post(reverse('erp:user_edit', args=[ravi.pk]), self.form_data(
            password='', confirm_password='', department=self.finishing.pk, is_active=''))
        self.assertRedirects(response, reverse('erp:user_list'))
        ravi.refresh_from_db()
        self.assertEqual(ravi.erp_profile.department, self.finishing)
        self.assertFalse(ravi.is_active)
        self.assertTrue(ravi.check_password('Press-Room-2026'))

    def test_department_list_and_quick_add(self):
        self.assertEqual(self.client.get(reverse('erp:master_list', args=['departments'])).status_code, 200)
        self.client.post(reverse('erp:master_create', args=['departments']),
                         {'name': 'Pre-press', 'order': 1, 'is_active': 'on'})
        self.assertTrue(Department.objects.filter(name='Pre-press').exists())
        r = self.client.post(reverse('erp:master_quick_add', args=['departments']), {'name': 'Binding'})
        self.assertTrue(r.json()['ok'])
        page = self.client.get(reverse('erp:user_create'))
        self.assertContains(page, 'Binding')
        self.assertContains(page, reverse('erp:master_quick_add', args=['departments']))

    def test_cannot_lock_yourself_out(self):
        response = self.client.post(reverse('erp:user_edit', args=[self.owner.pk]), self.form_data(
            username='karthi', email='owner@example.com', permission='view', is_active='',
            password='', confirm_password=''))
        errors = response.context['form'].errors
        self.assertIn('permission', errors)
        self.assertIn('is_active', errors)


class AccessTests(TestCase):
    def test_root_opens_erp(self):
        self.assertRedirects(self.client.get('/'), reverse('erp:dashboard'), target_status_code=302)

    def test_login_and_register_pages_load(self):
        for name in ('login', 'register'):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_register_creates_user_waiting_for_access(self):
        response = self.client.post(reverse('register'), {
            'username': 'newstaff', 'password1': 'Str0ng-Pass-123', 'password2': 'Str0ng-Pass-123',
        })
        self.assertRedirects(response, reverse('erp:dashboard'), target_status_code=403)
        self.assertFalse(User.objects.get(username='newstaff').is_staff)

    def test_login_and_logout(self):
        User.objects.create_user('tester', password='Str0ng-Pass-123', is_staff=True)
        response = self.client.post(reverse('login'), {'username': 'tester', 'password': 'Str0ng-Pass-123'})
        self.assertRedirects(response, reverse('erp:dashboard'))
        self.assertContains(self.client.get(reverse('erp:dashboard')), 'tester')

        self.assertEqual(self.client.get(reverse('logout')).status_code, 405)  # POST only
        self.assertRedirects(self.client.post(reverse('logout')), reverse('login'))

    def test_logged_out_goes_to_login(self):
        response = self.client.get(reverse('erp:dashboard'))
        self.assertRedirects(response, reverse('login') + '?next=' + reverse('erp:dashboard'))

    def test_non_staff_sees_waiting_page(self):
        user = User.objects.create_user('newuser', password='Str0ng-Pass-123')
        self.client.force_login(user)
        response = self.client.get(reverse('erp:job_list'))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'Waiting for access', status_code=403)


class DepartmentRightsTests(TestCase):
    """Master Data -> Department rights: module -> group -> page -> View / Create / Update / Delete / Status."""
    def setUp(self):
        self.owner = User.objects.create_superuser('owner', 'owner@example.com', 'Str0ng-Pass-123')
        self.dept = Department.objects.create(name='Press room')
        self.staff = User.objects.create_user('ravi', password='Str0ng-Pass-123', is_staff=True, first_name='Ravi')
        UserProfile.objects.create(user=self.staff, mobile='9876543210', permission=UserProfile.STAFF,
                                   department=self.dept)

    def save_rights(self, ticks, **extra):
        """Owner saves rights: ticks = ['job_orders:view', ...]."""
        self.client.force_login(self.owner)
        data = {'department': self.dept.pk, 'mode': 'department', 'r': ticks}
        data.update(extra)
        response = self.client.post(reverse('erp:rights'), data)
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.staff)

    def test_page_shows_modules_and_defaults(self):
        self.client.force_login(self.owner)
        page = self.client.get(reverse('erp:rights') + f'?department={self.dept.pk}')
        for text in ('Master Creation', 'Finance &amp; Accounts', 'People and access', 'User creation',
                     'Find a page', 'Not set yet', 'value="job_orders:status"'):
            self.assertContains(page, text)
        self.assertContains(page, 'value="job_orders:create" data-act="create" checked')
        self.assertNotContains(page, 'value="users:create" data-act="create" checked')  # Master Data is off by default

    def test_default_rights_like_before(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('erp:job_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('erp:user_list')).status_code, 403)
        self.assertEqual(self.client.get(reverse('erp:master_list', args=['machines'])).status_code, 403)
        r = self.client.post(reverse('erp:master_quick_add', args=['positions']), {'name': 'Owner'},
                             HTTP_ACCEPT='application/json')
        self.assertTrue(r.json()['ok'])  # the "+" on the lead form still works

    def test_actions_are_checked(self):
        self.save_rights(['customers:view', 'customers:create', 'job_orders:view', 'm_machines:view'])
        self.assertEqual(self.client.get(reverse('erp:customer_list')).status_code, 200)
        self.client.post(reverse('erp:customer_create'), {'name': 'Test Co'})
        self.assertTrue(Customer.objects.filter(name='Test Co').exists())
        cust = Customer.objects.get(name='Test Co')
        self.assertEqual(self.client.get(reverse('erp:customer_edit', args=[cust.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse('erp:customer_edit', args=[cust.pk]), {'name': 'X'}).status_code, 403)
        self.assertEqual(self.client.get(reverse('erp:customer_delete', args=[cust.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse('erp:payment_list')).status_code, 403)
        self.assertEqual(self.client.get(reverse('erp:master_list', args=['machines'])).status_code, 200)
        self.assertEqual(self.client.get(reverse('erp:master_create', args=['machines'])).status_code, 403)

    def test_menu_follows_rights(self):
        self.save_rights(['job_orders:view', 'm_machines:view'])
        page = self.client.get(reverse('erp:job_list'))
        self.assertNotContains(page, reverse('erp:payment_list'))
        self.assertNotContains(page, reverse('erp:stock_movement_list'))
        self.assertContains(page, reverse('erp:master_list', args=['machines']))
        self.assertNotContains(page, reverse('erp:user_list'))
        self.dept.refresh_from_db()
        self.assertTrue(self.dept.rights_summary.startswith('2/'))

    def test_everything_unticked_is_kept(self):
        self.save_rights([])
        self.dept.refresh_from_db()
        self.assertTrue(self.dept.rights)
        self.assertEqual(self.client.get(reverse('erp:job_list')).status_code, 403)

    def test_user_rights_override_department(self):
        self.save_rights(['job_orders:view'])
        self.client.force_login(self.owner)
        url = reverse('erp:rights')
        page = self.client.get(url + f'?department={self.dept.pk}&user={self.staff.pk}')
        self.assertContains(page, 'Applies to this user only')
        self.client.post(url, {'department': self.dept.pk, 'mode': 'user', 'user': self.staff.pk,
                               'r': ['payments:view']})
        self.staff.erp_profile.refresh_from_db()
        self.assertEqual(self.staff.erp_profile.rights, {'payments': ['view']})
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('erp:payment_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('erp:job_list')).status_code, 403)
        self.client.force_login(self.owner)
        self.client.post(url, {'department': self.dept.pk, 'mode': 'user', 'user': self.staff.pk, 'reset': '1'})
        self.staff.erp_profile.refresh_from_db()
        self.assertIsNone(self.staff.erp_profile.rights)

    def test_full_access_ignores_rights(self):
        UserProfile.objects.create(user=self.owner, mobile='9876543211', permission=UserProfile.FULL,
                                   department=self.dept)
        self.save_rights([])
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse('erp:payment_list')).status_code, 200)

    def test_staff_cannot_open_rights_page(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('erp:rights')).status_code, 403)


class CustomerFormTests(TestCase):
    """Customer creation: sections like the vendor form, auto code, GSTIN -> PAN, In use."""
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.owner = User.objects.create_superuser('owner', 'o@example.com', 'Str0ng-Pass-123')
        self.client.force_login(self.owner)

    def test_create_customer_with_details(self):
        page = self.client.get(reverse('erp:customer_create'))
        for text in ('Customer creation', 'Contact person', 'Address', 'Rate master', 'Pricing method', 'quickAdd'):
            self.assertContains(page, text)
        self.assertNotIn('code', page.context['form'].fields)
        r = self.client.post(reverse('erp:customer_create'), {
            'name': '  Sri   Bakery ', 'customer_type': 'business', 'contact_person': 'Anand', 'phone': '98260 11201',
            'email': 'anand@example.com', 'city': self._erode().pk, 'pincode': '638003', 'gstin': '33abcde1234f1z5',
            'credit_days': '15', 'credit_limit': '20000', 'is_active': 'on'})
        self.assertRedirects(r, reverse('erp:customer_list'))
        c = Customer.objects.get(name='Sri Bakery')
        self.assertTrue(c.code.startswith('C-'))
        self.assertEqual((c.gstin, c.pan, c.credit_days, c.credit_limit),
                         ('33ABCDE1234F1Z5', 'ABCDE1234F', 15, Decimal('20000')))
        listing = self.client.get(reverse('erp:customer_list') + '?q=' + c.code)
        self.assertContains(listing, 'Sri Bakery')
        self.assertEqual(c.city.name, 'Erode')
        self.assertContains(page, reverse('erp:master_quick_add', args=['cities']))   # City has a "+"
        by_city = self.client.get(reverse('erp:customer_list') + '?q=erode')
        self.assertContains(by_city, 'Sri Bakery')

    def _erode(self):
        from ..models import City
        return City.objects.get_or_create(name='Erode')[0]

    def test_bad_values_refused(self):
        r = self.client.post(reverse('erp:customer_create'), {
            'name': 'Bad Co', 'phone': '123', 'pincode': '12', 'gstin': 'XYZ', 'credit_limit': '-5'})
        errors = r.context['form'].errors
        for name in ('phone', 'pincode', 'gstin', 'credit_limit'):
            self.assertIn(name, errors)
        r = self.client.post(reverse('erp:customer_create'), {'name': 'anand sweets'})  # same name, other case
        self.assertIn('already in your customer list', r.context['form'].errors['name'][0])

    def test_customer_dashboard(self):
        c = Customer.objects.get(name='Jain Traders')
        listing = self.client.get(reverse('erp:customer_list'))
        url = reverse('erp:customer_detail', args=[c.pk])
        self.assertContains(listing, f'href="{url}"')                                  # name opens the dashboard
        self.assertContains(listing, f'href="{reverse("erp:customer_edit", args=[c.pk])}">Edit</a>')
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        jobs = [j for j in reports.jobs_with_received().filter(customer=c) if j.is_billed]
        total = sum((j.total for j in jobs), Decimal('0'))
        received = sum((j.received for j in jobs), Decimal('0'))
        kpi = page.context['kpi']
        self.assertEqual((kpi['total'], kpi['received'], kpi['balance'], kpi['jobs']),
                         (total, received, total - received, len(jobs)))
        self.assertEqual(len(page.context['chart']['months']), 12)
        self.assertTrue(page.context['chart']['line'].startswith('M'))
        dates = [e['date'] for e in page.context['events']]
        self.assertEqual(dates, sorted(dates, reverse=True))                           # activity: newest first
        for text in ('Customer profile', 'Payment health', 'Business, last 12 months', 'Activity', 'data-tabs',
                     'data-tab-panel="jobs"', 'data-tab-panel="payments"', 'cp-avatar', 'JT', '+ Quotation',
                     'Customer details', 'data-tab-panel="details"', 'Tax and credit', 'Credit limit', c.code):
            self.assertContains(page, text)
        labels = [label for _, _, rows in page.context['details'] for label, _, _ in rows]
        for label in ('Customer type', 'Contact person', 'Other phone', 'District', 'State', 'PIN code', 'PAN', 'Notes'):
            self.assertIn(label, labels)                                                # every form field is shown
        empty = Customer.objects.create(name='Brand New Co')
        self.assertContains(self.client.get(reverse('erp:customer_detail', args=[empty.pk])), 'No quotations yet')

    def test_hidden_customer_not_in_job_dropdown(self):
        c = Customer.objects.first()
        self.assertNotIn('is_active', self.client.get(reverse('erp:customer_create')).context['form'].fields)
        url = reverse('erp:customer_active', args=[c.pk])
        self.assertContains(self.client.get(reverse('erp:customer_list')), f'action="{url}"')
        self.assertTrue(self.client.post(url, {'status': 'inactive'}, HTTP_ACCEPT='application/json').json()['ok'])
        c.refresh_from_db()
        self.assertFalse(c.is_active)
        form = self.client.get(reverse('erp:job_create')).context['form']
        self.assertNotIn(c, form.fields['customer'].queryset)
        job = JobOrder.objects.filter(customer=c).first()
        if job:  # a job of a hidden customer still opens with its customer
            form = self.client.get(reverse('erp:job_edit', args=[job.pk])).context['form']
            self.assertIn(c, form.fields['customer'].queryset)
