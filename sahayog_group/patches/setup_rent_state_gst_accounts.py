import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

COMPANY_NAME = "Sahayog Multistate Credit Co-op Society Pvt Ltd."

STATE_GST_ACCOUNTS = [
	{"state": "Madhya Pradesh", "gstin": "23AAMAS3048R1ZV", "account_name": "Input GST MP", "foracid": "115501390030001", "sol_id": "1155"},
	{"state": "Jammu & Kashmir", "gstin": "01AAMAS3048R1Z1", "account_name": "Input GST JK", "foracid": "123401390030001", "sol_id": "1234"},
	{"state": "Chandigarh", "gstin": "04AAMAS3048R1ZV", "account_name": "Input GST CH", "foracid": "123501390030001", "sol_id": "1235"},
	{"state": "Puducherry", "gstin": "34AAMAS3048R1ZS", "account_name": "Input GST PU", "foracid": "123301390030001", "sol_id": "1233"},
	{"state": "Karnataka", "gstin": "29AAMAS3048R1ZJ", "account_name": "Input GST KR", "foracid": "112201390030001", "sol_id": "1122"},
	{"state": "Maharashtra", "gstin": "27AAMAS3048R1ZN", "account_name": "Input GST MH", "foracid": "100001390030001", "sol_id": "1000"},
	{"state": "Uttarakhand", "gstin": "05AAMAS3048R1ZT", "account_name": "Input GST UK", "foracid": "115901390030001", "sol_id": "1159"},
]


def execute():
	"""Create state-wise Input GST accounts, add Company mapping table, and populate Rental Accounts."""
	create_custom_fields(
		{
			"Company": [
				{
					"fieldname": "custom_state_gst_accounts",
					"label": "State GST Accounts",
					"fieldtype": "Table",
					"options": "Rent State GST Account",
					"insert_after": "custom_tds_account",
				}
			]
		},
		update=True,
	)

	if not frappe.db.exists("Company", COMPANY_NAME):
		return

	abbr = frappe.db.get_value("Company", COMPANY_NAME, "abbr")
	rent_acc = frappe.db.get_value(
		"Account", {"company": COMPANY_NAME, "account_name": "Rent Account"}, "name"
	)
	if rent_acc and not frappe.db.get_value("Account", rent_acc, "account_number"):
		frappe.db.set_value("Account", rent_acc, "account_number", "01790010007")

	parent_account = f"GST on Rent - {abbr}"
	if frappe.db.exists("Account", parent_account) and not frappe.db.get_value("Account", parent_account, "is_group"):
		frappe.db.set_value("Account", parent_account, "is_group", 1)

	state_account_names = {}
	for row in STATE_GST_ACCOUNTS:
		existing = frappe.db.get_value(
			"Account",
			{"company": COMPANY_NAME, "account_name": row["account_name"]},
			"name",
		)
		if not existing:
			doc = frappe.get_doc(
				{
					"doctype": "Account",
					"account_name": row["account_name"],
					"account_number": row["foracid"],
					"company": COMPANY_NAME,
					"parent_account": parent_account,
					"account_type": "Tax",
					"root_type": "Asset",
					"is_group": 0,
				}
			).insert(ignore_permissions=True)
			existing = doc.name
		else:
			acc_doc = frappe.get_doc("Account", existing)
			changed = False
			if not acc_doc.account_number:
				acc_doc.account_number = row["foracid"]
				changed = True
			if acc_doc.parent_account != parent_account:
				acc_doc.parent_account = parent_account
				changed = True
			if changed:
				acc_doc.save(ignore_permissions=True)
		state_account_names[row["state"]] = existing

	company = frappe.get_doc("Company", COMPANY_NAME)
	defaults = {
		"custom_rent_account": f"Rent Account - {abbr}",
		"custom_rcm_account": f"RCM Payable on Rent - {abbr}",
		"custom_tds_account": f"TDS Payable on Rent - {abbr}",
	}
	for field, acc in defaults.items():
		if not company.get(field) and frappe.db.exists("Account", acc):
			company.set(field, acc)

	if not company.get("custom_gst_account") or company.get("custom_gst_account") == parent_account:
		company.set("custom_gst_account", state_account_names["Maharashtra"])

	existing_states = {d.state for d in (company.get("custom_state_gst_accounts") or [])}
	for row in STATE_GST_ACCOUNTS:
		if row["state"] not in existing_states:
			company.append(
				"custom_state_gst_accounts",
				{
					"state": row["state"],
					"gst_account": state_account_names[row["state"]],
				},
			)

	company.save(ignore_permissions=True)
	frappe.db.commit()
