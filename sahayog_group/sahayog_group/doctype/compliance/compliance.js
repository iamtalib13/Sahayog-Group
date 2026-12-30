// Copyright (c) 2026, Talib Sheikh and contributors
// For license information, please see license.txt

frappe.ui.form.on("Compliance", {

	setup(frm) {
		frm.set_query("branch", () => {
			return {
				query: "sahayog_group.sahayog_group.doctype.compliance.compliance.cost_center_query",
				filters: {
					is_group: 0,
				},
			};
		});

		// Category options by the logged-in user's company, same rule as the
		// Add Compliance dialog: Multistate employees don't get the hospital
		// type categories (Doctor License/Vehicle/Insurance/GST) and hospital
		// employees don't get Rent & Lease. Generic categories (Licence, Fire
		// Safety, ...) stay available to everyone; users with no/both
		// companies (e.g. Administrator) are unrestricted.
		frm.set_query("category", () => {
			const excluded = frm._category_exclude_titles || [];
			return { filters: excluded.length ? { category: ["not in", excluded] } : {} };
		});
		frappe.call({
			method: "sahayog_group.sahayog_group.doctype.compliance.compliance.get_my_compliance_companies",
			callback(r) {
				const companies = (r && r.message) || [];
				if (!companies.length) return;
				frm._category_exclude_titles = Object.entries(COMPLIANCE_TYPE_MAP)
					.filter(([, cfg]) => !companies.includes(cfg.flag === "is_rent"
						? "Sahayog Multistate Credit Co-op Society Pvt Ltd."
						: "Sahayog Super Multispecialty Hospital"))
					.map(([title]) => title);
			},
		});

		frm.set_query("landlord_name", "landlords", () => {
			return {
				filters: {
					supplier_group: "Landlord"
				}
			};
		});

		frm.set_query("role", "assignments", () => {
			return {
				filters: {
					is_compliance: 1
				}
			};
		});

		// User options depend on the row's Role AND the Compliance's Company:
		// only users holding that Role who are employees of this company
		// are offered (e.g. Department Head -> Department Head users of
		// this company; other-company users never appear).
		frm.set_query("user", "assignments", (doc, cdt, cdn) => {
			const row = cdt && cdn ? locals[cdt] && locals[cdt][cdn] : null;
			return {
				query: "sahayog_group.sahayog_group.doctype.compliance.compliance.user_role_query",
				filters: {
					role: row ? row.role || "" : "",
					company: doc.company || "",
				},
			};
		});

		frm.set_query("department_head", () => {
			return {
				query: "sahayog_group.sahayog_group.doctype.compliance.compliance.user_role_query",
				filters: { role: "Department Head", company: frm.doc.company || "" },
			};
		});

		frm.set_query("custodian", () => {
			return {
				query: "sahayog_group.sahayog_group.doctype.compliance.compliance.user_role_query",
				filters: { role: "", company: frm.doc.company || "" },
			};
		});

		frm.set_query("insurance_location", () => {
			return {
				query: "sahayog_group.sahayog_group.doctype.compliance.compliance.get_insurance_locations",
			};
		});

		if (!document.getElementById("insurance-location-clean-dropdown")) {
			const style = document.createElement("style");
			style.id = "insurance-location-clean-dropdown";
			style.textContent = `
				[data-fieldname="insurance_location"] .awesomplete [role="option"] br,
				[data-fieldname="insurance_location"] .awesomplete [role="option"] .small {
					display: none;
				}
			`;
			document.head.appendChild(style);
		}
	},

	company(frm) {
		// Assignment users belong to the previous company; clear them so
		// only employees of the new company can be picked.
		const rows = frm.doc.assignments || [];
		if (rows.some((r) => r.user)) {
			rows.forEach((r) => {
				if (r.user) frappe.model.set_value(r.doctype, r.name, { user: "", name1: "" });
			});
			frm.refresh_field("assignments");
			frappe.show_alert({
				message: __("Company changed. Assignment users were cleared — pick employees of {0}.", [frm.doc.company || __("the selected company")]),
			});
		}
		if (frm.doc.department) fill_department_head(frm);
		update_alert_recipient_names(frm);
	},

	refresh(frm) {

 
		if (frm.is_new()) {
			set_company_by_rent(frm);
		}
		set_category_indicator(frm);
		update_alert_recipient_names(frm);
		load_requests_table(frm);
		calculate_period_duration_months(frm);
		setup_landlord_supplier_button(frm);
		setup_rent_payment_buttons(frm);
		setup_accounting_buttons(frm);
		render_rent_accounting_intro(frm);
		load_landlord_payment_history(frm);
	},


	validate(frm) {
		if (frm.doc.is_rent) {
			const rows = frm.doc.landlords || [];
			if (rows.length > 0) {
				const total = rows.reduce((acc, r) => acc + flt(r.share_ratio), 0);
				const rounded_total = Math.round(total * 100) / 100;
				if (rounded_total !== 100) {
					frappe.msgprint({
						title: __("Share Ratio Validation"),
						indicator: "red",
						message: __("Total Share Ratio of all landlords must be exactly 100%. Currently it is {0}%.", [rounded_total])
					});
					frappe.validated = false;
				}
			}
		}
	},

	is_rent(frm) {
		if (frm._syncing_type) return;
		handle_type_checkbox(frm, "is_rent", "Rent & Lease", "Agreement");
		if (frm.doc.is_rent) {
			if (!frm.doc.recurrence) frm.set_value("recurrence", "Monthly");
			if (!frm.doc.no_of_owners) frm.set_value("no_of_owners", 1);
		}
		setup_landlord_supplier_button(frm);
	},

	is_doctor(frm) {
		if (frm._syncing_type) return;
		handle_type_checkbox(frm, "is_doctor", "Doctor License", "Agreement");
	},

	is_vehicle(frm) {
		if (frm._syncing_type) return;
		handle_type_checkbox(frm, "is_vehicle", "Vehicle", "Licence");
		if (frm.doc.is_vehicle && !frm.doc.vehicle_tracker_type) {
			frappe.prompt(
				[
					{
						fieldname: "vehicle_tracker_type",
						fieldtype: "Select",
						label: __("Select Tracker Type"),
						options: ["Vehicle", "Outsourced Vehicle", "Driver", "Ambulance Driver"],
						reqd: 1,
					},
				],
				(values) => {
					frm.set_value("vehicle_tracker_type", values.vehicle_tracker_type);
				},
				__("Vehicle / Driver Tracker"),
				__("Continue")
			);
		}
	},

	is_insurance(frm) {
		if (frm._syncing_type) return;
		handle_type_checkbox(frm, "is_insurance", "Insurance", "Agreement");
	},

	is_gst(frm) {
		if (frm._syncing_type) return;
		handle_type_checkbox(frm, "is_gst", "GST", "Licence");
	},

	gstin(frm) {
		const gstin = String(frm.doc.gstin || "").toUpperCase();
		if (gstin !== (frm.doc.gstin || "")) {
			frm.set_value("gstin", gstin);
		}
		const error = gstin ? gstin_validation_error(gstin) : "";
		if (error) {
			frappe.show_alert({ message: error, indicator: "red" }, 7);
		}
	},

	category(frm) {
		if (frm._syncing_type) return;
		sync_type_from_category(frm);
	},

	branch(frm) {
		// Auto-populate Zone/State from the selected Branch Cost Center.
		// (Previously only in a DB Client Script on the dev site - now in code
		// so every site behaves the same after pull + migrate.)
		if (!frm.doc.branch) return;
		frappe.db.get_value("Cost Center", frm.doc.branch, ["custom_zone", "custom_state"], (r) => {
			if (!r) return;
			if (r.custom_zone) frm.set_value("zone", r.custom_zone);
			if (r.custom_state) frm.set_value("state", r.custom_state);
		});
	},

	department(frm) {
		fill_department_head(frm);
	},

	request_tab(frm) {
		load_requests_table(frm);
	},

	monthly_rent(frm) {
		calculate_rent_increments_client(frm);
		apply_default_tds_for_landlords(frm);
	},
	increment_type: calculate_rent_increments_client,
	increment_percentage: calculate_rent_increments_client,
	increment_amount: calculate_rent_increments_client,
	increment_frequency: calculate_rent_increments_client,
	custom_increment_months: calculate_rent_increments_client,

	start_date(frm) {
		calculate_period_duration_months(frm);
		calculate_rent_increments_client(frm);
	},

	end_date(frm) {
		calculate_period_duration_months(frm);
		calculate_rent_increments_client(frm);
	},
});

