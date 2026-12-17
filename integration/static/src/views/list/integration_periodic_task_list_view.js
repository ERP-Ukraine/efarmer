/** @odoo-module **/

import { registry } from '@web/core/registry';
import { listView } from '@web/views/list/list_view';
import { ListRenderer } from '@web/views/list/list_renderer';

export class IntegrationPeriodicTaskListRenderer extends ListRenderer {
    static template = 'integration.IntegrationPeriodicTaskListView';
}

registry.category('views').add('integration_periodic_task_list_view', {
    ...listView,
    Renderer: IntegrationPeriodicTaskListRenderer,
});
