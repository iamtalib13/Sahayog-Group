import frappe


def execute():
	"""Restrict Supplier.hold_type to only 'Payments' and default it to 'Payments'."""
	for prop, val in (("default", "Payments"), ("options", "Payments")):
		frappe.make_property_setter(
			{
				"doctype": "Supplier",
				"fieldname": "hold_type",
				"property": prop,
				"value": val,
				"property_type": "Text" if prop == "options" else "Data",
			}
		)