frappe.ui.form.on("Compliance Assignment Item", {
	// User options are filtered by the row's Role (see setup set_query), so
	// changing Role invalidates the previously selected User.
	role(frm, cdt, cdn) {
		const row = locals[cdt] ? locals[cdt][cdn] : null;
		if (row && row.user) {
			frappe.model.set_value(cdt, cdn, "user", "");
		}
		frm.refresh_field("user", cdn, cdt);
		update_alert_recipient_names(frm);
	},

	// The picked user's name belongs under the matching notify checkbox
	// in every Alert Schedule row (see update_alert_recipient_names).
	user(frm) {
		update_alert_recipient_names(frm);
	},
});

frappe.ui.form.on("Compliance Landlord Item", {
	landlords_add(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const other_total = (frm.doc.landlords || [])
			.filter((r) => r.name !== row.name)
			.reduce((acc, r) => acc + flt(r.share_ratio), 0);
		const remaining = Math.max(0, 100 - other_total);
		frappe.model.set_value(cdt, cdn, "share_ratio", remaining);
	},

	share_ratio(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const current_val = flt(row.share_ratio);
		const other_total = (frm.doc.landlords || [])
			.filter((r) => r.name !== row.name)
			.reduce((acc, r) => acc + flt(r.share_ratio), 0);
		const max_allowed = Math.max(0, 100 - other_total);

		if (current_val > max_allowed) {
			frappe.msgprint({
				message: __("Share ratio cannot exceed remaining limit of {0}%. Value reset to {0}%.", [max_allowed]),
				indicator: "orange",
				title: __("Share Ratio Limit Exceeded"),
			});
			frappe.model.set_value(cdt, cdn, "share_ratio", max_allowed);
		} else if (current_val < 0) {
			frappe.msgprint({
				message: __("Share ratio cannot be negative."),
				indicator: "red",
				title: __("Invalid Share Ratio"),
			});
			frappe.model.set_value(cdt, cdn, "share_ratio", 0);
		}
	},

	landlord_pan(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const pan = String(row.landlord_pan || "").toUpperCase();
		if (pan !== (row.landlord_pan || "")) {
			frappe.model.set_value(cdt, cdn, "landlord_pan", pan);
		}
		if (pan && !/^[A-Z]{5}[0-9]{4}[A-Z]$/.test(pan)) {
			frappe.show_alert({
				message: __("Landlord PAN must be 10 characters: 5 letters, 4 digits, 1 letter (for example ABCDE1234F)."),
				indicator: "red",
			}, 7);
		}
	},

	sahayog_account_no(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const value = String(row.sahayog_account_no || "");
		if (value && value.length !== 15) {
			frappe.show_alert({
				message: __("Sahayog Savings A/c No must be exactly 15 digits (you entered {0}).", [value.length]),
				indicator: "red",
			}, 7);
		}
	},
});

function set_category_indicator(frm) {
	if (!frm.doc.category) {
		frm.page.clear_indicator();
		return;
	}
	frappe.db.get_value("Compliance Category", frm.doc.category, "category").then((r) => {
		const label = (r && r.message && r.message.category) || frm.doc.category;
		frm.page.set_indicator(label, "blue");
	});
}

// In the Alert Schedule row editor, show under each notify checkbox the
// name of the user that checkbox will actually alert, taken from the
// Roles & Responsibility Matrix (Assignments) above. The name goes in
// the field description (small text under the checkbox) so the labels
// stay short and clean. No assignee set -> no text under the checkbox.
//
// Configuration: Alert Schedule notify field -> Assignments Role that
// staffs it (same mapping create_request / _ladder_step_recipients use
// in compliance_request.py). Roles used twice carry `occurrence`.
// CEO / Chairman's Office are not Assignments roles — alerts go to every
// enabled user holding a Role, so those entries use `role_names_key`
// and their names come from the server (get_alert_recipient_names).
// To display a future role's name, add one entry here — nothing else
// needs to change.
const ALERT_RECIPIENT_NAME_CONFIG = [
	{ fieldname: "notify_responsible", role: "Compliance User", occurrence: 0 },
	{ fieldname: "notify_reviewer", role: "Compliance Checker" },
	{ fieldname: "notify_dept_head", role: "Department Head" },
	{ fieldname: "notify_unit_head", role: "Compliance Facility Head" },
	{ fieldname: "notify_central_owner", role: "Compliance Coordinator" },
	{ fieldname: "notify_ceo", role_names_key: "ceo" },
	{ fieldname: "notify_chairmans_office", role_names_key: "chairmans_office" },
];

