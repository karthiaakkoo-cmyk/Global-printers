"""Paper & Ink Stock Kit."""
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse

from ..calc import stock
from ..models import BusinessSettings, StockItem, StockMovement, StockPlace, UserProfile
from ..utils import format_inr
from .helpers import AS_ON


# --------------------------------------------------------------------------
# Paper & Ink Stock Kit
# --------------------------------------------------------------------------


class StockTests(TestCase):
    """The same numbers as the kit's formulas for its 70 sample rows, as on 1-Dec-2026."""

    def setUp(self):
        call_command('erp_sample', '--stock', verbosity=0)
        s = BusinessSettings.load()
        s.as_on_date = AS_ON
        s.save()
        self.moves = stock.all_movements()

    def test_counts(self):
        self.assertEqual(StockItem.objects.count(), 19)
        self.assertEqual(StockPlace.objects.count(), 7)
        self.assertEqual(StockMovement.objects.count(), 70)
        self.assertEqual(min(m.date for m in self.moves), date(2026, 7, 4))
        self.assertEqual(max(m.date for m in self.moves), date(2026, 11, 30))

    def test_movement_columns(self):
        m = StockMovement.objects.get(item__code='ENV-1')
        self.assertEqual(format_inr(m.value, 2), '5,475.80')  # 4978 x 1.10
        self.assertEqual(m.signed_qty, 4978)
        m = StockMovement.objects.get(item__code='DPX-300')
        self.assertEqual(m.value, Decimal('15232'))  # 272 x 56
        self.assertEqual(m.signed_qty, -272)

    def test_stock_and_reorder(self):
        b = stock.stock_rows(self.moves, AS_ON)
        rows = {r['item'].code: r for r in b['rows']}
        map70 = rows['MAP-70']
        self.assertEqual((map70['opening'], map70['inward'], map70['issued'], map70['returned'], map70['stock_now']),
                         (1200, 1216, 77, 146, 2485))
        self.assertEqual(map70['value'], Decimal('193830'))
        self.assertEqual(rows['ART-170']['stock_now'], 1370)
        self.assertEqual(rows['GUM-1']['stock_now'], 77)
        self.assertEqual(rows['CRD-300']['monthly'], [0, 142, 0, 61, 130, 0])
        self.assertEqual(rows['GUM-1']['monthly'], [8, 0, 5, 4, 6, 0])
        self.assertTrue(all(r['status'] == 'OK' for r in b['rows']))
        self.assertEqual(format_inr(b['totals']['value'], 2), '7,25,224.80')
        self.assertEqual(b['totals']['reorder'], 0)

    def test_status_rules(self):
        self.assertEqual(stock.stock_status(Decimal('0'), Decimal('5')), 'Reorder now (nil)')
        self.assertEqual(stock.stock_status(Decimal('-3'), Decimal('5')), 'Reorder now (nil)')
        self.assertEqual(stock.stock_status(Decimal('5'), Decimal('5')), 'Reorder')
        self.assertEqual(stock.stock_status(Decimal('5.5'), Decimal('5')), 'OK')
        # Issue 10 of the 13 kg black ink left -> 3 kg, at/below the 5 kg level
        ink = StockItem.objects.get(code='INK-K')
        StockMovement.objects.create(date=AS_ON, movement='issue', item=ink, qty=10, place=StockPlace.objects.first())
        s = stock.summary()
        row = next(r for r in s['board']['rows'] if r['item'].code == 'INK-K')
        self.assertEqual((row['stock_now'], row['status']), (3, 'Reorder'))
        self.assertEqual(s['to_reorder'], 1)
        self.assertEqual(s['used_this_month'], Decimal('4200'))

    def test_kpis(self):
        s = stock.summary()
        self.assertEqual(s['bought_this_month'], 0)
        self.assertEqual(s['used_this_month'], 0)
        self.assertEqual(s['movements'], 70)
        self.assertEqual(s['returned_qty'], 161)

    def test_dashboard_tables(self):
        rows, totals, _ = stock.last_six_months(self.moves, AS_ON)
        self.assertEqual([(format_inr(r['bought'], 1), format_inr(r['used'])) for r in rows], [
            ('49,506.0', '22,280'), ('66,568.0', '48,084'), ('53,342.0', '14,678'),
            ('85,975.8', '17,768'), ('13,720.0', '19,490'), ('0.0', '0')])
        places, place_totals = stock.by_place(self.moves, AS_ON)
        self.assertEqual([(r['place'].name, r['used']) for r in places], [
            ('Offset 4 colour', 26084), ('Offset 2 colour', 19736), ('Digital press', 14240),
            ('Screen printing table', 16368), ('Cutting machine', 8910), ('Lamination machine', 16660),
            ('Store', 20302)])
        self.assertEqual(place_totals['used'], 122300)
        fy_start, fy_rows, fy_totals, _ = stock.financial_year(self.moves, AS_ON, 4)
        self.assertEqual(fy_start, date(2026, 4, 1))
        self.assertEqual(len(fy_rows), 12)
        self.assertEqual((format_inr(fy_totals['bought'], 1), fy_totals['used']), ('2,69,111.8', 122300))


class StockScreenTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--stock', verbosity=0)
        self.user = User.objects.create_user('owner', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45123', permission=UserProfile.FULL)
        self.client.force_login(self.user)
        self.move = StockMovement.objects.first()

    def test_screens(self):
        for url in [reverse('erp:stock_dashboard'), reverse('erp:stock_movement_list'),
                    reverse('erp:stock_movement_list') + '?movement=issue&item=1&place=1&q=ink',
                    reverse('erp:stock_movement_create'), reverse('erp:stock_movement_create') + '?movement=inward',
                    reverse('erp:stock_movement_edit', args=[self.move.pk]),
                    reverse('erp:stock_movement_delete', args=[self.move.pk]),
                    reverse('erp:stock_reorder'), reverse('erp:stock_reorder') + '?show=reorder',
                    reverse('erp:master_list', args=['stock-items'])]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_empty_screens(self):
        call_command('erp_sample', '--clear', '--yes', verbosity=0)
        for url in [reverse('erp:stock_dashboard'), reverse('erp:stock_movement_list'), reverse('erp:stock_reorder')]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_add_issue_and_warn(self):
        ink = StockItem.objects.get(code='INK-K')
        place = StockPlace.objects.get(name='Offset 4 colour')
        response = self.client.post(reverse('erp:stock_movement_create'), {
            'date': '2026-12-01', 'movement': 'issue', 'item': ink.pk, 'qty': '10', 'place': place.pk,
            'party': 'Mahesh', 'ref': 'PR-0144',
        }, follow=True)
        self.assertRedirects(response, reverse('erp:stock_movement_list'))
        self.assertContains(response, 'INK-K stock is now 3.00 kg')
        self.assertTrue(StockMovement.objects.filter(ref='PR-0144', qty=10).exists())

    def test_issue_needs_place_and_positive_qty(self):
        ink = StockItem.objects.get(code='INK-K')
        response = self.client.post(reverse('erp:stock_movement_create'), {
            'date': '2026-12-01', 'movement': 'issue', 'item': ink.pk, 'qty': '0'})
        self.assertEqual(response.status_code, 200)
        form = response.context['form']
        self.assertIn('qty', form.errors)
        self.assertIn('place', form.errors)
        self.assertEqual(StockMovement.objects.count(), 70)

    def test_inward_with_add_another(self):
        item = StockItem.objects.get(code='ART-130')
        response = self.client.post(reverse('erp:stock_movement_create'), {
            'date': '2026-12-01', 'movement': 'inward', 'item': item.pk, 'qty': '250.5',
            'party': 'Sharma Paper Mart', 'ref': 'Bill 4521', 'add_another': '1'})
        self.assertRedirects(response, reverse('erp:stock_movement_create') + '?movement=inward&date=2026-12-01')
        self.assertEqual(stock.stock_now(item), Decimal('1120.5'))  # 900 + 250.5 - 30

    def test_item_with_movements_is_protected(self):
        with self.assertRaises(ProtectedError):
            StockItem.objects.get(code='INK-K').delete()
        with self.assertRaises(ProtectedError):
            StockPlace.objects.get(name='Store').delete()

    def test_view_only_cannot_add(self):
        viewer = User.objects.create_user('viewer', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=viewer, mobile='1', permission=UserProfile.VIEW)
        self.client.force_login(viewer)
        self.assertEqual(self.client.get(reverse('erp:stock_movement_list')).status_code, 200)
        response = self.client.post(reverse('erp:stock_movement_create'), {})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get(reverse('erp:master_list', args=['stock-items'])).status_code, 403)
