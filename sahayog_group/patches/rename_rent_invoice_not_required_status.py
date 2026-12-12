import frappe

OPTIONS = "Pending\nUploaded\nVerified\nRejected\nInvoice Not Required"
DESCRIPTION = (
	"Invoice Not Required: Sahayog Savings landlord with GST not applicable - no invoice needed. "
	"Pending: invoice required but not uploaded yet. Uploaded: invoice uploaded, awaiting checker verification. "
	"Verified: checker verified - Payment Entry can be submitted. "
	"Rejected: checker rejected with remarks - resubmit the invoice."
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

	frappe.db.set_value(
		"Payment Entry",
		{"rent_invoice_status": "Not Required"},
		"rent_invoice_status",
		"Invoice Not Required",
		update_modified=False,
	)
	frappe.db.commit()
