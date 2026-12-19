frappe.provide("frappe.listview_settings");

function _compliance_status_pill(val, colors) {
	if (!val) return "";
	const color = colors[val] || "gray";
	return `<span class="indicator-pill ${color}">${__(val)}</span>`;
}

frappe.listview_settings["Compliance"] = {
	// Override the default "Add Compliance" action: instead of opening a
	// blank form directly, ask for the compliance type first (dialog below).
	// The button itself (label "Add Compliance") stays the native primary
	// action button -- only its click behaviour is replaced.
	primary_action() {
		show_add_compliance_dialog();
	},
	add_fields: ["compliance_name", "risk_tier", "is_active", "department", "category", "is_rent", "is_doctor", "is_vehicle", "is_insurance", "is_gst"],
	formatters: {
		risk_tier(val) {
			const colors = {
				Critical: "purple",
				High: "red",
				Medium: "yellow",
				Low: "green",
			};
			if (!val) return "";
			const color = colors[val] || "gray";
			return `<span class="indicator-pill ${color}">${__(val)}</span>`;
		},
		agreement_status(val) {
			return _compliance_status_pill(val, {
				Active: "green",
				Expired: "red",
				InActive: "gray",
			});
		},
		insurance_status(val) {
			return _compliance_status_pill(val, {
				Active: "green",
				Expired: "red",
				Cancelled: "red",
				Pending: "orange",
			});
		},
		gst_status(val) {
			return _compliance_status_pill(val, {
				Active: "green",
				Suspended: "orange",
				Cancelled: "red",
			});
		},
		indemnity_status(val) {
			return _compliance_status_pill(val, {
				Submitted: "blue",
				Pending: "orange",
				"Not Applicable": "gray",
			});
		},
		working_status(val) {
			return _compliance_status_pill(val, {
				Operational: "green",
				"Under Fit-out": "yellow",
				Vacating: "red",
			});
		},
	},
	button: {
		show(doc) {
			return true;
		},
		get_label(doc) {
			return `<span class="indicator-pill orange" style="margin-right: 4px;"></span>Pending`;
		},
		get_description(doc) {
			return __("View pending requests");
		},
		action(doc) {
			const title = doc.compliance_name || doc.name;
			show_pending_requests_dialog(doc.name, title);
		},
	},
	onload(listview) {
		setup_pending_button_first_column(listview);
	},
	// Older framework versions called post_render; v16 list view does not,
	// so onload + MutationObserver (below) is what actually runs there.
	post_render(listview) {
		setup_pending_button_first_column(listview);
	},
};

// Same type -> Category / Obligation / Company mapping as the checkbox
// handlers in compliance.js (handle_type_checkbox + set_company_by_rent),
// so a form opened from this dialog behaves exactly like one where the
// user ticked the checkbox on the form itself.
const ADD_COMPLIANCE_TYPE_MAP = {
	is_rent: {
		label: __("Rent & Lease"),
		description: __("Property / lease agreement"),
		icon: "building-2",
		category: "Rent & Lease",
		obligation_type: "Agreement",
		company: "Sahayog Multistate Credit Co-op Society Pvt Ltd.",
	},
	is_doctor: {
		label: __("Doctor / Consultant"),
		description: __("Doctor / consultant registration"),
		icon: "stethoscope",
		category: "Doctor License",
		obligation_type: "Agreement",
		company: "Sahayog Super Multispecialty Hospital",
	},
	is_vehicle: {
		label: __("Vehicle"),
		description: __("RC, PUC, permit & insurance validity"),
		icon: "car",
		category: "Vehicle",
		obligation_type: "Licence",
		company: "Sahayog Super Multispecialty Hospital",
	},
	is_insurance: {
		label: __("Insurance"),
		description: __("Insurance policy"),
		icon: "shield-check",
		category: "Insurance",
		obligation_type: "Agreement",
		company: "Sahayog Super Multispecialty Hospital",
	},
	is_gst: {
		label: __("GST Licence"),
		description: __("GST registration & returns"),
		icon: "receipt",
		category: "GST",
		obligation_type: "Licence",
		company: "Sahayog Super Multispecialty Hospital",
	},
};

function _add_compliance_type_icon(icon_name) {
	if (frappe.utils && frappe.utils.icon) {
		try {
			return frappe.utils.icon(icon_name, "xl");
		} catch (e) {
			return "";
		}
	}
	return "";
}

