frappe.provide("frappe.listview_settings");

frappe.listview_settings["Compliance Project"] = {
	formatters: {
		go_live_status(val) {
			const colors = {
				Proposed: "yellow",
				"In Project": "blue",
				"Pre-opening": "orange",
				Live: "green",
				Suspended: "gray",
				Closed: "gray",
			};
			if (!val) return "";
			const color = colors[val] || "gray";
			return `<span class="indicator-pill ${color}">${__(val)}</span>`;
		},
	},
};