function update_alert_recipient_names(frm) {
	const grid = frm.fields_dict.alert_days && frm.fields_dict.alert_days.grid;
	if (!grid || !grid.docfields) return;

	const by_role = {};
	(frm.doc.assignments || []).forEach((row) => {
		if (!row.role || !row.user) return;
		(by_role[row.role] = by_role[row.role] || []).push(row.name1 || row.user);
	});

	const esc = (s) => frappe.utils.escape_html(s || "");
	const role_names = frm._alert_role_names || {};
	const join_names = (names) => {
		const list = (names || []).filter(Boolean).map(esc);
		if (list.length <= 2) return list.join(", ");
		return `${list.slice(0, 2).join(", ")} +${list.length - 2} ${__("more")}`;
	};

	const set_description = (fieldname, value) => {
		try {
			grid.update_docfield_property(fieldname, "description", value);
		} catch (e) {
			// Fallback: update the grid/row docfields in place.
			const set_on = (docfields) => {
				const df = (docfields || []).find((d) => d.fieldname === fieldname);
				if (df) df.description = value;
			};
			set_on(grid.docfields);
			(grid.grid_rows || []).forEach((row) => row && set_on(row.docfields));
		}
	};

	ALERT_RECIPIENT_NAME_CONFIG.forEach((entry) => {
		let description = "";
		if (entry.role) {
			const name = (by_role[entry.role] || [])[entry.occurrence || 0] || "";
			if (name) {
				description = esc(name);
				// "Compliance User" has two rows: first is Responsible,
				// second is Backup Owner — both alerted on this step.
				if (entry.occurrence === 0 && by_role[entry.role].length > 1) {
					const backup = by_role[entry.role][1];
					description += `<br>${__("Backup")}: ${esc(backup)}`;
				}
			}
		} else if (entry.role_names_key) {
			description = join_names(role_names[entry.role_names_key]);
		}
		set_description(entry.fieldname, description);
	});
	if (grid.refresh) grid.refresh();

	// CEO / Chairman's Office names are role-based; fetch them once per form.
	if (frm._alert_role_names === undefined && !frm._alert_role_names_loading) {
		frm._alert_role_names_loading = true;
		frappe.call({
			method: "sahayog_group.sahayog_group.doctype.compliance_request.compliance_request.get_alert_recipient_names",
			callback(r) {
				frm._alert_role_names_loading = false;
				frm._alert_role_names = (r && r.message) || {};
				update_alert_recipient_names(frm);
			},
			error() {
				frm._alert_role_names_loading = false;
			},
		});
	}
}

function fill_department_head(frm) {
	if (!frm.doc.department) return;
	frappe.db.get_value("Compliance Department", frm.doc.department, "department_head").then((r) => {
		const head = r && r.message && r.message.department_head;
		if (!head) return;
		// Only auto-fill when the head is an employee of this Compliance's
		// company (mirrors the server-side guard in fill_department_head).
		frappe.db.get_value("Employee", { user_id: head }, "company").then((er) => {
			const head_company = er && er.message && er.message.company;
			if (frm.doc.company && head_company !== frm.doc.company) return;
			frappe.db.get_value("User", head, "full_name").then((res) => {
				const fullName = (res && res.message && res.message.full_name) || head;
				const row = (frm.doc.assignments || []).find((x) => x.role === "Department Head");
				if (row) {
					frappe.model.set_value(row.doctype, row.name, "user", head);
					frappe.model.set_value(row.doctype, row.name, "name1", fullName);
				} else {
					frm.add_child("assignments", { role: "Department Head", user: head, name1: fullName });
				}
				frm.refresh_field("assignments");
			});
		});
	});
}

function load_requests_table(frm) {
	if (!frm.fields_dict.html_filg) return;
	if (frm.doc.is_rent) {
		frm.fields_dict.html_filg.$wrapper.html("");
		return;
	}
	frappe.call({
		method: "sahayog_group.sahayog_group.doctype.compliance.compliance.get_requests_html",
		args: { compliance_name: frm.doc.name || "" },
		callback(r) {
			frm.fields_dict.html_filg.$wrapper.html((r && r.message) || "");
		},
	});
}

function calculate_rent_increments_client(frm) {
	if (!frm.doc.is_rent || !frm.doc.start_date || !frm.doc.end_date || !flt(frm.doc.monthly_rent)) {
		return;
	}

	const freq_map = {
		"Every 11 Months": 11,
		"Annual": 12,
		"Every 2 Years": 24,
		"Every 3 Years": 36,
		"Every 5 Years": 60,
	};

	let months_step = 12;
	if (frm.doc.increment_frequency === "Custom") {
		months_step = parseInt(frm.doc.custom_increment_months || 0, 10);
	} else {
		months_step = freq_map[frm.doc.increment_frequency] || 12;
	}

	if (months_step <= 0) {
		return;
	}

	const start_d = frappe.datetime.str_to_obj(frm.doc.start_date);
	const end_d = frappe.datetime.str_to_obj(frm.doc.end_date);

	if (start_d >= end_d) {
		return;
	}

	frm.clear_table("rent_increments");

	let current_rent = flt(frm.doc.monthly_rent);
	let cur_start = new Date(start_d.getTime());
	const inc_type = frm.doc.increment_type || "Percentage";
	const inc_pct = flt(frm.doc.increment_percentage);
	const inc_amt = flt(frm.doc.increment_amount);

	while (cur_start < end_d) {
		let next_date = new Date(cur_start.getTime());
		next_date.setMonth(next_date.getMonth() + months_step);

		let cur_end;
		if (next_date > end_d) {
			cur_end = new Date(end_d.getTime());
		} else {
			cur_end = new Date(next_date.getTime());
			cur_end.setDate(cur_end.getDate() - 1);
		}

		let inc_val = 0;
		if (cur_start > start_d) {
			if (inc_type === "Percentage") {
				inc_val = inc_pct;
				current_rent = Math.round((current_rent * (1.0 + (inc_pct / 100.0))) * 100) / 100;
			} else {
				inc_val = inc_amt;
				current_rent = Math.round((current_rent + inc_amt) * 100) / 100;
			}
		}

		let row = frm.add_child("rent_increments");
		row.effective_from = frappe.datetime.obj_to_str(cur_start);
		row.effective_to = frappe.datetime.obj_to_str(cur_end);
		row.increment_type = inc_type;
		row.increment_value = inc_val;
		row.revised_monthly_rent = current_rent;

		cur_start = next_date;
	}

	frm.refresh_field("rent_increments");
}

