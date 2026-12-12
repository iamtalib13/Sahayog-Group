import frappe

COMPANIES = [
	("Sahayog Multistate Credit Co-op Society Pvt Ltd.", "SMCCSPL"),
	("Sahayog Super Multispecialty Hospital", "SSMH"),
]

MULTISTATE = "Sahayog Multistate Credit Co-op Society Pvt Ltd."


def _ensure_company(company_name, abbr):
	"""Create the ERPNext Company (with standard chart) if missing on this site."""
	if frappe.db.exists("Company", company_name) or frappe.db.exists("Company", {"abbr": abbr}):
		return
	doc = frappe.get_doc({
		"doctype": "Company",
		"company_name": company_name,
		"abbr": abbr,
		"country": "India",
		"default_currency": "INR",
		"create_chart_of_accounts_based_on": "Standard Template",
		"chart_of_accounts": "India - Chart of Accounts",
		"gst_category": "Unregistered",
		"default_gst_rate": 18.0,
		"enable_perpetual_inventory": 1,
		"valuation_method": "FIFO",
	})
	doc.flags.ignore_permissions = True
	doc.insert(ignore_permissions=True)


def _ensure_account(account_name, parent_account, company, abbr, account_type=None, root_type=None):
	full_name = f"{account_name} - {abbr}"
	if frappe.db.exists("Account", full_name) or not frappe.db.exists("Account", parent_account):
		return full_name if frappe.db.exists("Account", full_name) else None
	acc = frappe.get_doc({
		"doctype": "Account",
		"account_name": account_name,
		"parent_account": parent_account,
		"company": company,
		"account_type": account_type,
		"root_type": root_type,
		"is_group": 0,
	})
	acc.flags.ignore_permissions = True
	acc.insert(ignore_permissions=True)
	return acc.name


def _ensure_party_account(parenttype, parent, company, account):
	existing = frappe.db.exists(
		"Party Account",
		{"parenttype": parenttype, "parent": parent, "company": company},
	)
	if existing:
		frappe.db.set_value("Party Account", existing, "account", account)
		return
	pa = frappe.get_doc({
		"doctype": "Party Account",
		"parenttype": parenttype,
		"parentfield": "accounts",
		"parent": parent,
		"company": company,
		"account": account,
		"idx": 1,
	})
	pa.flags.ignore_permissions = True
	pa.insert(ignore_permissions=True)


def execute():
	"""Ensure both Sahayog ERPNext Companies exist on every site.

	The Multistate company was created manually on the dev site, so other
	sites never got it via git. Also (re)create its dependent accounts
	(Landlord Payable + rental accounts) which earlier seed patches skip
	when the company is missing at their execution time.
	"""
	for company_name, abbr in COMPANIES:
		_ensure_company(company_name, abbr)
	frappe.db.commit()

	if not frappe.db.exists("Company", MULTISTATE):
		return
	abbr = frappe.db.get_value("Company", MULTISTATE, "abbr")

	_ensure_account("Rent Account", f"Indirect Expenses - {abbr}", MULTISTATE, abbr,
		account_type="Expense Account", root_type="Expense")
	_ensure_account("GST on Rent", f"Tax Assets - {abbr}", MULTISTATE, abbr,
		account_type="Tax", root_type="Asset")
	_ensure_account("RCM Payable on Rent", f"Duties and Taxes - {abbr}", MULTISTATE, abbr,
		account_type="Tax", root_type="Liability")
	_ensure_account("TDS Payable on Rent", f"Duties and Taxes - {abbr}", MULTISTATE, abbr,
		account_type="Tax", root_type="Liability")
	_ensure_account("Sahayog Bank", f"Bank Accounts - {abbr}", MULTISTATE, abbr,
		account_type="Bank", root_type="Asset")

	landlord_payable = _ensure_account(
		"Landlord Payable", f"Accounts Payable - {abbr}", MULTISTATE, abbr,
		account_type="Payable",
	)
	if landlord_payable:
		if frappe.db.exists("Supplier Group", "Landlord"):
			_ensure_party_account("Supplier Group", "Landlord", MULTISTATE, landlord_payable)
		for s_name in frappe.get_all(
			"Supplier", filters={"supplier_group": "Landlord"}, pluck="name"
		):
			_ensure_party_account("Supplier", s_name, MULTISTATE, landlord_payable)

	frappe.db.commit()
