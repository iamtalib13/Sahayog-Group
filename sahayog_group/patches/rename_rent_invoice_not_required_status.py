import frappe

OPTIONS = "Invoice Pending\nInvoice Uploaded\nInvoice Verified\nInvoice Rejected\nInvoice Not Required"
DESCRIPTION = (
	"Invoice Not Required: Sahayog Savings landlord with GST not applicable - no invoice needed. "
	"Invoice Pending: invoice required but not uploaded yet. Invoice Uploaded: invoice uploaded, awaiting checker verification. "
	"Invoice Verified: checker verified - Payment Entry can be submitted. "
	"Invoice Rejected: checker rejected with remarks - resubmit the invoice."
)


def execute():
	"""Rename rent invoice status 'Not Required' -> 'Invoice Not Required'.

	"Not Required" alone was ambiguous (not required for what?). The new
	value names the invoice explicitly. Existing Payment Entries carrying
	the old value are migrated; the field definition (options + help text
	defining every status) is updated to match.
	"""
	name = frappe.db.get_value(
		"Custom Field", {"dt": "Payment Entry", "fieldname": "rent_invoice_status"}, "name"
	)
	if name:
		frappe.db.set_value(
			"Custom Field", name,
			{"options": OPTIONS, "description": DESCRIPTION},
			update_modified=False,
		)

	for old_value, new_value in (
		("Not Required", "Invoice Not Required"),
		("Pending", "Invoice Pending"),
		("Uploaded", "Invoice Uploaded"),
		("Verified", "Invoice Verified"),
		("Rejected", "Invoice Rejected"),
	):
		frappe.db.set_value(
			"Payment Entry",
			{"rent_invoice_status": old_value},
			"rent_invoice_status",
			new_value,
			update_modified=False,
		)
	frappe.db.commit()
