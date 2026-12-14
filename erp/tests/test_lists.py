"""Master Data lists: list page, create, edit and delete for every small list."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from ..models import (City, CostComponent, ItemCategory, ItemSection, ItemSubCategory, Machine, Operator, OperatorType,
                      StockItem, Supplier, UserProfile)
from ..views.lists import LISTS


class MasterListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('erp_sample', '--load', '--production', '--stock', '--leads', '--purchase', verbosity=0)
        cls.user = User.objects.create_superuser('boss', 'boss@example.com', 'Str0ng-Pass-123')

    def setUp(self):
        self.client.force_login(self.user)

    def test_every_list_opens(self):
        for m in LISTS:
            obj = m.model.objects.first()
            urls = [reverse('erp:master_list', args=[m.slug]),
                    reverse('erp:master_list', args=[m.slug]) + '?q=a&show=active',
                    reverse('erp:master_create', args=[m.slug])]
            if obj:
                urls += [reverse('erp:master_edit', args=[m.slug, obj.pk]),
                         reverse('erp:master_delete', args=[m.slug, obj.pk])]
            for url in urls:
                with self.subTest(url=url):
                    self.assertEqual(self.client.get(url).status_code, 200)

    def test_unknown_list_is_404(self):
        self.assertEqual(self.client.get(reverse('erp:master_list', args=['nothing'])).status_code, 404)

    def test_create_machine(self):
        before = Machine.objects.count()
        response = self.client.post(reverse('erp:master_create', args=['machines']),
                                    {'name': 'Folding machine', 'order': '9', 'is_active': 'on'})
        self.assertRedirects(response, reverse('erp:master_list', args=['machines']))
        self.assertEqual(Machine.objects.count(), before + 1)

    def test_save_and_add_another(self):
        response = self.client.post(reverse('erp:master_create', args=['suppliers']),
                                    {'name': 'New Paper House', 'city': City.objects.get_or_create(name='Indore')[0].pk, 'phone': '9800000000',
                                     'credit_days': '15', 'order': '8', 'is_active': 'on', 'add_another': '1'})
        self.assertRedirects(response, reverse('erp:master_create', args=['suppliers']))
        self.assertEqual(Supplier.objects.get(name='New Paper House').credit_days, 15)

    def test_duplicate_name_is_refused(self):
        name = Machine.objects.first().name
        response = self.client.post(reverse('erp:master_create', args=['machines']),
                                    {'name': name, 'order': '1', 'is_active': 'on'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)

    def test_stock_item_code_in_capitals(self):
        self.client.post(reverse('erp:master_create', args=['stock-items']),
                         {'code': 'foil-g', 'description': 'Gold foil roll', 'unit': 'roll', 'opening_stock': '5',
                          'reorder_level': '2', 'rate': '850', 'order': '20', 'is_active': 'on',
                          'gst_percent': '18', 'sale_rate': '0', 'keep_stock': 'on'})
        self.assertTrue(StockItem.objects.filter(code='FOIL-G').exists())

    def test_edit_and_set_inactive_from_list(self):
        machine = Machine.objects.first()
        form = self.client.get(reverse('erp:master_edit', args=['machines', machine.pk])).context['form']
        self.assertNotIn('is_active', form.fields)                       # not on the form any more
        self.assertNotIn('is_active', self.client.get(reverse('erp:master_create', args=['machines'])).context['form'].fields)
        response = self.client.post(reverse('erp:master_edit', args=['machines', machine.pk]),
                                    {'name': 'Heidelberg 4 colour', 'order': '1'})
        self.assertRedirects(response, reverse('erp:master_list', args=['machines']))
        machine.refresh_from_db()
        self.assertEqual((machine.name, machine.is_active), ('Heidelberg 4 colour', True))   # saving keeps it active
        # Active / Inactive from the list dropdown
        listing = self.client.get(reverse('erp:master_list', args=['machines']))
        url = reverse('erp:master_active', args=['machines', machine.pk])
        self.assertContains(listing, f'action="{url}"')
        self.assertContains(listing, '>Inactive</option>')
        r = self.client.post(url, {'status': 'inactive'}, HTTP_ACCEPT='application/json').json()
        self.assertEqual((r['ok'], r['label']), (True, 'Inactive'))
        machine.refresh_from_db()
        self.assertFalse(machine.is_active)
        self.assertEqual(self.client.post(url, {'status': 'maybe'}, HTTP_ACCEPT='application/json').status_code, 400)
        self.assertEqual(self.client.get(reverse('erp:master_list', args=['machines']) + '?show=hidden')
                         .context['page'].paginator.count, 1)
        self.client.post(url, {'status': 'active'})
        machine.refresh_from_db()
        self.assertTrue(machine.is_active)

    def test_used_row_cannot_be_deleted(self):
        machine = Machine.objects.filter(job_cards__isnull=False).first()
        response = self.client.post(reverse('erp:master_delete', args=['machines', machine.pk]))
        self.assertRedirects(response, reverse('erp:master_edit', args=['machines', machine.pk]))
        self.assertTrue(Machine.objects.filter(pk=machine.pk).exists())

    def test_unused_row_is_deleted(self):
        comp = CostComponent.objects.create(name='Spot test', amount=Decimal('10'), order=99)
        response = self.client.post(reverse('erp:master_delete', args=['extra-components', comp.pk]))
        self.assertRedirects(response, reverse('erp:master_list', args=['extra-components']))
        self.assertFalse(CostComponent.objects.filter(pk=comp.pk).exists())

    def test_only_full_access(self):
        staff = User.objects.create_user('staff', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=staff, mobile='1', permission=UserProfile.STAFF)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(reverse('erp:master_list', args=['machines'])).status_code, 403)
        self.assertEqual(self.client.get(reverse('erp:master_create', args=['machines'])).status_code, 403)


class ItemMasterTests(TestCase):
    """Master Data -> Items: one list for stock and purchase bills."""
    def setUp(self):
        call_command('erp_sample', '--stock', verbosity=0)
        call_command('erp_sample', '--purchase', verbosity=0)
        self.owner = User.objects.create_superuser('owner', 'o@example.com', 'Str0ng-Pass-123')
        self.client.force_login(self.owner)

    def test_create_item_with_category_and_tax(self):
        page = self.client.get(reverse('erp:master_create', args=['stock-items']))
        for text in ('Consumable details', 'Tax and rates', 'HSN / SAC code', 'Keep stock', 'quickAdd'):
            self.assertContains(page, text)
        r = self.client.post(reverse('erp:master_quick_add', args=['item-categories']), {'name': 'Paper'})
        category = r.json()['id']
        response = self.client.post(reverse('erp:master_create', args=['stock-items']), {
            'code': 'sun-250', 'description': 'Sunshine board 250 gsm', 'category': category, 'unit': 'kg',
            'hsn_code': '4810', 'gst_percent': '12', 'rate': '78', 'sale_rate': '95', 'keep_stock': 'on',
            'opening_stock': '100', 'reorder_level': '20', 'order': '30', 'is_active': 'on'})
        self.assertRedirects(response, reverse('erp:master_list', args=['stock-items']))
        item = StockItem.objects.get(code='SUN-250')
        self.assertEqual((item.category.name, item.gst_percent, item.sale_rate), ('Paper', Decimal('12'), Decimal('95')))
        listing = self.client.get(reverse('erp:master_list', args=['stock-items']) + f'?category={category}')
        self.assertEqual(listing.context['page'].paginator.count, 1)
        self.assertEqual(self.client.get(reverse('erp:master_list', args=['item-categories'])).status_code, 200)

    def test_bad_gst_refused(self):
        response = self.client.post(reverse('erp:master_create', args=['stock-items']), {
            'code': 'X1', 'description': 'X', 'unit': 'kg', 'gst_percent': '150', 'rate': '1', 'sale_rate': '0',
            'opening_stock': '0', 'reorder_level': '0', 'order': '1'})
        self.assertIn('gst_percent', response.context['form'].errors)

    def test_service_item_not_in_stock_pages(self):
        service = StockItem.objects.get(description='Binding job work')
        self.assertFalse(service.keep_stock)
        movement = self.client.get(reverse('erp:stock_movement_create'))
        self.assertNotIn(service, movement.context['form'].fields['item'].queryset)
        self.assertNotContains(self.client.get(reverse('erp:stock_reorder')), 'Binding job work')
        bill = self.client.get(reverse('erp:purchase_create'))
        self.assertIn(service, bill.context['form'].fields['item'].queryset)
        self.assertContains(bill, 'id="itemInfo"')


class VendorTests(TestCase):
    """Master Data -> Vendors: full vendor creation (Supplier)."""
    def setUp(self):
        call_command('erp_sample', '--purchase', verbosity=0)
        self.owner = User.objects.create_superuser('owner', 'o@example.com', 'Str0ng-Pass-123')
        self.client.force_login(self.owner)
        self.url = reverse('erp:master_create', args=['suppliers'])

    def data(self, **extra):
        data = {'name': 'Sri Murugan Papers', 'vendor_type': 'material', 'contact_person': 'Senthil',
                'phone': '98430 12345', 'email': 'sales@murugan.in', 'address': '12, Market Road',
                'city': City.objects.get_or_create(name='Erode')[0].pk, 'pincode': '638001', 'gstin': '33abcde1234f1z5', 'pan': '',
                'credit_days': '30', 'credit_limit': '200000', 'bank_name': 'SBI', 'account_name': 'Sri Murugan',
                'account_no': '1234567890', 'ifsc': 'sbin0001234', 'upi_id': 'murugan@sbi', 'order': '50',
                'is_active': 'on'}
        data.update(extra)
        return data

    def test_existing_vendors_have_codes(self):
        codes = list(Supplier.objects.values_list('code', flat=True))
        self.assertTrue(all(c.startswith('V-') for c in codes))
        self.assertEqual(len(set(codes)), len(codes))

    def test_create_vendor(self):
        page = self.client.get(self.url)
        for text in ('Basic information', 'Contact details', 'Address', 'Tax details', 'Payment terms and bank',
                     'quickAdd'):
            self.assertContains(page, text)
        response = self.client.post(self.url, self.data())
        self.assertRedirects(response, reverse('erp:master_list', args=['suppliers']))
        v = Supplier.objects.get(name='Sri Murugan Papers')
        self.assertTrue(v.code.startswith('V-'))
        self.assertEqual((v.gstin, v.pan, v.ifsc), ('33ABCDE1234F1Z5', 'ABCDE1234F', 'SBIN0001234'))
        listing = self.client.get(reverse('erp:master_list', args=['suppliers']) + '?q=33ABCDE')
        self.assertContains(listing, 'Sri Murugan Papers')
        self.assertContains(listing, 'Vendors')

    def test_bad_tax_and_bank_values(self):
        response = self.client.post(self.url, self.data(gstin='33ABC', ifsc='SBI123', pincode='12', phone='123',
                                                        email='bad'))
        errors = response.context['form'].errors
        for name in ('gstin', 'ifsc', 'pincode', 'phone', 'email'):
            self.assertIn(name, errors)
        response = self.client.post(self.url, self.data(pan='ZZZZZ9999Z'))
        self.assertIn('pan', response.context['form'].errors)

    def test_quick_add_and_purchase_still_work(self):
        r = self.client.post(reverse('erp:master_quick_add', args=['suppliers']), {'name': 'Quick Vendor'})
        self.assertTrue(r.json()['ok'])
        self.assertTrue(Supplier.objects.get(name='Quick Vendor').code.startswith('V-'))
        self.assertEqual(self.client.get(reverse('erp:supplier_ledger')).status_code, 200)

    def test_no_order_box_new_vendor_goes_last(self):
        self.assertNotIn('order', self.client.get(self.url).context['form'].fields)
        self.assertNotIn('order', self.client.get(reverse('erp:master_create', args=['operators'])).context['form'].fields)
        last = max(Supplier.objects.values_list('order', flat=True))
        self.client.post(self.url, self.data(name='Brand New Paper Co'))
        self.assertEqual(Supplier.objects.get(name='Brand New Paper Co').order, last + 1)

    def test_image_and_document_upload(self):
        import tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as media, override_settings(MEDIA_ROOT=media):
            page = self.client.get(self.url)
            self.assertContains(page, 'multipart/form-data')
            self.assertContains(page, 'Image and document')
            png = SimpleUploadedFile('shop.png', b'\x89PNG\r\n\x1a\nfake', content_type='image/png')
            pdf = SimpleUploadedFile('gst.pdf', b'%PDF-1.4 fake', content_type='application/pdf')
            self.client.post(self.url, self.data(image=png, document=pdf))
            v = Supplier.objects.get(name='Sri Murugan Papers')
            self.assertTrue(v.image.name.startswith('vendors/images/shop'))
            self.assertTrue(v.document.name.startswith('vendors/documents/gst'))
            # edit page shows them; the file opens for a logged-in user only
            edit = reverse('erp:master_edit', args=['suppliers', v.pk])
            self.assertContains(self.client.get(edit), v.image.url)
            opened = self.client.get(v.document.url)
            self.assertEqual(opened.status_code, 200)
            opened.close()  # let Windows delete the temp folder
            self.client.logout()
            self.assertEqual(self.client.get(v.document.url).status_code, 302)
            self.client.force_login(self.owner)
            # wrong type and Remove tick
            exe = SimpleUploadedFile('virus.exe', b'MZ', content_type='application/octet-stream')
            response = self.client.post(edit, self.data(image=exe))
            self.assertIn('image', response.context['form'].errors)
            self.client.post(edit, self.data(**{'document-clear': 'on'}))
            v.refresh_from_db()
            self.assertFalse(v.document)
            self.assertTrue(v.image)


class OperatorTests(TestCase):
    """Master Data -> Operators and Operator types."""
    def setUp(self):
        call_command('erp_sample', '--production', verbosity=0)
        self.owner = User.objects.create_superuser('owner', 'o@example.com', 'Str0ng-Pass-123')
        self.client.force_login(self.owner)
        self.url = reverse('erp:master_create', args=['operators'])

    def test_existing_operators_have_codes(self):
        codes = list(Operator.objects.values_list('code', flat=True))
        self.assertTrue(codes and all(c.startswith('OP-') for c in codes))
        self.assertEqual(len(set(codes)), len(codes))

    def test_create_operator_with_type_and_machines(self):
        page = self.client.get(self.url)
        for text in ('Basic information', 'Machines and work', 'Emergency contact', 'quickAdd',
                     reverse('erp:master_quick_add', args=['operator-types'])):
            self.assertContains(page, text)
        r = self.client.post(reverse('erp:master_quick_add', args=['operator-types']), {'name': 'Press operator'})
        kind = r.json()['id']
        machines = list(Machine.objects.values_list('pk', flat=True)[:2])
        response = self.client.post(self.url, {
            'name': 'Murugan', 'operator_type': kind, 'mobile': '98430 11111', 'machines': machines,
            'shift': 'day', 'skill': 'expert', 'joining_date': '2025-06-01', 'experience_years': '8',
            'wage_type': 'daily', 'wage_rate': '850', 'emergency_name': 'Wife', 'emergency_phone': '98430 22222',
            'order': '20', 'is_active': 'on'})
        self.assertRedirects(response, reverse('erp:master_list', args=['operators']))
        op = Operator.objects.get(name='Murugan')
        self.assertTrue(op.code.startswith('OP-'))
        self.assertEqual(op.operator_type.name, 'Press operator')
        self.assertEqual(op.machines.count(), 2)
        listing = self.client.get(reverse('erp:master_list', args=['operators']) + f'?type={kind}')
        self.assertEqual(listing.context['page'].paginator.count, 1)
        types = self.client.get(reverse('erp:master_list', args=['operator-types']))
        self.assertContains(types, '1 operators')

    def test_minimal_operator_and_bad_mobile(self):
        response = self.client.post(self.url, {'name': 'Ravi', 'order': '30', 'is_active': 'on'})
        self.assertRedirects(response, reverse('erp:master_list', args=['operators']))
        self.assertEqual(Operator.objects.get(name='Ravi').shift, Operator.GENERAL)
        response = self.client.post(self.url, {'name': 'Kumar', 'mobile': '123', 'order': '31'})
        self.assertIn('mobile', response.context['form'].errors)

    def test_quick_add_operator_type_and_job_card_still_works(self):
        self.assertEqual(OperatorType.objects.count(), 0)
        self.assertEqual(self.client.get(reverse('erp:jobcard_create')).status_code, 200)



class ItemGroupTests(TestCase):
    """Item creation grouped as Section > Category > Sub-category (Paper & Board Stock Register)."""
    def setUp(self):
        self.owner = User.objects.create_superuser('owner', 'o@example.com', 'Str0ng-Pass-123')
        self.client.force_login(self.owner)
        self.paper = ItemSection.objects.get(name='Paper')
        self.board = ItemSection.objects.get(name='Board')
        self.copier = ItemCategory.objects.get(name='Copier paper')
        self.a4 = ItemSubCategory.objects.get(category=self.copier, name='A4')

    def _post(self, **extra):
        data = {'code': 'a4-tnpl-80', 'description': 'A4 TNPL 80 GSM', 'unit': 'packet', 'gst_percent': '12',
                'rate': '0', 'sale_rate': '0', 'keep_stock': 'on', 'opening_stock': '24', 'reorder_level': '5',
                'order': '1', 'is_active': 'on', 'brand': 'TNPL', 'gsm': '80', 'size': 'A4', 'colour': 'White',
                'pack_unit': 'packet', 'sheets_per_pack': '500'}
        data.update(extra)
        return self.client.post(reverse('erp:master_create', args=['stock-items']), data)

    def test_starting_tree_from_the_register(self):
        self.assertEqual(self.copier.section, self.paper)
        self.assertEqual(ItemCategory.objects.get(name='White board').section, self.board)
        self.assertTrue(ItemSubCategory.objects.filter(category__name='Maplitho paper', name='Colour').exists())

    def test_create_paper_item_with_group_and_details(self):
        page = self.client.get(reverse('erp:master_create', args=['stock-items']))
        for text in ('Group', 'Paper / board details', 'Sheets per pack', 'data-parent-select="id_section"',
                     f'data-parent="{self.paper.pk}"', 'data-parent="id_category"'):
            self.assertContains(page, text)
        response = self._post(sub_category=self.a4.pk)  # section and category fill in from the sub-category
        self.assertRedirects(response, reverse('erp:master_list', args=['stock-items']))
        item = StockItem.objects.get(code='A4-TNPL-80')
        self.assertEqual((item.section, item.category, item.sub_category), (self.paper, self.copier, self.a4))
        self.assertEqual((item.gsm, item.size, item.brand, item.sheets_per_pack), (80, 'A4', 'TNPL', 500))
        self.assertEqual(item.group_path, 'Paper › Copier paper › A4')
        listing = self.client.get(reverse('erp:master_list', args=['stock-items']) + f'?section={self.paper.pk}')
        self.assertEqual(listing.context['page'].paginator.count, 1)
        self.assertContains(listing, 'Paper › Copier paper › A4')

    def test_mismatched_group_refused(self):
        response = self._post(section=self.board.pk, category=self.copier.pk)
        self.assertIn('category', response.context['form'].errors)
        maplitho = ItemCategory.objects.get(name='Maplitho paper')
        response = self._post(category=maplitho.pk, sub_category=self.a4.pk)
        self.assertIn('sub_category', response.context['form'].errors)

    def test_quick_add_under_parent(self):
        url = reverse('erp:master_quick_add', args=['item-categories'])
        r = self.client.post(url, {'name': 'Tissue paper', 'parent': self.paper.pk})
        self.assertEqual(ItemCategory.objects.get(pk=r.json()['id']).section, self.paper)
        r = self.client.post(url, {'name': 'Copier paper', 'parent': self.board.pk})
        self.assertEqual(r.status_code, 400)
        sub_url = reverse('erp:master_quick_add', args=['item-sub-categories'])
        self.assertEqual(self.client.post(sub_url, {'name': 'F/S'}).status_code, 400)  # needs a category
        r = self.client.post(sub_url, {'name': 'A4', 'parent': self.copier.pk})
        self.assertEqual((r.json()['id'], r.json()['existed']), (self.a4.pk, True))
        bond = ItemCategory.objects.get(name='Bond paper')
        r = self.client.post(sub_url, {'name': 'Legal', 'parent': bond.pk})
        self.assertEqual(ItemSubCategory.objects.get(pk=r.json()['id']).category, bond)

    def test_group_lists_open(self):
        for slug in ('item-sections', 'item-categories', 'item-sub-categories'):
            self.assertEqual(self.client.get(reverse('erp:master_list', args=[slug])).status_code, 200)
            self.assertEqual(self.client.get(reverse('erp:master_create', args=[slug])).status_code, 200)
        r = self.client.post(reverse('erp:master_create', args=['item-sub-categories']),
                             {'category': self.copier.pk, 'name': 'a4', 'order': '9', 'is_active': 'on'})
        self.assertIn('name', r.context['form'].errors)  # A4 is already under Copier paper


class MachineMasterTests(TestCase):
    """Machine creation and machine types (from the daily production plan sheets)."""
    def setUp(self):
        call_command('erp_sample', '--production', verbosity=0)
        self.owner = User.objects.create_superuser('owner', 'o@example.com', 'Str0ng-Pass-123')
        self.client.force_login(self.owner)

    def _post(self, **extra):
        data = {'code': '', 'name': 'AB Dick', 'make': 'AB Dick', 'colours': '1', 'max_sheet_size': '15 x 20',
                'min_gsm': '57', 'max_gsm': '300', 'day_target': '10000', 'status': 'working', 'order': '10',
                'is_active': 'on'}
        data.update(extra)
        return self.client.post(reverse('erp:master_create', args=['machines']), data)

    def test_types_seeded_and_sample_machines_typed(self):
        from ..models import MachineType
        for name in ('Multicolour offset', 'Single colour offset', 'Paper cutting', 'Cover making',
                     'Punching and numbering'):
            self.assertTrue(MachineType.objects.filter(name=name).exists())
        self.assertEqual(Machine.objects.get(name='Cutting machine').machine_type.output_unit, 'sheets')
        self.assertTrue(all(m.code.startswith('MC-') for m in Machine.objects.all()))

    def test_create_machine_with_type_and_capacity(self):
        from ..models import MachineType
        page = self.client.get(reverse('erp:master_create', args=['machines']))
        for text in ('What it can do', 'Service and upkeep', 'Water coat unit', 'quickAdd'):
            self.assertContains(page, text)
        single = MachineType.objects.get(name='Single colour offset')
        self.assertRedirects(self._post(machine_type=single.pk), reverse('erp:master_list', args=['machines']))
        machine = Machine.objects.get(name='AB Dick')
        self.assertEqual((machine.code, machine.machine_type, machine.colours, machine.output_unit),
                         ('MC-07', single, 1, 'Copies (impressions)'))
        listing = self.client.get(reverse('erp:master_list', args=['machines']) + f'?type={single.pk}')
        self.assertEqual(listing.context['page'].paginator.count, 1)
        self.assertEqual(self.client.get(reverse('erp:master_list', args=['machine-types'])).status_code, 200)

    def test_status_only_on_the_list(self):
        self.assertNotIn('status', self.client.get(reverse('erp:master_create', args=['machines'])).context['form'].fields)
        machine = Machine.objects.get(name='Cutting machine')
        self.assertNotIn('status', self.client.get(reverse('erp:master_edit', args=['machines', machine.pk])).context['form'].fields)
        listing = self.client.get(reverse('erp:master_list', args=['machines']))
        self.assertContains(listing, reverse('erp:master_status', args=['machines', machine.pk]))
        url = reverse('erp:master_status', args=['machines', machine.pk])
        data = self.client.post(url, {'status': 'repair'}, HTTP_ACCEPT='application/json').json()
        self.assertEqual((data['ok'], data['label']), (True, 'Under repair'))
        machine.refresh_from_db()
        self.assertEqual(machine.status, 'repair')
        self.assertEqual(self.client.post(url, {'status': 'xyz'}, HTTP_ACCEPT='application/json').status_code, 400)
        self.assertEqual(self.client.post(reverse('erp:master_status', args=['suppliers', 1]), {'status': 'x'}).status_code, 404)
        # saving the edit form keeps the status set on the list
        self.client.post(reverse('erp:master_edit', args=['machines', machine.pk]),
                         {'code': machine.code, 'name': machine.name, 'order': '5', 'is_active': 'on'})
        machine.refresh_from_db()
        self.assertEqual(machine.status, 'repair')

    def test_bad_ranges_refused(self):
        r = self._post(min_gsm='300', max_gsm='100')
        self.assertIn('max_gsm', r.context['form'].errors)
        r = self._post(last_service='2026-11-01', next_service='2026-10-01')
        self.assertIn('next_service', r.context['form'].errors)

    def test_quick_add_machine_type(self):
        from ..models import MachineType
        r = self.client.post(reverse('erp:master_quick_add', args=['machine-types']), {'name': 'Eyelet punching'})
        self.assertTrue(r.json()['ok'])
        self.assertEqual(MachineType.objects.get(name='Eyelet punching').work_kind, 'printing')


class AutoCodeTests(TestCase):
    """Auto codes (MC-01, OP-001, V-0001) are never typed: not on the create / edit page, shown on the list."""
    def setUp(self):
        self.owner = User.objects.create_superuser('owner', 'o@example.com', 'Str0ng-Pass-123')
        self.client.force_login(self.owner)

    def test_no_code_field_and_code_given(self):
        for slug in ('machines', 'operators', 'suppliers'):
            page = self.client.get(reverse('erp:master_create', args=[slug]))
            self.assertNotIn('code', page.context['form'].fields, slug)
        self.client.post(reverse('erp:master_create', args=['machines']),
                         {'code': 'HACK', 'name': 'AB Dick', 'order': '1', 'is_active': 'on'})
        self.client.post(reverse('erp:master_create', args=['suppliers']),
                         {'code': 'HACK', 'name': 'Paper Mart', 'vendor_type': 'material', 'credit_days': '0',
                          'credit_limit': '0', 'order': '1', 'is_active': 'on'})
        self.assertEqual(Machine.objects.get(name='AB Dick').code, 'MC-01')
        self.assertEqual(Supplier.objects.get(name='Paper Mart').code, 'V-0001')
        listing = self.client.get(reverse('erp:master_list', args=['machines']))
        self.assertContains(listing, 'MC-01')


class ConsumablesAndItemsTests(TestCase):
    """Consumables = what you buy and use up (paper, ink, plate, chemical, blanket ...).
    Items = what you make and sell (covers, bill books, notices ...)."""
    def setUp(self):
        call_command('erp_sample', '--production', verbosity=0)
        call_command('erp_sample', '--stock', verbosity=0)
        self.owner = User.objects.create_superuser('owner', 'o@example.com', 'Str0ng-Pass-123')
        self.client.force_login(self.owner)

    def test_consumable_has_whole_tree_and_machine(self):
        page = self.client.get(reverse('erp:master_create', args=['stock-items']))
        self.assertContains(page, 'Consumable details')
        sections = [s.name for s in page.context['form'].fields['section'].queryset]
        for name in ('Paper', 'Board', 'Ink', 'Plates', 'Chemicals', 'Other consumables'):
            self.assertIn(name, sections)
        self.assertNotIn('Consumables', sections)  # renamed to "Other consumables"
        blanket_cat = ItemCategory.objects.get(name='Blankets and rollers')
        machine = Machine.objects.get(name='Offset 4 colour')
        r = self.client.post(reverse('erp:master_create', args=['stock-items']), {
            'code': 'blk-1', 'description': 'Blanket for Offset 4 colour', 'category': blanket_cat.pk,
            'machine': machine.pk, 'unit': 'pcs', 'gst_percent': '18', 'rate': '4500', 'sale_rate': '0',
            'keep_stock': 'on', 'opening_stock': '2', 'reorder_level': '1', 'order': '1', 'is_active': 'on'})
        self.assertRedirects(r, reverse('erp:master_list', args=['stock-items']))
        item = StockItem.objects.get(code='BLK-1')
        self.assertEqual((item.section.name, item.machine), ('Other consumables', machine))
        self.assertContains(self.client.get(reverse('erp:master_list', args=['stock-items'])), 'Consumables')
        self.assertIn(item, self.client.get(reverse('erp:stock_movement_create')).context['form'].fields['item'].queryset)

    def test_create_item_you_sell(self):
        from ..models import Product, ProductCategory, ProductSection, ProductSubCategory
        page = self.client.get(reverse('erp:master_create', args=['items']))
        for text in ('Item details', 'Group', 'How it is made', 'Selling', 'quickAdd',
                     'data-parent-select="id_section"'):
            self.assertContains(page, text)
        self.assertNotIn('code', page.context['form'].fields)
        covers = ProductSection.objects.get(name='Covers and envelopes')
        kraft = ProductCategory.objects.get(name='Kraft cover')
        plain = ProductSubCategory.objects.get(category=kraft, name='Plain')
        # the Items tree is its own: no consumable sections here
        self.assertNotIn('Paper', [s.name for s in page.context['form'].fields['section'].queryset])
        paper = 'Kraft paper'
        form = self.client.get(reverse('erp:master_create', args=['items'])).context['form']
        self.assertIn((paper, paper), form.fields['paper'].choices)   # Paper / board: the fixed paper list
        r = self.client.post(reverse('erp:master_create', args=['items']), {
            'name': ' Kraft  cover 10.5 x 4.5 ', 'sub_category': plain.pk, 'size': '10.5 x 4.5', 'paper': paper,
            'colours': 'none', 'sides': 'single', 'unit': 'box', 'pack_qty': '250', 'sale_rate': '180',
            'gst_percent': '18', 'hsn_code': '4817', 'order': '1', 'is_active': 'on'})
        self.assertRedirects(r, reverse('erp:master_list', args=['items']))
        item = Product.objects.get(name='Kraft cover 10.5 x 4.5')
        # section and category fill in from the sub-category
        self.assertEqual((item.code, item.section, item.category, item.sub_category, item.paper, item.pack_qty),
                         ('IT-0001', covers, kraft, plain, paper, 250))
        listing = self.client.get(reverse('erp:master_list', args=['items']) + f'?section={covers.pk}')
        self.assertContains(listing, 'Covers and envelopes › Kraft cover › Plain')
        # a sub-category from another category is refused
        bill = ProductSubCategory.objects.get(category__name='Bill book', name='Duplicate')
        r = self.client.post(reverse('erp:master_create', args=['items']),
                             {'name': 'Test cover', 'category': kraft.pk, 'sub_category': bill.pk})
        self.assertIn('sub_category', r.context['form'].errors)
        # "+" adds a sub-category under the picked category
        url = reverse('erp:master_quick_add', args=['product-sub-categories'])
        new = self.client.post(url, {'name': 'Foil printed', 'parent': kraft.pk}).json()
        self.assertEqual(ProductSubCategory.objects.get(pk=new['id']).category, kraft)
        for slug in ('product-sections', 'product-categories', 'product-sub-categories', 'finishes'):
            self.assertEqual(self.client.get(reverse('erp:master_list', args=[slug])).status_code, 200)
        # only names from the paper list are accepted
        bad = self.client.post(reverse('erp:master_create', args=['items']), {'name': 'Odd item', 'paper': 'Cyan ink'})
        self.assertIn('paper', bad.context['form'].errors)
        r = self.client.post(reverse('erp:master_create', args=['items']), {'name': 'kraft cover 10.5 x 4.5'})
        self.assertIn('already in your items', r.context['form'].errors['name'][0])

    def test_finishing_many_in_one_field_with_plus(self):
        from ..models import Finish, Product
        page = self.client.get(reverse('erp:master_create', args=['items']))
        self.assertContains(page, reverse('erp:master_quick_add', args=['finishes']))  # the "+"
        self.assertContains(page, 'multiple')                                            # one field, many values
        choices = [f.name for f in page.context['form'].fields['finishing'].queryset]
        for name in ('Water coat', 'Die cut', 'Numbering', 'Window (poly sheet)'):
            self.assertIn(name, choices)
        new = self.client.post(reverse('erp:master_quick_add', args=['finishes']), {'name': 'Foil stamping'}).json()
        foil, die = Finish.objects.get(pk=new['id']), Finish.objects.get(name='Die cut')
        r = self.client.post(reverse('erp:master_create', args=['items']), {
            'name': 'Wedding card gold', 'finishing': [foil.pk, die.pk], 'unit': 'pcs', 'order': '1', 'is_active': 'on'})
        self.assertRedirects(r, reverse('erp:master_list', args=['items']))
        card = Product.objects.get(name='Wedding card gold')
        self.assertEqual(set(card.finishing.all()), {foil, die})
        listing = self.client.get(reverse('erp:master_list', args=['items']) + f'?finishing={foil.pk}')
        self.assertEqual(listing.context['page'].paginator.count, 1)
        found = self.client.get(reverse('erp:master_list', args=['items']) + '?q=wedding card gold')
        self.assertEqual(found.context['page'].paginator.count, 1)     # listed once, not once per finishing
        self.assertContains(found, card.finishing_names)
        self.client.post(reverse('erp:master_edit', args=['items', card.pk]), {
            'name': 'Wedding card gold', 'unit': 'pcs', 'order': '1', 'is_active': 'on'})
        self.assertFalse(card.finishing.exists())                       # nothing picked = no finishing

class OutsourceWorkTypeTests(TestCase):
    """Master Data -> Outsource work types (Plate, Lamination, Binding ... given outside)."""
    def setUp(self):
        from ..models import OutsourceWorkType, Supplier
        self.WorkType, self.Supplier = OutsourceWorkType, Supplier
        self.owner = User.objects.create_superuser('owner', 'o@example.com', 'Str0ng-Pass-123')
        self.client.force_login(self.owner)
        self.url = reverse('erp:master_create', args=['outsource-types'])

    def test_seeded_and_in_menu(self):
        self.assertEqual(self.WorkType.objects.get(name='Plate (CTP)').unit, 'plates')
        self.assertEqual(self.WorkType.objects.count(), 13)
        page = self.client.get(reverse('erp:master_list', args=['outsource-types']))
        self.assertContains(page, 'Outsource work types')
        self.assertContains(page, 'Lamination')

    def test_create_with_job_work_vendor_only(self):
        ctp = self.Supplier.objects.create(name='Sri Ganesh CTP', vendor_type='job_work')
        paper = self.Supplier.objects.create(name='Paper Mart', vendor_type='material')
        form = self.client.get(self.url).context['form']
        self.assertEqual(list(form.fields['vendor'].queryset), [ctp])
        response = self.client.post(self.url, {'name': 'Gold foil', 'unit': 'sheets', 'usual_days': '4',
                                               'vendor': ctp.pk, 'rate': '1.25', 'order': '20', 'is_active': 'on'})
        self.assertRedirects(response, reverse('erp:master_list', args=['outsource-types']))
        w = self.WorkType.objects.get(name='Gold foil')
        self.assertEqual((w.unit, w.usual_days, w.vendor, w.rate), ('sheets', 4, ctp, Decimal('1.25')))
        bad = self.client.post(self.url, {'name': 'lamination', 'vendor': paper.pk, 'rate': '-1', 'order': '1'})
        self.assertEqual(set(bad.context['form'].errors), {'name', 'vendor', 'rate'})

    def test_quick_add_name_only(self):
        r = self.client.post(reverse('erp:master_quick_add', args=['outsource-types']), {'name': 'Pasting'})
        self.assertTrue(r.json()['ok'])
        w = self.WorkType.objects.get(name='Pasting')
        self.assertEqual((w.unit, w.usual_days, w.rate), ('copies', 1, Decimal('0')))


class ItemNameSizeTests(TestCase):
    """Items: one name with many sizes, the size written one way, Order optional."""
    def setUp(self):
        self.user = User.objects.create_user('ravi', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45124', permission=UserProfile.FULL)
        self.client.force_login(self.user)

    def test_same_name_other_size(self):
        from ..models import Product
        url = reverse('erp:master_create', args=['items'])
        self.client.post(url, {'name': 'Kraft cover', 'size': '9x4', 'unit': 'pcs'})
        self.client.post(url, {'name': 'Kraft  cover', 'size': '9 X 6', 'unit': 'pcs'})
        self.assertEqual(list(Product.objects.values_list('name', 'size', 'order')),
                         [('Kraft cover', '9 x 4', 1), ('Kraft cover', '9 x 6', 2)])
        self.assertEqual(str(Product.objects.get(size='9 x 6')), 'Kraft cover 9 x 6')
        r = self.client.post(url, {'name': 'kraft cover 9 x 4'})
        self.assertIn('already in your items', r.context['form'].errors['name'][0])
        r = self.client.post(url, {'name': 'Kraft cover', 'size': '9*6'})
        self.assertIn('already in your items', r.context['form'].errors['name'][0])
