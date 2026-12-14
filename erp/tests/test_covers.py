"""Covers: Master > Cover sizes / Cover papers, the Cover job card's sheets and die size, and the cover stock."""
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from ..models import CoverPaper, CoverSize, CoverStock, JobCard, ProductType, UserProfile


class CoverTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('ravi', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45124', permission=UserProfile.FULL)
        self.client.force_login(self.user)
        self.size = CoverSize.objects.get(name='9 x 4')
        self.white, self.kraft = CoverPaper.objects.get(name='White 70 gsm'), CoverPaper.objects.get(name='Kraft 70 gsm')

    def test_chart_loaded(self):
        self.assertEqual((self.size.ups_white, self.size.ups_kraft, self.size.die_size), (8, 16, '10.5 x 8.5'))
        self.assertEqual(CoverSize.objects.get(name='3.5 x 2.75').ups_white, 32)
        self.assertEqual(self.kraft.sheet, CoverPaper.KRAFT_SHEET)
        self.assertEqual((self.size.ups_for(self.white), self.size.ups_for(self.kraft)), (8, 16))
        for kind in ('cover-sizes', 'cover-papers'):
            page = self.client.get(reverse('erp:master_list', args=[kind]))
            self.assertEqual(page.status_code, 200)
        self.assertContains(self.client.get(reverse('erp:master_list', args=['cover-sizes'])), '10.5 x 8.5')

    def test_job_card_sheets_and_die(self):
        card = JobCard.objects.first()
        card.cover_size, card.cover_paper, card.planned_qty = self.size, self.kraft, 1000
        self.assertEqual((card.cover_ups, card.cover_sheets), (16, 63))          # 1000 / 16, rounded up
        card.cover_paper = self.white
        self.assertEqual((card.cover_ups, card.cover_sheets), (8, 125))
        card.save()
        self.assertContains(self.client.get(reverse('erp:jobcard_detail', args=[card.pk])), 'Die 10.5 x 8.5')
        self.assertContains(self.client.get(reverse('erp:jobcard_print', args=[card.pk])), '10.5 x 8.5')
        JobCard.objects.filter(pk=card.pk).update(stage=JobCard.DIECUT, die_cut=True)
        self.assertContains(self.client.get(reverse('erp:cutting_desk') + '?tab=die'), 'Die 10.5 x 8.5')

    def test_form_has_cover_details(self):
        page = self.client.get(reverse('erp:jobcard_create'))
        self.assertContains(page, 'id="jcCoverCalc"')
        self.assertContains(page, 'name="cover_size"')
        cover_map = page.context['form'].cover_map()
        self.assertEqual(cover_map['sizes'][str(self.size.pk)]['kraft'], 16)
        self.assertEqual(cover_map['papers'][str(self.kraft.pk)], 'kraft')
        # only Cover job cards keep a cover size / paper
        from ..forms.production import JobCardForm
        other = ProductType.objects.filter(jc_cover_form=False).first()
        form = JobCardForm()
        form.cleaned_data = {'product_type': other, 'cover_size': self.size, 'cover_paper': self.white}
        data = form.clean()
        self.assertEqual((data['cover_size'], data['cover_paper']), (None, None))
        form = JobCardForm()
        form.cleaned_data = {'product_type': ProductType.objects.get(name='Cover'), 'cover_size': self.size,
                             'cover_paper': self.white}
        self.assertEqual(form.clean()['cover_size'], self.size)

    def test_cover_stock_in_out(self):
        url = reverse('erp:cover_stock_size', args=[self.size.pk])
        self.client.post(url, {'date': '2026-12-12', 'paper': self.white.pk, 'way': 'in', 'count': '5000',
                               'note': 'Made'})
        self.assertEqual(CoverStock.balance(self.size, self.white), 5000)
        page = self.client.post(url, {'date': '2026-12-12', 'paper': self.white.pk, 'way': 'out', 'count': '6000'})
        self.assertContains(page, 'Only 5,000')                          # cannot take out more than in stock
        self.client.post(url, {'date': '2026-12-12', 'paper': self.white.pk, 'way': 'out', 'count': '1500'})
        self.assertEqual(CoverStock.balance(self.size, self.white), 3500)
        matrix = self.client.get(reverse('erp:cover_stock'))
        self.assertEqual(matrix.status_code, 200)
        row = next(r for r in matrix.context['rows'] if r['size'] == self.size)
        self.assertEqual(row['total'], 3500)
        register = self.client.get(url)
        self.assertContains(register, '-1,500')
        line = CoverStock.objects.get(qty=-1500)
        self.client.post(reverse('erp:cover_stock_delete', args=[line.pk]))
        self.assertEqual(CoverStock.balance(self.size, self.white), 5000)

    def test_sheet_load_command(self):
        call_command('erp_cover_stock_load', verbosity=0)
        self.assertEqual(CoverStock.balance(self.size, self.white), 9950)        # as on the sheet
        self.assertEqual(CoverStock.balance(self.size, self.kraft), 11650)
        self.assertEqual(CoverStock.balance(CoverSize.objects.get(name='3.5 x 2.75'),
                                            CoverPaper.objects.get(name='Vibuthi cover White')), 150000)
