# Copyright (c) 2026, Talib Sheikh and Contributors
# See license.txt

import frappe
from frappe.tests import IntegrationTestCase


# On IntegrationTestCase, the doctype test records and all
# link-field test record dependencies are recursively loaded
# Use these module variables to add/remove to/from that list
EXTRA_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]
IGNORE_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]



class IntegrationTestComplianceRequest(IntegrationTestCase):
	"""
	Integration tests for ComplianceRequest.
	Use this class for testing interactions between multiple components.
	"""

	def test_evidence_added_to_compliance_syncs_to_existing_request(self):
		# Evidence types added to a Compliance AFTER its request already
		# exists must auto-populate the request's Evidence table.
		evidence_types = frappe.get_all("Evidence Type", pluck="name")
		source = frappe.db.get_value(
			"Compliance",
			{"is_rent": 0, "assignments": ["is", "set"]},
			"name",
		)
		if len(evidence_types) < 2 or not source:
			self.skipTest("Needs two Evidence Types and a non-rent Compliance with assignments")

		doc = frappe.get_doc("Compliance", source)
		doc.name = None
		doc.compliance_name = "Evidence Sync Test"
		doc.set("evidence_rules", [])
		doc.append(
			"evidence_rules",
			{"evidence_type": evidence_types[0], "is_mandatory": 1, "is_payment_proof": 0},
		)
		# Alert Schedule is mandatory (non-Rent); source doc may not have one.
		if not doc.get("alert_days"):
			doc.append(
				"alert_days",
				{"offset_type": "Before Due Date", "days": 7, "notify_responsible": 1},
			)
		doc.insert(ignore_permissions=True)

		requests = frappe.get_all(
			"Compliance Request", filters={"compliance": doc.name}, pluck="name"
		)
		self.assertTrue(requests, "Compliance insert should auto-create a request")
		req = frappe.get_doc("Compliance Request", requests[0])
		self.assertEqual([r.evidence_type for r in req.evidence_items], [evidence_types[0]])

		doc.append(
			"evidence_rules",
			{"evidence_type": evidence_types[1], "is_mandatory": 0, "is_payment_proof": 0},
		)
		doc.save(ignore_permissions=True)

		req.reload()
		self.assertEqual(
			[r.evidence_type for r in req.evidence_items],
			[evidence_types[0], evidence_types[1]],
		)
