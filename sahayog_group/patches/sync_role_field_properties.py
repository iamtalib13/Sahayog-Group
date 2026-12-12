import frappe

# These custom-field properties were added by editing already-executed
# patches on the dev site, so sites that ran the earlier versions keep the
# old values (Patch Log prevents re-running). Sync them explicitly here so
# every site converges: Role.is_compliance in quick entry, rent invoice
# fields read-only on Payment Entry (upload only via Invoice Portal).
FIELD_UPDATES = {
	("Role", "is_compliance"): {"allow_in_quick_entry": 1},
	("Payment Entry", "rent_invoice_status"): {"read_only": 1},
	("Payment Entry", "rent_invoice_number"): {"read_only": 1},
	("Payment Entry", "rent_invoice_date"): {"read_only": 1},
	("Payment Entry", "rent_invoice_amount"): {"read_only": 1},
	("Payment Entry", "rent_invoice_file"): {"read_only": 1},
}


def execute():
	# All seeded compliance roles must be flagged is_compliance so they appear
	# in Compliance Assignment Item.role on every site (setup_roles also
	# converges this on migrate; kept here for sites already migrated).
	try:
		from sahayog_group.sahayog_group.roles import ROLES

		for role in ROLES:
			if frappe.db.exists("Role", role) and frappe.db.has_column("Role", "is_compliance"):
				frappe.db.set_value("Role", role, "is_compliance", 1, update_modified=False)
	except Exception:
		pass

	for (dt, fieldname), props in FIELD_UPDATES.items():
		name = frappe.db.get_value("Custom Field", {"dt": dt, "fieldname": fieldname}, "name")
		if name:
			frappe.db.set_value("Custom Field", name, props)
	frappe.db.commit()
