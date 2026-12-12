import frappe


def execute():
	"""Rent payment now happens directly on Payment Entry (rent_payment.py).

	Remove the Rent Payment Schedule / Rent Schedule Item DocTypes (and
	their orphaned records) - child first, then parent.
	"""
	for name in ("Rent Schedule Item", "Rent Payment Schedule"):
		if frappe.db.exists("DocType", name):
			frappe.delete_doc("DocType", name, ignore_permissions=True, force=True)

	frappe.db.commit()
