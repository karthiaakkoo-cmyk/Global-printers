"""Leads & Repeat Customer Kit (expected numbers copied from the kit PDF, as on 02-Dec-2026)."""
from datetime import date

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse

from ..calc import leads as lead_calc
from ..models import BusinessSettings, City, Customer, Lead, LeadProduct, LeadSource, TeamMember, UserProfile
from ..utils import format_inr


# --------------------------------------------------------------------------
# Leads & Repeat Customer Kit (expected numbers copied from the kit PDF, as on 02-Dec-2026)
# --------------------------------------------------------------------------

LEADS_AS_ON = date(2026, 12, 2)


class LeadTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--leads', verbosity=0)
        s = BusinessSettings.load()
        s.as_on_date = LEADS_AS_ON
        s.save()
        self.leads = lead_calc.all_leads(LEADS_AS_ON)

    def row(self, name):
        return next(x for x in self.leads if x.name == name)

    def test_counts(self):
        self.assertEqual((LeadSource.objects.count(), LeadProduct.objects.count(), TeamMember.objects.count(),
                          Lead.objects.count()), (7, 8, 3, 44))

    def test_white_columns(self):
        expected = {  # name: (date, days open, follow-up)  -- rows of the PDF Leads page
            'Shree Ram Kirana': (date(2026, 7, 19), 136, 'Call pending'),
            'Apna Bazaar': (date(2026, 7, 21), 0, 'Closed'),
            'Fresh Farm Dairy': (date(2026, 7, 30), 125, 'Call pending'),
            'Ganpati Tiles': (date(2026, 8, 18), 106, 'Planned'),
            'Lotus Boutique': (date(2026, 8, 21), 103, 'Planned'),
            'Kids Zone School (2)': (date(2026, 10, 24), 39, 'Planned'),
            'Star Mobile Gallery (2)': (date(2026, 11, 2), 30, 'Call pending'),
            'Shakti Gym (2)': (date(2026, 11, 23), 9, 'Call pending'),
            'Nirmal Photo Studio (2)': (date(2026, 12, 1), 0, 'Closed'),
        }
        for name, values in expected.items():
            with self.subTest(name=name):
                x = self.row(name)
                self.assertEqual((x.date, x.days_open, x.follow_up), values)

    def test_follow_up_rules(self):
        x = Lead(date=date(2026, 11, 1), stage=Lead.NEW)
        self.assertEqual(lead_calc.follow_up(x, LEADS_AS_ON), 'No date set')
        x.next_follow_up = LEADS_AS_ON
        self.assertEqual(lead_calc.follow_up(x, LEADS_AS_ON), 'Call today')
        x.stage = Lead.LOST
        self.assertEqual(lead_calc.follow_up(x, LEADS_AS_ON), 'Closed')
        self.assertEqual(lead_calc.days_open(x, LEADS_AS_ON), 0)

    def test_kpis(self):
        s = lead_calc.summary()
        self.assertEqual((s['new_this_month'], s['open_now'], s['calls_pending']), (1, 15, 8))
        self.assertEqual(s['won_this_month'], 40800)
        self.assertEqual(format_inr(s['win_rate']), '83')
        self.assertEqual(format_inr(s['open_pipeline']), '4,48,900')

    def test_source_board(self):
        b = lead_calc.source_board(self.leads, LEADS_AS_ON)
        self.assertEqual([(r['source'].name, r['leads'], r['open'], r['won'], r['lost'], format_inr(r['win_rate']),
                           format_inr(r['won_value']), r['monthly']) for r in b['rows']], [
            ('Reference', 5, 1, 4, 0, '100', '1,48,300', [1, 2, 0, 1, 1, 0]),
            ('Walk-in', 9, 4, 4, 1, '80', '1,77,300', [1, 0, 4, 1, 3, 0]),
            ('Phone call', 9, 2, 6, 1, '86', '2,08,700', [3, 1, 2, 0, 2, 1]),
            ('Online listing', 6, 1, 2, 3, '40', '57,800', [1, 2, 1, 0, 2, 0]),
            ('Old customer', 7, 2, 5, 0, '100', '85,400', [2, 2, 1, 2, 0, 0]),
            ('Designer / agency', 4, 3, 1, 0, '100', '30,200', [0, 1, 0, 3, 0, 0]),
            ('Sales visit', 4, 2, 2, 0, '100', '1,07,900', [1, 1, 0, 1, 1, 0]),
        ])
        t = b['totals']
        self.assertEqual((t['leads'], t['open'], t['won'], t['lost'], format_inr(t['won_value']), t['monthly']),
                         (44, 15, 24, 5, '8,15,600', [9, 9, 8, 8, 9, 1]))

    def test_dashboard_tables(self):
        rows, totals, _ = lead_calc.last_six_months(self.leads, LEADS_AS_ON)
        self.assertEqual([(r['leads'], r['won'], format_inr(r['won_value'])) for r in rows], [
            (9, 4, '1,16,500'), (9, 5, '1,19,500'), (8, 3, '1,26,100'), (8, 6, '2,01,500'), (9, 5, '2,11,200'),
            (1, 1, '40,800')])
        self.assertEqual((totals['leads'], totals['won'], format_inr(totals['won_value'])), (44, 24, '8,15,600'))
        stages, stage_totals = lead_calc.by_stage(self.leads)
        self.assertEqual([(r['label'], r['leads'], format_inr(r['value'])) for r in stages], [
            ('New', 2, '38,600'), ('Contacted', 6, '1,99,100'),
            ('Negotiation', 7, '2,11,200'), ('Won', 24, '8,15,600'), ('Lost', 5, '1,43,400')])
        self.assertEqual((stage_totals['leads'], format_inr(stage_totals['value'])), (44, '14,07,900'))
        fy_start, fy_rows, fy_totals, _ = lead_calc.financial_year(self.leads, LEADS_AS_ON, 4)
        self.assertEqual((fy_start, len(fy_rows)), (date(2026, 4, 1), 12))
        self.assertEqual((fy_totals['leads'], fy_totals['won'], format_inr(fy_totals['won_value'])),
                         (44, 24, '8,15,600'))


class LeadScreenTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--leads', verbosity=0)
        s = BusinessSettings.load()
        s.as_on_date = LEADS_AS_ON
        s.save()
        self.user = User.objects.create_user('owner', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45123', permission=UserProfile.FULL,
                                   see_phones=True)   # numbers in full for these screens
        self.client.force_login(self.user)
        self.lead = Lead.objects.get(name='Shree Ram Kirana')

    def test_screens(self):
        for url in [reverse('erp:lead_list'), reverse('erp:lead_list') + '?stage=open&source=1&handled_by=1&q=ujjain',
                    reverse('erp:lead_create'), reverse('erp:lead_edit', args=[self.lead.pk]),
                    reverse('erp:lead_delete', args=[self.lead.pk]), reverse('erp:lead_source_board'),
                    reverse('erp:leads_dashboard'), reverse('erp:master_list', args=['lead-sources'])]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_empty_screens(self):
        call_command('erp_sample', '--clear', '--yes', verbosity=0)
        for url in [reverse('erp:lead_list'), reverse('erp:lead_source_board'), reverse('erp:leads_dashboard')]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_follow_up_filters(self):
        counts = {}
        for follow in ('calls', 'pending', 'today', 'planned', 'nodate', 'closed'):
            counts[follow] = self.client.get(reverse('erp:lead_list') + f'?follow={follow}').context['page'] \
                .paginator.count
        self.assertEqual(counts, {'calls': 8, 'pending': 8, 'today': 0, 'planned': 7, 'nodate': 0, 'closed': 29})

    def test_enquiry_page(self):
        lead = Lead.objects.filter(next_follow_up__isnull=False).first() or Lead.objects.first()
        url = reverse('erp:lead_detail', args=[lead.pk])
        listing = self.client.get(reverse('erp:lead_list'))
        self.assertContains(listing, f'href="{url}"')                                   # name opens the page
        self.assertContains(listing, f'href="{reverse("erp:lead_edit", args=[lead.pk])}">Edit</a>')
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        self.assertEqual(len(page.context['steps']), 4)   # New, Contacted, Negotiation, Won/Lost
        self.assertEqual(page.context['follow'], lead_calc.follow_up(lead, LEADS_AS_ON))
        dates = [e['date'] for e in page.context['timeline']]
        self.assertEqual(dates, sorted(dates))                                         # oldest first
        self.assertTrue(0 <= page.context['insight']['source']['pct'] <= 100)
        if lead.phone:
            self.assertContains(page, 'https://wa.me/')
        for text in (lead.name, 'Expected value', 'Next call', 'Enquiry details', 'jc-steps', 'Came from',
                     'Win chances', 'Timeline', 'Enquiry received'):
            self.assertContains(page, text)

    def test_create_lead_and_change_stage(self):
        self.assertNotIn('stage', self.client.get(reverse('erp:lead_create')).context['form'].fields)
        from ..forms.jobs import JobOrderForm
        self.assertNotIn('status', JobOrderForm().fields)  # job status too: only on the Job Orders list
        response = self.client.post(reverse('erp:lead_create'), {
            'date': '2026-12-02', 'name': 'Hotel Sunshine', 'phone': '98266 77807', 'city': City.objects.get(name='Indore').pk,
            'source': LeadSource.objects.get(name='Phone call').pk, 'wants': LeadProduct.objects.first().pk,
            'expected_value': '12000', 'stage': 'new', 'handled_by': TeamMember.objects.first().pk,
            'next_follow_up': '2026-12-02'})
        self.assertRedirects(response, reverse('erp:lead_list'))
        lead = Lead.objects.get(name='Hotel Sunshine')
        self.assertEqual(lead_calc.follow_up(lead, LEADS_AS_ON), 'Call today')

        data = self.client.post(reverse('erp:lead_stage', args=[lead.pk]), {'status': 'won'},
                                HTTP_ACCEPT='application/json').json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['cells']['follow']['text'], 'Closed')
        self.assertEqual(data['kpis']['won_this_month'], '₹52,800')  # 40,800 + 12,000
        lead.refresh_from_db()
        self.assertIsNone(lead.next_follow_up)  # Won clears the next call

        # Won -> the lead becomes a customer at once (no extra button)
        customer = Customer.objects.get(name='Hotel Sunshine')
        self.assertEqual((lead.customer, customer.city.name, customer.phone), (customer, 'Indore', '98266 77807'))
        self.assertEqual((customer.source, customer.code[:2]), (lead.source, 'C-'))  # lead details carried over
        self.assertEqual(data['cells']['customer']['text'], '· customer')
        self.assertIn('added to your customer list', data['message'])
        # changing it again (or back to Won) never adds the customer twice
        self.client.post(reverse('erp:lead_stage', args=[lead.pk]), {'status': 'negotiation'})
        data = self.client.post(reverse('erp:lead_stage', args=[lead.pk]), {'status': 'won'},
                                HTTP_ACCEPT='application/json').json()
        self.assertIn('is in your customer list', data['message'])
        self.assertEqual(Customer.objects.filter(name='Hotel Sunshine').count(), 1)
        # a lost lead does not become a customer
        other = Lead.objects.filter(stage__in=Lead.OPEN, customer__isnull=True).first()
        self.client.post(reverse('erp:lead_stage', args=[other.pk]), {'status': 'lost'})
        other.refresh_from_db()
        self.assertIsNone(other.customer)

    def test_won_lead_makes_job_order(self):
        lead = Lead.objects.get(name='Nirmal Photo Studio (2)')
        response = self.client.post(reverse('erp:lead_to_job', args=[lead.pk]))
        customer = Customer.objects.get(name='Nirmal Photo Studio')  # "(2)" is dropped
        self.assertRedirects(response, reverse('erp:job_create') + f'?customer={customer.pk}&job=Wedding+cards',
                             fetch_redirect_response=False)
        lead.refresh_from_db()
        self.assertEqual(lead.customer, customer)
        # The first enquiry of the same customer is found as a repeat, the customer is not added twice
        first = Lead.objects.get(name='Nirmal Photo Studio')
        page = self.client.get(reverse('erp:lead_edit', args=[first.pk]))
        self.assertEqual(page.context['customer'], customer)
        self.assertEqual([h.name for h in page.context['history']], ['Nirmal Photo Studio (2)'])

    def test_source_in_use_is_protected(self):
        with self.assertRaises(ProtectedError):
            LeadSource.objects.get(name='Walk-in').delete()

    def test_view_only_cannot_change_stage(self):
        viewer = User.objects.create_user('viewer', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=viewer, mobile='1', permission=UserProfile.VIEW)
        self.client.force_login(viewer)
        self.assertEqual(self.client.get(reverse('erp:lead_list')).status_code, 200)
        response = self.client.post(reverse('erp:lead_stage', args=[self.lead.pk]), {'status': 'won'})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get(reverse('erp:master_list', args=['lead-sources'])).status_code, 403)


