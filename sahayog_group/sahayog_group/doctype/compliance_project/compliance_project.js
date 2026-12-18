// Copyright (c) 2026, Talib Sheikh and contributors
// For license information, please see license.txt

frappe.ui.form.on("Compliance Project", {
	refresh(frm) {
		load_readiness_table(frm);
		setup_go_live_buttons(frm);
	},
});

function setup_go_live_buttons(frm) {
	if (frm.is_new() || frm.doc.go_live_status === "Live") return;

	const is_master =
		frappe.user_roles.includes("Compliance Master") ||
		frappe.user_roles.includes("System Manager");
	const is_project_head = frm.doc.project_head === frappe.session.user;

	if ((is_project_head || is_master) && !frm.doc.go_live_requested_on) {
		frm.add_custom_button(__("Request Go-Live"), () => {
			frappe.call({
				method: "sahayog_group.sahayog_group.doctype.compliance_project.compliance_project.request_go_live",
				args: { project_name: frm.doc.name },
				callback() {
					frappe.show_alert({ message: __("Go-Live request sent to Compliance Master"), indicator: "green" });
					frm.reload_doc();
				},
			});
		});
	}

	if (is_master) {
		frm.add_custom_button(__("Mark Live"), () => {
			frm.set_value("go_live_status", "Live");
			frm.save();
		}).addClass("btn-primary");
	}
}

function load_readiness_table(frm) {
	if (frm.is_new() || !frm.fields_dict.readiness_html) return;
	frappe.call({
		method: "sahayog_group.sahayog_group.doctype.compliance_project.compliance_project.get_project_readiness_html",
		args: { project_name: frm.doc.name },
		callback(r) {
			frm.fields_dict.readiness_html.$wrapper.html(r.message || "");
		},
	});
}
