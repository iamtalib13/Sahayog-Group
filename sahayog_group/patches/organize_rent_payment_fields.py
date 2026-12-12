import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	"""Organize rent fields on Payment Entry into a dedicated section.

	Previously the rent_* custom fields formed one long chain after the
	Compliance field. Move them into their own "Rent Payment" section at
	the TOP of the form (after Compliance/Bank Account, before Payment
	From/To)
	in 3-column rows:
	Month/Year/Mode | GST Applicable/Gross/GST | TDS/Net/Status |
	Invoice No/Date/Amount | File/Remarks/Resubmitted.
	"""
	create_custom_fields(
		{
			"Payment Entry": [
				{
					"fieldname": "rent_payment_section",
					"label": "Rent Payment",
					"fieldtype": "Section Break",
					"depends_on": "eval:doc.compliance",
					"insert_after": "bank_account",
				},
				{
					"fieldname": "rent_month",
					"label": "Rent Month",
					"fieldtype": "Select",
					"options": "\n".join([
						"January", "February", "March", "April", "May", "June",
						"July", "August", "September", "October", "November", "December",
					]),
					"insert_after": "rent_payment_section",
				},
				{
					"fieldname": "rent_year",
					"label": "Rent Year",
					"fieldtype": "Int",
					"insert_after": "rent_month",
				},
				{
					# Hidden on the form: mode_of_payment now carries the same
					# rent mode visibly. Kept in DB for portal queue/export logic.
					"fieldname": "rent_payment_mode",
					"label": "Rent Payment Mode",
					"fieldtype": "Select",
					"options": "Sahayog Savings Account\nExternal Bank - NEFT",
					"hidden": 1,
					"insert_after": "rent_year",
				},
				{
					"fieldname": "rent_col_break_1",
					"fieldtype": "Column Break",
					"insert_after": "rent_payment_mode",
				},
				{
					"fieldname": "rent_gst_applicable",
					"label": "Rent GST Applicable",
					"fieldtype": "Check",
					"default": "0",
					"insert_after": "rent_col_break_1",
				},
				{
					"fieldname": "rent_gross_amount",
					"label": "Rent Gross Amount",
					"fieldtype": "Currency",
					"read_only": 1,
					"insert_after": "rent_gst_applicable",
				},
				{
					"fieldname": "rent_gst_amount",
					"label": "Rent GST Amount",
					"fieldtype": "Currency",
					"read_only": 1,
					"insert_after": "rent_gross_amount",
				},
				{
					"fieldname": "rent_col_break_2",
					"fieldtype": "Column Break",
					"insert_after": "rent_gst_amount",
				},
				{
					"fieldname": "rent_tds_amount",
					"label": "Rent TDS Amount",
					"fieldtype": "Currency",
					"read_only": 1,
					"insert_after": "rent_col_break_2",
				},
				{
					"fieldname": "rent_net_payable",
					"label": "Rent Net Payable",
					"fieldtype": "Currency",
					"read_only": 1,
					"insert_after": "rent_tds_amount",
				},
				{
					"fieldname": "rent_invoice_status",
					"label": "Rent Invoice Status",
					"fieldtype": "Select",
					"options": "Invoice Pending\nInvoice Uploaded\nInvoice Verified\nInvoice Rejected\nInvoice Not Required",
					"default": "Invoice Pending",
					"description": "Invoice Not Required: Sahayog Savings landlord with GST not applicable - no invoice needed. Invoice Pending: invoice required but not uploaded yet. Invoice Uploaded: invoice uploaded, awaiting checker verification. Invoice Verified: checker verified - Payment Entry can be submitted. Invoice Rejected: checker rejected with remarks - resubmit the invoice.",
					"read_only": 1,
					"insert_after": "rent_net_payable",
				},
				{
					"fieldname": "rent_col_break_3",
					"fieldtype": "Column Break",
					"insert_after": "rent_invoice_status",
				},
				{
					"fieldname": "rent_invoice_number",
					"label": "Rent Invoice Number",
					"fieldtype": "Data",
					"read_only": 1,
					"insert_after": "rent_col_break_3",
				},
				{
					"fieldname": "rent_invoice_date",
					"label": "Rent Invoice Date",
					"fieldtype": "Date",
					"read_only": 1,
					"insert_after": "rent_invoice_number",
				},
				{
					"fieldname": "rent_invoice_amount",
					"label": "Rent Invoice Amount",
					"fieldtype": "Currency",
					"read_only": 1,
					"insert_after": "rent_invoice_date",
				},
				{
					"fieldname": "rent_col_break_4",
					"fieldtype": "Column Break",
					"insert_after": "rent_invoice_amount",
				},
				{
					"fieldname": "rent_invoice_file",
					"label": "Rent Invoice Attachment",
					"fieldtype": "Attach",
					"read_only": 1,
					"insert_after": "rent_col_break_4",
				},
				{
					"fieldname": "rent_return_remarks",
					"label": "Rent Invoice Return Remarks",
					"fieldtype": "Small Text",
					"read_only": 1,
					"insert_after": "rent_invoice_file",
				},
				{
					"fieldname": "rent_resubmitted_on",
					"label": "Rent Invoice Resubmitted On",
					"fieldtype": "Datetime",
					"read_only": 1,
					"insert_after": "rent_return_remarks",
				},
			]
		},
		update=True,
	)
	frappe.db.commit()
