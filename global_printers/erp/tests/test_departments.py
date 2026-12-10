"""Master Data -> Departments: list with sections, the Sections pop-up, created / updated by."""
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ..models import Department, Section


class DepartmentSectionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser('owner', 'o@example.com', 'Str0ng-Pass-123',
                                                   first_name='Prakash', last_name='R')
        self.client.force_login(self.owner)
        self.list_url = reverse('erp:master_list', args=['departments'])

    def test_create_department_keeps_who_and_when(self):
        r = self.client.post(reverse('erp:master_create', args=['departments']),
                             {'name': 'Sales & CRM', 'order': '1', 'is_active': 'on'})
        self.assertRedirects(r, self.list_url)
        d = Department.objects.get(name='Sales & CRM')
        self.assertEqual((d.created_by, d.updated_by), (self.owner, self.owner))
        self.assertIsNotNone(d.created_at)
        page = self.client.get(self.list_url)
        for text in ('Department creation', 'Total sections', 'Without sections', 'PRAKASH R', '0 sections',
                     'secDialog', 'sectionsData', '+ Create Department', 'data-list-foot'):
            self.assertContains(page, text)
        self.assertEqual(page.context['kpi']['empty'], 1)

    def test_sections_add_rename_delete(self):
        d = Department.objects.create(name='Sales & CRM')
        add = reverse('erp:section_add', args=[d.pk])
        r = self.client.post(add, {'name': '  Manager '}, HTTP_ACCEPT='application/json').json()
        self.assertTrue(r['ok'])
        self.assertEqual((r['section']['name'], r['section']['created_by']['name']), ('Manager', 'PRAKASH R'))
        self.client.post(add, {'name': 'CRM & Customer Experience Coordinator'})
        dup = self.client.post(add, {'name': 'manager'})
        self.assertEqual(dup.status_code, 400)
        self.assertIn('already', dup.json()['error'])
        self.assertEqual(self.client.post(add, {'name': ' '}).status_code, 400)

        s = Section.objects.get(name='Manager')
        r = self.client.post(reverse('erp:section_edit', args=[s.pk]), {'name': 'Sales Manager'}).json()
        self.assertEqual(r['section']['name'], 'Sales Manager')
        self.assertEqual(self.client.post(reverse('erp:section_edit', args=[s.pk]),
                                          {'name': 'crm & customer experience coordinator'}).status_code, 400)

        page = self.client.get(self.list_url)
        self.assertContains(page, '2 sections')
        self.assertEqual((page.context['kpi']['sections'], page.context['kpi']['largest']), (2, ('Sales & CRM', 2)))
        self.assertEqual(len(page.context['sections_data'][d.pk]['sections']), 2)
        self.assertEqual(self.client.get(self.list_url + '?q=sales manager').context['page'].paginator.count, 1)

        self.assertTrue(self.client.post(reverse('erp:section_delete', args=[s.pk])).json()['ok'])
        self.assertEqual(d.sections.count(), 1)
        # Deleting a department takes its sections with it
        self.client.post(reverse('erp:master_delete', args=['departments', d.pk]))
        self.assertFalse(Section.objects.exists())

    def test_sections_need_full_access(self):
        from ..models import UserProfile
        staff = User.objects.create_user('ravi', password='Str0ng-Pass-123')
        UserProfile.objects.create(user=staff, permission=UserProfile.STAFF)
        self.client.force_login(staff)
        d = Department.objects.create(name='Accounts')
        r = self.client.post(reverse('erp:section_add', args=[d.pk]), {'name': 'Cashier'})
        self.assertNotEqual(r.status_code, 200)
        self.assertFalse(Section.objects.exists())