function setup_landlord_supplier_button(frm) {
	frm.remove_custom_button(__("Create Landlord"));
	if (frm.doc.is_rent) {
		frm.add_custom_button(__("Create Landlord"), () => {
			open_create_landlord_dialog(frm);
		});
	}
}

function setup_rent_payment_buttons(frm) {
	frm.remove_custom_button(__("Create Payment Entries"), __("Rent Payment"));
	frm.remove_custom_button(__("Export NEFT Rows"), __("Rent Payment"));
	if (!frm.doc.is_rent || frm.is_new()) return;
	const can_generate = [
		"System Manager",
		"Compliance Master",
		"Compliance Checker",
		"Compliance Executive",
		"Compliance User",
		"Rent Maker",
	].some((r) => frappe.user_roles.includes(r));
	if (!can_generate) return;

	const month_options = [
		"January", "February", "March", "April", "May", "June",
		"July", "August", "September", "October", "November", "December",
	];
	const period_fields = [
		{
			fieldname: "rent_date",
			fieldtype: "Date",
			label: __("Rent Date"),
			description: __("Pick any date in the month for which entries are needed."),
			default: frappe.datetime.get_today(),
			reqd: 1,
		},
	];
	const period_from_date = (value) => {
		const [year, month] = value.split("-").map(Number);
		return { month: month_options[month - 1], year };
	};

	frm.add_custom_button(__("Create Payment Entries"), () => {
		frappe.prompt(period_fields, (v) => {
			frappe.call({
				method: "sahayog_group.sahayog_group.rent_payment.generate_rent_payment_entries",
				args: { compliance_name: frm.doc.name, date: v.rent_date },
				freeze: true,
				callback: (r) => {
					const msg = r.message || {};
					const created = msg.created || [];
					const skipped = msg.skipped || [];
					const picked = period_from_date(v.rent_date);
					const period = `${picked.month} ${picked.year}`;
					const bullet_list = (names) =>
						names
							.map((n) => `• ${frappe.utils.get_form_link("Payment Entry", n, true, frappe.utils.escape_html(n))}`)
							.join("<br>");

					let title, message, indicator;
					if (created.length) {
						title = __("Payment Entries Created");
						indicator = "green";
						message =
							(created.length === 1
								? __("1 new Payment Entry created for {0}:", [period])
								: __("{0} new Payment Entries created for {1}:", [created.length, period])) +
							"<br>" + bullet_list(created);
						if (skipped.length) {
							message +=
								"<br><br>" +
								(skipped.length === 1
									? __("1 entry already existed for this month, so it was not created again:", [])
									: __("{0} entries already existed for this month, so they were not created again:", [skipped.length])) +
								"<br>" + bullet_list(skipped);
						}
					} else if (skipped.length) {
						title = __("Payment Entries Already Exist");
						indicator = "orange";
						message =
							(skipped.length === 1
								? __("No new entry created — the Payment Entry for {0} already exists:", [period])
								: __("No new entries created — Payment Entries for {0} already exist:", [period])) +
							"<br>" + bullet_list(skipped);
					} else {
						title = __("Payment Entries");
						indicator = "orange";
						message = __("No Payment Entries were created for {0}.", [period]);
					}

					frappe.msgprint({ title, message, indicator });
					load_landlord_payment_history(frm);
				},
			});
		}, __("Create Rent Payment Entries"), __("Create"));
	}, __("Rent Payment"));

	frm.add_custom_button(__("Export NEFT Rows"), () => {
		frappe.prompt(period_fields, (v) => {
			frappe.call({
				method: "sahayog_group.sahayog_group.rent_payment.get_neft_export_rows",
				args: { compliance_name: frm.doc.name, date: v.rent_date },
				freeze: true,
				callback: (r) => {
					const rows = r.message || [];
					if (!rows.length) {
						frappe.msgprint(__("No NEFT landlord rows found."));
						return;
					}
					const headers = Object.keys(rows[0]);
					const csv = [headers.join(",")].concat(
						rows.map((row) => headers.map((h) => `"${String(row[h] ?? "").replace(/"/g, '""')}"`).join(","))
					).join("\n");
					const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
					const link = document.createElement("a");
					link.href = URL.createObjectURL(blob);
					const picked = period_from_date(v.rent_date);
					link.download = `${frm.doc.name}-${picked.month}-${picked.year}-neft.csv`;
					link.click();
					URL.revokeObjectURL(link.href);
				},
			});
		}, __("Export NEFT Rows"), __("Export"));
	}, __("Rent Payment"));
}

function setup_accounting_buttons(frm) {
	frm.remove_custom_button(__("General Ledger"), __("Accounting"));
	frm.remove_custom_button(__("Journal Entries"), __("Accounting"));
	frm.remove_custom_button(__("Payment Entries"), __("Accounting"));
	if (!frm.doc.is_rent || frm.is_new()) {
		return;
	}

	const suppliers = (frm.doc.landlords || []).map((r) => r.supplier || r.landlord_name).filter(Boolean);

	frm.add_custom_button(__("General Ledger"), () => {
		const opts = {};
		if (frm.doc.branch) opts.cost_center = frm.doc.branch;
		if (suppliers.length === 1) {
			opts.party_type = "Supplier";
			opts.party = suppliers[0];
		}
		frappe.set_route("query-report", "General Ledger", opts);
	}, __("Accounting"));

	frm.add_custom_button(__("Journal Entries"), () => {
		frappe.set_route("List", "Journal Entry", {
			user_remark: ["like", `%${frm.doc.name}%`]
		});
	}, __("Accounting"));

	frm.add_custom_button(__("Payment Entries"), () => {
		const filters = {
			party_type: "Supplier",
			compliance: frm.doc.name,
		};
		if (suppliers.length === 1) {
			filters.party = suppliers[0];
		} else if (suppliers.length > 1) {
			filters.party = ["in", suppliers];
		}
		frappe.set_route("List", "Payment Entry", filters);
	}, __("Accounting"));
}

