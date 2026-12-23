import frappe
from frappe.utils import add_days, getdate, nowdate


@frappe.whitelist()
def get_dashboard_data():
	"""Return KPI and chart data for the compliance dashboard."""
	today = getdate(nowdate())
	soon = getdate(add_days(today, 30))

	rows = frappe.get_list(
		"Compliance",
		fields=[
			"name",
			"compliance_name",
			"category",
			"obligation_type",
			"company",
			"department",
			"recurrence",
			"risk_tier",
			"is_active",
			"not_applicable",
			"is_critical",
			"end_date",
			"working_status",
		],
		limit_page_length=5000,
	)

	total = len(rows)
	active = 0
	inactive = 0
	not_applicable = 0
	expired = 0
	expiring_soon = 0
	critical = 0

	by_category = {}
	by_risk = {}
	by_recurrence = {}
	by_obligation = {}
	upcoming = []

	for row in rows:
		if row.not_applicable:
			not_applicable += 1
		elif row.is_active:
			active += 1
		else:
			inactive += 1

		if row.is_critical:
			critical += 1

		end_date = getdate(row.end_date) if row.end_date else None
		if end_date and not row.not_applicable:
			if end_date < today:
				expired += 1
			elif end_date <= soon:
				expiring_soon += 1
			if end_date <= soon:
				upcoming.append(
					{
						"name": row.name,
						"compliance_name": row.compliance_name or row.name,
						"category": row.category or "",
						"company": row.company or "",
						"end_date": str(end_date),
						"risk_tier": row.risk_tier or "",
						"status": "Expired" if end_date < today else "Expiring Soon",
					}
				)

		_count(by_category, row.category or "Uncategorized")
		_count(by_risk, row.risk_tier or "Not Set")
		_count(by_recurrence, row.recurrence or "Not Set")
		_count(by_obligation, row.obligation_type or "Not Set")

	upcoming.sort(key=lambda item: item["end_date"])

	for row in rows:
		row["end_date"] = str(row.end_date) if row.end_date else ""

	return {
		"kpis": {
			"total": total,
			"active": active,
			"inactive": inactive,
			"not_applicable": not_applicable,
			"expired": expired,
			"expiring_soon": expiring_soon,
			"critical": critical,
		},
		"by_category": _to_chart_data(by_category),
		"by_risk": _to_chart_data(by_risk, order=["Critical", "High", "Medium", "Low", "Not Set"]),
		"by_recurrence": _to_chart_data(by_recurrence),
		"by_obligation": _to_chart_data(by_obligation),
		"upcoming": upcoming[:15],
		"raw": rows,
	}


def _count(bucket, key):
	bucket[key] = bucket.get(key, 0) + 1


def _to_chart_data(bucket, order=None):
	if order:
		labels = [key for key in order if key in bucket]
		labels += [key for key in sorted(bucket) if key not in labels]
	else:
		labels = sorted(bucket, key=lambda key: (-bucket[key], key))
	return {"labels": labels, "values": [bucket[label] for label in labels]}
