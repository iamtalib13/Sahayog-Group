import frappe


def execute():
	"""Default Supplier Group = Landlord for new Supplier documents.

	Property Setter (not a DocType JSON edit on ERPNext's Supplier) so the
	default travels to every site via this patch on migrate.
	"""
	if not frappe.db.exists("Supplier Group", "Landlord"):
		frappe.get_doc(
			{"doctype": "Supplier Group", "supplier_group_name": "Landlord", "is_group": 0}
		).insert(ignore_permissions=True)

	frappe.make_property_setter(
		{
			"doctype": "Supplier",
			"fieldname": "supplier_group",
			"property": "default",
			"value": "Landlord",
		},
		is_system_generated=False,
	)
	frappe.db.commit()
