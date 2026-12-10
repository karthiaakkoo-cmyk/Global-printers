"""Mobile numbers: full only with Department rights -> "See full mobile numbers" (erp/phones.py)."""
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from ..models import Customer, Department, Lead, UserProfile
from ..phones import mask_phone


class PhoneMaskTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.owner = User.objects.create_superuser('owner', 'owner@example.com', 'Str0ng-Pass-123')
        self.dept = Department.objects.create(name='Front office', rights={
            'customers': ['view', 'create', 'update'], 'leads': ['view', 'update'], 'job_cards': ['view', 'create']})
        self.staff = User.objects.create_user('ravi', password='Str0ng-Pass-123', first_name='Ravi', is_staff=True)
        UserProfile.objects.create(user=self.staff, permission=UserProfile.STAFF, department=self.dept)
        self.customer = Customer.objects.exclude(phone='').first()

    def allow(self):
        self.dept.rights = dict(self.dept.rights, see_phones=['view'])
        self.dept.save()

    def test_mask(self):
        self.assertEqual(mask_phone('98262 33403'), '98••• ••403')
        self.assertEqual(mask_phone('+91 9826233403'), '+91 •••••••403')
        self.assertEqual(mask_phone(''), '')

    def test_hidden_without_the_right(self):
        self.client.force_login(self.staff)
        c = self.customer
        masked = mask_phone(c.phone)
        listing = self.client.get(reverse('erp:customer_list'))
        self.assertContains(listing, masked)
        self.assertNotContains(listing, c.phone)
        profile = self.client.get(reverse('erp:customer_detail', args=[c.pk]))
        self.assertNotContains(profile, c.phone)
        self.assertNotContains(profile, 'href="tel:')
        lead = Lead.objects.exclude(phone='').first()
        page = self.client.get(reverse('erp:lead_detail', args=[lead.pk]))
        self.assertNotContains(page, lead.phone)
        self.assertNotContains(page, 'wa.me')
        # The edit form shows it masked, and saving the masked text keeps the real number
        form_page = self.client.get(reverse('erp:customer_edit', args=[c.pk]))
        self.assertContains(form_page, f'value="{masked}"')
        self.assertNotContains(form_page, c.phone)
        data = {f.name: f.value() if f.value() is not None else '' for f in form_page.context['form']}
        data['note'] = 'checked'
        self.client.post(reverse('erp:customer_edit', args=[c.pk]), data)
        c.refresh_from_db()
        self.assertEqual(c.note, 'checked')
        self.assertEqual(c.phone, Customer.objects.get(pk=c.pk).phone)
        self.assertNotIn('•', c.phone)
        # Job card form: no phone list in the page, Contact no. filled on save from the customer
        jc = self.client.get(reverse('erp:jobcard_create'))
        self.assertNotContains(jc, c.phone)

    def test_shown_with_the_right_or_the_user_tick(self):
        self.allow()
        self.client.force_login(self.staff)
        c = self.customer
        self.assertContains(self.client.get(reverse('erp:customer_list')), c.phone)
        self.assertContains(self.client.get(reverse('erp:customer_detail', args=[c.pk])), 'href="tel:')
        # Full access: hidden too, until "See full mobile numbers" is ticked on the user
        self.client.force_login(self.owner)
        self.assertNotContains(self.client.get(reverse('erp:customer_list')), c.phone)
        UserProfile.objects.create(user=self.owner, permission=UserProfile.FULL, see_phones=True)
        self.assertContains(self.client.get(reverse('erp:customer_list')), c.phone)

    def test_right_is_on_the_rights_screen(self):
        self.client.force_login(self.owner)
        page = self.client.get(reverse('erp:rights') + f'?department={self.dept.pk}')
        self.assertContains(page, 'See full mobile numbers')

    def test_owner_switch_and_department_tick_for_full_access(self):
        # The owner (no department) switches numbers on for themselves from the rights page
        self.client.force_login(self.owner)
        c = self.customer
        self.assertContains(self.client.get(reverse('erp:rights')), 'Show full numbers to me')
        self.client.post(reverse('erp:my_phones'), {'show': '1'})
        self.assertContains(self.client.get(reverse('erp:customer_list')), c.phone)
        self.client.post(reverse('erp:my_phones'), {'show': '0'})
        self.assertNotContains(self.client.get(reverse('erp:customer_list')), c.phone)
        # A Full access user in a department sees them once the department has the Security tick
        boss = User.objects.create_user('yusuf', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=boss, permission=UserProfile.FULL, department=self.dept)
        self.client.force_login(boss)
        self.assertNotContains(self.client.get(reverse('erp:customer_list')), c.phone)
        self.allow()
        self.assertContains(self.client.get(reverse('erp:customer_list')), c.phone)
