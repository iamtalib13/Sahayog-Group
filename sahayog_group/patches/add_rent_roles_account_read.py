import frappe

RENT_ROLES = ("Rent Master", "Rent Checker")


def execute():
	"""Rent roles need Account read to fetch account values on Payment Entry.

	Rent Master only had `select` on Account (dropdown picking), so
	frappe.client.get_value on the PE form threw "Cannot Fetch Values".
	Rent Checker (invoice review + General Ledger) needs it too.
	"""
	if not frappe.db.exists("DocType", "Account"):
		return
	from frappe.permissions import add_permission, update_permission_property

	for role in RENT_ROLES:
		if not frappe.db.exists("Custom DocPerm", {"parent": "Account", "role": role}):
			add_permission("Account", role, 0)
		for perm, value in (("read", 1), ("select", 1), ("report", 1), ("email", 1), ("print", 1)):
			update_permission_property("Account", role, 0, perm, value)
