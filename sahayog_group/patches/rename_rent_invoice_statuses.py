import frappe

OPTIONS = "Invoice Pending\nInvoice Uploaded\nInvoice Verified\nInvoice Rejected\nInvoice Not Required"
DESCRIPTION = (
	"Invoice Not Required: Sahayog Savings landlord with GST not applicable - no invoice needed. "
	"Invoice Pending: invoice required but not uploaded yet. Invoice Uploaded: invoice uploaded, awaiting checker verification. "
	"Invoice Verified: checker verified - Payment Entry can be submitted. "
	"Invoice Rejected: checker rejected with remarks - resubmit the invoice."
)
VALUE_MAP = {
	"Not Required": "Invoice Not Required",
	"Pending": "Invoice Pending",
	"Uploaded": "Invoice Uploaded",
	"Verified": "Invoice Verified",
	"Rejected": "Invoice Rejected",
}


def execute():
	"""Prefix every rent invoice status with 'Invoice ' for clarity.

	Statuses were renamed Not Required -> Invoice Not Required earlier;
	this completes the set (Pending/Uploaded/Verified/Rejected) and
	migrates existing Payment Entry values on sites that already ran the
	earlier rename patch.
	"""
	name = frappe.db.get_value(
		"Custom Field", {"dt": "Payment Entry", "fieldname": "rent_invoice_status"}, "name"
	)
	if name:
		frappe.db.set_value(
			"Custom Field", name,
			{"options": OPTIONS, "description": DESCRIPTION, "default": "Invoice Pending"},
			update_modified=False,
		)

	for old_value, new_value in VALUE_MAP.items():
		frappe.db.set_value(
			"Payment Entry",
			{"rent_invoice_status": old_value},
			"rent_invoice_status",
			new_value,
			update_modified=False,
		)
	frappe.db.commit()
