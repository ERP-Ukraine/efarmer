# See LICENSE file for full copyright and licensing details.

import gc
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .config.integration_init import OdooIntegrationInit


def _periodic_test(self):
    return True


@tagged('post_install', '-at_install', 'test_periodic_tasks')
class TestPeriodicTasks(OdooIntegrationInit):
    """The Periodic Tasks cron queues a job for every task that is due and only then."""

    def setUp(self):
        super().setUp()

        patcher = patch.object(type(self.env['sale.integration']), '_periodic_test', _periodic_test, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)

        # Leave only the tasks and the stores of this test to the cron
        self.env['integration.periodic.task'].search([]).is_enabled = False
        self.stores = self.get_all_integrations()
        for store in self.env['sale.integration'].search([]):
            store.state = 'active' if store in self.stores else 'draft'
        self.jobs_before = self.env['queue.job'].search([])

    def _task(self, **vals):
        return self.env['integration.periodic.task'].create({
            'name': 'Test Task',
            'method_name': '_periodic_test',
            'interval': '60',
            **vals,
        })

    def _jobs(self):
        return self.env['queue.job'].search([
            ('id', 'not in', self.jobs_before.ids),
            ('identity_key', '=like', 'periodic_task-%'),
        ])

    def test_due_task_queues_job_per_active_store(self):
        task = self._task()
        cron = self.env['integration.periodic.task']

        cron._cron_run_due_tasks()

        jobs = self._jobs()
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs.integration_id, self.stores, 'One job per active store')
        self.assertTrue(task.last_run, 'Last run is recorded')

        jobs.state = 'done'
        cron._cron_run_due_tasks()
        self.assertEqual(self._jobs(), jobs, 'A task that ran 0 minutes ago is not due')

        self.integration_no_api_2.state = 'draft'
        task.last_run = fields.Datetime.now() - timedelta(minutes=58)
        cron._cron_run_due_tasks()
        new_jobs = self._jobs() - jobs
        self.assertEqual(len(new_jobs), 1, 'An hourly task is due a few minutes early, not a cron tick late')
        self.assertEqual(new_jobs.integration_id, self.integration_no_api_1, 'A draft store is skipped')

    def test_global_task_queues_single_job_and_disabled_task_none(self):
        self._task(scope='global')
        self._task(is_enabled=False, integration_type='no_api')

        self.env['integration.periodic.task']._cron_run_due_tasks()

        jobs = self._jobs()
        self.assertEqual(len(jobs), 1, 'The global task queues one job, the disabled one none')
        self.assertFalse(jobs.integration_id, 'The global job is not bound to a store')

    def test_only_periodic_methods_are_accepted(self):
        task = self._task()

        for method_name in ('unlink', '_periodic_missing'):
            with self.assertRaises(ValidationError):
                task.method_name = method_name

    def test_broken_task_does_not_stop_the_others(self):
        broken = self._task(name='A Broken Task', scope='global')
        task = self._task(name='B Working Task', scope='global')
        self.env.flush_all()
        # A module update does not rewrite a "noupdate" task when its method is renamed
        self.env.cr.execute(
            "UPDATE integration_periodic_task SET method_name = '_periodic_missing' WHERE id = %s", [broken.id],
        )
        broken.invalidate_recordset()

        with mute_logger(
            'odoo.addons.integration.models.integration_periodic_task',
            'odoo.addons.integration_queue_job.delay',
        ):
            self.env['integration.periodic.task']._cron_run_due_tasks()
            # The job that was never queued logs a warning when it is garbage collected, so collect it here
            gc.collect()

        self.assertEqual(self._jobs().mapped('name'), [task.name])
        self.assertFalse(broken.last_run, 'The broken task is tried again on the next cron run')
