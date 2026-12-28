# Copyright (c) 2026, Talib Sheikh and Contributors
# See license.txt

from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase
from sahayog_group.sahayog_group import permissions as permissions_module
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

	def test_gst_defaults(self):
		doc = self._new_doc(compliance_name="Test", is_gst=1)
		doc.apply_type_defaults()
		self.assertEqual(frappe.db.get_value("Compliance Category", doc.category, "category"), "GST")
		self.assertEqual(doc.obligation_type, "Licence")

	def test_gst_and_vehicle_together_rejected(self):
		doc = self._new_doc(compliance_name="Test", is_gst=1, is_vehicle=1)
		self.assertRaises(frappe.ValidationError, doc.validate_type_flags)

	def test_gst_requires_gstin(self):
		doc = self._new_doc(compliance_name="Test", is_gst=1)
		self.assertRaises(frappe.ValidationError, doc.validate_type_details)

	def test_gst_invalid_gstin_rejected(self):
		doc = self._new_doc(compliance_name="Test", is_gst=1, gstin="27AAACS1234A1Z")
		self.assertRaises(frappe.ValidationError, doc.validate_type_details)

	def test_gst_valid_gstin_passes_and_is_uppercased(self):
		doc = self._new_doc(
			compliance_name="Test",
			is_gst=1,
			gstin=" 27aapfu0939f1zv ",
			start_date="2025-04-01",
		)
		doc.validate_type_details()
		self.assertEqual(doc.gstin, "27AAPFU0939F1ZV")

	def test_gst_checksum_typo_rejected(self):
		# Format, state code and PAN are fine; only the checksum digit is wrong.
		doc = self._new_doc(
			compliance_name="Test",
			is_gst=1,
			gstin="27AAPFU0939F1ZX",
			start_date="2025-04-01",
		)
		self.assertRaises(frappe.ValidationError, doc.validate_type_details)

	def test_gst_invalid_state_code_rejected(self):
		# Checksum is correct for this number, but state code 39 does not exist.
		doc = self._new_doc(
			compliance_name="Test",
			is_gst=1,
			gstin="39AAPFU0939F1ZQ",
			start_date="2025-04-01",
		)
		self.assertRaises(frappe.ValidationError, doc.validate_type_details)

	def test_gst_invalid_pan_entity_type_rejected(self):
		# PAN's 4th character 'D' is not a valid entity type (checksum is correct).
		doc = self._new_doc(
			compliance_name="Test",
			is_gst=1,
			gstin="27AAPDU0939F1ZZ",
			start_date="2025-04-01",
		)
		self.assertRaises(frappe.ValidationError, doc.validate_type_details)

	def test_gst_duplicate_gstin_rejected(self):
		doc = self._new_doc(
			compliance_name="Test",
			is_gst=1,
			company="Company A",
			gstin="27AAPFU0939F1ZV",
			start_date="2025-04-01",
		)
		with mock.patch.object(frappe.db, "exists", return_value="COMP-0001"):
			self.assertRaises(frappe.ValidationError, doc.validate_type_details)

	def test_gst_cancelled_requires_end_date(self):
		doc = self._new_doc(
			compliance_name="Test",
			is_gst=1,
			gstin="27AAPFU0939F1ZV",
			gst_status="Cancelled",
			start_date="2025-04-01",
		)
		self.assertRaises(frappe.ValidationError, doc.validate_type_details)
		doc.end_date = "2026-03-31"
		doc.validate_type_details()

	def test_gst_end_before_start_rejected(self):
		doc = self._new_doc(
			compliance_name="Test",
			is_gst=1,
			gstin="27AAPFU0939F1ZV",
			start_date="2025-04-01",
			end_date="2025-03-31",
		)
		self.assertRaises(frappe.ValidationError, doc.validate_type_details)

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

	def test_rent_role_conditions_restrict_to_multistate(self):
		with mock.patch.object(permissions_module.frappe, "get_roles", return_value=["Rent Master"]):
			cond = permissions_module.compliance_conditions("rent@example.com")
		self.assertIn(permissions_module.MULTISTATE_COMPANY, cond)

	def test_rent_role_with_group_role_unrestricted(self):
		with mock.patch.object(
			permissions_module.frappe, "get_roles", return_value=["Rent Master", "Compliance Master"]
		):
			self.assertEqual(permissions_module.compliance_conditions("rent@example.com"), "")

	def test_rent_checker_doc_permission_company_scope(self):
		doc = self._new_doc(compliance_name="Test", company=permissions_module.MULTISTATE_COMPANY)
		doc.name = "COMP-TEST-1"
		with mock.patch.object(permissions_module.frappe, "get_roles", return_value=["Rent Checker"]):
			self.assertTrue(permissions_module.has_permission(doc, "read", user="rent@example.com"))
			doc.company = "Sahayog Super Multispecialty Hospital"
			self.assertFalse(permissions_module.has_permission(doc, "read", user="rent@example.com"))

	def test_employee_company_conditions_restrict_all_company_doctypes(self):
		with (
			mock.patch.object(permissions_module.frappe, "get_roles", return_value=["Compliance User"]),
			mock.patch.object(permissions_module, "_employee_companies", return_value=["Company A"]),
		):
			for doctype in ("Compliance", "Compliance Request", "Compliance Project"):
				cond = permissions_module.company_conditions("a@example.com", doctype=doctype)
				self.assertIn("Company A", cond)
				self.assertIn("`tab{0}`".format(doctype), cond)

	def test_employee_company_has_permission_denies_other_company(self):
		doc = self._new_doc(compliance_name="Test", company="Company A")
		doc.name = "COMP-TEST-1"
		with (
			mock.patch.object(permissions_module.frappe, "get_roles", return_value=["Compliance User"]),
			mock.patch.object(permissions_module, "_employee_companies", return_value=["Company A"]),
		):
			self.assertTrue(permissions_module.company_has_permission(doc, "read", user="a@example.com"))
			doc.company = "Company B"
			self.assertFalse(permissions_module.company_has_permission(doc, "read", user="a@example.com"))

	def test_no_employee_record_keeps_existing_behaviour(self):
		doc = self._new_doc(compliance_name="Test", company="Company B")
		doc.name = "COMP-TEST-1"
		with (
			mock.patch.object(permissions_module.frappe, "get_roles", return_value=["Compliance User"]),
			mock.patch.object(permissions_module, "_employee_companies", return_value=[]),
		):
			self.assertEqual(
				permissions_module.company_conditions("x@example.com", doctype="Compliance"), ""
			)
			self.assertTrue(permissions_module.company_has_permission(doc, "read", user="x@example.com"))

	def test_group_role_unrestricted_despite_employee_company(self):
		doc = self._new_doc(compliance_name="Test", company="Company B")
		doc.name = "COMP-TEST-1"
		with (
			mock.patch.object(
				permissions_module.frappe, "get_roles", return_value=["Compliance Master"]
			),
			mock.patch.object(permissions_module, "_employee_companies", return_value=["Company A"]),
		):
			self.assertEqual(
				permissions_module.company_conditions("a@example.com", doctype="Compliance"), ""
			)
			self.assertTrue(permissions_module.company_has_permission(doc, "read", user="a@example.com"))

	def test_rent_role_company_guard_without_employee_record(self):
		with (
			mock.patch.object(permissions_module.frappe, "get_roles", return_value=["Rent Checker"]),
			mock.patch.object(permissions_module, "_employee_companies", return_value=[]),
		):
			cond = permissions_module.company_conditions("rent@example.com", doctype="Compliance")
		self.assertIn(permissions_module.MULTISTATE_COMPANY, cond)

	def test_alert_log_compliance_master_sees_only_own_company_logs(self):
		with (
			mock.patch.object(
				permissions_module.frappe, "get_roles", return_value=["Compliance Master"]
			),
			mock.patch.object(permissions_module, "_employee_companies", return_value=["Company A"]),
		):
			cond = permissions_module.alert_log_conditions("master@example.com")
		self.assertIn("Company A", cond)
		self.assertNotIn("recipient", cond)

	def test_alert_log_rent_master_sees_multistate_logs(self):
		with (
			mock.patch.object(permissions_module.frappe, "get_roles", return_value=["Rent Master"]),
			mock.patch.object(permissions_module, "_employee_companies", return_value=[]),
		):
			cond = permissions_module.alert_log_conditions("rent@example.com")
		self.assertIn(permissions_module.MULTISTATE_COMPANY, cond)

	def test_alert_log_group_without_employee_unrestricted(self):
		with (
			mock.patch.object(
				permissions_module.frappe, "get_roles", return_value=["Compliance Master"]
			),
			mock.patch.object(permissions_module, "_employee_companies", return_value=[]),
		):
			self.assertEqual(permissions_module.alert_log_conditions("master@example.com"), "")

	def test_alert_log_employee_user_scope_and_company(self):
		with (
			mock.patch.object(permissions_module.frappe, "get_roles", return_value=["Compliance User"]),
			mock.patch.object(permissions_module, "_employee_companies", return_value=["Company A"]),
		):
			cond = permissions_module.alert_log_conditions("a@example.com")
		self.assertIn("recipient", cond)
		self.assertIn("Company A", cond)

	def test_alert_log_has_permission_company_scope(self):
		doc = frappe.get_doc(
			{
				"doctype": "Alert Log",
				"name": "AL-TEST-1",
				"recipient": "other@example.com",
				"compliance_request": "CR-TEST-1",
			}
		)
		with (
			mock.patch.object(
				permissions_module.frappe, "get_roles", return_value=["Compliance Master"]
			),
			mock.patch.object(permissions_module, "_employee_companies", return_value=["Company A"]),
			mock.patch.object(
				permissions_module.frappe.db, "get_value", return_value="Company A"
			),
		):
			self.assertTrue(
				permissions_module.alert_log_has_permission(doc, "read", user="master@example.com")
			)
		with (
			mock.patch.object(
				permissions_module.frappe, "get_roles", return_value=["Compliance Master"]
			),
			mock.patch.object(permissions_module, "_employee_companies", return_value=["Company A"]),
			mock.patch.object(
				permissions_module.frappe.db, "get_value", return_value="Company B"
			),
		):
			self.assertFalse(
				permissions_module.alert_log_has_permission(doc, "read", user="master@example.com")
			)

	def test_category_conditions_exclude_other_company_types(self):
		with (
			mock.patch.object(permissions_module.frappe, "get_roles", return_value=["Compliance User"]),
			mock.patch.object(
				permissions_module, "_employee_companies", return_value=[permissions_module.MULTISTATE_COMPANY]
			),
		):
			cond = permissions_module.category_conditions("m@example.com")
		self.assertIn(permissions_module.MULTISTATE_COMPANY, cond)
		self.assertIn("'Rent & Lease'", cond)
		self.assertNotIn(permissions_module.HOSPITAL_COMPANY, cond)
		self.assertNotIn("'Doctor License'", cond)
		self.assertNotIn("'Fire Safety'", cond)

	def test_category_conditions_hospital_excludes_rent(self):
		with (
			mock.patch.object(
				permissions_module.frappe, "get_roles", return_value=["Compliance Master"]
			),
			mock.patch.object(
				permissions_module, "_employee_companies", return_value=[permissions_module.HOSPITAL_COMPANY]
			),
		):
			cond = permissions_module.category_conditions("h@example.com")
		self.assertIn(permissions_module.HOSPITAL_COMPANY, cond)
		self.assertIn("'Doctor License'", cond)
		self.assertIn("'Fire Safety'", cond)
		self.assertNotIn(permissions_module.MULTISTATE_COMPANY, cond)
		self.assertNotIn("'Rent & Lease'", cond)

	def test_category_has_permission_uses_creator_company(self):
		doc = self._new_doc(compliance_name="Test", category="New Rent Thing")
		doc.name = "CC-TEST-1"
		doc.owner = "rent-creator@example.com"
		with mock.patch.object(permissions_module.frappe, "get_roles", return_value=["Rent Checker"]):
			with mock.patch.object(
				permissions_module, "_employee_companies",
				return_value=[permissions_module.MULTISTATE_COMPANY],
			):
				self.assertTrue(permissions_module.category_has_permission(doc, "read", user="rent@example.com"))
			with mock.patch.object(
				permissions_module, "_employee_companies",
				return_value=[permissions_module.HOSPITAL_COMPANY],
			):
				self.assertFalse(permissions_module.category_has_permission(doc, "read", user="rent@example.com"))

	def test_category_conditions_no_employee_unrestricted(self):
		with (
			mock.patch.object(permissions_module.frappe, "get_roles", return_value=["Compliance User"]),
			mock.patch.object(permissions_module, "_employee_companies", return_value=[]),
		):
			self.assertEqual(permissions_module.category_conditions("x@example.com"), "")

	def test_department_conditions_via_head_company(self):
		with (
			mock.patch.object(permissions_module.frappe, "get_roles", return_value=["Compliance User"]),
			mock.patch.object(
				permissions_module, "_employee_companies", return_value=[permissions_module.HOSPITAL_COMPANY]
			),
		):
			cond = permissions_module.department_conditions("h@example.com")
		self.assertIn("tabEmployee", cond)
		self.assertIn(permissions_module.HOSPITAL_COMPANY, cond)

	def test_department_has_permission_head_company_scope(self):
		doc = frappe.get_doc(
			{"doctype": "Compliance Department", "name": "DEPT-TEST-1", "department_head": "head@example.com"}
		)
		with (
			mock.patch.object(permissions_module.frappe, "get_roles", return_value=["Compliance User"]),
			mock.patch.object(
				permissions_module, "_employee_companies", return_value=[permissions_module.HOSPITAL_COMPANY]
			),
			mock.patch.object(
				permissions_module.frappe, "get_all", return_value=[permissions_module.MULTISTATE_COMPANY]
			),
		):
			self.assertFalse(
				permissions_module.department_has_permission(doc, "read", user="h@example.com")
			)
		with (
			mock.patch.object(permissions_module.frappe, "get_roles", return_value=["Compliance User"]),
			mock.patch.object(
				permissions_module, "_employee_companies", return_value=[permissions_module.HOSPITAL_COMPANY]
			),
			mock.patch.object(permissions_module.frappe, "get_all", return_value=[]),
		):
			# Head has no Employee record, so the department cannot be attributed: visible.
			self.assertTrue(
				permissions_module.department_has_permission(doc, "read", user="h@example.com")
			)

	def test_audit_log_conditions_company_scope_for_master(self):
		with (
			mock.patch.object(
				permissions_module.frappe, "get_roles", return_value=["Compliance Master"]
			),
			mock.patch.object(
				permissions_module, "_employee_companies", return_value=[permissions_module.HOSPITAL_COMPANY]
			),
		):
			cond = permissions_module.audit_log_conditions("h@example.com")
		self.assertIn("`tabCompliance Audit Log`", cond)
		self.assertIn(permissions_module.HOSPITAL_COMPANY, cond)
