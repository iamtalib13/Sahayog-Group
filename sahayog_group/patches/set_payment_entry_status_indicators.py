import frappe

from sahayog_group.sahayog_group.rent_payment import ensure_payment_entry_status_indicators


def execute():
	"""Define Payment Entry status badge colors (Draft yellow, Submitted green, Cancelled gray).

	Delegates to the after_migrate hook function so the states are
	re-applied on every migrate (DocType sync resets them from ERPNext JSON).
	"""
	ensure_payment_entry_status_indicators()
	frappe.db.commit()
