	frappe.ui.form.on("Supplier", {
	setup(frm) {
		frm.set_query("gender", () => {
			return {
				filters: {
					name: ["in", ["Male", "Female", "Other"]]
				}
			};
		});

		frm.set_query("default_bank_account", (doc) => {
			return {
				filters: {
					disabled: 0
				}
			};
		});
		frm.set_df_property("default_bank_account", "label", "Bank Account");
	},
	onload(frm) {
		apply_supplier_view_restrictions(frm);
		if (frm.is_new() && frm.doc.hold_type !== "Payments") {
			frm.set_value("hold_type", "Payments");
		}
	},
	refresh(frm) {
		apply_supplier_view_restrictions(frm);
		render_supplier_checklist_intro(frm);
		if (frm.doc.on_hold && frm.doc.hold_type !== "Payments") {
			frm.set_value("hold_type", "Payments");
		}
	},
	on_hold(frm) {
		if (frm.doc.on_hold && frm.doc.hold_type !== "Payments") {
			frm.set_value("hold_type", "Payments");
		}
	}
});

function render_supplier_checklist_intro(frm) {
	frm.set_intro(null);

	const show_checklist = (bank_info) => {
		const party_accs = (frm.doc.accounts || []).map((a) => a.account).filter(Boolean);
		const acc_no = bank_info?.bank_account_no || frm.doc.sahayog_account_no || frm.doc.bank_account_no || "";
		const bank_name = bank_info?.bank || (frm.doc.landlord_payment_mode === "Sahayog Savings Account" ? "Sahayog Society" : frm.doc.bank_name) || "";
		const items = [
			{ label: "Party Account (GL)", value: party_accs[0] || "", doctype: "Account", action: "party_account" },
			{ label: "Payment Mode", value: frm.doc.landlord_payment_mode, action: "payment_mode" },
			{ label: "Default Bank Account", value: frm.doc.default_bank_account, doctype: "Bank Account", action: "default_bank_account" },
			{ label: "Bank Name", value: bank_name, doctype: bank_info?.bank ? "Bank" : null },
			{ label: "Account Number", value: acc_no, action: "account_no" },
			{ label: "GSTIN", value: frm.doc.gstin || frm.doc.landlord_gstin, action: "gstin" },
			{ label: "Primary Contact", value: frm.doc.supplier_primary_contact, doctype: "Contact", action: "contact" },
			{ label: "Primary Address", value: frm.doc.supplier_primary_address, doctype: "Address", action: "address" }
		];

		const list_html = items.map((item) => {
			const checked = item.value ? "checked" : "";
			let display = "Not Set";
			if (item.value) {
				const text = frappe.utils.escape_html(String(item.value));
				display = item.doctype
					? frappe.utils.get_form_link(item.doctype, String(item.value), true, text)
					: text;
			} else if (item.action) {
				display = `<a href="#" class="supplier-checklist-action" data-action="${item.action}" style="text-decoration: underline;">Not Set (Set Now)</a>`;
			}
			return `
				<li style="list-style: none; margin-bottom: 4px; display: flex; align-items: center; gap: 8px;">
					<input type="checkbox" disabled ${checked} style="margin: 0; pointer-events: none;">
					<span>${item.label}: <b>${display}</b></span>
				</li>
			`;
		}).join("");

		frm.set_intro(`
			<b>Please verify the following details:</b>
			<ul style="margin-top: 8px; padding-left: 4px; margin-bottom: 0;">
				${list_html}
			</ul>
		`, "blue");

		$(frm.page.wrapper)
			.off("click.supplier_checklist")
			.on("click.supplier_checklist", ".supplier-checklist-action", (e) => {
				e.preventDefault();
				handle_supplier_checklist_action(frm, $(e.currentTarget).data("action"));
			});
	};

	if (frm.doc.default_bank_account) {
		frappe.db.get_value(
			"Bank Account",
			frm.doc.default_bank_account,
			["bank", "bank_account_no"]
		).then((r) => {
			show_checklist(r.message || {});
		});
	} else {
		show_checklist({});
	}
}

function handle_supplier_checklist_action(frm, action) {
	const focus_first = (fields) => {
		const target = fields.find((f) => frm.fields_dict[f]);
		if (target) frm.scroll_to_field(target, true);
	};

	if (action === "party_account") {
		focus_first(["accounts"]);
	} else if (action === "payment_mode") {
		focus_first(["landlord_payment_mode", "default_bank_account"]);
	} else if (action === "default_bank_account") {
		focus_first(["default_bank_account"]);
	} else if (action === "account_no") {
		if (frm.doc.default_bank_account) {
			frappe.set_route("Form", "Bank Account", frm.doc.default_bank_account);
		} else {
			focus_first(["sahayog_account_no", "bank_account_no", "default_bank_account"]);
		}
	} else if (action === "gstin") {
		focus_first(["gstin", "landlord_gstin"]);
	} else if (action === "contact") {
		if (frm.is_new()) {
			frappe.show_alert({ message: __("Please save the Supplier first to add a Contact."), indicator: "orange" });
			return;
		}
		focus_first(["contact_html", "supplier_primary_contact"]);
	} else if (action === "address") {
		if (frm.is_new()) {
			frappe.show_alert({ message: __("Please save the Supplier first to add an Address."), indicator: "orange" });
			return;
		}
		focus_first(["address_html", "supplier_primary_address"]);
	}
}

function apply_supplier_view_restrictions(frm) {
	if (!frm || !frm.layout) return;

	frm.set_df_property("default_bank_account", "label", "Bank Account");

	const hide_tab_names = [
		"overview_tab",
		"items_tab",
		"portal_users_tab",
		"more_info_tab",
		"dashboard_tab"
	];

	// Direct tab element hide
	(frm.layout.tabs || []).forEach((t) => {
		if (t.df && hide_tab_names.includes(t.df.fieldname)) {
			t.df.hidden = 1;
			if (t.tab_link) t.tab_link.hide();
			if (t.wrapper) t.wrapper.hide();
		}
	});

	// Also toggle via frm api
	hide_tab_names.forEach((t) => {
		frm.toggle_display(t, false);
		if (frm.fields_dict[t]) {
			frm.set_df_property(t, "hidden", 1);
		}
	});

	// Ensure Gender is always visible
	frm.toggle_display("gender", true);
	if (frm.fields_dict["gender"]) {
		frm.set_df_property("gender", "hidden", 0);
		frm.set_df_property("gender", "depends_on", "");
	}

	// If current active tab is hidden, activate Details tab
	setTimeout(() => {
		if (frm.layout && frm.layout.tabs) {
			const active_tab = frm.layout.tabs.find((t) => t.is_active && t.is_active());
			if (!active_tab || hide_tab_names.includes(active_tab.df.fieldname)) {
				const details = frm.layout.tabs.find((t) => t.df && t.df.fieldname === "details_tab");
				if (details) details.set_active();
			}
		}
	}, 100);
}
