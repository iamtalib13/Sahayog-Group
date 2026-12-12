frappe.provide("frappe.listview_settings");

frappe.listview_settings["Alert Log"] = {
	formatters: {
		delivery_status(val) {
			const colors = {
				Sent: "green",
				Failed: "red",
			};
			if (!val) return "";
			const color = colors[val] || "gray";
			return `<span class="indicator-pill ${color}">${__(val)}</span>`;
		},
	},
};
