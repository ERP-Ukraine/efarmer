# See LICENSE file for full copyright and licensing details.

import logging
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

# Interval values are minutes
INTERVALS = [
    ('15', 'Every 15 Minutes'),
    ('30', 'Every 30 Minutes'),
    ('60', 'Every Hour'),
    ('360', 'Every 6 Hours'),
    ('720', 'Every 12 Hours'),
    ('1440', 'Every Day'),
    ('10080', 'Every Week'),
]

# Cron start times drift; without slack an hourly task would slip to the next 15-minute tick.
DUE_SLACK = timedelta(minutes=5)

# The cron runs as superuser and managers can write tasks: only methods made for it may be called.
METHOD_PREFIX = '_periodic_'


class IntegrationPeriodicTask(models.Model):
    _name = 'integration.periodic.task'
    _description = 'Integration Periodic Task'
    _order = 'name'

    name = fields.Char(
        string='Name',
        required=True,
        translate=True,
    )
    method_name = fields.Char(
        string='Method Name',
        required=True,
    )
    integration_type = fields.Selection(
        selection='_get_integration_type_selection',
        string='Store Type',
    )
    scope = fields.Selection(
        selection=[
            ('integration', 'Each Active Store'),
            ('global', 'Once'),
        ],
        string='Runs For',
        required=True,
        default='integration',
    )
    interval = fields.Selection(
        selection=INTERVALS,
        string='Interval',
        required=True,
        default='60',
    )
    is_enabled = fields.Boolean(
        string='Enabled',
        default=True,
    )
    last_run = fields.Datetime(
        string='Last Run',
        readonly=True,
    )
    next_run = fields.Datetime(
        string='Next Run',
        compute='_compute_next_run',
    )

    @api.model
    def _get_integration_type_selection(self):
        return self.env['sale.integration']._fields['type_api'].selection

    @api.depends('last_run', 'interval')
    def _compute_next_run(self):
        for rec in self:
            rec.next_run = rec.last_run and rec.last_run + timedelta(minutes=int(rec.interval))

    @api.constrains('method_name')
    def _check_method_name(self):
        for rec in self:
            method = getattr(self.env['sale.integration'], rec.method_name, None)

            if not rec.method_name.startswith(METHOD_PREFIX) or not callable(method):
                raise ValidationError(_('"%s" is not a periodic task method of E-Commerce Store.') % rec.method_name)

    @api.model
    def _cron_run_due_tasks(self):
        now = fields.Datetime.now()
        tasks = self.search([('is_enabled', '=', True)])

        for task in tasks:
            if task.next_run and task.next_run - DUE_SLACK > now:
                continue

            try:
                task._enqueue_jobs()
            except Exception:
                # One broken task must not stop the others
                _logger.exception('Periodic task "%s" could not be queued', task.name)

    def action_run_now(self):
        self.ensure_one()
        integrations = self._enqueue_jobs()

        if self.scope == 'global':
            message, ttype = _('"%s" is queued.') % self.name, 'success'
        elif integrations:
            message = _('"%(task)s" is queued for: %(stores)s.') % {
                'task': self.name,
                'stores': ', '.join(integrations.mapped('name')),
            }
            ttype = 'success'
        else:
            message, ttype = _('"%s" has no active store to run for.') % self.name, 'warning'

        return self.display_integration_notification(message, title=_('Run Now'), ttype=ttype, reload=True)

    def _enqueue_jobs(self):
        """Queue the task's method: one job per matching active store, or a single job for a global task.

        :return: the stores the jobs were queued for (empty for a global task)
        """
        self.ensure_one()
        integrations = self.env['sale.integration']

        if self.scope == 'global':
            self._delay_method(integrations)
        else:
            domain = [('state', '=', 'active')]
            if self.integration_type:
                domain.append(('type_api', '=', self.integration_type))
            integrations = integrations.search(domain)

            for integration in integrations:
                self._delay_method(integration)

        self.last_run = fields.Datetime.now()

        return integrations

    def _delay_method(self, integration):
        context = {
            'company_id': integration.company_id.id,
            'job_integration_id': integration.id,
        }
        job_kwargs = self._job_kwargs_periodic_task(integration)
        delayable = integration.with_context(**context).with_delay(**job_kwargs)

        return getattr(delayable, self.method_name)()

    def _job_kwargs_periodic_task(self, integration):
        return {
            'priority': 10,  # after orders, before bulk product jobs
            'description': f'{integration.name}: {self.name}' if integration else self.name,
            'identity_key': f'periodic_task-{self.id}-{integration.id}',
        }
