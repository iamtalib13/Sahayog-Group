import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	"""Keep only Finacle Integration tab and Finacle FI URL on System Settings."""
	for fieldname in (
		"finacle_env_col",
		"finacle_environment",
		"finacle_bank_id",
		"finacle_channel_id",
		"finacle_timeout",
		"finacle_verify_ssl",
	):
		cf_name = frappe.db.get_value("Custom Field", {"dt": "System Settings", "fieldname": fieldname})
		if cf_name:
			frappe.delete_doc("Custom Field", cf_name, ignore_permissions=True)

	create_custom_fields(
		{
			"System Settings": [
				{
					"fieldname": "finacle_integration_tab",
					"label": "Finacle Integration",
					"fieldtype": "Tab Break",
					"insert_after": "frappectl_help",
				},
				{
					"fieldname": "finacle_fi_url",
					"label": "Finacle FI URL",
					"fieldtype": "Data",
					"default": "https://smcprd.sahayog.net.in:2950/FISERVLET/fihttp",
					"insert_after": "finacle_integration_tab",
				},
			]
		},
		update=True,
	)
