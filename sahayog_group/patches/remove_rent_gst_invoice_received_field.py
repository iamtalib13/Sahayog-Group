import frappe


def execute():
	"""Remove redundant Rent GST Invoice Received check from Payment Entry.

	Invoice-received state is already carried by rent_invoice_status
	(Pending/Uploaded/Verified/Rejected) plus rent_invoice_file, so the
	derived check field duplicated that information. Also fix the
	insert_after chain for rent_return_remarks (now follows the file field).
	"""
	name = frappe.db.get_value(
		"Custom Field", {"dt": "Payment Entry", "fieldname": "rent_gst_invoice_received"}, "name"
	)
	if name:
		frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)

	remarks = frappe.db.get_value(
		"Custom Field", {"dt": "Payment Entry", "fieldname": "rent_return_remarks"}, "name"
	)
	if remarks:
		frappe.db.set_value("Custom Field", remarks, "insert_after", "rent_invoice_file")

	frappe.db.commit()
