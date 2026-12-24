import frappe

from sahayog_group.sahayog_group.dashboard import get_dashboard


@frappe.whitelist()
def get_dashboard_data(view=None):
	"""Return the role-wise dashboard payload (see dashboard.py)."""
	return get_dashboard(view)
