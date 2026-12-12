import frappe


def execute():
	"""Default Payment Type = Pay for new Payment Entry documents.

	Property Setter patch so the default travels to every site via pull +
	migrate, same as setting Default in the DocType UI on one site.
	"""
	frappe.make_property_setter(
		{
			"doctype": "Payment Entry",
			"fieldname": "payment_type",
			"property": "default",
			"value": "Pay",
		},
		is_system_generated=False,
	)
	frappe.db.commit()