function render_rent_accounting_intro(frm) {
	frm.set_intro(null);
	const wrapper = frm.fields_dict.rent_accounting_overview_html
		? frm.fields_dict.rent_accounting_overview_html.$wrapper
		: null;
	if (!frm.doc.is_rent || frm.is_new()) {
		if (wrapper) wrapper.html("");
		return;
	}

	frappe.call({
		method: "sahayog_group.sahayog_group.doctype.compliance.compliance.get_rent_accounting_summary",
		args: { compliance_name: frm.doc.name },
		callback: function (r) {
			const data = r.message || {};
			const format_link = (doctype, value) => {
				if (!value) {
					return `<span class="indicator-pill red no-indicator-dot" style="font-size: 11px;">Not Set</span>`;
				}
				const text = frappe.utils.escape_html(String(value));
				return doctype ? frappe.utils.get_form_link(doctype, String(value), true, text) : text;
			};

			const status_icon = (ok) => ok
				? `<span style="color: var(--green-500, #28a745); font-weight: 700;">&#10003;</span>`
				: `<span style="color: var(--red-500, #dc3545); font-weight: 700;">&#10007;</span>`;

			const render_badges = (badges) => (badges || [])
				.map((b) => `<span class="indicator-pill ${b.color} no-indicator-dot" style="font-size: 11px; padding: 2px 8px;">${frappe.utils.escape_html(b.text)}</span>`)
				.join("");

			const render_row = (label, value, doctype, badges) => `
				<div style="padding: 12px 0; border-top: 1px solid var(--border-color, #ebeff2); display: flex; flex-direction: column; gap: 6px;">
					<div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;">
						<span style="font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.4px; color: var(--text-muted, #6c7680);">
							${status_icon(Boolean(value))} ${label}
						</span>
						<div style="display: flex; gap: 4px; flex-wrap: wrap;">${render_badges(badges)}</div>
					</div>
					<div style="font-size: 13px; font-weight: 600; color: var(--text-color, #1f272e); word-break: break-word;">
						${format_link(doctype, value)}
					</div>
				</div>
			`;

			const landlords = data.landlords || [];
			const cards_source = landlords.length ? landlords : [{}];
			const cards_html = cards_source.map((ll, idx) => {
				const bank_badges = [];
				if (ll.bank_account_no) {
					bank_badges.push({ text: `A/c: ${ll.bank_account_no}`, color: "gray" });
				}
				if (ll.bank_type) {
					bank_badges.push({
						text: ll.bank_type,
						color: ll.bank_type === "Sahayog Society" ? "cyan" : "purple"
					});
				}
				bank_badges.push({ text: "CR (Payout)", color: "green" });

				const share_pill = ll.supplier
					? `<span class="indicator-pill blue no-indicator-dot" style="font-size: 12px; font-weight: 600; padding: 3px 10px;">Share Ratio: ${flt(ll.share_ratio)}%</span>`
					: `<span class="indicator-pill red no-indicator-dot" style="font-size: 11px;">Not Linked</span>`;

				return `
					<div style="width: 100%; display: flex; flex-direction: column; border: 1px solid var(--border-color, #d1d8dd); border-radius: 8px; background: var(--card-bg, #ffffff);">
						<div style="background: #f8f9fa; border-bottom: 1px solid var(--border-color, #ebeff2); border-radius: 8px 8px 0 0; padding: 12px 16px; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;">
							<div style="display: flex; align-items: center; gap: 10px; min-width: 0; flex: 1; flex-wrap: wrap;">
								<span style="border: 1px solid var(--border-color, #d1d8dd); background: #ffffff; color: var(--text-color, #1f272e); font-size: 13px; font-weight: 800; padding: 2px 10px; border-radius: 6px;">
									Landlord #${idx + 1}
								</span>
								<span style="font-size: 14px; font-weight: 700; color: var(--text-color, #1f272e); word-break: break-word;">
									${status_icon(Boolean(ll.supplier))} ${format_link("Supplier", ll.supplier)}
								</span>
							</div>
							<div style="flex-shrink: 0;">${share_pill}</div>
						</div>
						<div style="padding: 4px 16px 12px; display: flex; flex-direction: column;">
							${render_row("Bank Account", ll.bank_account, "Bank Account", bank_badges)}
							${render_row("Payable Account (GL)", ll.payable_account, "Account", [
								{ text: "CR (Booking)", color: "orange" },
								{ text: "DR (Payment)", color: "blue" }
							])}
						</div>
					</div>
				`;
			}).join("");

			if (wrapper) {
				wrapper.html(`
					<div style="padding: 4px 0;">
						<div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; padding-bottom: 12px; margin-bottom: 16px; border-bottom: 1px solid var(--border-color, #e2e8f0);">
							<div style="font-size: 14px; font-weight: 700; color: var(--text-color, #1f272e);">
								Rent Accounting Setup Checklist
							</div>
							<div style="display: flex; align-items: center; gap: 6px; font-size: 13px; background: var(--card-bg, #ffffff); border: 1px solid var(--border-color, #d1d8dd); border-radius: 6px; padding: 5px 12px;">
								${status_icon(Boolean(data.branch))}
								<span style="color: var(--text-muted, #6c7680);">Cost Center (Branch):</span>
								<b>${format_link("Cost Center", data.branch)}</b>
							</div>
						</div>
						<div style="display: flex; flex-direction: column; gap: 18px;">
							${cards_html}
						</div>
					</div>
				`);
			}
		}
	});
}

function load_landlord_payment_history(frm) {
	const wrapper = frm.fields_dict.landlord_payment_history_html
		? frm.fields_dict.landlord_payment_history_html.$wrapper
		: null;
	if (!wrapper) return;
	if (!frm.doc.is_rent || frm.is_new()) {
		wrapper.html("");
		return;
	}
	frappe.call({
		method: "sahayog_group.sahayog_group.doctype.compliance.compliance.get_landlord_payment_history_html",
		args: { compliance_name: frm.doc.name },
		callback: function (r) {
			wrapper.html((r && r.message) || "");
		}
	});
}

