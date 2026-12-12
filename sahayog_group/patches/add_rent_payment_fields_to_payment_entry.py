from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def _chain(fields):
	"""insert_after chain so fields appear in order after Compliance."""
	anchor = "compliance"
	for field in fields:
		field["insert_after"] = anchor
		anchor = field["fieldname"]
	return fields


def execute():
	months = "\n".join([
		"January", "February", "March", "April", "May", "June",
		"July", "August", "September", "October", "November", "December",
	])
	create_custom_fields(
		{
			"Payment Entry": _chain([
				{
					"fieldname": "rent_month",
					"label": "Rent Month",
					"fieldtype": "Select",
					"options": months,
				},
				{
					"fieldname": "rent_year",
					"label": "Rent Year",
					"fieldtype": "Int",
				},
				{
					"fieldname": "rent_payment_mode",
					"label": "Rent Payment Mode",
					"fieldtype": "Select",
					"options": "Sahayog Savings Account\nExternal Bank - NEFT",
				},
				{
					"fieldname": "rent_gst_applicable",
					"label": "Rent GST Applicable",
					"fieldtype": "Check",
					"default": "0",
				},
				{
					"fieldname": "rent_gross_amount",
					"label": "Rent Gross Amount",
					"fieldtype": "Currency",
					"read_only": 1,
				},
				{
					"fieldname": "rent_gst_amount",
					"label": "Rent GST Amount",
					"fieldtype": "Currency",
					"read_only": 1,
				},
				{
					"fieldname": "rent_tds_amount",
					"label": "Rent TDS Amount",
					"fieldtype": "Currency",
					"read_only": 1,
				},
				{
					"fieldname": "rent_net_payable",
					"label": "Rent Net Payable",
					"fieldtype": "Currency",
					"read_only": 1,
				},
				{
					"fieldname": "rent_invoice_status",
					"label": "Rent Invoice Status",
					"fieldtype": "Select",
					"read_only": 1,
					"options": "Invoice Pending\nInvoice Uploaded\nInvoice Verified\nInvoice Rejected\nInvoice Not Required",
					"default": "Invoice Pending",
					"description": "Invoice Not Required: Sahayog Savings landlord with GST not applicable - no invoice needed. Invoice Pending: invoice required but not uploaded yet. Invoice Uploaded: invoice uploaded, awaiting checker verification. Invoice Verified: checker verified - Payment Entry can be submitted. Invoice Rejected: checker rejected with remarks - resubmit the invoice.",
				},
				{
					"fieldname": "rent_invoice_number",
					"label": "Rent Invoice Number",
					"fieldtype": "Data",
					"read_only": 1,
				},
				{
					"fieldname": "rent_invoice_date",
					"label": "Rent Invoice Date",
					"fieldtype": "Date",
					"read_only": 1,
				},
				{
					"fieldname": "rent_invoice_amount",
					"label": "Rent Invoice Amount",
					"fieldtype": "Currency",
					"read_only": 1,
				},
				{
					"fieldname": "rent_invoice_file",
					"label": "Rent Invoice Attachment",
					"fieldtype": "Attach",
					"read_only": 1,
				},
				{
					"fieldname": "rent_return_remarks",
					"label": "Rent Invoice Return Remarks",
					"fieldtype": "Small Text",
					"read_only": 1,
				},
				{
					"fieldname": "rent_resubmitted_on",
					"label": "Rent Invoice Resubmitted On",
					"fieldtype": "Datetime",
					"read_only": 1,
				},
			])
		},
		update=True,
	)