class LeadDetailsTests(TestCase):
    """The longer lead form: contact, secondary contacts / e-mails, address, other details, quick add."""
    def setUp(self):
        call_command('erp_sample', '--leads', verbosity=0)
        self.user = User.objects.create_user('owner', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=self.user, mobile='98260 45123', permission=UserProfile.FULL)
        self.client.force_login(self.user)

    def _data(self, **extra):
        data = {'date': '2026-12-02', 'name': 'Ravi', 'company': 'Sri Murugan Textiles', 'phone': '98420 11111',
                'email': 'ravi@example.com', 'source': LeadSource.objects.first().pk, 'stage': 'new',
                'expected_value': '15000', 'address': '12, Brough Road', 'zip_code': '638001',
                'gstin': '33abcde1234f1z5', 'description': 'Wants bill books every month',
                'contacts-TOTAL_FORMS': '2', 'contacts-INITIAL_FORMS': '0',
                'contacts-0-name': 'Kumar', 'contacts-0-phone': '98420 22222',
                'contacts-1-name': '', 'contacts-1-phone': '',            # removed row: left empty
                'emails-TOTAL_FORMS': '1', 'emails-INITIAL_FORMS': '0',
                'emails-0-name': 'Accounts', 'emails-0-email': 'accounts@example.com'}
        data.update(extra)
        return data

    def test_quick_add_and_full_lead(self):
        url = reverse('erp:master_quick_add', args=['districts'])
        d = self.client.post(url, {'name': 'Erode'}).json()
        self.assertTrue(d['ok'])
        again = self.client.post(url, {'name': 'erode'}).json()           # same name: no duplicate
        self.assertEqual(again['id'], d['id'])
        self.assertEqual(self.client.post(url, {'name': ' '}).status_code, 400)
        position = self.client.post(reverse('erp:master_quick_add', args=['positions']), {'name': 'Owner'}).json()

        response = self.client.post(reverse('erp:lead_create'),
                                    self._data(district=d['id'], position=position['id']))
        self.assertRedirects(response, reverse('erp:lead_list'))
        lead = Lead.objects.get(company='Sri Murugan Textiles')
        self.assertEqual((lead.district.name, lead.position.name, lead.gstin), ('Erode', 'Owner', '33ABCDE1234F1Z5'))
        self.assertEqual([(c.name, c.phone) for c in lead.contacts.all()], [('Kumar', '98420 22222')])
        self.assertEqual(lead.emails.get().email, 'accounts@example.com')

        # Edit: remove the contact, add a second e-mail
        contact = lead.contacts.get()
        email = lead.emails.get()
        response = self.client.post(reverse('erp:lead_edit', args=[lead.pk]), self._data(**{
            'contacts-TOTAL_FORMS': '1', 'contacts-INITIAL_FORMS': '1', 'contacts-0-id': contact.pk,
            'contacts-0-lead': lead.pk, 'contacts-0-name': 'Kumar', 'contacts-0-phone': '98420 22222',
            'contacts-0-DELETE': 'on',
            'emails-TOTAL_FORMS': '2', 'emails-INITIAL_FORMS': '1', 'emails-0-id': email.pk, 'emails-0-lead': lead.pk,
            'emails-1-name': 'Owner', 'emails-1-email': 'owner@example.com'}))
        self.assertRedirects(response, reverse('erp:lead_list'))
        self.assertFalse(lead.contacts.exists())
        self.assertEqual(lead.emails.count(), 2)

        # Won -> customer gets the company name and GSTIN
        lead.stage = Lead.WON
        lead.save()
        self.client.post(reverse('erp:lead_to_job', args=[lead.pk]))
        self.assertEqual(Customer.objects.get(name='Sri Murugan Textiles').gstin, '33ABCDE1234F1Z5')

    def test_bad_email_is_refused(self):
        response = self.client.post(reverse('erp:lead_create'), self._data(**{'emails-0-email': 'not-an-email'}))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Lead.objects.filter(company='Sri Murugan Textiles').exists())

    def test_form_page_has_sections(self):
        html = self.client.get(reverse('erp:lead_create')).content.decode()
        for text in ['Basic information', 'Contact details', 'Secondary contacts', 'Secondary emails',
                     'Address details', 'Other details', 'data-quick-add', 'id="quickAdd"']:
            self.assertIn(text, html)