function open_create_landlord_dialog(frm) {
	const d = new frappe.ui.Dialog({
		title: __("Create Landlord"),
		fields: [
			{
				fieldname: "sec_basic",
				fieldtype: "Section Break",
				label: __("Basic & Personal Details")
			},
			{
				fieldname: "supplier_name",
				fieldtype: "Data",
				label: __("Landlord Name"),
				reqd: 1
			},
			{
				fieldname: "gender",
				fieldtype: "Select",
				options: "\nMale\nFemale\nOther",
				label: __("Gender")
			},
			{
				fieldname: "col_basic",
				fieldtype: "Column Break"
			},
			{
				fieldname: "pan",
				fieldtype: "Data",
				label: __("Landlord PAN"),
				length: 10
			},
			{
				fieldname: "share_ratio",
				fieldtype: "Percent",
				label: __("Share Ratio (%)"),
				default: 100,
				hidden: 1
			},
			{
				fieldname: "sec_contact",
				fieldtype: "Section Break",
				label: __("Contacts")
			},
			{
				fieldname: "contact_mobile",
				fieldtype: "Data",
				label: __("Mobile No"),
				length: 10
			},
			{
				fieldname: "col_contact",
				fieldtype: "Column Break"
			},
			{
				fieldname: "contact_email",
				fieldtype: "Data",
				label: __("Email ID")
			},
			{
				fieldname: "address_details_section",
				fieldtype: "Section Break",
				label: __("Address Details")
			},
			{
				fieldname: "landlord_address",
				fieldtype: "Small Text",
				label: __("Landlord Address")
			},
			{
				fieldname: "column_break_wngi",
				fieldtype: "Column Break"
			},
			{
				fieldname: "city",
				fieldtype: "Data",
				label: __("City / Town")
			},
			{
				fieldname: "state",
				fieldtype: "Data",
				label: __("State")
			},
			{
				fieldname: "pincode",
				fieldtype: "Data",
				label: __("Postal Code / PIN"),
				length: 6
			},
			{
				fieldname: "sec_payment",
				fieldtype: "Section Break",
				label: __("Bank Account Details")
			},
			{
				fieldname: "landlord_payment_mode",
				fieldtype: "Select",
				label: __("Payment Mode"),
				options: "Sahayog Savings Account\nExternal Bank - NEFT",
				default: "Sahayog Savings Account",
				reqd: 1
			},
			{
				fieldname: "bank_name",
				fieldtype: "Data",
				label: __("Bank Name"),
				depends_on: "eval:doc.landlord_payment_mode=='External Bank - NEFT'"
			},
			{
				fieldname: "col_payment",
				fieldtype: "Column Break"
			},
			{
				fieldname: "sahayog_account_no",
				fieldtype: "Data",
				label: __("Sahayog Savings A/c No"),
				length: 15,
				depends_on: "eval:doc.landlord_payment_mode=='Sahayog Savings Account'"
			},
			{
				fieldname: "bank_account_no",
				fieldtype: "Data",
				label: __("Bank Account No"),
				depends_on: "eval:doc.landlord_payment_mode=='External Bank - NEFT'"
			},
			{
				fieldname: "ifsc_code",
				fieldtype: "Data",
				label: __("IFSC Code"),
				length: 11,
				depends_on: "eval:doc.landlord_payment_mode=='External Bank - NEFT'"
			},
			{
				fieldname: "sec_tax",
				fieldtype: "Section Break",
				label: __("Tax Compliance (TDS & GST)")
			},
			{
				fieldname: "tds_applicable",
				fieldtype: "Check",
				label: __("TDS Applicable"),
				default: 1
			},
			{
				fieldname: "tds_rate",
				fieldtype: "Percent",
				label: __("TDS Rate (%)"),
				default: 10,
				depends_on: "eval:doc.tds_applicable==1"
			},
			{
				fieldname: "col_tax",
				fieldtype: "Column Break"
			},
			{
				fieldname: "gst_applicable",
				fieldtype: "Check",
				label: __("GST Applicable"),
				default: 0
			},
			{
				fieldname: "landlord_gstin",
				fieldtype: "Data",
				label: __("Landlord GSTIN"),
				length: 15,
				depends_on: "eval:doc.gst_applicable==1"
			}
		],
		primary_action_label: __("Create"),
		primary_action: function (values) {
			// Validation
			if (values.pan) {
				const pan = values.pan.trim().toUpperCase();
				values.pan = pan;
				if (!/^[A-Z]{5}[0-9]{4}[A-Z]$/.test(pan)) {
					frappe.msgprint(__("Landlord PAN is not valid. It must be 10 characters (e.g. ABCDE1234F)."));
					return;
				}
			}

			if (values.landlord_payment_mode === "Sahayog Savings Account") {
				const acc = (values.sahayog_account_no || "").trim();
				if (!acc) {
					frappe.msgprint(__("Sahayog Savings A/c No is mandatory."));
					return;
				}
				if (!/^\d{15}$/.test(acc)) {
					frappe.msgprint(__("Sahayog Savings A/c No must be exactly 15 digits."));
					return;
				}
			} else if (values.landlord_payment_mode === "External Bank - NEFT") {
				if (!values.bank_name) {
					frappe.msgprint(__("Bank Name is mandatory."));
					return;
				}
				if (!values.bank_account_no) {
					frappe.msgprint(__("Bank Account No is mandatory."));
					return;
				}
				const ifsc = (values.ifsc_code || "").trim().toUpperCase();
				values.ifsc_code = ifsc;
				if (!ifsc) {
					frappe.msgprint(__("IFSC Code is mandatory."));
					return;
				}
				if (!/^[A-Z]{4}0[A-Z0-9]{6}$/.test(ifsc)) {
					frappe.msgprint(__("IFSC Code must be 11 characters (e.g. SBIN0001234)."));
					return;
				}
			}

			if (values.contact_mobile) {
				const mob = (values.contact_mobile || "").trim();
				if (!/^\d{10}$/.test(mob)) {
					frappe.msgprint(__("Mobile No must be exactly 10 digits."));
					return;
				}
			}

			const share_ratio = values.share_ratio;
			const tds_applicable = values.tds_applicable ? 1 : 0;
			const tds_rate = tds_applicable ? (flt(values.tds_rate) || 10) : 0;
			const gst_applicable = values.gst_applicable ? 1 : 0;
			const landlord_gstin = gst_applicable ? (values.landlord_gstin || "").trim().toUpperCase() : "";
			const landlord_address = (values.landlord_address || "").trim();
			const city = (values.city || "").trim();
			const state = (values.state || "").trim();
			const pincode = (values.pincode || "").trim();

			frappe.call({
				method: "sahayog_group.sahayog_group.rent_landlord_validation.create_landlord_supplier",
				args: { values: values },
				freeze: true,
				freeze_message: __("Creating Landlord Supplier..."),
				callback: function (r) {
					if (!r.exc && r.message) {
						d.hide();
						frappe.show_alert({
							message: __("Landlord {0} created successfully.", [r.message.name]),
							indicator: "green"
						});

						// Add or select in child table
						const landlords = frm.doc.landlords || [];
						let target_row = landlords.find((row) => !row.landlord_name);
						if (!target_row) {
							target_row = frm.add_child("landlords");
						}
						target_row.landlord_name = r.message.name;
						if (share_ratio !== undefined && share_ratio !== null && share_ratio !== "") {
							target_row.share_ratio = share_ratio;
						}
						target_row.tds_applicable = tds_applicable;
						target_row.tds_rate = tds_rate;
						target_row.gst_applicable = gst_applicable;
						target_row.landlord_gstin = landlord_gstin;
						target_row.landlord_address = landlord_address;
						target_row.city = city;
						target_row.state = state;
						target_row.pincode = pincode;
						frm.script_manager.trigger("landlord_name", target_row.doctype, target_row.name);
						frm.refresh_field("landlords");
					}
				}
			});
		}
	});

	d.show();
	d.$wrapper.find(".modal-dialog").addClass("modal-xl").css("max-width", "950px");
}

