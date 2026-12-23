frappe.pages["compliance-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: "Compliance Dashboard",
		single_column: true,
	});

	wrapper.compliance_dashboard = new ComplianceDashboard(page);
};

class ComplianceDashboard {
	constructor(page) {
		this.page = page;
		this.wrapper = $(page.body);
		this.make_filters();
		this.make_layout();
		this.load();
	}

	make_filters() {
		this.page.set_primary_action("Refresh", () => this.load(), "refresh");

		this.company_filter = this.page.add_field({
			fieldname: "company",
			label: "Company",
			fieldtype: "Link",
			options: "Company",
			change: () => this.render(),
		});

		this.category_filter = this.page.add_field({
			fieldname: "category",
			label: "Category",
			fieldtype: "Link",
			options: "Compliance Category",
			change: () => this.render(),
		});
	}

	make_layout() {
		this.wrapper.empty();
		this.root = $(`
			<div class="compliance-pbi">
				<div class="pbi-header">
					<div>
						<div class="pbi-title">Compliance Overview</div>
						<div class="pbi-subtitle">Live compliance health across your organization</div>
					</div>
					<div class="pbi-updated text-muted"></div>
				</div>
				<div class="pbi-kpis"></div>
				<div class="pbi-grid">
					<div class="pbi-panel pbi-panel-wide">
						<div class="pbi-panel-title">Compliance by Category</div>
						<div class="pbi-chart" id="pbi-category"></div>
					</div>
					<div class="pbi-panel">
						<div class="pbi-panel-title">Risk Distribution</div>
						<div class="pbi-chart" id="pbi-risk"></div>
					</div>
					<div class="pbi-panel">
						<div class="pbi-panel-title">Recurrence Mix</div>
						<div class="pbi-chart" id="pbi-recurrence"></div>
					</div>
					<div class="pbi-panel pbi-panel-wide">
						<div class="pbi-panel-title">Obligation Types</div>
						<div class="pbi-chart" id="pbi-obligation"></div>
					</div>
				</div>
				<div class="pbi-panel pbi-panel-table">
					<div class="pbi-panel-title">Upcoming & Expired Compliances</div>
					<div class="pbi-table-wrap"></div>
				</div>
			</div>
		`).appendTo(this.wrapper);
	}

	load() {
		frappe.call({
			method: "sahayog_group.sahayog_group.page.compliance_dashboard.compliance_dashboard.get_dashboard_data",
			callback: (r) => {
				this.data = r.message || {};
				this.root.find(".pbi-updated").text("Updated " + frappe.datetime.now_datetime());
				this.render();
			},
		});
	}

	filteredRows() {
		const company = this.company_filter.get_value();
		const category = this.category_filter.get_value();
		let rows = (this.data.raw || []);
		if (company) rows = rows.filter((row) => row.company === company);
		if (category) rows = rows.filter((row) => row.category === category);
		return rows;
	}

	render() {
		if (!this.data || !this.data.kpis) return;
		const hasFilter = this.company_filter.get_value() || this.category_filter.get_value();
		const view = hasFilter ? this.buildView(this.filteredRows()) : this.data;

		this.renderKpis(view.kpis);
		this.renderChart("#pbi-category", view.by_category, "bar", ["#118DFF"]);
		this.renderChart("#pbi-risk", view.by_risk, "donut", ["#E74C3C", "#F39C12", "#F1C40F", "#2ECC71", "#95A5A6"]);
		this.renderChart("#pbi-recurrence", view.by_recurrence, "pie", ["#118DFF", "#12239E", "#E66C37", "#6B007B", "#E044A7", "#744EC2", "#D9B300"]);
		this.renderChart("#pbi-obligation", view.by_obligation, "bar", ["#00A67E"]);
		this.renderTable(view.upcoming || []);
	}

