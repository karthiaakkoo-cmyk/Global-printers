"""Production -> Outsource work: send out, status from the list, job order link."""
import tempfile
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from ..models import BusinessSettings, JobOrder, OutsourceWork, OutsourceWorkType, Supplier
from .helpers import AS_ON


class OutsourceWorkTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        s = BusinessSettings.load()
        s.as_on_date = AS_ON
        s.save()
        self.today = s.today
        self.owner = User.objects.create_superuser('owner', 'o@example.com', 'Str0ng-Pass-123')
        self.client.force_login(self.owner)
        self.ctp = Supplier.objects.create(name='Sri Ganesh CTP', vendor_type=Supplier.JOB_WORK)
        self.plate = OutsourceWorkType.objects.get(name='Plate (CTP)')
        self.plate.vendor, self.plate.rate, self.plate.usual_days = self.ctp, Decimal('350'), 1
        self.plate.save()
        self.job = JobOrder.objects.get(job_no='PR-0146')

    def data(self, **extra):
        data = {'date': self.today.isoformat(), 'job_order': self.job.pk, 'work_type': self.plate.pk,
                'vendor': self.ctp.pk, 'qty': '4', 'unit': 'plates', 'rate': '350', 'gst_percent': '18',
                'expected_date': (self.today + timedelta(days=1)).isoformat(), 'details': 'Letterhead A4, 2 colour'}
        data.update(extra)
        return data

    def test_form_fills_from_job_and_work_type(self):
        page = self.client.get(reverse('erp:outsource_create') + f'?job={self.job.pk}')
        form = page.context['form']
        self.assertEqual(form.initial['job_order'], self.job.pk)
        self.assertIn(self.job.job, form.initial['details'])
        self.assertNotIn('status', form.fields)            # status only on the list
        self.assertNotIn('received_qty', form.fields)      # only once it is back
        fill = form.fields['work_type'].widget.details[str(self.plate.pk)]
        self.assertEqual((fill['vendor'], fill['unit'], fill['rate'], fill['expected_date']),
                         (self.ctp.pk, 'plates', '350.00', (self.today + timedelta(days=1)).isoformat()))
        self.assertEqual(list(form.fields['vendor'].queryset), [self.ctp])   # job work / service vendors
        self.assertContains(page, 'data-fill-select')
        self.assertContains(page, 'Outsource work')   # in the Production menu

    def test_send_out_receive_and_bill(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as media, override_settings(MEDIA_ROOT=media):
            pdf = SimpleUploadedFile('letterhead.pdf', b'%PDF-1.4 fake', content_type='application/pdf')
            response = self.client.post(reverse('erp:outsource_create'), self.data(design_file=pdf))
            self.assertRedirects(response, reverse('erp:outsource_list'))
            w = OutsourceWork.objects.get()
            self.assertEqual((w.out_no, w.status, w.amount, w.total), ('OW-0001', 'sent', Decimal('1400'),
                                                                     Decimal('1652.00')))
            self.assertTrue(w.design_file.name.startswith('outsource/letterhead'))

        listing = self.client.get(reverse('erp:outsource_list'))
        self.assertEqual(listing.context['s']['outside_now'], 1)
        self.assertContains(listing, 'OW-0001')
        self.assertContains(listing, 'data-list-foot')

        url = reverse('erp:outsource_status', args=[w.pk])
        r = self.client.post(url, {'status': 'received'}, HTTP_ACCEPT='application/json').json()
        self.assertTrue(r['ok'])
        self.assertEqual(r['kpis']['outside_now'], '0')
        self.assertEqual(r['kpis']['to_bill'], '1')
        w.refresh_from_db()
        self.assertEqual((w.status, w.received_date), ('received', self.today))
        self.assertEqual(self.client.post(url, {'status': 'xyz'}, HTTP_ACCEPT='application/json').status_code, 400)

        # Edit: received qty and their bill no.; status stays as set on the list
        edit = reverse('erp:outsource_edit', args=[w.pk])
        self.client.post(edit, self.data(received_qty='3', bill_no='GC-88'))
        w.refresh_from_db()
        self.assertEqual((w.status, w.received_qty, w.short_qty, w.bill_no), ('received', 3, 1, 'GC-88'))
        self.client.post(url, {'status': 'billed'})
        w.refresh_from_db()
        self.assertEqual((w.status, w.received_date), ('billed', self.today))   # date kept

        detail = self.client.get(reverse('erp:job_detail', args=[self.job.pk]))
        self.assertEqual(detail.context['outside_cost'], Decimal('1400'))
        self.assertContains(detail, 'OW-0001')
        self.assertContains(detail, 'Send out work')

    def test_late_and_checks(self):
        late = OutsourceWork.objects.create(date=self.today - timedelta(days=5), work_type=self.plate,
                                            vendor=self.ctp, qty=2, rate=Decimal('300'),
                                            expected_date=self.today - timedelta(days=2))
        page = self.client.get(reverse('erp:outsource_list') + '?status=late')
        self.assertEqual([w.pk for w in page.context['page']], [late.pk])
        self.assertEqual(page.context['s']['late'], 1)
        self.assertContains(page, 'row-late')
        bad = self.client.post(reverse('erp:outsource_create'), self.data(
            expected_date=(self.today - timedelta(days=1)).isoformat(), rate='-5', vendor=''))
        self.assertEqual(set(bad.context['form'].errors), {'expected_date', 'rate', 'vendor'})
        edit = self.client.post(reverse('erp:outsource_edit', args=[late.pk]), self.data(qty='2', received_qty='5'))
        self.assertIn('received_qty', edit.context['form'].errors)
        # Cancelled work costs the job nothing
        late.job_order = self.job
        late.set_status(OutsourceWork.CANCELLED)
        late.save()
        self.assertEqual(self.client.get(reverse('erp:job_detail', args=[self.job.pk])).context['outside_cost'], 0)
