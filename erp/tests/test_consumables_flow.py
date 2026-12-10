"""Purchase order -> purchase entry -> consuming entry -> stock ledger."""
from decimal import Decimal

from django.utils import timezone
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from ..models import JobCard, JobMaterial, PurchaseOrder, StockItem, StockMovement, Supplier, UserProfile


class ConsumablesFlowTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('store', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45125', permission=UserProfile.FULL)
        self.client.force_login(self.user)
        self.card = JobCard.objects.exclude(stage=JobCard.DELIVERED).first()
        self.film = StockItem.objects.create(code='T-FILM', description='Lamination film 12 inch', unit='mt',
                                             opening_stock=Decimal('10'), rate=Decimal('4'))
        self.supplier = Supplier.objects.create(name='Film house')

    def test_po_received_makes_bill_and_stock(self):
        r = self.client.post(reverse('erp:po_create'), {
            'date': '2026-12-08', 'supplier': self.supplier.pk, 'item': self.film.pk, 'qty': '100', 'unit': '',
            'rate': '4.50'})
        self.assertRedirects(r, reverse('erp:po_list'))
        po = PurchaseOrder.objects.get()
        self.assertEqual((po.po_no, po.unit, po.amount), ('PO-0001', 'mt', Decimal('450')))
        self.assertContains(self.client.get(reverse('erp:po_list')), 'PO-0001')
        # Received -> the purchase entry form, filled from the PO
        r = self.client.post(reverse('erp:po_status', args=[po.pk]), {'to': 'received'})
        self.assertRedirects(r, reverse('erp:purchase_create') + f'?po={po.pk}')
        page = self.client.get(r.url)
        self.assertContains(page, 'PO-0001')
        self.assertEqual(page.context['form'].initial['qty'], Decimal('100'))
        r = self.client.post(reverse('erp:purchase_create'), {
            'po': po.pk, 'bill_no': 'FH-77', 'date': '2026-12-08', 'supplier': self.supplier.pk, 'item': self.film.pk,
            'qty': '100', 'unit': 'mt', 'rate': '4.50', 'gst_percent': '18', 'paid': '0'})
        self.assertRedirects(r, reverse('erp:po_list'))
        po.refresh_from_db()
        self.assertEqual((po.status, po.purchase.bill_no), (PurchaseOrder.RECEIVED, 'FH-77'))
        self.assertEqual(self.film.movements.get().qty, Decimal('100'))     # stock went up

    def test_po_cancel(self):
        po = PurchaseOrder.objects.create(supplier=self.supplier, item=self.film, qty=5, unit='mt', rate=4)
        self.client.post(reverse('erp:po_status', args=[po.pk]), {'to': 'cancelled'})
        po.refresh_from_db()
        self.assertEqual(po.status, PurchaseOrder.CANCELLED)

    def test_consuming_entry_and_ledger(self):
        StockMovement.objects.create(movement=StockMovement.INWARD, item=self.film, qty=Decimal('40'), ref='Bill X')
        r = self.client.post(reverse('erp:consumption_create'), {
            'card': self.card.pk, 'date': timezone.localdate().isoformat(), 'item': self.film.pk, 'qty': '15'})
        self.assertRedirects(r, reverse('erp:consumption_list'))
        m = JobMaterial.objects.get(card=self.card, item=self.film)
        self.assertEqual((m.qty, m.issue.movement, m.issue.ref), (Decimal('15'), StockMovement.ISSUE, self.card.card_no))
        page = self.client.get(reverse('erp:consumption_list'))
        row = [x for x in page.context['page'] if x.pk == m.issue_id][0]
        self.assertEqual((row.card, row.left), (self.card, Decimal('35')))          # 10 + 40 - 15
        page = self.client.get(reverse('erp:stock_ledger') + f'?item={self.film.pk}')
        ledger = page.context['ledger']
        self.assertEqual([r['balance'] for r in ledger['rows']], [Decimal('50'), Decimal('35')])
        self.assertEqual(ledger['rows'][1]['card'], self.card)
        self.assertEqual(ledger['used'], Decimal('15'))
        row = [r for r in self.client.get(reverse('erp:stock_ledger')).context['rows'] if r['item'] == self.film][0]
        self.assertEqual((row['stock_now'], row['used']), (Decimal('35'), Decimal('15')))
        self.assertContains(page, self.card.card_no)
        self.assertContains(page, 'Bill X')

    def test_ledger_list_and_cards(self):
        page = self.client.get(reverse('erp:stock_ledger'))
        self.assertIsNone(page.context['item'])
        self.assertIn(self.film, [r['item'] for r in page.context['rows']])
        self.assertContains(page, 'Stock value now')
        page = self.client.get(reverse('erp:stock_ledger') + '?q=t-film')
        self.assertEqual([r['item'] for r in page.context['rows']], [self.film])
        page = self.client.get(reverse('erp:stock_ledger') + f'?item={self.film.pk}')
        self.assertContains(page, 'Used so far')
        self.assertEqual(page.context['ledger']['value'], Decimal('40'))      # 10 mt x ₹4

    def test_screens_open(self):
        for name in ('po_list', 'po_create', 'consumption_list', 'consumption_create', 'stock_ledger'):
            self.assertEqual(self.client.get(reverse(f'erp:{name}')).status_code, 200, name)

    def test_movement_party_is_a_dropdown(self):
        from ..forms.stock import StockMovementForm
        from ..models import Operator
        field = StockMovementForm().fields['party']
        groups = dict((label, [v for v, _ in opts]) for label, opts in field.choices[1:])
        self.assertIn('Film house', groups['Suppliers'])
        self.assertEqual(groups['Operators (issued to)'],
                         list(Operator.objects.filter(is_active=True).values_list('name', flat=True)))
        old = StockMovement.objects.create(movement=StockMovement.INWARD, item=self.film, qty=1, party='Old typed name')
        self.assertIn('Old typed name', [v for v, _ in dict(StockMovementForm(instance=old).fields['party'].choices[1:])['Other']])
