"""Purchase & Supplier Ledger Kit (expected numbers copied from the kit PDF, as on 02-Dec-2026)."""
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse

from ..calc import purchase as calc
from ..models import BusinessSettings, Purchase, StockItem, Supplier, UserProfile
from ..utils import format_inr

PURCHASE_AS_ON = date(2026, 12, 2)


def money(values):
    return [format_inr(v) for v in values]


class PurchaseTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--purchase', verbosity=0)
        s = BusinessSettings.load()
        s.as_on_date = PURCHASE_AS_ON
        s.save()
        self.bills = calc.all_purchases(PURCHASE_AS_ON)

    def row(self, bill_no):
        return next(x for x in self.bills if x.bill_no == bill_no)

    def test_counts(self):
        self.assertEqual((Supplier.objects.count(), StockItem.objects.count(), Purchase.objects.count()),
                         (7, 10, 48))

    def test_white_columns(self):
        expected = {  # bill: (date, amount, bill total, balance, pay by, status) -- rows of the PDF Purchases page
            'B-8149': (date(2026, 7, 7), '85,344', '1,00,706', '0', date(2026, 8, 6), 'Paid'),
            'B-7054': (date(2026, 7, 9), '81,686', '96,389', '0', date(2026, 7, 16), 'Paid'),
            'B-9829': (date(2026, 11, 13), '5,814', '6,861', '6,861', date(2026, 11, 20), 'Pay now'),
            'B-1318': (date(2026, 11, 15), '3,965', '4,679', '4,679', date(2026, 11, 22), 'Pay now'),
            'B-6565': (date(2026, 11, 19), '60,648', '71,565', '35,783', date(2026, 12, 10), 'Not yet due'),
            'B-5789': (date(2026, 11, 20), '24,000', '28,320', '0', date(2026, 11, 27), 'Paid'),
            'B-6699': (date(2026, 11, 26), '62,529', '73,784', '73,784', date(2026, 12, 17), 'Not yet due'),
            'B-2196': (date(2026, 11, 29), '81,512', '96,184', '48,092', date(2026, 12, 20), 'Not yet due'),
        }
        for bill_no, values in expected.items():
            with self.subTest(bill=bill_no):
                x = self.row(bill_no)
                self.assertEqual((x.date, format_inr(x.amount), format_inr(x.total), format_inr(x.balance), x.pay_by,
                                  x.status), values)

    def test_status_rules(self):
        self.assertEqual(calc.status(Decimal('0.50'), date(2026, 1, 1), PURCHASE_AS_ON), 'Paid')
        self.assertEqual(calc.status(Decimal('0.51'), PURCHASE_AS_ON, PURCHASE_AS_ON), 'Not yet due')  # due today
        self.assertEqual(calc.status(Decimal('1'), date(2026, 12, 1), PURCHASE_AS_ON), 'Pay now')

    def test_kpis(self):
        s = calc.summary()
        self.assertEqual(money([s['bought_this_month'], s['to_pay'], s['pay_now'], s['gst_this_month']]),
                         ['0', '1,69,198', '11,539', '0'])
        self.assertEqual((s['bills_open'], s['suppliers_used'], s['pay_now_bills']), (5, 7, 2))

    def test_supplier_ledger(self):
        b = calc.supplier_ledger(self.bills, PURCHASE_AS_ON)
        self.assertEqual([m.strftime('%b %y') for m in b['months']],
                         ['Jul 26', 'Aug 26', 'Sep 26', 'Oct 26', 'Nov 26', 'Dec 26'])
        self.assertEqual([[r['supplier'].name, r['bills']] + money([r['bought'], r['paid'], r['balance'], r['pay_now']])
                          + money(r['monthly']) for r in b['rows']], [
            ['Paper Mart', 7, '3,09,525', '3,09,525', '0', '0', '1,42,971', '99,842', '23,653', '43,058', '0', '0'],
            ['Malwa Paper Traders', 9, '4,97,067', '3,39,408', '1,57,659', '0',
             '91,851', '87,259', '37,300', '39,124', '2,41,533', '0'],
            ['Ink and Chemical House', 6, '1,39,312', '1,39,312', '0', '0',
             '17,512', '52,740', '50,693', '18,367', '0', '0'],
            ['Plate Makers (CTP)', 7, '1,33,995', '1,27,134', '6,861', '6,861',
             '0', '15,335', '55,230', '28,249', '35,181', '0'],
            ['Lamination Film Store', 7, '3,34,851', '3,34,851', '0', '0',
             '1,29,078', '6,832', '1,32,555', '4,843', '61,543', '0'],
            ['Binding Works', 9, '3,84,020', '3,79,342', '4,679', '4,679',
             '1,96,739', '15,749', '1,09,063', '0', '62,469', '0'],
            ['Board and Duplex Depot', 3, '1,25,661', '1,25,661', '0', '0', '21,877', '11,743', '0', '92,040', '0', '0'],
        ])
        t = b['totals']
        self.assertEqual([t['bills']] + money([t['bought'], t['paid'], t['balance'], t['pay_now']]) + money(t['monthly']),
                         [48, '19,24,430', '17,55,232', '1,69,198', '11,539',
                          '6,00,029', '2,89,501', '4,08,494', '2,25,681', '4,00,726', '0'])

    def test_dashboard_tables(self):
        rows, totals, _ = calc.last_six_months(self.bills, PURCHASE_AS_ON)
        self.assertEqual([(format_inr(r['bought']), format_inr(r['unpaid'])) for r in rows], [
            ('6,00,029', '0'), ('2,89,501', '0'), ('4,08,494', '0'), ('2,25,681', '0'), ('4,00,726', '1,69,198'),
            ('0', '0')])
        self.assertEqual(money([totals['bought'], totals['unpaid']]), ['19,24,430', '1,69,198'])
        fy_start, fy_rows, fy_totals, _ = calc.financial_year(self.bills, PURCHASE_AS_ON, 4)
        self.assertEqual((fy_start, len(fy_rows)), (date(2026, 4, 1), 12))
        self.assertEqual(money([fy_totals['bought'], fy_totals['unpaid']]), ['19,24,430', '1,69,198'])


class PurchaseScreenTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--purchase', verbosity=0)
        s = BusinessSettings.load()
        s.as_on_date = PURCHASE_AS_ON
        s.save()
        self.user = User.objects.create_user('owner', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45123', permission=UserProfile.FULL)
        self.client.force_login(self.user)
        self.bill = Purchase.objects.get(bill_no='B-9829')

    def test_screens(self):
        supplier = Supplier.objects.first()
        for url in [reverse('erp:purchase_list'),
                    reverse('erp:purchase_list') + f'?status=pay_now&supplier={supplier.pk}&q=film&month=2026-11',
                    reverse('erp:purchase_create'), reverse('erp:purchase_edit', args=[self.bill.pk]),
                    reverse('erp:purchase_delete', args=[self.bill.pk]), reverse('erp:supplier_ledger'),
                    reverse('erp:purchase_dashboard'), reverse('erp:master_list', args=['suppliers'])]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_empty_screens(self):
        call_command('erp_sample', '--clear', '--yes', verbosity=0)
        for url in [reverse('erp:purchase_list'), reverse('erp:supplier_ledger'), reverse('erp:purchase_dashboard')]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_status_filter(self):
        counts = {}
        for code in ('pay_now', 'not_due', 'paid', 'open'):
            counts[code] = self.client.get(reverse('erp:purchase_list') + f'?status={code}').context['page'] \
                .paginator.count
        self.assertEqual(counts, {'pay_now': 2, 'not_due': 3, 'paid': 43, 'open': 5})

    def test_create_bill(self):
        response = self.client.post(reverse('erp:purchase_create'), {
            'bill_no': 'B-9001', 'date': '2026-12-02', 'supplier': Supplier.objects.get(name='Paper Mart').pk,
            'item': StockItem.objects.get(description='Art paper').pk, 'qty': '100', 'unit': 'kg', 'rate': '90',
            'gst_percent': '18', 'paid': '0'})
        self.assertRedirects(response, reverse('erp:purchase_list'))
        s = calc.summary()
        self.assertEqual(format_inr(s['bought_this_month']), '10,620')  # 100 × 90 × 1.18
        self.assertEqual(format_inr(s['gst_this_month']), '1,620')

    def test_paid_more_than_total_is_refused(self):
        data = {'bill_no': 'B-9002', 'date': '2026-12-02', 'supplier': Supplier.objects.first().pk,
                'item': StockItem.objects.first().pk, 'qty': '10', 'unit': 'kg', 'rate': '100',
                'gst_percent': '18', 'paid': '2000'}
        response = self.client.post(reverse('erp:purchase_create'), data)
        self.assertEqual(response.status_code, 200)
        self.assertIn('paid', response.context['form'].errors)

    def test_pay_in_full(self):
        data = self.client.post(reverse('erp:purchase_pay', args=[self.bill.pk]),
                                HTTP_ACCEPT='application/json').json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['kpis']['pay_now'], '₹4,679')  # 11,539 - 6,861
        self.assertEqual(data['cells']['status']['text'], 'Paid')
        self.bill.refresh_from_db()
        self.assertEqual(format_inr(self.bill.balance, 2), '0.00')

    def test_supplier_in_use_is_protected(self):
        with self.assertRaises(ProtectedError):
            Supplier.objects.get(name='Paper Mart').delete()

    def test_view_only_cannot_pay(self):
        viewer = User.objects.create_user('viewer', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=viewer, mobile='1', permission=UserProfile.VIEW)
        self.client.force_login(viewer)
        self.assertEqual(self.client.get(reverse('erp:purchase_list')).status_code, 200)
        self.assertEqual(self.client.post(reverse('erp:purchase_pay', args=[self.bill.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse('erp:master_list', args=['suppliers'])).status_code, 403)
