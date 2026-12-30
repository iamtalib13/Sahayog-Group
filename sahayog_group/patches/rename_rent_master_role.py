import frappe

# "Rent Master" role is renamed to "Rent Maker" (same maker role as
# "Rent Checker"). Code/doctype JSON/fixtures now use the new name, but
# existing sites still carry the OLD role in DB with user assignments and
# permissions. This patch converges every site: rename in place, or merge
# into the new role if it already exists (e.g. setup_roles created it).
OLD_ROLE = "Rent Master"
NEW_ROLE = "Rent Maker"


def _merge_role_rows(old, new):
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

	for doctype in ("DocPerm", "Custom DocPerm"):
		if not frappe.db.has_table(doctype):
			continue
		for dp in frappe.db.get_all(doctype, filters={"role": old}, fields=["name", "parent", "permlevel"]):
			conflict = frappe.db.exists(
				doctype, {"parent": dp.parent, "role": new, "permlevel": dp.permlevel or 0}
			)
			if conflict:
				frappe.db.delete(doctype, dp.name)
			else:
				frappe.db.set_value(doctype, dp.name, "role", new)


def execute():
	if not frappe.db.exists("Role", OLD_ROLE):
		return
	if not frappe.db.exists("Role", NEW_ROLE):
		frappe.rename_doc("Role", OLD_ROLE, NEW_ROLE, force=True)
	else:
		_merge_role_rows(OLD_ROLE, NEW_ROLE)
		frappe.delete_doc("Role", OLD_ROLE, ignore_permissions=True, force=True)
	frappe.db.commit()
