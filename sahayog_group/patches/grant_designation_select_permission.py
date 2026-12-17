import frappe
from frappe.permissions import copy_perms


def execute():
	"""Let the compliance roles use the Designation link.

	Compliance / Compliance Request link doctor_designation to Designation,
	an ERPNext doctype whose standard permissions only cover HR User, HR
	Manager and Sales User. Clicking the link as a compliance role raised
	"Insufficient Permission for Designation". Select is enough for link
	fields, so grant it to every seeded compliance role.
	"""
	from sahayog_group.sahayog_group.roles import ROLES

	if not frappe.db.exists("DocType", "Designation"):
		return

	# Once any Custom DocPerm exists, standard DocPerm rows are ignored, so
	# keep the existing (HR / Sales) access by copying them first.
	if not frappe.db.exists("Custom DocPerm", {"parent": "Designation"}):
		copy_perms("Designation")

	for role in ROLES:
		if not frappe.db.exists("Role", role):
			continue
		if frappe.db.exists("Custom DocPerm", {"parent": "Designation", "role": role, "permlevel": 0}):
			continue
		frappe.get_doc(
			{
				"doctype": "Custom DocPerm",
				"parent": "Designation",
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": role,
				"select": 1,
				"permlevel": 0,
			}
		).insert(ignore_permissions=True)

	frappe.db.commit()
