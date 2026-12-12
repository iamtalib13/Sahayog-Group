import frappe

RENT_MODES = ["Sahayog Savings Account", "External Bank - NEFT"]
COMPANY = "Sahayog Multistate Credit Co-op Society Pvt Ltd."


def _ensure_mode(name):
	if frappe.db.exists("Mode of Payment", name):
		return frappe.get_doc("Mode of Payment", name)
	doc = frappe.get_doc({"doctype": "Mode of Payment", "mode_of_payment": name})
	doc.flags.ignore_permissions = True
	doc.insert(ignore_permissions=True)
	return doc


def execute():
	"""Ensure rent Mode of Payment documents exist on every site.

	Rent Payment Entries use these two modes (dropdown restricted to them
	on rent entries): Sahayog Savings Account and External Bank - NEFT.
	They were missing on fresh sites (only Cash/Bank-style standard modes
	exist there), which failed generation. Also map SMCCSPL's Cash
	account so manual entry creation defaults the account correctly.
	"""
	for mode in RENT_MODES + ["Bank"]:
		_ensure_mode(mode)

	if frappe.db.exists("Company", COMPANY):
		abbr = frappe.db.get_value("Company", COMPANY, "abbr")
		cash_account = frappe.db.get_value(
			"Account", {"account_name": "Cash", "company": COMPANY, "is_group": 0}, "name"
		)
		if cash_account:
			for mode in RENT_MODES:
				doc = frappe.get_doc("Mode of Payment", mode)
				row = next((a for a in doc.get("accounts") or [] if a.company == COMPANY), None)
				if row is None:
					doc.append("accounts", {"company": COMPANY, "default_account": cash_account})
					doc.save(ignore_permissions=True)
				elif not row.default_account:
					row.default_account = cash_account
					doc.save(ignore_permissions=True)

	frappe.db.commit()
