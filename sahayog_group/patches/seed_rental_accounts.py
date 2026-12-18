import frappe


def execute():
	"""Seed standard Rental Accounts (Rent, GST, RCM, TDS) for Sahayog Multistate Credit Co-op Society Pvt Ltd."""
	company_name = "Sahayog Multistate Credit Co-op Society Pvt Ltd."
	if not frappe.db.exists("Company", company_name):
		return

	company_abbr = frappe.db.get_value("Company", company_name, "abbr")

	accounts = [
		{
			"account_name": "Rent Account",
			"account_number": "01790010007",
			"parent_account": f"Indirect Expenses - {company_abbr}",
			"account_type": "Expense Account",
			"root_type": "Expense",
		},
		{
			"account_name": "GST on Rent",
			"parent_account": f"Tax Assets - {company_abbr}",
			"account_type": "Tax",
			"root_type": "Asset",
			"is_group": 1,
		},
		{
			"account_name": "RCM Payable on Rent",
			"parent_account": f"Duties and Taxes - {company_abbr}",
			"account_type": "Tax",
			"root_type": "Liability",
		},
		{
			"account_name": "TDS Payable on Rent",
			"parent_account": f"Duties and Taxes - {company_abbr}",
			"account_type": "Tax",
			"root_type": "Liability",
		},
	]

	for acc in accounts:
		full_account_name = f"{acc['account_name']} - {company_abbr}"
		if not frappe.db.exists("Account", full_account_name):
			doc = frappe.get_doc(
				{
					"doctype": "Account",
					"account_name": acc["account_name"],
					"account_number": acc.get("account_number"),
					"company": company_name,
					"parent_account": acc["parent_account"],
					"account_type": acc.get("account_type"),
					"root_type": acc.get("root_type"),
					"is_group": acc.get("is_group", 0),
				}
			)
			doc.insert(ignore_permissions=True)

	frappe.db.commit()
