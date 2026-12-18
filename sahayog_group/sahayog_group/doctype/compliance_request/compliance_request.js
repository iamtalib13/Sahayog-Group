// Copyright (c) 2026, Talib Sheikh and contributors
// For license information, please see license.txt

// Assignment user fields -> Role their dropdown is filtered by (mirrors
// ASSIGNMENT_USER_ROLES in compliance_request.py). Every dropdown is also
// filtered by this request's Company: only employees of that company
// (Employee.user_id -> Employee.company) are offered, in addition to
// holding the role above.
const ASSIGNMENT_USER_ROLES = {
	responsible_person: "Compliance User",
	backup_owner: "Compliance User",
	reviewer: "Compliance Checker",
	department_head: "Department Head",
	unit_head: "Compliance Facility Head",
	central_compliance_owner: "Compliance Coordinator",
	applicability_reviewer: "",
};
const USER_ROLE_QUERY =
	"sahayog_group.sahayog_group.doctype.compliance.compliance.user_role_query";

frappe.ui.form.on("Compliance Request", {
	setup(frm) {
		Object.keys(ASSIGNMENT_USER_ROLES).forEach((fieldname) => {
			frm.set_query(fieldname, () => {
				return {
					query: USER_ROLE_QUERY,
					filters: {
						role: ASSIGNMENT_USER_ROLES[fieldname],
						company: frm.doc.company || "",
					},
				};
			});
		});
	},

	onload(frm) {
		snapshot_evidence(frm);
		if (frm.is_new() && frm.doc.compliance) {
			set_compliance_defaults(frm);
		}
	},

	compliance: set_compliance_defaults,

	validate(frm) {
		const missing_document_date = [];
		for (const row of frm.doc.evidence_items || []) {
			if (needs_change_reason(frm, row) && !has_valid_change_reason(frm, row)) {
				frappe.validated = false;
				sync_change_reason_ui(frm, row, true);
				const d = frappe.msgprint({
					title: __("Error"),
					indicator: "red",
					// clear: replace the previous message instead of appending
					// to the still-open dialog (otherwise the list grows on
					// every save attempt).
					clear: true,
					message: __(
						"Evidence row {0}: enter a Change Reason when changing or replacing an uploaded file.",
						[row.idx]
					),
				});
				if (d) {
					d.onhide = () => sync_change_reason_ui(frm, row, true);
				}
				return false;
			}
			if (row.file && !row.document_date) {
				missing_document_date.push(row.idx);
			}
		}
		if (missing_document_date.length) {
			frappe.validated = false;
			const rows_label =
				missing_document_date.length === 1
					? __("row {0}", [missing_document_date[0]])
					: __("rows {0}", [missing_document_date.join(", ")]);
			frappe.msgprint({
				title: __("Missing Fields"),
				indicator: "red",
				clear: true,
				message: __(
					"In Evidence Items - Document Date is required in {0} because a file is attached. Please fill the Document Date column for these rows.",
					[rows_label]
				),
			});
			return false;
		}
	},

	refresh(frm) {
		if (frm.is_new()) return;
		if (!frm.is_dirty()) snapshot_evidence(frm);

		const user = frappe.session.user;
		const d = frm.doc;
		const s = d.status;
		const is_owner = [d.responsible_person, d.backup_owner].includes(user);
		const is_reviewer = d.reviewer === user;
		const is_manager = [d.reviewer, d.department_head].includes(user);
		const path = "sahayog_group.sahayog_group.doctype.compliance_request.compliance_request.";

		render_status_stepper(frm);

		// Audit controls: log evidence access
		const audit_api = "sahayog_group.sahayog_group.audit_controls.log_evidence_access";
		const log = (file, action) => frappe.call({ method: audit_api, args: { name: d.name, file_url: file || "", action: action } });
		if ((d.evidence_items || []).some((r) => r.file) && frm.__evidence_logged !== d.name) {
			frm.__evidence_logged = d.name;
			log(null, "Record Opened");
		}
		$(frm.wrapper).off("click.evlog").on("click.evlog", "a[href*='/files/']", function () {
			log($(this).attr("href"), "File Opened");
		});

		// Check unacknowledged alerts
		frappe.call({
			method: path + "get_pending_alert_count",
			args: { name: frm.doc.name },
			callback(r) {
				if (!r.message) return;
				frm.add_custom_button(__("Acknowledge Alert"), () => {
					frappe.call({
						method: path + "acknowledge_alerts",
						args: { name: frm.doc.name },
						freeze: true,
						callback: () => frm.reload_doc(),
					});
				});
			},
		});

		const call = (method, args) => {
			frappe.call({
				method: path + method,
				args: Object.assign({ name: frm.doc.name }, args),
				freeze: true,
				callback: () => frm.reload_doc(),
			});
		};

		const guard = () => {
			if (frm.is_dirty()) {
				frappe.msgprint(__("Please save the record first."));
				return false;
			}
			return true;
		};

		// Button layout: ONE primary button = the next correct step for this
		// status/role. Everything secondary goes into the "More Actions"
		// dropdown so the toolbar never shows 3-4 equal buttons at once.
		// (Acknowledge Alert stays a separate top-level button above --
		// it is time-sensitive because it stops escalation.)
		const MORE_ACTIONS = __("More Actions");
		const add = (label, handler, primary = false, group = null) => {
			frm.add_custom_button(
				__(label),
				() => { if (guard()) handler(); },
				group,
				primary ? "primary" : "default"
			);
		};

		const simple = (label, primary = false, group = null) => add(label, () => call("run_action", { action: label }), primary, group);
		const asking = (label, fields, primary = false, group = null) => add(label, () => {
			frappe.prompt(fields, (v) => call("run_action", Object.assign({ action: label }, v)), __(label), __(label));
		}, primary, group);

		const working = ["In Progress", "Application Submitted", "Awaiting Authority / Third Party"];

		if (is_owner) {
			if (["Draft", "Upcoming", "Action Required"].includes(s)) simple("Start Work", true);
			// Add the primary Request Closure before any More Actions item so
			// the toolbar order is Request Closure -> More Actions — Frappe
			// appends buttons/groups to the toolbar in addition order.
			const closure_is_primary =
				working.includes(s) &&
				(s === "In Progress" || s === "Awaiting Authority / Third Party");
			if (closure_is_primary) simple("Request Closure", true);
			if (s === "In Progress") simple("Submit Application", false, MORE_ACTIONS);
			if (s === "Application Submitted") simple("Mark Awaiting Authority", true);
			if (working.includes(s) || ["Blocked / At Risk", "Overdue", "Upcoming", "Action Required", "Exception Approved"].includes(s)) {
				asking("Request Exception", [
					{ fieldname: "reason", fieldtype: "Small Text", label: __("Exception Justification / Reason"), reqd: 1 },
					{ fieldname: "revised_date", fieldtype: "Date", label: __("Revised Extension Date"), reqd: 1 },
					{ fieldname: "exception_attachment", fieldtype: "Attach", label: __("Authority Communication / Proof") },
				], false, MORE_ACTIONS);
			}
			if (working.includes(s)) {
				if (!closure_is_primary) simple("Request Closure", false, MORE_ACTIONS);
				asking("Mark Blocked", [
					{ fieldname: "blocker", fieldtype: "Small Text", label: __("Blocker"), reqd: 1 },
					{ fieldname: "next_action", fieldtype: "Small Text", label: __("Next Action (mitigation plan)"), reqd: 1 },
				], false, MORE_ACTIONS);
			}
			if (["Blocked / At Risk", "Exception Approved", "Overdue"].includes(s)) simple("Resume Work", true);
			if (s === "Exception Approved") simple("Request Closure", false, MORE_ACTIONS);
		}

		if (is_reviewer && s === "Completion Submitted") {
			add("Approve", () => frappe.confirm(__("Are you sure you want to approve this record?"), () => call("run_action", { action: "Approve" })), true);
			asking("Reject", [{ fieldname: "reason", fieldtype: "Small Text", label: __("Rejection Reason"), reqd: 1 }], false, MORE_ACTIONS);
		}

		if (s === "Overdue") {
			const due_date = d.due_date ? frappe.datetime.str_to_user(d.due_date) : "-";
			let days_overdue = "";
			if (d.due_date) {
				const diff = Math.round(
					(frappe.datetime.str_to_obj(frappe.datetime.get_today()) - frappe.datetime.str_to_obj(d.due_date)) / 86400000
				);
				if (diff > 0) days_overdue = ` (${diff} day(s) overdue)`;
			}
			frm.set_intro(
				__("<b>Overdue Alert:</b> This request was due on {0}{1}. Please acknowledge the alert to stop escalation.", [
					frappe.utils.escape_html(due_date),
					frappe.utils.escape_html(days_overdue),
				]),
				"red"
			);
		}

		const is_admin = frappe.user_roles.includes("Compliance Master") || frappe.user_roles.includes("System Manager");
		if ((is_manager || is_admin || d.unit_head === user) && s === "Exception Requested") {
			const rev_date = d.revised_target_date ? frappe.datetime.str_to_user(d.revised_target_date) : "-";
			const exc_reason = frappe.utils.escape_html(d.exception_reason || "-");
			frm.set_intro(
				__("<b>Exception Requested</b> by {0} — <b>Revised Date:</b> {1} | <b>Reason:</b> {2}. Please use <b>Approve Exception</b> or <b>Reject Exception</b>.", [
					frappe.utils.escape_html(d.responsible_person || "-"),
					rev_date,
					exc_reason,
				]),
				"orange"
			);
			add("Approve Exception", () => frappe.confirm(__("Are you sure you want to approve this exception and extend the deadline?"), () => call("run_action", { action: "Approve Exception" })), true);
			asking("Reject Exception", [{ fieldname: "reason", fieldtype: "Small Text", label: __("Rejection Reason"), reqd: 1 }], false, MORE_ACTIONS);
		}

		if (is_manager && s === "Closed / Completed") {
			asking("Reopen", [{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason for Reopening"), reqd: 1 }], false, MORE_ACTIONS);
		}

		if (d.department_head === user && !["Closed / Completed", "Superseded / Inactive"].includes(s)) {
			add("Reassign", () => {
				// secondary admin action -- lives in More Actions dropdown
				const company_user_query = () => ({
					query: USER_ROLE_QUERY,
					filters: { role: "Compliance User", company: frm.doc.company || "" },
				});
				frappe.prompt([
					{ fieldname: "new_responsible", fieldtype: "Link", options: "User", label: __("New Responsible Person"), reqd: 1, get_query: company_user_query },
					{ fieldname: "new_backup", fieldtype: "Link", options: "User", label: __("New Backup Owner"), get_query: company_user_query },
					{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
				], (v) => call("reassign", v), __("Reassign"), __("Reassign"));
			}, false, MORE_ACTIONS);
		}
	},
});

// Lifecycle stepper at the top of the form: where this request is in the
// flow (Upcoming -> In Progress -> Submitted -> Completion -> Closed).
// Off-path statuses (Overdue / Blocked / Exception / Inactive) get a
// coloured badge instead of a wrong "current" step.
function render_status_stepper(frm) {
	const field = frm.fields_dict.workflow_steps_html;
	if (!field || !field.$wrapper || frm.is_new()) return;

	const steps = [
		{ label: __("Upcoming"), title: __("Upcoming") },
		{ label: __("In Progress"), title: __("In Progress") },
		{ label: __("Application Submitted"), title: __("Application Submitted") },
		{ label: __("Completion Submitted"), title: __("Completion Submitted") },
		{ label: __("Closed / Completed"), title: __("Closed / Completed") },
	];
	const current_by_status = {
		Draft: 0,
		"Not Yet Applicable": 0,
		Upcoming: 0,
		"Action Required": 0,
		"In Progress": 1,
		"Application Submitted": 2,
		"Completion Submitted": 3,
		"Closed / Completed": 4,
	};

	const s = frm.doc.status;
	let current = current_by_status[s];
	let badge = null;
	if (current === undefined) {
		current = -1;
		if (s === "Overdue") badge = { text: __("Overdue"), color: "#e57373" };
		else if (s === "Blocked / At Risk") badge = { text: __("Blocked"), color: "#e57373" };
		else if (s === "Exception Requested" || s === "Exception Approved") badge = { text: __("Exception"), color: "#e67e22" };
		else if (s === "Superseded / Inactive") badge = { text: __("Inactive"), color: "#8d99a6" };
	}

	const styles = {
		done: "background:#3d9970;color:#fff;border:1px solid #3d9970;",
		current: "background:#5b9bd5;color:#fff;border:1px solid #5b9bd5;font-weight:600;",
		next: "background:#f4f6f8;color:#5b6b7c;border:1px solid #d7dee5;",
	};
	const pill = (step, state) =>
		`<span title="${frappe.utils.escape_html(step.title)}" style="display:inline-block;padding:2px 6px;border-radius:999px;font-size:11px;white-space:nowrap;${styles[state]}">${state === "done" ? "✓ " : ""}${frappe.utils.escape_html(step.label)}</span>`;

	const pills = steps
		.map((step, i) =>
			pill(
				step,
				i < current || (i === current && s === "Closed / Completed")
					? "done"
					: i === current
						? "current"
						: "next"
			)
		)
		.join(`<span style="color:#9aa7b4;padding:0 2px;">›</span>`);
	const badge_html = badge
		? ` <span style="display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;color:#fff;background:${badge.color};">${frappe.utils.escape_html(badge.text)}</span>`
		: "";
	field.$wrapper.html(
		`<div style="display:flex;align-items:center;gap:4px;padding:2px 0 10px;">${pills}${badge_html}</div>`
	);
}

// Auto-populate Compliance metadata, assignments, evidence items, and default Due Date on selecting Compliance
function set_compliance_defaults(frm) {
	if (!frm.is_new() || !frm.doc.compliance) return;
	if (frm._defaults_loading_for === frm.doc.compliance) return;
	frm._defaults_loading_for = frm.doc.compliance;
	frappe.call({
		method: "sahayog_group.sahayog_group.doctype.compliance_request.compliance_request.get_compliance_defaults",
		args: { compliance: frm.doc.compliance },
		callback(r) {
			frm._defaults_loading_for = null;
			const data = r.message || {};
			const fields = [
				"category", "department", "company", "project", "risk_tier",
				"responsible_person", "backup_owner", "reviewer",
				"department_head", "unit_head", "central_compliance_owner",
				"validity_end",
			];
			fields.forEach((f) => {
				frm.set_value(f, data[f] || "");
			});
			if (data.due_date && (!frm.doc.due_date || frm.doc.due_date === frm._auto_due_date)) {
				frm._auto_due_date = data.due_date;
				frm.set_value("due_date", data.due_date);
			}
			frm.clear_table("evidence_items");
			(data.evidence_items || []).forEach((item) => {
				const row = frm.add_child("evidence_items");
				row.evidence_type = item.evidence_type;
				row.is_mandatory = item.is_mandatory;
				row.is_payment_proof = item.is_payment_proof;
			});
			frm.refresh_field("evidence_items");
		},
	});
}

frappe.ui.form.on("Evidence Item", {
	file(frm, cdt, cdn) {
		on_evidence_modified(frm, cdt, cdn);
	},
	evidence_type(frm, cdt, cdn) {
		on_evidence_modified(frm, cdt, cdn);
	},
	change_reason(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row) sync_change_reason_ui(frm, row, false);
	},
});

function snapshot_evidence(frm) {
	const map = {};
	for (const r of frm.doc.evidence_items || []) {
		if (r.name) {
			map[r.name] = {
				file: r.file || "",
				evidence_type: r.evidence_type || "",
				change_reason: (r.change_reason || "").trim(),
			};
		}
	}
	frm.__orig_evidence = map;
}

function needs_change_reason(frm, row) {
	const orig = frm.__orig_evidence && row && frm.__orig_evidence[row.name];
	if (!orig || !orig.file) return false;
	return (row.file || "") !== orig.file || (row.evidence_type || "") !== orig.evidence_type;
}

function has_valid_change_reason(frm, row) {
	const orig = frm.__orig_evidence && row && frm.__orig_evidence[row.name];
	const reason = (row.change_reason || "").trim();
	if (!reason) return false;
	return !(orig && orig.change_reason && reason === orig.change_reason);
}

function on_evidence_modified(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	if (!row) return;
	if (needs_change_reason(frm, row)) {
		const orig = frm.__orig_evidence[row.name];
		if (orig.change_reason && (row.change_reason || "").trim() === orig.change_reason) {
			frappe.model.set_value(cdt, cdn, "change_reason", "");
		}
		sync_change_reason_ui(frm, row, true);
		frappe.show_alert({
			message: __("Evidence row {0}: Change Reason is required.", [row.idx]),
			indicator: "red",
		});
	} else {
		sync_change_reason_ui(frm, row, false);
	}
}

function sync_change_reason_ui(frm, row, open_and_focus) {
	const grid = frm.fields_dict.evidence_items && frm.fields_dict.evidence_items.grid;
	const grid_row = grid && grid.grid_rows_by_docname && grid.grid_rows_by_docname[row.name];
	if (!grid_row) return;
	const required = needs_change_reason(frm, row);
	const missing = required && !has_valid_change_reason(frm, row);
	if (grid_row.toggle_reqd) grid_row.toggle_reqd("change_reason", required);
	if (open_and_focus && missing && !grid_row.open_form_wrapper) {
		grid_row.toggle_view(true);
	}
	setTimeout(() => {
		const field = grid_row.get_field && grid_row.get_field("change_reason");
		const $input = field && field.$input;
		if (!$input || !$input.length) return;
		if (missing) {
			$input.css({ border: "1.5px solid #e24c4c", "box-shadow": "0 0 0 2px rgba(226,76,76,0.2)" });
			if (open_and_focus) $input.focus();
		} else {
			$input.css({ border: "", "box-shadow": "" });
		}
	}, 50);
}
