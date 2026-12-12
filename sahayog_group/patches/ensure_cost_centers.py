import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

MULTISTATE = "Sahayog Multistate Credit Co-op Society Pvt Ltd."

# Branch cost centers present on the dev site (created manually there).
# Seeded here so every site gets the same branch cost centers under SMCCSPL.
BRANCH_COST_CENTERS = [
	# (cost_center_name, cost_center_number, custom_zone, custom_state)
	("1035 - Wardha", "1035", None, None),
	("1059 - Pune RO - Rent", "1059", "ZONE-1", "Maharashtra"),
	("Gondia HO", None, "ZONE-1", "Maharashtra"),
]


def execute():
	# Zone/State custom fields on Cost Center (created via UI on dev site;
	# the quick-entry patch only flags them if they already exist).
	create_custom_fields(
		{
			"Cost Center": [
				{
					"fieldname": "custom_zone",
					"label": "Zone",
					"fieldtype": "Select",
					"options": "\nZONE-1\nZONE-2\nZONE-3\nZONE-4\nZONE-5\nZONE-6\nZONE-7",
					"insert_after": "cost_center_name",
					"allow_in_quick_entry": 1,
				},
				{
					"fieldname": "custom_state",
					"label": "State",
					"fieldtype": "Data",
					"insert_after": "custom_zone",
					"allow_in_quick_entry": 1,
				},
			]
		},
		update=True,
	)

	if not frappe.db.exists("Company", MULTISTATE):
		return
	abbr = frappe.db.get_value("Company", MULTISTATE, "abbr")
	root_name = f"{MULTISTATE} - {abbr}"
	if not frappe.db.exists("Cost Center", root_name):
		return

	for display_name, number, zone, state in BRANCH_COST_CENTERS:
		full_name = f"{display_name} - {abbr}"
		if frappe.db.exists("Cost Center", full_name):
			continue
		doc = frappe.get_doc({
			"doctype": "Cost Center",
			"cost_center_name": display_name,
			"parent_cost_center": root_name,
			"company": MULTISTATE,
			"is_group": 0,
			"cost_center_number": number,
			"custom_zone": zone,
			"custom_state": state,
		})
		doc.flags.ignore_permissions = True
		doc.insert(ignore_permissions=True)

	frappe.db.commit()