// Mirror of get_gstin_error in compliance.py — keep both in sync.
function gstin_validation_error(gstin) {
	if (!/^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/.test(gstin)) {
		return __("GSTIN must be 15 characters: 2-digit state code, 10-character PAN, entity code, Z, checksum digit (e.g. 27AAPFU0939F1ZV).");
	}
	const state_code = parseInt(gstin.slice(0, 2), 10);
	if (state_code < 1 || state_code > 38) {
		return __("GSTIN state code {0} is not a valid State/UT code.", [gstin.slice(0, 2)]);
	}
	if (!"ABCFGHJLPT".includes(gstin[5])) {
		return __("GSTIN PAN entity type '{0}' is invalid (4th PAN character).", [gstin[5]]);
	}
	const chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";
	let total = 0;
	gstin.slice(0, 14).split("").forEach((ch, i) => {
		const product = chars.indexOf(ch) * (i % 2 === 0 ? 1 : 2);
		total += Math.floor(product / 36) + (product % 36);
	});
	if (gstin[14] !== chars[(36 - (total % 36)) % 36]) {
		return __("GSTIN checksum digit is invalid. Please re-check the GSTIN.");
	}
	return "";
}

function calculate_period_duration_months(frm) {
	if (frm.doc.start_date && frm.doc.end_date) {
		const s = frappe.datetime.str_to_obj(frm.doc.start_date);
		const e = frappe.datetime.str_to_obj(frm.doc.end_date);
		if (e >= s) {
			const diffDays = Math.round((e - s) / (1000 * 60 * 60 * 24)) + 1;
			const months = Math.round(diffDays / 30.4375);
			frm.set_value("period_duration_months", months);
		} else {
			frm.set_value("period_duration_months", 0);
		}
	} else {
		frm.set_value("period_duration_months", 0);
	}
}

frappe.ui.form.on("Compliance Landlord Item", {
	landlords_add(frm, cdt, cdn) {
		const rows = frm.doc.landlords || [];
		let current_total = 0;
		rows.forEach((r) => {
			if (r.name !== cdn) {
				current_total += flt(r.share_ratio);
			}
		});
		let rem = Math.max(0, 100 - current_total);
		frappe.model.set_value(cdt, cdn, {
			share_ratio: rem,
			gender: "",
			landlord_pan: "",
			payment_mode: "",
			sahayog_account_no: "",
			bank_name: "",
			bank_account_no: "",
			ifsc_code: "",
			tds_applicable: 0,
			tds_rate: 10,
			gst_applicable: 0,
			landlord_gstin: "",
			contact_mobile: "",
			contact_email: "",
			landlord_address: "",
			city: "",
			state: "",
			pincode: ""
		});
	},
	share_ratio(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const rows = frm.doc.landlords || [];
		let other_total = 0;
		rows.forEach((r) => {
			if (r.name !== cdn) {
				other_total += flt(r.share_ratio);
			}
		});
		const max_allowed = Math.max(0, Math.round((100 - other_total) * 100) / 100);
		const entered = flt(row.share_ratio);

		if (entered <= 0) {
			frappe.msgprint(__("Share Ratio must be greater than 0%."));
			frappe.model.set_value(cdt, cdn, "share_ratio", max_allowed > 0 ? max_allowed : 0);
		} else if (entered > max_allowed) {
			frappe.msgprint({
				title: __("Share Ratio Limit"),
				indicator: "orange",
				message: __("Remaining share is {0}%. You can only add up to {0}%.", [max_allowed])
			});
			frappe.model.set_value(cdt, cdn, "share_ratio", max_allowed);
		}
		apply_default_tds_for_landlords(frm, cdt, cdn);
	},
	landlords_add(frm, cdt, cdn) {
		apply_default_tds_for_landlords(frm, cdt, cdn);
	},
	tds_applicable(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.tds_applicable && !flt(row.tds_rate)) {
			frappe.model.set_value(cdt, cdn, "tds_rate", 10);
		}
	},
	landlord_name(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.landlord_name) {
			frappe.model.set_value(cdt, cdn, {
				supplier: "",
				gender: "",
				landlord_pan: "",
				payment_mode: "",
				sahayog_account_no: "",
				bank_name: "",
				bank_account_no: "",
				ifsc_code: "",
				tds_applicable: 0,
				tds_rate: 10,
				gst_applicable: 0,
				landlord_gstin: "",
				contact_mobile: "",
				contact_email: "",
				landlord_address: "",
				city: "",
				state: "",
				pincode: ""
			});
			frm.refresh_field("landlords");
			return;
		}

		frappe.db.get_doc("Supplier", row.landlord_name).then((supp) => {
			const values = {
				supplier: supp.name,
				gender: supp.gender || "",
				landlord_pan: supp.pan || supp.tax_id || "",
				payment_mode: supp.landlord_payment_mode || "",
				sahayog_account_no: supp.sahayog_account_no || "",
				bank_name: supp.bank_name || "",
				bank_account_no: supp.bank_account_no || "",
				ifsc_code: supp.ifsc_code || "",
				gst_applicable: supp.gst_applicable || row.gst_applicable || 0,
				landlord_gstin: supp.landlord_gstin || supp.gstin || row.landlord_gstin || "",
				...(supp.tds_applicable !== undefined ? {
					tds_applicable: supp.tds_applicable ? 1 : 0,
					tds_rate: supp.tds_applicable ? flt(supp.tds_rate) : 0
				} : {}),
				contact_mobile: supp.contact_mobile || supp.mobile_no || "",
				contact_email: supp.contact_email || supp.email_id || "",
				landlord_address: supp.landlord_address || supp.primary_address || row.landlord_address || "",
				city: supp.city || row.city || "",
				state: supp.state || row.state || "",
				pincode: supp.pincode || row.pincode || ""
			};

			const apply_values = () => {
				if (frm.doc.is_rent) {
					const annual_rent = flt(frm.doc.monthly_rent) * (flt(row.share_ratio) / 100.0) * 12.0;
					if (annual_rent > 50000) {
						values.tds_applicable = 1;
						values.tds_rate = flt(values.tds_rate) || flt(row.tds_rate) || 10;
					}
				}
				frappe.model.set_value(cdt, cdn, values);
				frm.refresh_field("landlords");
			};

			const addr_promise = supp.supplier_primary_address
				? frappe.db.get_value("Address", supp.supplier_primary_address, ["address_line1", "city", "state", "pincode"])
					.then((r) => {
						const addr = r && r.message;
						if (!addr) return;
						if (addr.address_line1 && !values.landlord_address) values.landlord_address = addr.address_line1;
						if (addr.city) values.city = addr.city;
						if (addr.state) values.state = addr.state;
						if (addr.pincode) values.pincode = addr.pincode;
					})
				: Promise.resolve();

			const bank_promise = supp.default_bank_account
				? frappe.db.get_doc("Bank Account", supp.default_bank_account).then((bank) => {
					const payment_mode = (bank.bank || "").toLowerCase().includes("sahayog")
						? "Sahayog Savings Account"
						: "External Bank - NEFT";
					const account_no = bank.bank_account_no || "";
					values.payment_mode = payment_mode;
					values.sahayog_account_no = payment_mode === "Sahayog Savings Account" ? account_no : "";
					values.bank_name = payment_mode === "External Bank - NEFT"
						? ((bank.bank && bank.bank !== "Commercial Bank" ? bank.bank : supp.bank_name) || bank.bank || "")
						: "";
					values.bank_account_no = payment_mode === "External Bank - NEFT" ? account_no : "";
					values.ifsc_code = payment_mode === "External Bank - NEFT" ? (bank.branch_code || "") : "";
				})
				: Promise.resolve();

			Promise.all([addr_promise, bank_promise]).then(apply_values);
		});
	}
});

