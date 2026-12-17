# Copyright (c) 2026, Talib Sheikh and Contributors
# See license.txt

from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase
from sahayog_group.sahayog_group.doctype.compliance import compliance as compliance_module


# On IntegrationTestCase, the doctype test records and all
# link-field test record dependencies are recursively loaded
# Use these module variables to add/remove to/from that list
EXTRA_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]
IGNORE_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]


class IntegrationTestCompliance(IntegrationTestCase):
	"""Integration tests for Compliance type flags and defaults."""

	def _new_doc(self, **kwargs):
		return frappe.get_doc({"doctype": "Compliance", **kwargs})

	def test_only_one_type_allowed(self):
		doc = self._new_doc(compliance_name="Test", is_rent=1, is_doctor=1)
		self.assertRaises(frappe.ValidationError, doc.validate_type_flags)

	def test_doctor_defaults(self):
		doc = self._new_doc(compliance_name="Test", is_doctor=1)
		doc.apply_type_defaults()
		self.assertEqual(frappe.db.get_value("Compliance Category", doc.category, "category"), "Doctor License")
		self.assertEqual(doc.obligation_type, "Agreement")

	def test_vehicle_defaults(self):
		doc = self._new_doc(compliance_name="Test", is_vehicle=1)
		doc.apply_type_defaults()
		self.assertEqual(frappe.db.get_value("Compliance Category", doc.category, "category"), "Vehicle")
		self.assertEqual(doc.obligation_type, "Licence")

	def test_rent_defaults(self):
		doc = self._new_doc(compliance_name="Test", is_rent=1)
		doc.apply_type_defaults()
		self.assertEqual(frappe.db.get_value("Compliance Category", doc.category, "category"), "Rent & Lease")
		self.assertEqual(doc.obligation_type, "Agreement")

	def test_insurance_defaults(self):
		doc = self._new_doc(compliance_name="Test", is_insurance=1)
		doc.apply_type_defaults()
		self.assertEqual(frappe.db.get_value("Compliance Category", doc.category, "category"), "Insurance")
		self.assertEqual(doc.obligation_type, "Agreement")

	def test_doctor_requires_name(self):
		doc = self._new_doc(compliance_name="Test", is_doctor=1)
		self.assertRaises(frappe.ValidationError, doc.validate_type_details)

	def test_doctor_agreement_status_optional(self):
		doc = self._new_doc(compliance_name="Test", is_doctor=1, doctor_name="Dr. Test")
		doc.validate_type_details()

	def test_evidence_rule_required(self):
		doc = self._new_doc(compliance_name="Test", is_doctor=1, doctor_name="Dr. Test")
		self.assertRaises(frappe.ValidationError, doc.validate_evidence_rules)

	def test_evidence_rule_passes_with_row(self):
		doc = self._new_doc(
			compliance_name="Test",
			is_doctor=1,
			doctor_name="Dr. Test",
			evidence_rules=[{"evidence_type": "Payment Receipt / Challan"}],
		)
		doc.validate_evidence_rules()

	def test_evidence_rule_not_required_for_rent(self):
		doc = self._new_doc(compliance_name="Test", is_rent=1)
		doc.validate_evidence_rules()

	def test_alert_schedule_required(self):
		doc = self._new_doc(compliance_name="Test", is_doctor=1, doctor_name="Dr. Test")
		self.assertRaises(frappe.ValidationError, doc.validate_alert_days)

	def test_alert_schedule_passes_with_row(self):
		doc = self._new_doc(
			compliance_name="Test",
			is_doctor=1,
			doctor_name="Dr. Test",
			alert_days=[{"offset_type": "Before Due Date", "days": 7, "notify_responsible": 1}],
		)
		doc.validate_alert_days()

	def test_alert_schedule_row_requires_recipient(self):
		doc = self._new_doc(
			compliance_name="Test",
			is_doctor=1,
			doctor_name="Dr. Test",
			alert_days=[{"offset_type": "Before Due Date", "days": 7}],
		)
		self.assertRaises(frappe.ValidationError, doc.validate_alert_days)

	def test_alert_schedule_not_required_for_rent(self):
		doc = self._new_doc(compliance_name="Test", is_rent=1)
		doc.validate_alert_days()

	def test_vehicle_requires_registration(self):
		doc = self._new_doc(compliance_name="Test", is_vehicle=1)
		self.assertRaises(frappe.ValidationError, doc.validate_type_details)

	def _doc_with_assignment(self, user):
		return self._new_doc(
			compliance_name="Test",
			company="Company A",
			assignments=[{"role": "Compliance User", "user": user}],
		)

	def test_assignment_same_company_user_passes(self):
		doc = self._doc_with_assignment("emp-a@example.com")
		with mock.patch.object(
			compliance_module, "get_user_employee_companies", return_value=["Company A"]
		):
			doc.validate_assignments()

	def test_assignment_other_company_user_rejected(self):
		doc = self._doc_with_assignment("emp-b@example.com")
		with mock.patch.object(
			compliance_module, "get_user_employee_companies", return_value=["Company B"]
		):
			self.assertRaises(frappe.ValidationError, doc.validate_assignments)

	def test_assignment_user_without_employee_rejected(self):
		doc = self._doc_with_assignment("admin@example.com")
		with mock.patch.object(
			compliance_module, "get_user_employee_companies", return_value=[]
		):
			self.assertRaises(frappe.ValidationError, doc.validate_assignments)

	def test_driver_requires_name_and_license(self):
		doc = self._new_doc(compliance_name="Test", is_vehicle=1, vehicle_tracker_type="Driver")
		self.assertRaises(frappe.ValidationError, doc.validate_type_details)
		doc.driver_name = "Mr. Santosh Dahare"
		self.assertRaises(frappe.ValidationError, doc.validate_type_details)
		doc.driver_license_no = "MH 35 20070002846"
		doc.validate_type_details()