	buildView(rows) {
		const today = frappe.datetime.str_to_obj(frappe.datetime.get_today());
		const soon = frappe.datetime.str_to_obj(frappe.datetime.add_days(frappe.datetime.get_today(), 30));
		const kpis = { total: 0, active: 0, inactive: 0, not_applicable: 0, expired: 0, expiring_soon: 0, critical: 0 };
		const byCategory = {};
		const byRisk = {};
		const byRecurrence = {};
		const byObligation = {};
		const upcoming = [];

		rows.forEach((row) => {
			kpis.total += 1;
			if (row.not_applicable) kpis.not_applicable += 1;
			else if (row.is_active) kpis.active += 1;
			else kpis.inactive += 1;
			if (row.is_critical) kpis.critical += 1;

			const end = row.end_date ? frappe.datetime.str_to_obj(row.end_date) : null;
			if (end && !row.not_applicable) {
				if (end < today) kpis.expired += 1;
				else if (end <= soon) kpis.expiring_soon += 1;
				if (end <= soon) {
					upcoming.push({
						name: row.name,
						compliance_name: row.compliance_name || row.name,
						category: row.category || "",
						company: row.company || "",
						end_date: row.end_date,
						risk_tier: row.risk_tier || "",
						status: end < today ? "Expired" : "Expiring Soon",
					});
				}
			}

			this.count(byCategory, row.category || "Uncategorized");
			this.count(byRisk, row.risk_tier || "Not Set");
			this.count(byRecurrence, row.recurrence || "Not Set");
			this.count(byObligation, row.obligation_type || "Not Set");
		});

		upcoming.sort((a, b) => (a.end_date > b.end_date ? 1 : -1));
		return {
			kpis,
			by_category: this.toChartData(byCategory),
			by_risk: this.toChartData(byRisk, ["Critical", "High", "Medium", "Low", "Not Set"]),
			by_recurrence: this.toChartData(byRecurrence),
			by_obligation: this.toChartData(byObligation),
			upcoming: upcoming.slice(0, 15),
		};
	}

	count(bucket, key) {
		bucket[key] = (bucket[key] || 0) + 1;
	}

	toChartData(bucket, order) {
		let labels;
		if (order) {
			labels = order.filter((key) => bucket[key]);
			Object.keys(bucket).sort().forEach((key) => {
				if (!labels.includes(key)) labels.push(key);
			});
		} else {
			labels = Object.keys(bucket).sort((a, b) => bucket[b] - bucket[a] || a.localeCompare(b));
		}
		return { labels, values: labels.map((label) => bucket[label]) };
	}

	renderKpis(kpis) {
		const cards = [
			{ label: "Total Compliances", value: kpis.total, color: "#118DFF", note: "All records" },
			{ label: "Active", value: kpis.active, color: "#00A67E", note: "Currently active" },
			{ label: "Expiring Soon", value: kpis.expiring_soon, color: "#F39C12", note: "Within 30 days" },
			{ label: "Expired", value: kpis.expired, color: "#E74C3C", note: "Past end date" },
			{ label: "Critical", value: kpis.critical, color: "#6B007B", note: "Marked critical" },
			{ label: "Not Applicable", value: kpis.not_applicable, color: "#7F8C8D", note: "Excluded records" },
		];

		const html = cards
			.map(
				(card) => `
				<div class="pbi-kpi" style="--pbi-accent:${card.color}">
					<div class="pbi-kpi-label">${frappe.utils.escape_html(card.label)}</div>
					<div class="pbi-kpi-value">${card.value}</div>
					<div class="pbi-kpi-note">${frappe.utils.escape_html(card.note)}</div>
				</div>`
			)
			.join("");

		this.root.find(".pbi-kpis").html(html);
	}

	renderChart(selector, chartData, type, colors) {
		const el = this.root.find(selector).get(0);
		el.innerHTML = "";
		const labels = (chartData && chartData.labels) || [];
		const values = (chartData && chartData.values) || [];

		if (!labels.length) {
			el.innerHTML = '<div class="pbi-empty">No data</div>';
			return;
		}

		new frappe.Chart(el, {
			data: { labels, datasets: [{ values }] },
			type,
			height: 260,
			colors: colors,
			truncateLegends: true,
			axisOptions: { xAxisMode: "tick", xIsSeries: 1, shortenYAxisNumbers: 1 },
			barOptions: { spaceRatio: 0.4 },
		});
	}

	renderTable(rows) {
		const wrap = this.root.find(".pbi-table-wrap");
		if (!rows.length) {
			wrap.html('<div class="pbi-empty pbi-empty-table">No upcoming or expired compliances</div>');
			return;
		}

		const body = rows
			.map((row) => {
				const badge = row.status === "Expired" ? "pbi-badge-red" : "pbi-badge-amber";
				const link = `/app/compliance/${encodeURIComponent(row.name)}`;
				return `
					<tr>
						<td><a href="${link}">${frappe.utils.escape_html(row.compliance_name)}</a></td>
						<td>${frappe.utils.escape_html(row.category || "-")}</td>
						<td>${frappe.utils.escape_html(row.company || "-")}</td>
						<td>${frappe.utils.escape_html(row.risk_tier || "-")}</td>
						<td>${frappe.utils.escape_html(row.end_date || "-")}</td>
						<td><span class="pbi-badge ${badge}">${row.status}</span></td>
					</tr>`;
			})
			.join("");

		wrap.html(`
			<table class="table table-sm pbi-table">
				<thead>
					<tr>
						<th>Compliance</th>
						<th>Category</th>
						<th>Company</th>
						<th>Risk</th>
						<th>End Date</th>
						<th>Status</th>
					</tr>
				</thead>
				<tbody>${body}</tbody>
			</table>
		`);
	}
}
