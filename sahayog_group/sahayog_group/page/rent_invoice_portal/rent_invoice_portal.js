frappe.pages["rent-invoice-portal"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Admin Rent Invoice Portal"),
		single_column: true,
	});

	const months = [
		"",
		"January",
		"February",
		"March",
		"April",
		"May",
		"June",
		"July",
		"August",
		"September",
		"October",
		"November",
		"December",
	];

	const status_field = page.add_field({
		label: __("Invoice Status"),
		fieldtype: "Select",
		fieldname: "status_filter",
		options: ["All", "Invoice Pending", "Invoice Uploaded", "Invoice Verified", "Invoice Rejected"],
		default: "All",
		change: () => load_queue(),
	});

	const month_field = page.add_field({
		label: __("Rent Month"),
		fieldtype: "Select",
		fieldname: "month",
		options: months,
		change: () => load_queue(),
	});

	const year_field = page.add_field({
		label: __("Rent Year"),
		fieldtype: "Int",
		fieldname: "year",
		description: __("Leave blank to show all years."),
		change: () => load_queue(),
	});

	page.set_primary_action(__("Refresh"), () => load_queue(), "refresh");

	const $container = $('<div class="rent-invoice-portal-body p-3"></div>').appendTo(page.body);
	let current_rows = [];


	const status_badge = (st) => {
		const colors = {
			"Invoice Pending": "orange",
			"Invoice Uploaded": "blue",
			"Invoice Verified": "green",
			"Invoice Rejected": "red",
			"Invoice Not Required": "gray",
		};
		const c = colors[st] || "gray";
		return `<span class="indicator-pill ${c}">${frappe.utils.escape_html(st || "Invoice Pending")}</span>`;
	};

	function load_queue() {
		$container.html(`<div class="text-muted p-4">${__("Loading invoice queue...")}</div>`);
		frappe.call({
			method: "sahayog_group.sahayog_group.rent_payment.get_admin_invoice_queue",
			args: {
				status_filter: status_field.get_value() || "All",
				month: month_field.get_value() || "",
				year: year_field.get_value() || "",
			},
			callback: (r) => {
				current_rows = r.message || [];
				render_table(current_rows);
			},
		});
	}

	function render_table(rows) {
		if (!rows.length) {
			$container.html(`<div class="text-muted p-4">${__("No matching rent invoices found.")}</div>`);
			return;
		}

		const body_html = rows
			.map((row, idx) => {
				const file_link = row.invoice_file
					? `<a href="${frappe.utils.escape_html(row.invoice_file)}" target="_blank">${__("View File")}</a>`
					: `<span class="text-muted">-</span>`;
				const remarks = row.return_remarks
					? `<div class="text-danger small">${frappe.utils.escape_html(row.return_remarks)}</div>`
					: `<span class="text-muted">-</span>`;

				const actions = `<a class="btn btn-xs btn-default" href="/app/payment-entry/${encodeURIComponent(row.payment_entry)}">${__("Open Payment Entry")}</a>`;

				return `
					<tr>
						<td><a href="/app/payment-entry/${encodeURIComponent(row.payment_entry)}">${frappe.utils.escape_html(row.payment_entry)}</a></td>
						<td>${frappe.utils.escape_html(row.branch_name || "-")}</td>
						<td>${frappe.utils.escape_html(row.rent_month)} ${row.rent_year}</td>
						<td>${frappe.utils.escape_html(row.landlord_name)}<div class="small text-muted">${frappe.utils.escape_html(row.payment_mode || "")}${row.gst_applicable ? " (GST)" : ""}</div></td>
						<td class="text-right">${format_currency(row.net_payable)}</td>
						<td>${frappe.utils.escape_html(row.invoice_number || "-")}<div>${file_link}</div></td>
						<td>${status_badge(row.invoice_status)}</td>
						<td>${remarks}</td>
						<td style="white-space:nowrap;">${actions || "-"}</td>
					</tr>
				`;
			})
			.join("");

		$container.html(`
			<div class="table-responsive">
				<table class="table table-bordered table-hover bg-white">
					<thead>
						<tr>
							<th>${__("Payment Entry")}</th>
							<th>${__("Branch")}</th>
							<th>${__("Period")}</th>
							<th>${__("Landlord")}</th>
							<th class="text-right">${__("Net Payable")}</th>
							<th>${__("Invoice")}</th>
							<th>${__("Status")}</th>
							<th>${__("Return Remarks")}</th>
							<th>${__("Actions")}</th>
						</tr>
					</thead>
					<tbody>${body_html}</tbody>
				</table>
			</div>
		`);
	}

	load_queue();
};
