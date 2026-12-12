// Payment Entry list: rent invoice status pill colours.
// Frappe's default Select badge uses guess_colour(), which maps unknown
// texts like "Invoice Uploaded"/"Invoice Verified" to gray. Render the
// rent_invoice_status column with the defined palette instead.
frappe.provide("frappe.listview_settings");

const _pe_settings = frappe.listview_settings["Payment Entry"] || {};
frappe.listview_settings["Payment Entry"] = {
	..._pe_settings,
	formatters: {
		...(_pe_settings.formatters || {}),
		status(value) {
			const colors = {
				Draft: "yellow",
				Submitted: "green",
				Cancelled: "red",
			};
			if (!value) return "";
			const color = colors[value] || "gray";
			return `<span class="indicator-pill ${color}">${frappe.utils.escape_html(__(value))}</span>`;
		},
		payment_type(value) {
			const colors = {
				Pay: "orange",
				Receive: "green",
				"Internal Transfer": "blue",
			};
			if (!value) return "";
			const color = colors[value] || "gray";
			return `<span class="indicator-pill ${color}">${frappe.utils.escape_html(__(value))}</span>`;
		},
		rent_invoice_status(value) {
			if (!value) return "";
			const colors = {
				"Invoice Pending": "orange",
				"Invoice Uploaded": "blue",
				"Invoice Verified": "green",
				"Invoice Rejected": "red",
				"Invoice Not Required": "gray",
			};
			const color = colors[value] || "gray";
			return `<span class="indicator-pill ${color}">${frappe.utils.escape_html(__(value))}</span>`;
		},
	},
};
