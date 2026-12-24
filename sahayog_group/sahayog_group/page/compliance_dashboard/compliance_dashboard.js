frappe.pages["compliance-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: "Compliance Dashboard",
		single_column: true,
	});
	wrapper.compliance_dashboard = new ComplianceDashboard(page);
};

const CD_TONES = { red: "red", amber: "orange", green: "green", blue: "blue", grey: "gray", gray: "gray" };

class ComplianceDashboard {
	constructor(page) {
		this.page = page;
		this.wrapper = $(page.body);
		this.view = null;

		this.page.set_primary_action(__("Refresh"), () => this.load(), "refresh");
		this.makeLayout();
		this.load();
	}

	makeLayout() {
		this.wrapper.html(`
			<div class="cd-wrap">
				<div class="cd-toolbar">
					<div class="cd-views"></div>
					<div class="cd-meta text-muted"></div>
				</div>
				<div class="cd-kpis"></div>
				<div class="cd-widgets"></div>
			</div>
		`);
	}

	load() {
		frappe.call({
			method:
				"sahayog_group.sahayog_group.page.compliance_dashboard.compliance_dashboard.get_dashboard_data",
			args: { view: this.view || undefined },
			freeze: true,
			callback: (r) => {
				if (r.exc) {
					this.wrapper.find(".cd-widgets").html(`<div class="cd-empty">${__("Could not load the dashboard.")}</div>`);
					return;
				}
				this.render(r.message || {});
			},
		});
	}

	render(data) {
		this.view = data.view || this.view;
		this.renderToolbar(data);
		this.wrapper.find(".cd-kpis").empty();
		this.wrapper.find(".cd-widgets").empty();

		if (!data.views || !data.views.length) {
			this.wrapper.find(".cd-widgets").html(
				`<div class="cd-empty">${frappe.utils.escape_html(data.message || __("No dashboard available."))}</div>`
			);
			return;
		}

		for (const widget of data.widgets || []) {
			if (widget.type === "kpis") this.renderKpis(widget.items || []);
			else if (widget.type === "bars") this.wrapper.find(".cd-widgets").append(this.barsWidget(widget));
			else if (widget.type === "table") this.wrapper.find(".cd-widgets").append(this.tableWidget(widget));
		}
	}

	renderToolbar(data) {
		const views = data.views || [];
		this.wrapper
			.find(".cd-views")
			.html(
				views
					.map(
						(v) =>
							`<button type="button" class="btn btn-sm ${v.key === data.view ? "btn-primary" : "btn-default"}" data-view="${frappe.utils.escape_html(v.key)}">${frappe.utils.escape_html(v.label)}</button>`
					)
					.join("")
			);
		this.wrapper.find(".cd-views button").on("click", (e) => {
			this.view = $(e.currentTarget).data("view");
			this.load();
		});
		this.wrapper.find(".cd-meta").text(data.generated ? `${__("Updated")} ${data.generated}` : "");
	}

	renderKpis(items) {
		const cards = items.map((kpi) => {
			const tone = CD_TONES[kpi.tone] || "blue";
			const clickable = kpi.filters ? " cd-kpi--link" : "";
			const hint = kpi.hint ? `<div class="cd-kpi-hint">${frappe.utils.escape_html(kpi.hint)}</div>` : "";
			return `
				<div class="cd-kpi tone-${tone}${clickable}" ${kpi.filters ? `data-filters='${JSON.stringify(kpi.filters)}'` : ""}>
					<div class="cd-kpi-label">${frappe.utils.escape_html(kpi.label)}</div>
					<div class="cd-kpi-value">${frappe.utils.escape_html(kpi.value)}</div>
					<div class="cd-kpi-dot"></div>
					${hint}
				</div>`;
		});
		this.wrapper.find(".cd-kpis").html(cards.join(""));
		this.wrapper.find(".cd-kpi--link").on("click", (e) => {
			frappe.set_route("List", "Compliance Request", JSON.parse($(e.currentTarget).attr("data-filters")));
		});
	}

	barsWidget(widget) {
		const items = widget.items || [];
		const max = items.reduce((m, i) => Math.max(m, i.value || 0), 0) || 1;
		const rows = items.length
			? items
					.map(
						(i) => `
						<div class="cd-bar-row">
							<div class="cd-bar-meta">
								<span>${frappe.utils.escape_html(i.label)}</span>
								<strong>${frappe.utils.escape_html(i.value)}</strong>
							</div>
							<div class="cd-bar-track"><div class="cd-bar-fill" style="width:${Math.round(((i.value || 0) / max) * 100)}%"></div></div>
						</div>`
					)
					.join("")
			: `<div class="cd-empty">${__("No data")}</div>`;
		return `<section class="cd-card cd-card--half"><h3 class="cd-card-title">${frappe.utils.escape_html(widget.title)}</h3>${rows}</section>`;
	}

	tableWidget(widget) {
		const head = (widget.columns || []).map((c) => `<th>${frappe.utils.escape_html(c)}</th>`).join("");
		const body = (widget.rows || []).map((row) => `<tr>${row.map((cell) => `<td>${this.cell(cell)}</td>`).join("")}</tr>`).join("");
		const content = (widget.rows || []).length
			? `<div class="cd-table-wrap"><table class="table table-bordered cd-table">
				<thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`
			: `<div class="cd-empty">${frappe.utils.escape_html(widget.empty || __("Nothing to show."))}</div>`;
		return `<section class="cd-card cd-card--wide"><h3 class="cd-card-title">${frappe.utils.escape_html(widget.title)}</h3>${content}</section>`;
	}

	cell(cell) {
		if (cell && typeof cell === "object") {
			const text = frappe.utils.escape_html(cell.text ?? "");
			if (Array.isArray(cell.link)) return frappe.utils.get_form_link(cell.link[0], cell.link[1], true, text);
			if (cell.tone) return `<span class="indicator-pill ${CD_TONES[cell.tone] || "gray"}">${text}</span>`;
			return text;
		}
		return frappe.utils.escape_html(cell ?? "-");
	}
}