function show_add_compliance_dialog() {
	const all_types = ["is_rent", "is_doctor", "is_vehicle", "is_insurance", "is_gst"];
	// Company-wise cards: an employee only sees the types of their own
	// company (Multistate -> Rent only, Hospital -> Doctor/Vehicle/etc.).
	// No Employee record (e.g. Administrator) -> all types.
	frappe.call({
		method: "sahayog_group.sahayog_group.doctype.compliance.compliance.get_my_compliance_companies",
		callback(r) {
			const companies = (r && r.message) || [];
			const visible = companies.length
				? all_types.filter((f) => companies.includes(ADD_COMPLIANCE_TYPE_MAP[f].company))
				: [];
			open_add_compliance_dialog(visible.length ? visible : all_types);
		},
		error() {
			open_add_compliance_dialog(all_types);
		},
	});
}

function open_add_compliance_dialog(type_fields) {
	let selected_type = null;

	const cards_html = type_fields
		.map((flag) => {
			const type = ADD_COMPLIANCE_TYPE_MAP[flag];
			return `
				<div class="sahayog-add-type-option" role="button" tabindex="0" data-flag="${flag}"
					title="${frappe.utils.escape_html(type.label)}">
					<span class="sahayog-add-type-icon">${_add_compliance_type_icon(type.icon)}</span>
					<span class="sahayog-add-type-label">${frappe.utils.escape_html(type.label)}</span>
					<span class="sahayog-add-type-desc">${frappe.utils.escape_html(type.description)}</span>
					<span class="sahayog-add-type-check">&#10003;</span>
				</div>`;
		})
		.join("");

	const picker_css = `
		<style>
			.sahayog-add-type-grid {
				display: grid;
				grid-template-columns: repeat(5, 1fr);
				gap: 10px;
				margin: 4px 0 8px;
			}
			.sahayog-add-type-option {
				position: relative;
				display: flex;
				flex-direction: column;
				align-items: center;
				gap: 3px;
				min-width: 0;
				padding: 14px 8px 10px;
				border: 1.5px solid var(--border-color, #d1d8dd);
				border-radius: 10px;
				background: var(--card-bg, #ffffff);
				cursor: pointer;
				text-align: center;
				transition: border-color .18s ease, box-shadow .18s ease,
					transform .18s ease, background-color .18s ease;
				outline: none;
				user-select: none;
			}
			.sahayog-add-type-option:hover,
			.sahayog-add-type-option:focus-visible {
				border-color: var(--blue-600, #2490ef);
				box-shadow: 0 6px 18px rgba(36, 144, 239, 0.18);
				transform: translateY(-3px);
			}
			.sahayog-add-type-option:hover .sahayog-add-type-icon,
			.sahayog-add-type-option:focus-visible .sahayog-add-type-icon {
				color: var(--blue-600, #2490ef);
				transform: scale(1.12);
			}
			.sahayog-add-type-option.is-selected {
				border-color: var(--blue-600, #2490ef);
				background: var(--blue-50, #eef6fe);
				box-shadow: 0 6px 18px rgba(36, 144, 239, 0.22);
			}
			.sahayog-add-type-option.is-selected .sahayog-add-type-icon {
				color: var(--blue-600, #2490ef);
			}
			.sahayog-add-type-icon {
				display: flex;
				align-items: center;
				justify-content: center;
				color: var(--text-muted, #8d99a6);
				transition: color .18s ease, transform .18s ease;
			}
			.sahayog-add-type-icon svg {
				width: 28px;
				height: 28px;
			}
			.sahayog-add-type-label {
				font-size: 13px;
				line-height: 1.25;
				font-weight: 700;
				color: var(--text-color, #1f272e);
			}
			.sahayog-add-type-desc {
				font-size: 11px;
				line-height: 1.3;
				color: var(--text-muted, #8d99a6);
			}
			.sahayog-add-type-check {
				position: absolute;
				top: 6px;
				right: 6px;
				width: 18px;
				height: 18px;
				border-radius: 50%;
				background: var(--blue-600, #2490ef);
				color: #ffffff;
				font-size: 11px;
				line-height: 18px;
				text-align: center;
				opacity: 0;
				transform: scale(0.5);
				transition: opacity .18s ease, transform .18s ease;
			}
			.sahayog-add-type-option.is-selected .sahayog-add-type-check {
				opacity: 1;
				transform: scale(1);
			}
			@media (max-width: 768px) {
				.sahayog-add-type-grid { grid-template-columns: 1fr 1fr; }
			}
			@media (max-width: 480px) {
				.sahayog-add-type-grid { grid-template-columns: 1fr; }
			}
		</style>`;

	const d = new frappe.ui.Dialog({
		title: __("Add Compliance"),
		size: "large",
		fields: [
			{
				fieldname: "type_picker_html",
				fieldtype: "HTML",
				options: `
					${picker_css}
					<p class="text-muted" style="margin-bottom: 10px;">${__(
						"Select the compliance type. Click again to deselect — no selection means a normal compliance."
					)}</p>
					<div class="sahayog-add-type-grid" style="grid-template-columns: repeat(${type_fields.length}, 1fr); max-width: ${type_fields.length * 230}px; margin-left: auto; margin-right: auto;">${cards_html}</div>`,
			},
		],
		primary_action_label: __("Create"),
		primary_action() {
			d.hide();
			const defaults = { is_rent: 0, is_doctor: 0, is_vehicle: 0, is_insurance: 0, is_gst: 0 };
			if (selected_type) {
				defaults[selected_type] = 1;
				const type = ADD_COMPLIANCE_TYPE_MAP[selected_type];
				defaults.obligation_type = type.obligation_type;
				defaults.company = type.company;
				if (selected_type === "is_rent") {
					defaults.recurrence = "Monthly";
					defaults.no_of_owners = 1;
				}
				// Category docnames are CC-# (e.g. CC-1 = "Rent & Lease" title):
				// resolve the docname by title so the Link field is valid.
				frappe.db
					.get_value("Compliance Category", { category: type.category }, "name")
					.then((r) => {
						const category_name = r && r.message && r.message.name;
						if (category_name) {
							defaults.category = category_name;
							frappe.new_doc("Compliance", defaults);
						} else {
							// Legacy sites where the category docname IS the title.
							frappe.db.get_value("Compliance Category", type.category, "name").then((r2) => {
								const legacy_name = r2 && r2.message && r2.message.name;
								if (legacy_name) defaults.category = legacy_name;
								frappe.new_doc("Compliance", defaults);
							});
						}
					});
				return;
			}
			// Opens the same (full) new Compliance form; the selected type makes
			// the matching tab visible via the existing depends_on rules.
			frappe.new_doc("Compliance", defaults);
		},
	});

	d.show();

	// Single-select icon cards: clicking a card selects it (and deselects any
	// other), clicking the selected card again clears the selection.
	const $cards = d.$wrapper.find(".sahayog-add-type-option");
	const select_card = ($card) => {
		const flag = $card.attr("data-flag");
		selected_type = selected_type === flag ? null : flag;
		$cards.removeClass("is-selected");
		if (selected_type) {
			$card.addClass("is-selected");
		}
	};
	$cards.on("click", function () {
		select_card($(this));
	});
	$cards.on("keydown", function (e) {
		if (e.key === "Enter" || e.key === " ") {
			e.preventDefault();
			select_card($(this));
		}
	});
}

