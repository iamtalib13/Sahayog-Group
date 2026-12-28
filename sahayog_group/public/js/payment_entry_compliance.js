frappe.ui.form.on("Payment Entry", {
	setup(frm) {
		const originalSetIntro = frm.set_intro.bind(frm);
		frm.set_intro = (msg, color) => {
			if (msg && String(msg).includes("not editable due to a Workflow")) return;
			return originalSetIntro(msg, color);
		};
		// Rent entries only offer the two BRD payment modes; standard
		// modes remain available on regular payment entries.
		frm.set_query("mode_of_payment", (doc) => {
			if (doc.rent_month) {
				return {
					filters: {
						name: ["in", ["Sahayog Savings Account", "External Bank - NEFT"]],
					},
				};
			}
			return {};
		});
	},

	refresh(frm) {
		_sync_compliance_landlord_filter(frm);
		_setup_rent_invoice_actions(frm);
		_setup_finacle_sync_actions(frm);
	},

	compliance(frm) {
		_sync_compliance_landlord_filter(frm, true);
		_set_compliance_landlord_amount(frm);
	},

	party_type(frm) {
		_sync_compliance_landlord_filter(frm);
	},

	party(frm) {
		_set_compliance_landlord_amount(frm);
	},

	posting_date(frm) {
		_set_compliance_landlord_amount(frm);
	},

	before_workflow_action(frm) {
		if (frm.selected_workflow_action !== "Reject") return;
		const required = frm.doc.rent_month && (frm.doc.rent_payment_mode === "External Bank - NEFT" || !!frm.doc.rent_gst_applicable);
		if (required && !frm.doc.rent_invoice_file) {
			frappe.dom.unfreeze();
			frm.selected_workflow_action = null;
			frappe.msgprint(__("Invoice is required and not uploaded yet. Reviewer cannot verify, reject, or approve until invoice is uploaded."));
			return Promise.reject();
		}
		frappe.dom.unfreeze();
		return new Promise((resolve, reject) => {
			let done = false;
			const d = new frappe.ui.Dialog({
				title: __("Reject Invoice"),
				fields: [
					{ fieldname: "remarks", fieldtype: "Small Text", label: __("Return Remarks"), reqd: 1, default: frm.doc.rent_return_remarks || "" },
				],
				primary_action_label: __("Reject"),
				async primary_action(v) {
					const remarks = (v.remarks || "").trim();
					if (!remarks) {
						frappe.msgprint(__("Return remarks are mandatory when rejecting an invoice."));
						return;
					}
					done = true;
					d.hide();
					frm.doc.rent_return_remarks = remarks;
					try {
						await frappe.xcall("frappe.client.set_value", {
							doctype: "Payment Entry",
							name: frm.doc.name,
							fieldname: "rent_return_remarks",
							value: remarks,
						});
						await frm.reload_doc();
						frm.doc.rent_return_remarks = remarks;
					} catch (e) {
						// still proceed with in-memory value
					}
					resolve();
				},
			});
			d.onhide = () => {
				if (done) return;
				frm.selected_workflow_action = null;
				reject();
			};
			d.show();
		});
	},
});

function _sync_compliance_landlord_filter(frm, clear_invalid_party = false) {
	if (!frm.doc.compliance) {
		frm.set_query("party", () => ({}));
		return;
	}

	frappe.call({
		method: "sahayog_group.sahayog_group.rent_landlord_validation.get_allowed_landlords_for_compliance",
		args: { compliance: frm.doc.compliance },
		callback(r) {
			const data = r.message || {};
			const suppliers = data.suppliers || [];
			const is_rent = Boolean(data.is_rent);

			if (!is_rent && !suppliers.length) {
				frm.set_query("party", () => ({}));
				return;
			}

			if (clear_invalid_party && !frm.doc.party_type) {
				frm.set_value("party_type", "Supplier");
			}

			frm.set_query("party", () => {
				if (frm.doc.party_type === "Supplier") {
					return {
						filters: {
							name: ["in", suppliers.length ? suppliers : ["__none__"]],
						},
					};
				}
				return {};
			});

			if (
				clear_invalid_party &&
				frm.doc.party &&
				(frm.doc.party_type !== "Supplier" || !suppliers.includes(frm.doc.party))
			) {
				frappe.msgprint({
					title: __("Invalid Compliance Landlord"),
					indicator: "orange",
					message: __(
						"Selected Party {0} is not a linked landlord for Compliance {1}. Clearing Party.",
						[frm.doc.party, frm.doc.compliance]
					),
				});
				frm.set_value("party", "");
			}
		},
	});
}

// --- Rent invoice actions on the Payment Entry form -----------------------
// Same upload/verify/reject functionality (and dialog UI) as the Admin
// Invoice Portal, so the whole rent-invoice work happens on the entry
// itself; the portal remains a queue/overview linking here.

function _rent_invoice_status_badge(status) {
	const colors = {
		"Invoice Pending": "orange",
		"Invoice Uploaded": "blue",
		"Invoice Verified": "green",
		"Invoice Rejected": "red",
		"Invoice Not Required": "gray",
	};
	const color = colors[status] || "gray";
	return `<span class="indicator-pill ${color}">${frappe.utils.escape_html(status || "Invoice Pending")}</span>`;
}

