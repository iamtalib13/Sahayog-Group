from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	"""Add Finacle sync tracking fields to Payment Entry."""
	create_custom_fields(
		{
			"Payment Entry": [
				{
					"fieldname": "finacle_sync_section",
					"label": "Finacle Sync",
					"fieldtype": "Section Break",
					"insert_after": "rent_net_payable",
					"depends_on": "eval:doc.compliance",
				},
				{
					"fieldname": "finacle_sync_status",
					"label": "Finacle Sync Status",
					"fieldtype": "Select",
					"options": "Pending\nSuccess\nFailed",
					"default": "Pending",
					"insert_after": "finacle_sync_section",
					"read_only": 1,
					"no_copy": 1,
				},
				{
					"fieldname": "finacle_tran_id",
					"label": "Finacle Tran ID / UTR",
					"fieldtype": "Data",
					"insert_after": "finacle_sync_status",
					"read_only": 0,
					"read_only_depends_on": "eval:1",
					"no_copy": 1,
				},
				{
					"fieldname": "finacle_synced_at",
					"label": "Finacle Synced At",
					"fieldtype": "Datetime",
					"insert_after": "finacle_tran_id",
					"read_only": 0,
					"read_only_depends_on": "eval:1",
					"no_copy": 1,
				},
				{
					"fieldname": "finacle_error",
					"label": "Finacle Error",
					"fieldtype": "Small Text",
					"insert_after": "finacle_synced_at",
					"read_only": 0,
					"read_only_depends_on": "eval:1",
					"no_copy": 1,
				},
			]
		},
		update=True,
	)