function setup_pending_button_first_column(listview) {
	// Frappe v16 list view has no post_render hook, and rows are re-rendered
	// on every refresh/filter/scroll — so watch the result container and
	// re-place the Pending button as the first column whenever rows appear.
	if (!listview || listview._pending_button_setup_done) return;
	listview._pending_button_setup_done = true;

	const place = () => place_pending_button_first(listview);
	place();

	const target = listview.$result && listview.$result.get(0);
	if (!target || typeof MutationObserver === "undefined") return;
	const observer = new MutationObserver(() => {
		if (!document.contains(target)) {
			observer.disconnect();
			return;
		}
		place();
	});
	observer.observe(target, { childList: true, subtree: true });
}

function place_pending_button_first(listview) {
	if (!listview.$result) return;

	// Rows: prepend the Pending button column as the first column.
	listview.$result.find(".list-row-container").each(function () {
		const $row = $(this);
		const $btnCol = $row.find(".btn-action").closest(".list-row-col");
		const $left = $row.find(".level-left").first();
		if ($btnCol.length && $left.length) {
			$btnCol.css({ "margin-right": "12px", "min-width": "95px" });
			if ($left.children().first().get(0) !== $btnCol.get(0)) {
				$left.prepend($btnCol);
			}
		}
	});

	// Header: "Requests" as the first header column, and drop the empty
	// trailing header column the framework adds for the button at the end.
	const $headLeft = listview.$result.find(".list-row-head .level-left").first();
	if ($headLeft.length) {
		let $headCol = $headLeft.find(".head-action-first");
		if (!$headCol.length) {
			$headCol = $(`
				<div class="list-row-col head-action-first" style="min-width: 95px; max-width: 110px; margin-right: 12px; font-weight: 600; font-size: 12px;">
					${__("Requests")}
				</div>
			`);
		}
		$headLeft
			.children(".list-row-col:not([data-fieldname])")
			.filter(function () {
				return !$(this).text().trim() && !$(this).hasClass("head-action-first");
			})
			.last()
			.remove();
		if ($headLeft.children().first().get(0) !== $headCol.get(0)) {
			$headLeft.prepend($headCol);
		}
	}

	// Update counts dynamically (cached per set of visible rows)
	const names = (listview.data || []).map((d) => d.name).filter(Boolean);
	if (!names.length) return;

	const apply_counts = (summary) => {
		listview.$result.find(".btn-action[data-name]").each(function () {
			const $btn = $(this);
			const name = $btn.attr("data-name");
			const count = summary[name] ? summary[name].length : 0;
			const color = count > 0 ? "orange" : "gray";
			const text = count > 0 ? `${count} Pending` : `0 Pending`;
			if ($btn.text().trim() !== text) {
				$btn.html(`<span class="indicator-pill ${color}" style="margin-right: 4px;"></span>${text}`);
			}
		});
	};

	const key = names.slice().sort().join(",");
	if (listview._pending_counts_key === key && listview._pending_counts_cache) {
		apply_counts(listview._pending_counts_cache);
		return;
	}
	frappe.call({
		method: "sahayog_group.sahayog_group.doctype.compliance.compliance.get_pending_requests_summary",
		args: { compliance_names: names },
		callback(r) {
			listview._pending_counts_key = key;
			listview._pending_counts_cache = r.message || {};
			apply_counts(listview._pending_counts_cache);
		},
	});
}

