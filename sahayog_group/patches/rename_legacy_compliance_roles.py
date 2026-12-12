import frappe

# Role renames done manually (rename_doc) on the dev site were never codified,
# so other sites still carry the OLD role names in DB (with user assignments
# and DocPerms) while code checks the NEW names. This patch makes the rename
# durable on every site: rename in place, or merge into the new role if
# setup_roles() already created it empty.
ROLE_PAIRS = [
	("Compliance Master Admin", "Compliance Master"),
	("Compliance Department Head", "Department Head"),
]


def _merge_old_role_into_new(old, new):
	# Move user assignments (Has Role) to the new role, de-duplicating.
	for hr in frappe.db.get_all(
		"Has Role", filters={"role": old}, fields=["name", "parent", "parenttype", "parentfield"]
	):
		exists = frappe.db.exists(
			"Has Role",
			{
				"parent": hr.parent,
				"parenttype": hr.parenttype,
				"parentfield": hr.parentfield or "roles",
				"role": new,
			},
		)
		if exists:
			frappe.db.delete("Has Role", hr.name)
		else:
			frappe.db.set_value("Has Role", hr.name, "role", new)

	# Move DocPerm rows to the new role where no conflicting row exists.
	for dp in frappe.db.get_all(
		"DocPerm", filters={"role": old}, fields=["name", "parent", "permlevel"]
	):
		conflict = frappe.db.exists(
			"DocPerm", {"parent": dp.parent, "role": new, "permlevel": dp.permlevel or 0}
		)
		if conflict:
			frappe.db.delete("DocPerm", dp.name)
		else:
			frappe.db.set_value("DocPerm", dp.name, "role", new)


def execute():
	for old, new in ROLE_PAIRS:
		if not frappe.db.exists("Role", old):
			continue
		if not frappe.db.exists("Role", new):
			frappe.rename_doc("Role", old, new, force=True)
		else:
			_merge_old_role_into_new(old, new)
			frappe.delete_doc("Role", old, ignore_permissions=True, force=True)
	frappe.db.commit()
