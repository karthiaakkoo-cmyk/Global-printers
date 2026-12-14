"""Designer and Printing screens: Designing -> Ready to print -> Printing -> Printed."""
import shutil
from decimal import Decimal
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from ..models import Department, JobCard, JobOrder, UserProfile


class DeskTests(TestCase):
    def setUp(self):
        call_command('erp_sample', '--load', verbosity=0)
        self.user = User.objects.create_user('ravi', password='Str0ng-Pass-123', is_staff=True, first_name='Ravi')
        UserProfile.objects.create(user=self.user, mobile='98260 45124', permission=UserProfile.FULL)
        self.client.force_login(self.user)
        JobCard.objects.filter(stage=JobCard.INWARD).update(stage=JobCard.DESIGNING)   # material approved
        self.card = JobCard.objects.filter(status=JobCard.PLANNED).first()

    def test_new_cards_start_in_design(self):
        self.assertEqual(self.card.stage, JobCard.DESIGNING)
        fresh = JobCard.objects.create(customer=self.card.customer, job='Fresh', planned_qty=10)
        self.assertEqual(fresh.stage, JobCard.INWARD)                 # every new card: Inward page first
        self.assertFalse(JobCard.objects.filter(status=JobCard.DONE).exclude(stage=JobCard.PACKED).exists())
        self.assertFalse(JobCard.objects.filter(status=JobCard.RUNNING).exclude(stage=JobCard.PRINTING).exists())

    def test_screens_show_their_own_cards(self):
        page = self.client.get(reverse('erp:designer_desk'))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, self.card.card_no)
        self.assertNotIn(self.card, self.client.get(reverse('erp:printing_desk')).context['ready'])
        self.assertEqual(list(self.client.get(reverse('erp:designer_desk') + '?q=zzzz').context['page']), [])

    def test_full_flow_keeps_who_and_when(self):
        url = reverse('erp:designer_action', args=[self.card.pk])
        self.client.post(url, {'action': 'done'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.design_by), (JobCard.DESIGNED, self.user))
        self.assertIsNotNone(self.card.design_done_at)
        self.assertNotIn(self.card, self.client.get(reverse('erp:printing_desk')).context['ready'])
        self.assertContains(self.client.get(reverse('erp:jobcard_list')), 'Send to printing')
        self.client.post(reverse('erp:jobcard_send_printing', args=[self.card.pk]))
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.READY)
        self.assertIn(self.card, self.client.get(reverse('erp:printing_desk')).context['ready'])

        url = reverse('erp:printing_action', args=[self.card.pk])
        self.client.post(url, {'action': 'start'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.status, self.card.print_by), (JobCard.PRINTING, JobCard.RUNNING, self.user))

        self.client.post(url, {'action': 'done', 'good_qty': '', 'waste_qty': '5'})   # good copies needed
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.PRINTING)

        self.client.post(url, {'action': 'done', 'good_qty': '1,000', 'waste_qty': '20', 'hours': '1.5'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.status, self.card.good_qty, self.card.waste_qty, str(self.card.hours)),
                         (JobCard.PRINTED, JobCard.DONE, 1000, 20, '1.50'))
        self.assertIn(self.card, self.client.get(reverse('erp:printing_desk')).context['done'])
        self.assertContains(self.client.get(reverse('erp:jobcard_detail', args=[self.card.pk])), 'Ravi')

    def test_printing_picks_the_operator(self):
        from ..models import Operator
        op = Operator.objects.first()
        JobCard.objects.filter(pk=self.card.pk).update(stage=JobCard.READY, operator=None)
        page = self.client.get(reverse('erp:printing_desk'))
        self.assertContains(page, 'Select operator')
        url = reverse('erp:printing_action', args=[self.card.pk])
        self.client.post(url, {'action': 'operator', 'operator': str(op.pk)})
        self.card.refresh_from_db()
        self.assertEqual(self.card.operator, op)
        self.client.post(url, {'action': 'start'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.operator), (JobCard.PRINTING, op))
        self.client.post(url, {'action': 'operator', 'operator': ''})
        self.card.refresh_from_db()
        self.assertIsNone(self.card.operator)

    def test_wrong_step_and_back_to_design(self):
        url = reverse('erp:printing_action', args=[self.card.pk])
        self.client.post(url, {'action': 'start'})              # still in design: not possible
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.DESIGNING)
        self.client.post(reverse('erp:designer_action', args=[self.card.pk]), {'action': 'done'})
        self.client.post(reverse('erp:jobcard_send_printing', args=[self.card.pk]))
        self.client.post(url, {'action': 'back'})
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.DESIGNING)

    def test_done_from_list_leaves_the_screens(self):
        self.card.good_qty = 10
        self.card.save()
        self.client.post(reverse('erp:jobcard_status', args=[self.card.pk]), {'status': JobCard.DONE})
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.PRINTED)

    def test_proof_upload(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        with override_settings(MEDIA_ROOT=media):
            url = reverse('erp:designer_action', args=[self.card.pk])
            self.client.post(url, {'action': 'save', 'proof': SimpleUploadedFile('bad.exe', b'x')})
            self.card.refresh_from_db()
            self.assertFalse(self.card.proof)
            self.client.post(url, {'action': 'save', 'proof': SimpleUploadedFile('proof.pdf', b'%PDF-1.4')})
            self.card.refresh_from_db()
            self.assertTrue(self.card.proof.name.endswith('.pdf'))
            self.assertEqual(self.card.stage, JobCard.DESIGNING)

    def test_rights(self):
        dept = Department.objects.create(name='Design team', rights={'designer_desk': ['view']})
        user = User.objects.create_user('des', password='Str0ng-Pass-123', is_staff=True)
        UserProfile.objects.create(user=user, mobile='98260 45125', permission=UserProfile.STAFF, department=dept)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('erp:designer_desk')).status_code, 200)
        self.assertNotEqual(self.client.get(reverse('erp:printing_desk')).status_code, 200)
        self.client.post(reverse('erp:designer_action', args=[self.card.pk]), {'action': 'done'})
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.DESIGNING)    # no Status right: cannot move it

    def test_design_status_and_designer(self):
        url = reverse('erp:designer_action', args=[self.card.pk])
        self.client.post(url, {'action': 'save', 'design_status': 'proof', 'designer': str(self.user.pk)})
        self.card.refresh_from_db()
        self.assertEqual((self.card.design_status, self.card.designer, self.card.stage),
                         (JobCard.D_PROOF, self.user, JobCard.DESIGNING))
        page = self.client.get(reverse('erp:designer_desk') + '?ds=proof&designer=me')
        self.assertEqual(page.context['waiting'], [self.card])

        self.client.post(url, {'action': 'save', 'design_status': 'cancelled', 'designer': str(self.user.pk)})
        self.assertNotIn(self.card, self.client.get(reverse('erp:designer_desk')).context['waiting'])
        self.assertIn(self.card, self.client.get(reverse('erp:designer_desk') + '?ds=cancelled').context['waiting'])

        self.client.post(url, {'action': 'save', 'design_status': 'approved', 'designer': str(self.user.pk)})
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.DESIGNED)       # Approved: waits for "Send to printing"

    def test_cutting(self):
        self.card.stage, self.card.status, self.card.good_qty = JobCard.PRINTED, JobCard.DONE, 500
        self.card.save()
        page = self.client.get(reverse('erp:cutting_desk'))
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.context['waiting'], [self.card])
        self.assertNotIn(self.card, self.client.get(reverse('erp:binding_desk')).context['waiting'])
        url = reverse('erp:cutting_action', args=[self.card.pk])
        self.client.post(url, {'action': 'done'})                       # not started yet
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.PRINTED)
        self.client.post(url, {'action': 'start', 'cut_note': '1/4 cut'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.cut_by, self.card.cut_note), (JobCard.CUTTING, self.user, '1/4 cut'))
        self.client.post(url, {'action': 'back'})
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.PRINTED)
        self.client.post(url, {'action': 'start'})
        self.client.post(url, {'action': 'done', 'cut_qty': '2,000'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.cut_qty), (JobCard.CUT, 2000))
        self.assertIsNotNone(self.card.cut_at)
        self.assertIn(self.card, self.client.get(reverse('erp:cutting_desk')).context['done'])
        self.assertIn(self.card, self.client.get(reverse('erp:cutting_desk') + '?show=cut').context['page'])
        self.assertEqual(self.client.get(reverse('erp:binding_desk')).context['waiting'], [self.card])
        self.assertContains(self.client.get(reverse('erp:jobcard_detail', args=[self.card.pk])), '2,000 pcs')

    def test_cutting_before_printing(self):
        self.card.cut_before = True
        self.card.stage = JobCard.DESIGNED
        self.card.save()
        self.client.post(reverse('erp:jobcard_send_printing', args=[self.card.pk]))
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.PRECUT)              # first to the cutter, not the press
        self.assertNotIn(self.card, self.client.get(reverse('erp:printing_desk')).context['ready'])
        page = self.client.get(reverse('erp:cutting_desk') + '?tab=before')
        self.assertEqual(page.context['waiting'], [self.card])
        self.assertContains(page, 'Before printing')
        self.assertNotIn(self.card, self.client.get(reverse('erp:cutting_desk')).context['waiting'])   # After tab
        url = reverse('erp:cutting_action', args=[self.card.pk])
        self.client.post(url, {'action': 'status', 'to': 'running', 'cut_note': 'A4 to A5'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.pre_cut_by, self.card.pre_cut_note, self.card.cut_note),
                         (JobCard.PRECUTTING, self.user, 'A4 to A5', ''))
        self.client.post(url, {'action': 'status', 'to': 'on_hold', 'hold_reason': 'Blade change'})
        self.card.refresh_from_db()
        self.assertTrue(self.card.cut_on_hold)
        self.client.post(url, {'action': 'status', 'to': 'cut', 'cut_qty': '1000'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.pre_cut_qty, self.card.cut_qty, self.card.cut_on_hold),
                         (JobCard.READY, 1000, None, False))
        self.assertIsNotNone(self.card.pre_cut_at)
        self.assertIn(self.card, self.client.get(reverse('erp:printing_desk')).context['ready'])
        self.assertIn(self.card, self.client.get(reverse('erp:cutting_desk') + '?tab=before&show=cut').context['page'])

    def test_die_cutting(self):
        # Cover: printed -> Die cutting tab (not the normal cutting) -> Binding
        self.card.die_cut, self.card.cut_after = True, False
        self.card.stage, self.card.status, self.card.good_qty = JobCard.PRINTING, JobCard.RUNNING, 0
        self.card.save()
        self.client.post(reverse('erp:printing_action', args=[self.card.pk]), {'action': 'done', 'good_qty': '800'})
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.DIECUT)
        self.assertNotIn(self.card, self.client.get(reverse('erp:cutting_desk')).context['waiting'])
        page = self.client.get(reverse('erp:cutting_desk') + '?tab=die')
        self.assertEqual(page.context['waiting'], [self.card])
        self.assertContains(page, 'Die cutting')
        url = reverse('erp:cutting_action', args=[self.card.pk])
        self.client.post(url, {'action': 'status', 'to': 'running', 'cut_note': 'Die no. 12'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.die_cut_by, self.card.die_cut_note, self.card.cut_note),
                         (JobCard.DIECUTTING, self.user, 'Die no. 12', ''))
        self.client.post(url, {'action': 'status', 'to': 'on_hold', 'hold_reason': 'Die broken'})
        self.card.refresh_from_db()
        self.assertTrue(self.card.cut_on_hold)
        self.client.post(url, {'action': 'status', 'to': 'cut', 'cut_qty': '780'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.die_cut_qty, self.card.cut_qty, self.card.cut_on_hold),
                         (JobCard.CUT, 780, None, False))
        self.assertIsNotNone(self.card.die_cut_at)
        self.assertEqual(self.client.get(reverse('erp:binding_desk')).context['waiting'], [self.card])
        self.assertIn(self.card, self.client.get(reverse('erp:cutting_desk') + '?tab=die&show=cut').context['page'])

    def test_skip_cutting_ticks(self):
        # No cutting before: straight to Ready to print; no cutting after: printed -> Cut (Binding)
        self.card.stage, self.card.cut_after = JobCard.DESIGNED, False
        self.card.save()
        self.card.send_to_printing()
        self.assertEqual(self.card.stage, JobCard.READY)
        self.card.stage, self.card.status, self.card.good_qty = JobCard.PRINTING, JobCard.RUNNING, 0
        self.card.save()
        self.client.post(reverse('erp:printing_action', args=[self.card.pk]), {'action': 'done', 'good_qty': '500'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.no_cutting), (JobCard.CUT, True))
        # "No cutting" on the Before printing tab sends it to printing
        other = JobCard.objects.exclude(pk=self.card.pk).filter(stage=JobCard.DESIGNING).first()
        JobCard.objects.filter(pk=other.pk).update(stage=JobCard.PRECUT, cut_before=True)
        self.client.post(reverse('erp:cutting_action', args=[other.pk]), {'action': 'status', 'to': 'skip'})
        other.refresh_from_db()
        self.assertEqual(other.stage, JobCard.READY)

    def test_no_cutting(self):
        self.card.stage = JobCard.PRINTED
        self.card.save()
        self.client.post(reverse('erp:cutting_action', args=[self.card.pk]), {'action': 'skip'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.no_cutting), (JobCard.CUT, True))
        self.client.post(reverse('erp:binding_action', args=[self.card.pk]), {'action': 'skip'})
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.FINISHED)

    def test_cutting_status_dropdown(self):
        self.card.stage, self.card.status, self.card.good_qty = JobCard.PRINTED, JobCard.DONE, 500
        self.card.save()
        url = reverse('erp:cutting_action', args=[self.card.pk])
        self.client.post(url, {'action': 'status', 'to': 'running'})            # Running = start cutting
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.CUTTING)
        self.client.post(url, {'action': 'status', 'to': 'on_hold'})            # no remarks: not held
        self.card.refresh_from_db()
        self.assertFalse(self.card.cut_on_hold)
        self.client.post(url, {'action': 'status', 'to': 'on_hold', 'hold_reason': 'Blade change'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.cut_on_hold, self.card.hold_reason), (True, 'Blade change'))
        self.assertContains(self.client.get(reverse('erp:cutting_desk')), 'Blade change')
        self.client.post(url, {'action': 'status', 'to': 'running'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.cut_on_hold, self.card.hold_reason), (False, ''))
        self.client.post(url, {'action': 'status', 'to': 'waiting'})            # back to waiting
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.PRINTED)
        self.client.post(url, {'action': 'status', 'to': 'printing'})           # back to printing, on hold there
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.status, self.card.printed_at),
                         (JobCard.PRINTING, JobCard.ON_HOLD, None))
        self.card.stage = JobCard.CUTTING
        self.card.save()
        self.client.post(url, {'action': 'status', 'to': 'cut', 'cut_qty': '480'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.cut_qty), (JobCard.CUT, 480))

    def test_printing_status_and_timer(self):
        from datetime import timedelta
        self.card.stage = JobCard.READY
        self.card.save()
        url = reverse('erp:printing_action', args=[self.card.pk])
        self.client.post(url, {'action': 'status', 'to': 'designing'})        # dropdown: send back to design
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.DESIGNING)
        self.card.stage = JobCard.READY
        self.card.save()
        self.client.post(url, {'action': 'status', 'to': 'running'})          # dropdown: Running = Start
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.status), (JobCard.PRINTING, JobCard.RUNNING))
        self.assertIsNotNone(self.card.print_run_since)
        # 2 hours on the machine, then on hold (the clock stops)
        JobCard.objects.filter(pk=self.card.pk).update(print_run_since=self.card.print_run_since - timedelta(hours=2))
        self.client.post(url, {'action': 'status', 'to': 'on_hold'})            # no remarks: not held
        self.card.refresh_from_db()
        self.assertEqual(self.card.status, JobCard.RUNNING)
        self.client.post(url, {'action': 'status', 'to': 'on_hold', 'hold_reason': ' Paper  not come '})
        self.card.refresh_from_db()
        self.assertEqual((self.card.status, self.card.print_run_since), (JobCard.ON_HOLD, None))
        self.assertEqual(self.card.hold_reason, 'Paper not come')
        self.assertGreaterEqual(self.card.print_secs, 7200)
        page = self.client.get(reverse('erp:printing_desk'))
        self.assertContains(page, '2 h 0 m')
        self.assertTrue(page.context['running'][0].on_hold)
        self.assertContains(page, 'Paper not come')
        # back to running for 30 minutes more, then Printed from the dropdown: hours come from the timer
        self.client.post(url, {'action': 'status', 'to': 'running'})
        self.card.refresh_from_db()
        JobCard.objects.filter(pk=self.card.pk).update(print_run_since=self.card.print_run_since - timedelta(minutes=30))
        self.client.post(url, {'action': 'status', 'to': 'printed', 'good_qty': '', 'hours': ''})   # good copies needed
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.PRINTING)
        self.client.post(url, {'action': 'status', 'to': 'printed', 'good_qty': '900', 'hours': ''})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.hours), (JobCard.PRINTED, Decimal('2.50')))
        self.assertIsNone(self.card.print_run_since)

    def test_typed_hours_win_over_timer(self):
        self.card.stage = JobCard.READY
        self.card.save()
        url = reverse('erp:printing_action', args=[self.card.pk])
        self.client.post(url, {'action': 'start'})
        self.client.post(url, {'action': 'done', 'good_qty': '100', 'hours': '1.75'})
        self.card.refresh_from_db()
        self.assertEqual(self.card.hours, Decimal('1.75'))

    def test_quotation_boxes_go_to_the_job_card(self):
        job = JobOrder.objects.exclude(status__in=JobOrder.NOT_BILLED).first()
        job.processing_type, job.plate_type, job.colour = 'without', 'old', 'Royal blue'
        job.paper_size, job.sides, job.sheets, job.paper_details = 'crown', 'double', '6 pkt', '30 pad'
        job.numbering, job.binding_works, job.binding_note = 'pad', ['numbering', 'pad'], '50 x 2 set'
        job.save()
        form = self.client.get(reverse('erp:jobcard_create') + f'?job={job.pk}').context['form']
        for name, value in (('processing_type', 'without'), ('plate_type', 'old'), ('colour', 'Royal blue'),
                            ('paper_size', 'crown'), ('sides', 'double'), ('sheets', '6 pkt'), ('numbering', 'pad'),
                            ('binding_works', ['numbering', 'pad']), ('binding_note', '50 x 2 set')):
            self.assertEqual(form.initial[name], value, name)
        self.assertIn('30 pad', form.initial['paper_details'])
        page = self.client.get(reverse('erp:job_edit', args=[job.pk])).content.decode()
        for name in ('processing_type', 'plate_type', 'paper_size', 'sides', 'sheets', 'paper_details', 'colour'):
            self.assertIn(f'name="{name}"', page)
        for name in ('numbering', 'binding_works', 'binding_note'):     # binding: job card only
            self.assertNotIn(f'name="{name}"', page)

    def test_machine_comes_from_the_item(self):
        from ..models import Machine, Product
        machine = Machine.objects.order_by('-pk').first()
        item = Product.objects.create(name='Bill book 2', machine=machine)
        job = JobOrder.objects.exclude(status__in=JobOrder.NOT_BILLED).first()
        job.item = item
        job.save()
        form = self.client.get(reverse('erp:jobcard_create') + f'?job={job.pk}').context['form']
        self.assertNotIn('machine', form.fields)   # not asked on the job card form
        self.assertEqual(form.fields['job_order'].widget.details[str(job.pk)]['machine'], machine.pk)
        # the Printing screen shows the card's machine, no dropdown to pick (only a card with no machine gets one)
        self.card.stage = JobCard.READY
        self.card.save()
        page = self.client.get(reverse('erp:printing_desk')).content.decode()
        self.assertNotIn('name="machine"', page)
        self.assertIn(str(self.card.machine), page)

    def test_binding(self):
        self.card.stage, self.card.status, self.card.good_qty, self.card.numbering = JobCard.CUT, JobCard.DONE, 500, 'pad'
        self.card.save()
        page = self.client.get(reverse('erp:binding_desk'))
        self.assertEqual(page.status_code, 200)
        waiting = page.context['waiting']
        self.assertEqual(waiting, [self.card])
        self.assertEqual(waiting[0].work_guess, ['pad'])            # from the card's Number details
        url = reverse('erp:binding_action', args=[self.card.pk])
        self.client.post(url, {'action': 'start'})                       # work needed
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.CUT)
        self.client.post(url, {'action': 'start', 'binding_works': ['numbering', 'pad'], 'binding_note': '50 x 2'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.bind_by, self.card.binding_note), (JobCard.BINDING, self.user, '50 x 2'))
        self.assertEqual(self.card.binding_works, ['numbering', 'pad'])
        self.client.post(url, {'action': 'done', 'bound_qty': '10'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.bound_qty), (JobCard.FINISHED, 10))
        self.assertIsNotNone(self.card.bound_at)
        self.assertIn(self.card, self.client.get(reverse('erp:binding_desk')).context['done'])
        self.assertContains(self.client.get(reverse('erp:jobcard_detail', args=[self.card.pk])), 'Pad making')
        # Done from the list later must not pull it back to Printed
        self.client.post(reverse('erp:jobcard_status', args=[self.card.pk]), {'status': JobCard.DONE})
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.FINISHED)

    def test_binding_works_given_on_the_job_card(self):
        edit = self.client.get(reverse('erp:jobcard_edit', args=[self.card.pk]))
        self.assertContains(edit, 'name="binding_works"')
        self.card.stage, self.card.binding_works = JobCard.CUT, ['numbering', 'perforation', 'book']
        self.card.save()
        page = self.client.get(reverse('erp:binding_desk'))
        self.assertContains(page, 'Perforation')
        self.client.post(reverse('erp:binding_action', args=[self.card.pk]), {'action': 'start'})   # no pick needed
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.BINDING)
        self.assertEqual(self.card.works_display, 'Numbering, Perforation, Book binding')

    def test_each_binding_work_has_status_and_timer(self):
        from datetime import timedelta
        self.card.stage, self.card.binding_works = JobCard.CUT, ['numbering', 'perforation', 'book']
        self.card.save()
        url = reverse('erp:binding_action', args=[self.card.pk])
        self.client.post(url, {'action': 'save', 'st_numbering': 'running'})
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.BINDING)                       # first work started
        self.assertEqual(self.card.work_state('numbering')['status'], 'running')
        # 3 hours later (the next day), numbering on hold; then done after 1 more hour
        info = self.card.binding_done['numbering']
        info['since'] = (timezone.now() - timedelta(hours=3)).isoformat()
        JobCard.objects.filter(pk=self.card.pk).update(binding_done={'numbering': info})
        self.client.post(url, {'action': 'save', 'st_numbering': 'on_hold'})
        self.card.refresh_from_db()
        self.assertGreaterEqual(self.card.work_state('numbering')['secs'], 3 * 3600)
        self.assertIsNone(self.card.work_state('numbering')['since'])
        page = self.client.get(reverse('erp:binding_desk'))
        self.assertContains(page, '⏸ 3 h 0 m')
        self.assertContains(page, 'On hold · 0/3 done')
        self.client.post(url, {'action': 'save', 'st_numbering': 'done', 'st_perforation': 'running'})
        self.card.refresh_from_db()
        self.assertEqual(self.card.works_done_count, 1)
        self.assertEqual(self.card.works_running, ['Perforation'])
        self.assertContains(self.client.get(reverse('erp:binding_desk')), 'Running · 1/3 done')
        self.client.post(url, {'action': 'save', 'st_perforation': 'done', 'st_book': 'done', 'bound_qty': '80'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.bound_qty), (JobCard.FINISHED, 80))   # all done: finished
        self.assertContains(self.client.get(reverse('erp:jobcard_detail', args=[self.card.pk])), '3/3 done')

    def test_pick_works_on_the_screen_when_not_given(self):
        self.card.stage = JobCard.CUT
        self.card.save()
        url = reverse('erp:binding_action', args=[self.card.pk])
        self.client.post(url, {'action': 'save'})
        self.card.refresh_from_db()
        self.assertEqual(self.card.binding_works, [])                       # nothing picked: error, nothing saved
        self.client.post(url, {'action': 'save', 'binding_works': ['folding', 'stitching']})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.binding_works), (JobCard.CUT, ['folding', 'stitching']))

    def test_no_binding(self):
        self.card.stage = JobCard.CUT
        self.card.save()
        self.client.post(reverse('erp:binding_action', args=[self.card.pk]), {'action': 'skip'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.binding_work), (JobCard.FINISHED, JobCard.NO_BINDING))

    def test_packing(self):
        self.card.stage, self.card.bound_qty = JobCard.FINISHED, 40
        self.card.save()
        page = self.client.get(reverse('erp:packing_desk'))
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.context['waiting'], [self.card])
        self.assertNotIn(self.card, self.client.get(reverse('erp:delivery_desk')).context['waiting'])
        url = reverse('erp:packing_action', args=[self.card.pk])
        self.client.post(url, {'action': 'done'})                       # not started yet
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.FINISHED)
        self.client.post(url, {'action': 'start', 'pack_note': 'brown cover'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.pack_by, self.card.pack_note), (JobCard.PACKING, self.user, 'brown cover'))
        self.client.post(url, {'action': 'back'})
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.FINISHED)
        self.client.post(url, {'action': 'start'})
        self.client.post(url, {'action': 'done', 'packets': '4'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.packets), (JobCard.PACKED, 4))
        self.assertIn(self.card, self.client.get(reverse('erp:packing_desk')).context['done'])
        self.assertIn(self.card, self.client.get(reverse('erp:packing_desk') + '?show=packed').context['page'])
        self.assertIn(self.card, self.client.get(reverse('erp:delivery_desk')).context['waiting'])
        self.assertContains(self.client.get(reverse('erp:jobcard_detail', args=[self.card.pk])), '4 box/bundles')

    def test_no_packing(self):
        self.card.stage = JobCard.FINISHED
        self.card.save()
        self.client.post(reverse('erp:packing_action', args=[self.card.pk]), {'action': 'skip'})
        self.card.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.no_packing), (JobCard.PACKED, True))

    def test_delivery_with_challan(self):
        job = JobOrder.objects.filter(status=JobOrder.IN_WORK).first() or JobOrder.objects.exclude(status__in=JobOrder.NOT_BILLED).first()
        JobCard.objects.filter(job_order=job).exclude(pk=self.card.pk).update(stage=JobCard.DELIVERED)
        self.card.job_order, self.card.stage, self.card.good_qty = job, JobCard.PACKED, 900
        self.card.save()
        job.status = JobOrder.IN_WORK
        job.save()
        page = self.client.get(reverse('erp:delivery_desk'))
        self.assertIn(self.card, page.context['waiting'])
        url = reverse('erp:delivery_action', args=[self.card.pk])
        self.client.post(url, {'action': 'deliver', 'delivered_qty': ''})       # qty needed
        self.card.refresh_from_db()
        self.assertEqual(self.card.stage, JobCard.PACKED)
        r = self.client.post(url, {'action': 'deliver', 'delivered_qty': '900', 'delivery_mode': 'courier',
                                   'received_by': 'Kumar', 'delivery_note': 'LR 123', 'print': '1'})
        self.card.refresh_from_db()
        self.assertRedirects(r, reverse('erp:delivery_challan', args=[self.card.pk]))
        self.assertEqual((self.card.stage, self.card.delivered_qty, self.card.received_by, self.card.delivered_by),
                         (JobCard.DELIVERED, 900, 'Kumar', self.user))
        self.assertTrue(self.card.dc_no.startswith('DC-'))
        job.refresh_from_db()
        self.assertEqual(job.status, JobOrder.DELIVERED)                    # all its cards went out
        challan = self.client.get(reverse('erp:delivery_challan', args=[self.card.pk]))
        self.assertContains(challan, self.card.dc_no)
        self.assertContains(challan, 'LR 123')
        dc = self.card.dc_no
        self.client.post(url, {'action': 'undo'})
        self.card.refresh_from_db()
        job.refresh_from_db()
        self.assertEqual((self.card.stage, self.card.dc_no, job.status), (JobCard.PACKED, dc, JobOrder.READY))

    def test_dc_numbers_go_up(self):
        other = JobCard.objects.exclude(pk=self.card.pk).first()
        for c in (self.card, other):
            c.stage = JobCard.PACKED
            c.save()
            self.client.post(reverse('erp:delivery_action', args=[c.pk]), {'action': 'deliver', 'delivered_qty': '5'})
            c.refresh_from_db()
        self.assertEqual(other.dc_number, self.card.dc_number + 1)
        self.assertEqual(self.client.get(reverse('erp:delivery_challan', args=[JobCard.objects.filter(dc_no='').first().pk])).status_code, 302)
