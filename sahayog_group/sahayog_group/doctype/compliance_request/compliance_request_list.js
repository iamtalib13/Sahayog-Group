frappe.provide("frappe.listview_settings");

function _compliance_status_pill(val, colors) {
	if (!val) return "";
	const color = colors[val] || "gray";
	return `<span class="indicator-pill ${color}">${__(val)}</span>`;
}

const _AGREEMENT_STATUS_COLORS = {
	Active: "green",
	Expired: "red",
	InActive: "gray",
};
const _INSURANCE_STATUS_COLORS = {
	Active: "green",
	Expired: "red",
	Cancelled: "red",
	Pending: "orange",
};
const _INDEMNITY_STATUS_COLORS = {
	Submitted: "blue",
	Pending: "orange",
	"Not Applicable": "gray",
};

// Same palette as the DocType states defined in compliance_request.json.
const _REQUEST_STATUS_COLORS = {
	Draft: "yellow",
	"Not Yet Applicable": "gray",
	Upcoming: "blue",
	"Action Required": "orange",
	"In Progress": "blue",
	"Application Submitted": "yellow",
	"Awaiting Authority / Third Party": "yellow",
	"Blocked / At Risk": "purple",
	"Completion Submitted": "blue",
	"Closed / Completed": "green",
	Overdue: "red",
	"Exception Requested": "orange",
	"Exception Approved": "blue",
	"Superseded / Inactive": "gray",
};

frappe.listview_settings["Compliance Request"] = {
	formatters: {
		status(val) {
			return _compliance_status_pill(val, _REQUEST_STATUS_COLORS);
		},
		agreement_status(val) {
			return _compliance_status_pill(val, _AGREEMENT_STATUS_COLORS);
		},
		indemnity_status(val) {
			return _compliance_status_pill(val, _INDEMNITY_STATUS_COLORS);
		},
		insurance_status(val) {
			return _compliance_status_pill(val, _INSURANCE_STATUS_COLORS);
		},
	},
};