function _setup_rent_invoice_actions(frm) {
	if (!frm.doc.rent_month) return;

	const status = frm.doc.rent_invoice_status || "Invoice Pending";
	let intro = _rent_invoice_status_badge(status);
	if (frm.doc.rent_return_remarks) {
		intro += `<div class="text-danger small" style="margin-top: 4px;">${frappe.utils.escape_html(frm.doc.rent_return_remarks)}</div>`;
	}
	frm.set_intro(intro);

	const is_reviewer =
		frappe.user_roles.includes("System Manager") ||
		frappe.user_roles.includes("Compliance Master") ||
		frappe.user_roles.includes("Compliance Checker") ||
		frappe.user_roles.includes("Rent Checker");
	const can_upload = frm.doc.docstatus === 0 && frappe.user_roles.includes("Rent Master");

	const guard = () => {
		if (frm.is_dirty()) {
			frappe.msgprint(__("Please save the record first."));
			return false;
		}
		return true;
	};

	if (can_upload && ["Invoice Pending", "Invoice Rejected"].includes(status)) {
		frm.add_custom_button(
			status === "Invoice Rejected" ? __("Resubmit Invoice") : __("Upload Invoice"),
			() => {
				if (guard()) _open_rent_invoice_upload_dialog(frm);
			}
		);
	}
}


function _open_rent_invoice_upload_dialog(frm) {
	const doc = frm.doc;
	const d = new frappe.ui.Dialog({
		title: doc.rent_invoice_status === "Invoice Rejected" ? __("Resubmit Rejected Invoice") : __("Upload Invoice"),
		fields: [
			{
				fieldname: "return_remarks_banner",
				fieldtype: "HTML",
				options: doc.rent_return_remarks
					? `<div class="alert alert-danger mb-3"><strong>${__("Return Remarks")}:</strong> ${frappe.utils.escape_html(doc.rent_return_remarks)}</div>`
					: "",
			},
			{
				fieldname: "invoice_number",
				fieldtype: "Data",
				label: __("Invoice Number"),
				default: doc.rent_invoice_number || "",
				reqd: 1,
			},
			{
				fieldname: "invoice_date",
				fieldtype: "Date",
				label: __("Invoice Date"),
				default: doc.rent_invoice_date || frappe.datetime.get_today(),
				reqd: 1,
			},
			{
				fieldname: "invoice_amount",
				fieldtype: "Currency",
				label: __("Invoice Amount"),
				default: doc.rent_invoice_amount || doc.rent_gross_amount || 0,
				reqd: 1,
			},
			{
				fieldname: "invoice_file",
				fieldtype: "Attach",
				label: __("Invoice Attachment"),
				default: doc.rent_invoice_file || "",
				reqd: 1,
			},
		],
		primary_action_label: doc.rent_invoice_status === "Invoice Rejected" ? __("Resubmit") : __("Save Invoice"),
		primary_action(values) {
			frappe.call({
				method: "sahayog_group.sahayog_group.rent_payment.upload_or_resubmit_invoice",
				args: {
					payment_entry: doc.name,
					...values,
				},
				callback: () => {
					d.hide();
					frappe.show_alert({ message: __("Invoice saved successfully."), indicator: "green" });
					frm.reload_doc();
				},
			});
		},
	});
	d.show();
}

function _set_compliance_landlord_amount(frm) {
	if (frm.doc.docstatus !== 0 || !frm.doc.compliance || !frm.doc.party || frm.doc.party_type !== "Supplier") {
		return;
	}

	frappe.call({
		method: "sahayog_group.sahayog_group.rent_landlord_validation.get_compliance_landlord_payment_amount",
		args: {
			compliance: frm.doc.compliance,
			party: frm.doc.party,
			posting_date: frm.doc.posting_date,
		},
		callback(r) {
			const data = r.message || {};
			if (data.paid_to && !frm.doc.paid_to) {
				frm.set_value("paid_to", data.paid_to);
			}
			if (data.has_rent && data.amount > 0) {
				frm.set_value("paid_amount", data.amount);
				frm.set_value("received_amount", data.amount);
			}
		},
	});
}

function _setup_finacle_sync_actions(frm) {
	if (
		frm.doc.docstatus !== 1 ||
		!frm.doc.compliance ||
		frm.doc.rent_payment_mode !== "Sahayog Savings Account" ||
		frm.doc.finacle_sync_status === "Synced"
	) {
		return;
	}

	const label = frm.doc.finacle_sync_status === "Failed" ? __("Retry Finacle Sync") : __("Sync to Finacle");
	frm.add_custom_button(label, () => {
		frappe.call({
			method: "sahayog_group.sahayog_group.rent_payment.sync_payment_entry_to_finacle",
			args: { payment_entry_name: frm.doc.name },
			freeze: true,
			freeze_message: __("Syncing with Finacle..."),
			callback(r) {
				const res = r.message || {};
				if (res.status === "Success") {
					frappe.show_alert({ message: __("Synced to Finacle. Tran ID: {0}", [res.trn_id || "-"]), indicator: "green" });
				} else {
					frappe.msgprint({ title: __("Finacle Sync Failed"), indicator: "red", message: res.error || __("Unknown error") });
				}
				frm.reload_doc();
			},
		});
	});
}

