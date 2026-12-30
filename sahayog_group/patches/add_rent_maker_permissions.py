import frappe

# Rent Maker grants that were made by editing ERPNext/Frappe DocType JSONs
# on the dev bench (they only exist in bench-local commits there).
# Stock ERPNext/Frappe know nothing about this role, so a fresh bench
# install loses these permissions. Granting them here via Custom DocPerm
# (same pattern as add_rent_roles_account_read) makes sahayog_group alone
# sufficient: Account and Payment Entry are already granted by earlier
# rent patches, the rest are granted below.
ROLE = "Rent Maker"
PERMISSIONS = {
	"Bank Account": ("read", "email", "print", "report"),
	"Cost Center": ("create", "read", "write", "delete", "print", "export", "report"),
	"Currency": ("read", "email", "print", "report"),
	"GL Entry": ("create", "read", "write", "delete", "email", "print", "export", "report"),
	"Mode of Payment": ("read", "email", "print", "report"),
	"Supplier": ("create", "read", "write", "delete", "email", "print", "report"),
}


def execute():
	from frappe.permissions import add_permission, update_permission_property

	for doctype, perms in PERMISSIONS.items():
		if not frappe.db.exists("DocType", doctype):
			continue
		if not frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": ROLE}):
			add_permission(doctype, ROLE, 0)
		for perm in perms:
			update_permission_property(doctype, ROLE, 0, perm, 1)

	if frappe.db.exists("Report", "General Ledger"):
		doc = frappe.get_doc("Report", "General Ledger")
		if not any((row.role or "").strip() == ROLE for row in doc.get("roles") or []):
			doc.append("roles", {"role": ROLE})
			doc.save(ignore_permissions=True)
