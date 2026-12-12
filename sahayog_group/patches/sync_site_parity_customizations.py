import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

# End-to-end parity with the dev site ("as it is"):
# 1) Company Rental Accounts tab fields exist only as DB custom fields there.
# 2) Supplier landlord custom fields were removed on the dev site (only the
#    PAN field and sec_landlord_tax section remain, both from India
#    Compliance); earlier add-landlord patches re-create them on fresh
#    sites, so delete them here to converge to the same final state.
# 3) List-view / field property setters made via UI on the dev site.

SUPPLIER_LANDLORD_FIELDS_TO_DELETE = [
	"salutation",
	"landlord_title",
	"landlord_payment_mode",
	"sahayog_account_no",
	"bank_name",
	"bank_account_no",
	"ifsc_code",
	"tds_applicable",
	"tds_rate",
	"gst_applicable",
	"landlord_gstin",
	"sec_landlord_contact",
	"contact_mobile",
	"contact_email",
	"sec_landlord_address",
	"landlord_address",
	"city",
	"state",
	"pincode",
	"sec_landlord_bank",
]

# (doctype, fieldname, property, value)
PROPERTY_SETTERS = [
	("Compliance", "branch", "in_list_view", "1"),
	("Compliance", "category", "in_list_view", "1"),
	("Compliance", "company", "in_list_view", "1"),
	("Compliance", "compliance_name", "in_list_view", "1"),
	("Compliance", "department", "in_list_view", "1"),
	("Compliance", "project", "in_list_view", "1"),
	("Compliance", "agreement_status", "in_list_view", "1"),
	("Compliance", "is_active", "in_list_view", "0"),
	("Compliance", "risk_tier", "in_list_view", "0"),
	("Compliance Request", "agreement_status", "in_list_view", "1"),
	("Compliance Request", "category", "in_list_view", "1"),
	("Compliance Request", "compliance", "in_list_view", "1"),
	("Compliance Request", "doctor_name", "in_list_view", "1"),
	("Compliance Request", "due_date", "in_list_view", "1"),
	("Compliance Request", "is_active", "in_list_view", "1"),
	("Compliance Request", "reviewer_decision", "in_list_view", "1"),
	("Compliance Request", "status", "in_list_view", "1"),
	("Compliance Request", "responsible_person", "in_list_view", "0"),
	("Supplier", "gender", "hidden", "0"),
	("Supplier", "gender", "depends_on", ""),
	("Supplier", "naming_series", "options", "SUP-.YYYY.-"),
]


def execute():
	# 1) Company: Rental Accounts tab + account links (as on dev site).
	create_custom_fields(
		{
			"Company": [
				{
					"fieldname": "custom_rental_accounts",
					"label": "Rental Accounts",
					"fieldtype": "Tab Break",
					"insert_after": "dashboard_tab",
				},
				{
					"fieldname": "custom_rent_account",
					"label": "Rent Account",
					"fieldtype": "Link",
					"options": "Account",
					"insert_after": "custom_rental_accounts",
				},
				{
					"fieldname": "custom_gst_account",
					"label": "GST Account",
					"fieldtype": "Link",
					"options": "Account",
					"insert_after": "custom_rent_account",
				},
				{
					"fieldname": "custom_rcm_account",
					"label": "RCM Account",
					"fieldtype": "Link",
					"options": "Account",
					"insert_after": "custom_gst_account",
				},
				{
					"fieldname": "custom_tds_account",
					"label": "TDS Account",
					"fieldtype": "Link",
					"options": "Account",
					"insert_after": "custom_rcm_account",
				},
			]
		},
		update=True,
	)

	# 2) Supplier: remove landlord custom fields (dev-site final state).
	for fieldname in SUPPLIER_LANDLORD_FIELDS_TO_DELETE:
		name = frappe.db.get_value(
			"Custom Field", {"dt": "Supplier", "fieldname": fieldname}, "name"
		)
		if name:
			frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)

	# 3) Property setters (list views + Supplier gender/naming).
	for doctype, fieldname, prop, value in PROPERTY_SETTERS:
		if not frappe.get_meta(doctype).get_field(fieldname):
			continue
		frappe.make_property_setter(
			{
				"doctype": doctype,
				"fieldname": fieldname,
				"property": prop,
				"value": value,
			},
			is_system_generated=False,
		)

	# 4) Drop orphaned property setters of the removed Rent Payment Schedule.
	frappe.db.delete("Property Setter", {"doc_type": "Rent Payment Schedule"})

	frappe.db.commit()