function show_pending_requests_dialog(compliance_id, compliance_title) {
	frappe.call({
		method: "sahayog_group.sahayog_group.doctype.compliance.compliance.get_pending_requests_summary",
		args: { compliance_names: [compliance_id] },
		freeze: true,
		freeze_message: __("Loading Pending Requests..."),
		callback(r) {
			const summary = r.message || {};
			const list = summary[compliance_id] || [];

			let contentHtml = "";
			if (!list.length) {
				contentHtml = `
					<div class="text-center text-muted" style="padding: 30px 15px;">
						<i class="fa fa-check-circle" style="font-size: 32px; color: var(--green-500, #28a745); margin-bottom: 10px;"></i>
						<p style="font-size: 13px; margin: 0;">No pending requests! All obligations for this compliance are up-to-date.</p>
					</div>
				`;
			} else {
				const rows = list
					.map((item) => {
						const statusColor = get_status_color(item.status);
						return `
						<tr>
							<td style="font-weight: 600;"><a href="/desk/compliance-request/${item.name}" target="_blank">${item.name}</a></td>
							<td><span class="indicator-pill ${statusColor}">${item.status}</span></td>
							<td>${item.due_date}</td>
							<td>${item.responsible_person}</td>
							<td>${item.reviewer}</td>
						</tr>
					`;
					})
					.join("");

				contentHtml = `
					<div style="max-height: 400px; overflow-y: auto;">
						<table class="table table-bordered table-hover" style="margin-bottom: 0; font-size: 12px;">
							<thead style="background: var(--table-header-bg, #f4f5f7);">
								<tr>
									<th>Request ID</th>
									<th>Status</th>
									<th>Due Date</th>
									<th>Responsible</th>
									<th>Reviewer</th>
								</tr>
							</thead>
							<tbody>
								${rows}
							</tbody>
						</table>
					</div>
				`;
			}

			const d = new frappe.ui.Dialog({
				title: __("Pending Requests: {0}", [compliance_title]),
				size: "large",
				fields: [
					{
						fieldname: "html_content",
						fieldtype: "HTML",
						options: contentHtml,
					},
				],
				primary_action_label: __("Open All in Compliance Request"),
				primary_action() {
					d.hide();
					frappe.set_route("List", "Compliance Request", { compliance: compliance_id });
				},
			});

			d.show();
		},
	});
}

function get_status_color(status) {
	// Same palette as Compliance Request DocType states.
	const map = {
		Overdue: "red",
		"Blocked / At Risk": "purple",
		"Action Required": "orange",
		"In Progress": "blue",
		Upcoming: "blue",
		Draft: "yellow",
		"Not Yet Applicable": "gray",
		"Application Submitted": "yellow",
		"Awaiting Authority / Third Party": "yellow",
		"Completion Submitted": "blue",
		"Closed / Completed": "green",
		"Exception Requested": "orange",
		"Exception Approved": "blue",
		"Superseded / Inactive": "gray",
	};
	return map[status] || "gray";
}