function apply_default_tds_for_landlords(frm, cdt, cdn) {
	if (!frm.doc.is_rent) return;
	const monthly_rent = flt(frm.doc.monthly_rent);
	if (monthly_rent <= 0) return;

	const targets = cdt && cdn ? [locals[cdt][cdn]].filter(Boolean) : (frm.doc.landlords || []);
	targets.forEach((row) => {
		const annual_rent = monthly_rent * (flt(row.share_ratio) / 100.0) * 12.0;
		if (annual_rent > 50000) {
			if (!row.tds_applicable) {
				frappe.model.set_value(row.doctype, row.name, "tds_applicable", 1);
			}
			if (!flt(row.tds_rate)) {
				frappe.model.set_value(row.doctype, row.name, "tds_rate", 10);
			}
		}
	});
}

function set_company_by_rent(frm) {
	const target_company = frm.doc.is_rent
		? "Sahayog Multistate Credit Co-op Society Pvt Ltd."
		: "Sahayog Super Multispecialty Hospital";
	if (frm.doc.company !== target_company) {
		frm.set_value("company", target_company);
	}
}

const COMPLIANCE_TYPE_MAP = {
	"Rent & Lease": { flag: "is_rent", obligation_type: "Agreement" },
	"Doctor License": { flag: "is_doctor", obligation_type: "Agreement" },
	"Vehicle": { flag: "is_vehicle", obligation_type: "Licence" },
	"Insurance": { flag: "is_insurance", obligation_type: "Agreement" },
	"GST": { flag: "is_gst", obligation_type: "Licence" },
};

function handle_type_checkbox(frm, active_flag, target_category, default_obligation) {
	// target_category is a Compliance Category *title* (e.g. "Rent & Lease");
	// docnames are CC-# so resolve title -> docname before setting the Link.
	const finish = (category_name) => {
		frm._syncing_type = true;
		try {
			if (frm.doc[active_flag]) {
				["is_rent", "is_doctor", "is_vehicle", "is_insurance", "is_gst"].forEach((f) => {
					if (f !== active_flag && frm.doc[f]) frm.set_value(f, 0);
				});
				if (category_name) frm.set_value("category", category_name);
				if (!frm.doc.obligation_type || ["Agreement", "Licence"].includes(frm.doc.obligation_type)) {
					frm.set_value("obligation_type", default_obligation);
				}
			} else {
				if (category_name === "") frm.set_value("category", "");
				if (frm.doc.obligation_type === default_obligation) frm.set_value("obligation_type", "");
			}
			set_company_by_rent(frm);
		} finally {
			frm._syncing_type = false;
		}
	};
	if (frm.doc[active_flag]) {
		frappe.db.get_value("Compliance Category", { category: target_category }, "name").then((r) => {
			finish((r && r.message && r.message.name) || target_category);
		});
	} else if (frm.doc.category) {
		frappe.db.get_value("Compliance Category", frm.doc.category, "category").then((r) => {
			const title = r && r.message && r.message.category;
			finish(title === target_category ? "" : null);
		});
	} else {
		finish(null);
	}
}

function sync_type_from_category(frm) {
	// frm.doc.category is a docname (CC-#); COMPLIANCE_TYPE_MAP is keyed by
	// the category title, so resolve docname -> title first.
	const apply_sync = (category_title) => {
		const match = COMPLIANCE_TYPE_MAP[category_title];
		frm._syncing_type = true;
		try {
			["is_rent", "is_doctor", "is_vehicle", "is_insurance", "is_gst"].forEach((f) => {
				const should_check = match ? match.flag === f : 0;
				if (cint(frm.doc[f]) !== (should_check ? 1 : 0)) {
					frm.set_value(f, should_check ? 1 : 0);
				}
			});
			if (match) {
				if (!frm.doc.obligation_type) frm.set_value("obligation_type", match.obligation_type);
				if (match.flag === "is_rent") {
					if (!frm.doc.recurrence) frm.set_value("recurrence", "Monthly");
					if (!frm.doc.no_of_owners) frm.set_value("no_of_owners", 1);
				}
			}
			set_company_by_rent(frm);
			setup_landlord_supplier_button(frm);
		} finally {
			frm._syncing_type = false;
		}
	};
	if (!frm.doc.category) {
		apply_sync("");
		return;
	}
	frappe.db.get_value("Compliance Category", frm.doc.category, "category").then((r) => {
		apply_sync((r && r.message && r.message.category) || frm.doc.category);
	});
}

frappe.ui.form.on("Insurance Policy Section", {
	sum_insured(frm) {
		update_insurance_sum_insured(frm);
	},
	insurance_sections_remove(frm) {
		update_insurance_sum_insured(frm);
	},
});

function update_insurance_sum_insured(frm) {
	const rows = frm.doc.insurance_sections || [];
	if (!rows.length) return;
	const total = rows.reduce((acc, r) => acc + flt(r.sum_insured), 0);
	frm.set_value("sum_insured", total);
}
