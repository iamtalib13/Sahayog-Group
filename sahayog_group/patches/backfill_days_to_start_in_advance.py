import frappe


def execute():
	"""days_to_start_in_advance is now mandatory on Compliance.

	Backfill blanks/0 with the field default (30) so existing records
	do not fail mandatory validation on their next save.
	"""
	if not frappe.db.has_column("Compliance", "days_to_start_in_advance"):
		return
	frappe.db.sql(
		"""
		UPDATE `tabCompliance`
		SET days_to_start_in_advance = 30
		WHERE days_to_start_in_advance IS NULL OR days_to_start_in_advance = 0
		"""
	)
