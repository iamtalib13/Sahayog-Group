import frappe


def execute():
	"""Default Create User Automatically = 1 and hide User ID until unticked."""
	frappe.make_property_setter(
		{
			"doctype": "Employee",
			"fieldname": "create_user_automatically",
			"property": "default",
			"value": "1",
		},
		is_system_generated=False,
	)
	frappe.make_property_setter(
		{
			"doctype": "Employee",
			"fieldname": "user_id",
			"property": "depends_on",
			"value": "eval:!doc.create_user_automatically || doc.user_id",
		},
		is_system_generated=False,
	)
	frappe.db.commit()
