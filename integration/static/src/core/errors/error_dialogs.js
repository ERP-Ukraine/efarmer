import { patch } from "@web/core/utils/patch";
import { registry } from "@web/core/registry";
import { WarningDialog } from "@web/core/errors/error_dialogs";
import { FormErrorDialog } from "@web/views/form/form_error_dialog/form_error_dialog";

// ErrorStore puts blank lines before "Error Exxx:" to set the text apart in tracebacks; the dialogs need none.
const ERROR_STORE_GAP = /^\s*\n(?=Error E\d+:)/;

function withoutErrorStoreGap(message) {
    return typeof message === "string" ? message.replace(ERROR_STORE_GAP, "") : message;
}

patch(WarningDialog.prototype, {
    setup() {
        super.setup(...arguments);
        this.message = withoutErrorStoreGap(this.message);
    },
});

// Shown when saving a form fails on leaving it, and by the Save button itself in Odoo 17 and 18.
patch(FormErrorDialog.prototype, {
    setup() {
        super.setup(...arguments);
        this.message = withoutErrorStoreGap(this.message);
    },
});

registry
    .category("error_dialogs")
    .add("odoo.addons.integration.exceptions.ApiImportError", WarningDialog);
