"""Job card materials: told on the job card, checked against stock, Issue (stock out) or Buy (purchase bill adds stock)."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from ..calc.stock import stock_now
from ..calc import stock
from ..models import JobCard, JobMaterial, Machine, Operator, Product, Purchase, PurchaseOrder, StockItem, StockMovement, Supplier, UserProfile


class MaterialTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('ravi', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45124', permission=UserProfile.FULL)
        self.client.force_login(self.user)
        self.card = JobCard.objects.first()
        self.paper = StockItem.objects.create(code='T-PAPER', description='Test maplitho 70', unit='ream',
                                              opening_stock=Decimal('5'), rate=Decimal('900'))
        self.supplier = Supplier.objects.create(name='Test paper house')

    def _bill(self, qty, item=None):
        return Purchase.objects.create(bill_no='T-1', supplier=self.supplier, item=item or self.paper,
                                       qty=Decimal(qty), rate=Decimal('900'))

    def test_materials_are_given_on_the_job_card_form(self):
        Product.objects.create(name='Bill book')       # Job name is picked from Items
        data = {'date': '2026-12-07', 'customer': self.card.customer_id, 'job': 'Bill book',
                'machine': Machine.objects.first().pk, 'operator': Operator.objects.first().pk, 'planned_qty': 1000,
                'mat-TOTAL_FORMS': '3', 'mat-INITIAL_FORMS': '0', 'mat-MIN_NUM_FORMS': '0', 'mat-MAX_NUM_FORMS': '1000',
                'mat-0-item': self.paper.pk, 'mat-0-qty': '8', 'mat-1-item': '', 'mat-1-qty': '',
                'mat-2-item': '', 'mat-2-qty': ''}
        response = self.client.post(reverse('erp:jobcard_create'), data)
        card = JobCard.objects.get(job='Bill book')
        self.assertRedirects(response, reverse('erp:jobcard_detail', args=[card.pk]))
        self.assertEqual([(m.item, m.qty) for m in card.materials.all()], [(self.paper, Decimal('8'))])

    def test_materials_start_with_one_row_and_add_button(self):
        page = self.client.get(reverse('erp:jobcard_create'))
        self.assertEqual(len(page.context['materials'].forms), 1)
        self.assertNotIn('id="matRowTpl"', page.content.decode())   # Materials needed card is not on the job card form
        # rows added then one removed in the browser: a missing form number is skipped
        Product.objects.create(name='Gap job')
        data = {'date': '2026-12-07', 'customer': self.card.customer_id, 'job': 'Gap job', 'planned_qty': 100,
                'mat-TOTAL_FORMS': '3', 'mat-INITIAL_FORMS': '0', 'mat-MIN_NUM_FORMS': '0', 'mat-MAX_NUM_FORMS': '1000',
                'mat-0-item': self.paper.pk, 'mat-0-qty': '2', 'mat-2-item': self.paper.pk, 'mat-2-qty': '3'}
        self.client.post(reverse('erp:jobcard_create'), data)
        card = JobCard.objects.get(job='Gap job')
        self.assertEqual(sorted(m.qty for m in card.materials.all()), [Decimal('2'), Decimal('3')])

    def test_add_rows_make_one_job_card_each(self):
        """"+ Add" in Paper details: every filled row is its own job card, same customer and header."""
        page = self.client.get(reverse('erp:jobcard_create')).content.decode()
        self.assertIn('data-line-add', page)
        self.assertIn('id="lineRowTpl"', page)
        for name in ('Visiting card', 'Cover A', 'Cover B'):
            Product.objects.create(name=name)
        data = {'date': '2026-12-11', 'customer': self.card.customer_id, 'job': 'Visiting card', 'planned_qty': 500,
                'processing_type': 'without', 'notes': 'Urgent', 'total_amount': '1000', 'advance': '200',
                'line-TOTAL_FORMS': '3', 'line-INITIAL_FORMS': '0', 'line-MIN_NUM_FORMS': '0', 'line-MAX_NUM_FORMS': '1000',
                'line-0-job': 'Cover A', 'line-0-planned_qty': '2000', 'line-0-size': '9 x 4',
                'line-0-total_amount': '3000', 'line-0-advance': '0',
                'line-2-job': 'Cover B', 'line-2-planned_qty': '1000'}       # row 1 was taken out in the browser
        response = self.client.post(reverse('erp:jobcard_create'), data)
        self.assertRedirects(response, reverse('erp:jobcard_list'))
        cards = list(JobCard.objects.filter(customer=self.card.customer, notes='Urgent').order_by('number'))
        self.assertEqual([(c.job, c.planned_qty) for c in cards], [('Visiting card', 500), ('Cover A', 2000), ('Cover B', 1000)])
        self.assertEqual(len({c.card_no for c in cards}), 3)               # own number each
        self.assertTrue(all(c.processing_type == 'without' for c in cards))  # header copied: shows on Inward mapping
        self.assertEqual((cards[1].size, cards[1].total_amount, cards[1].balance), ('9 x 4', 3000, 3000))
        self.assertEqual(cards[2].total_amount, 0)
        # a row with an error: nothing is saved, the rows come back
        data.update({'line-2-total_amount': '40', 'line-2-advance': '50', 'notes': 'Second try'})
        response = self.client.post(reverse('erp:jobcard_create'), data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(JobCard.objects.filter(notes='Second try').exists())
        self.assertIn('advance', response.context['lines'].forms[2].errors)

    def test_stock_check_buy_then_issue(self):
        m = JobMaterial.objects.create(card=self.card, item=self.paper, qty=Decimal('8'))
        url = reverse('erp:jobcard_detail', args=[self.card.pk])
        row = self.client.get(url).context['materials'][0]
        self.assertEqual((row.state, row.stock, row.short), ('short', Decimal('5'), Decimal('3')))
        self.assertIn('qty=3', row.order_query)

        action = reverse('erp:jobcard_material', args=[self.card.pk, m.pk])
        self.client.post(action, {'action': 'issue'})             # not enough yet
        m.refresh_from_db()
        self.assertIsNone(m.issue)

        # Order (PO): the form comes filled in for this job card; saving goes back to the job card
        order = self.client.get(reverse('erp:po_create') + '?' + row.order_query)
        initial = order.context['form'].initial
        self.assertEqual((initial['item'], initial['qty'], initial['job_card']), (self.paper.pk, '3', str(self.card.pk)))
        response = self.client.post(reverse('erp:po_create'), {
            'job_card': self.card.pk, 'date': '2026-12-07', 'supplier': self.supplier.pk, 'item': self.paper.pk,
            'qty': '3', 'unit': 'ream', 'rate': '900', 'next': url + '#materials'})
        self.assertRedirects(response, url + '#materials', fetch_redirect_response=False)
        po = PurchaseOrder.objects.get(job_card=self.card)
        row = self.client.get(url).context['materials'][0]
        self.assertEqual(row.orders, [po])                         # "PO-0001 ordered" on the job card
        list_page = self.client.get(reverse('erp:po_list') + '?q=' + self.card.card_no)
        self.assertEqual(list(list_page.context['page']), [po])    # the PO list tells which job it is for
        # Goods came: Received -> bill filled from the PO -> stock up -> back to the job card to Issue
        response = self.client.post(reverse('erp:purchase_create'), {
            'po': po.pk, 'bill_no': 'B-77', 'date': '2026-12-07', 'supplier': self.supplier.pk, 'item': self.paper.pk,
            'qty': '3', 'unit': 'ream', 'rate': '900', 'gst_percent': '12', 'paid': '0'})
        self.assertRedirects(response, url + '#materials', fetch_redirect_response=False)
        po.refresh_from_db()
        self.assertEqual(po.status, PurchaseOrder.RECEIVED)
        self.assertEqual(stock.ledger(self.paper)['rows'][-1]['card'], self.card)   # ledger: bought for this job
        self.assertEqual(stock_now(self.paper), Decimal('8'))
        self.assertEqual(self.client.get(url).context['materials'][0].state, 'ok')

        self.client.post(action, {'action': 'issue'})
        m.refresh_from_db()
        self.assertEqual((m.issue.movement, m.issue.qty, m.issue.ref), (StockMovement.ISSUE, Decimal('8'), self.card.card_no))
        self.assertEqual(stock_now(self.paper), Decimal('0'))

        self.client.post(action, {'action': 'undo'})
        m.refresh_from_db()
        self.assertIsNone(m.issue)
        self.assertEqual(stock_now(self.paper), Decimal('8'))

    def test_purchase_bill_keeps_its_inward_row_in_step(self):
        bill = self._bill('10')
        self.assertEqual(stock_now(self.paper), Decimal('15'))
        bill.qty = Decimal('4')
        bill.save()
        self.assertEqual(stock_now(self.paper), Decimal('9'))
        self.assertEqual(StockMovement.objects.filter(item=self.paper).count(), 1)
        bill.delete()
        self.assertEqual(stock_now(self.paper), Decimal('5'))
        self.assertFalse(StockMovement.objects.filter(item=self.paper).exists())

    def test_service_items_add_no_stock(self):
        service = StockItem.objects.create(code='T-SVC', description='Binding job work', unit='pcs', keep_stock=False)
        bill = self._bill('100', item=service)
        self.assertIsNone(bill.stock_move)
        self.assertFalse(StockMovement.objects.filter(item=service).exists())

    def test_issued_row_cannot_be_removed_from_the_form(self):
        m = JobMaterial.objects.create(card=self.card, item=self.paper, qty=Decimal('2'))
        self.client.post(reverse('erp:jobcard_material', args=[self.card.pk, m.pk]), {'action': 'issue'})
        page = self.client.get(reverse('erp:jobcard_edit', args=[self.card.pk]))
        self.assertTrue(page.context['materials'].forms[0].fields['item'].disabled)
