import re

import frappe
from frappe import _
from frappe.utils import flt, getdate

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
SAHAYOG = "Sahayog Savings Account"
NEFT = "External Bank - NEFT"


def _pct(value):
    return ("%.2f" % value).rstrip("0").rstrip(".")


def sync_landlord_suppliers(doc):
    """Auto create or link ERPNext Supplier, Address, Contact & Bank Account for Landlords."""
    if not doc.get("is_rent"):
        return

    for row in doc.get("landlords") or []:
        name = (row.landlord_name or "").strip()
        pan = (row.landlord_pan or "").strip().upper()
        if not name:
            continue

        supplier_name = None
        # Try matching existing supplier by pan in tax_id or by exact supplier_name
        if pan:
            supplier_name = frappe.db.get_value("Supplier", {"tax_id": pan}, "name")

        if not supplier_name:
            supplier_name = frappe.db.get_value("Supplier", {"supplier_name": name}, "name")

        # Create new Supplier if not found
        gender = row.get("gender") or None
        title = (row.get("title") or "").lower().strip()
        if not gender:
            if title == "mr":
                gender = "Male"
            elif title in ("ms", "mrs"):
                gender = "Female"

        if not supplier_name:
            supplier_type = "Company" if (pan and len(pan) >= 4 and pan[3] in ("C", "F")) else "Individual"
            group = "Landlord" if frappe.db.exists("Supplier Group", "Landlord") else "Services"

            supp = frappe.get_doc({
                "doctype": "Supplier",
                "supplier_name": name,
                "supplier_group": group,
                "supplier_type": supplier_type,
                "tax_id": pan or None,
                "gender": gender,
            })
            _append_default_payable_account(supp)
            supp.flags.ignore_permissions = True
            supp.insert()
            supplier_name = supp.name
        elif gender:
            frappe.db.set_value("Supplier", supplier_name, "gender", gender)

        row.supplier = supplier_name

        # Sync Contact (Mobile & Email)
        mobile = (row.get("contact_mobile") or "").strip()
        email = (row.get("contact_email") or "").strip()
        if mobile or email:
            contact_name = frappe.db.get_value("Dynamic Link", {
                "link_doctype": "Supplier",
                "link_name": supplier_name,
                "parenttype": "Contact"
            }, "parent")

            if not contact_name:
                contact = frappe.get_doc({
                    "doctype": "Contact",
                    "first_name": name,
                    "is_primary_contact": 1,
                    "links": [{
                        "link_doctype": "Supplier",
                        "link_name": supplier_name
                    }]
                })
                if mobile:
                    contact.append("phone_nos", {"phone": mobile, "is_primary_mobile_no": 1})
                if email:
                    contact.append("email_ids", {"email_id": email, "is_primary": 1})
                contact.flags.ignore_permissions = True
                contact.insert()
                frappe.db.set_value("Supplier", supplier_name, {
                    "supplier_primary_contact": contact.name,
                    "mobile_no": mobile or None,
                    "email_id": email or None
                })
            else:
                frappe.db.set_value("Supplier", supplier_name, {
                    "mobile_no": mobile or None,
                    "email_id": email or None
                })

        # Sync Landlord Address
        landlord_addr = (row.get("landlord_address") or "").strip()
        city = (row.get("city") or doc.get("city") or "").strip()
        state = (row.get("state") or doc.get("state") or "").strip()
        pincode = (row.get("pincode") or "").strip()

        if landlord_addr or city:
            addr_name = frappe.db.get_value("Dynamic Link", {
                "link_doctype": "Supplier",
                "link_name": supplier_name,
                "parenttype": "Address"
            }, "parent")

            if not addr_name:
                addr = frappe.get_doc({
                    "doctype": "Address",
                    "address_title": f"{name} - Address",
                    "address_type": "Billing",
                    "address_line1": landlord_addr[:140] if landlord_addr else (city or "Landlord Address"),
                    "city": city or "Not Specified",
                    "state": state or None,
                    "pincode": pincode or None,
                    "country": "India",
                    "is_primary_address": 1,
                    "links": [{
                        "link_doctype": "Supplier",
                        "link_name": supplier_name
                    }]
                })
                addr.flags.ignore_permissions = True
                addr.insert()
                full_display = f"{landlord_addr}, {city}" if (landlord_addr and city) else (landlord_addr or city)
                frappe.db.set_value("Supplier", supplier_name, {
                    "supplier_primary_address": addr.name,
                    "primary_address": full_display
                })
            else:
                addr = frappe.get_doc("Address", addr_name)
                if landlord_addr:
                    addr.address_line1 = landlord_addr[:140]
                if city:
                    addr.city = city
                if state:
                    addr.state = state
                if pincode:
                    addr.pincode = pincode
                addr.flags.ignore_permissions = True
                addr.save()
                full_display = f"{landlord_addr}, {city}" if (landlord_addr and city) else (landlord_addr or city)
                frappe.db.set_value("Supplier", supplier_name, {
                    "supplier_primary_address": addr_name,
                    "primary_address": full_display
                })

        # Sync Bank Account (Sahayog savings or external bank)
        mode = row.payment_mode
        bank_acc = row.get("sahayog_account_no") if mode == SAHAYOG else row.get("bank_account_no")
        bank_name = "Sahayog Society" if mode == SAHAYOG else ((row.get("bank_name") or "").strip() or "Commercial Bank")
        _sync_supplier_bank_account(
            supplier_name=supplier_name,
            display_name=name,
            mode=mode,
            bank_name=bank_name,
            bank_acc=bank_acc,
            ifsc_code=row.get("ifsc_code") or None,
        )


def _append_default_payable_account(supp):
    """Attach Landlord Payable (from Supplier Group or Landlord Payable account) or Company default payable to Supplier.accounts."""
    if supp.get("accounts"):
        return
    company = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value("Global Defaults", "default_company")
    if not company:
        company = frappe.db.get_value("Company", {}, "name")
    if not company:
        return
    payable_acc = None
    if supp.get("supplier_group"):
        payable_acc = frappe.db.get_value(
            "Party Account",
            {"parenttype": "Supplier Group", "parent": supp.supplier_group, "company": company},
            "account",
        )
    if not payable_acc:
        payable_acc = frappe.db.get_value("Account", {"account_name": "Landlord Payable", "company": company}, "name")
    if not payable_acc:
        payable_acc = frappe.db.get_value("Company", company, "default_payable_account")
    if payable_acc:
        supp.append("accounts", {"company": company, "account": payable_acc})


def _sync_supplier_bank_account(supplier_name, display_name, mode, bank_name, bank_acc, ifsc_code=None):
    """Sync Supplier payment mode fields and create/update linked Bank Account."""
    if mode in (SAHAYOG, NEFT):
        frappe.db.set_value("Supplier", supplier_name, {
            "landlord_payment_mode": mode,
            "sahayog_account_no": (bank_acc or "") if mode == SAHAYOG else "",
            "bank_name": bank_name if mode == NEFT else "",
            "bank_account_no": (bank_acc or "") if mode == NEFT else "",
            "ifsc_code": (ifsc_code or "") if mode == NEFT else "",
        })

    if not bank_acc:
        return

    if not frappe.db.exists("Bank", bank_name):
        frappe.get_doc({"doctype": "Bank", "bank_name": bank_name}).insert(ignore_permissions=True)

    b_exists = frappe.db.exists("Bank Account", {
        "party_type": "Supplier",
        "party": supplier_name,
        "bank_account_no": bank_acc,
    })
    if b_exists:
        ba_data = frappe.db.get_value("Bank Account", b_exists, ["bank", "account_name"], as_dict=True)
        updates = {"bank": bank_name, "branch_code": ifsc_code or None}
        frappe.db.set_value("Bank Account", b_exists, updates)
        target_name = b_exists
        if ba_data and ba_data.bank != bank_name:
            clean_acc = (ba_data.account_name or display_name).split(" - ")[0].strip()
            new_name = f"{clean_acc} - {bank_name}"
            if new_name != b_exists and not frappe.db.exists("Bank Account", new_name):
                frappe.db.set_value("Bank Account", b_exists, "account_name", clean_acc)
                frappe.rename_doc("Bank Account", b_exists, new_name, force=True, show_alert=False)
                target_name = new_name
        frappe.db.set_value("Supplier", supplier_name, "default_bank_account", target_name)
        return

    b_doc = frappe.get_doc({
        "doctype": "Bank Account",
        "account_name": display_name,
        "bank": bank_name,
        "bank_account_no": bank_acc,
        "branch_code": ifsc_code or None,
        "party_type": "Supplier",
        "party": supplier_name,
        "is_default": 1,
    })
    b_doc.flags.ignore_permissions = True
    b_doc.insert(ignore_if_duplicate=True)
    frappe.db.set_value("Bank Account", b_doc.name, {
        "bank_account_no": bank_acc,
        "branch_code": ifsc_code or None,
    })
    frappe.db.set_value("Supplier", supplier_name, "default_bank_account", b_doc.name)


def validate_landlords(doc):
    """Rent details: at least one landlord, shares add up to at most 100%, PAN format and payment-mode details."""
    rows = doc.get("landlords") or []
    errors = []

    if doc.get("is_rent"):
        no_of_owners = int(doc.get("no_of_owners") or 0)
        if no_of_owners > 0 and len(rows) != no_of_owners:
            errors.append(_("Total landlords ({0}) must match the specified No. of Owners ({1}).").format(len(rows), no_of_owners))
        if not rows:
            frappe.throw(_("Add at least one Landlord in the Property Details tab."), title=_("Landlords"))

    remaining = 100.0
    monthly_rent = flt(doc.get("monthly_rent"))
    seen_pans = {}
    has_supplier_pan_col = frappe.db.has_column("Supplier", "pan")
    for row in rows:
        n = row.idx
        who = _("Landlord {0}").format(n)

        # ---- share ratio
        share = round(flt(row.share_ratio), 2)
        if share <= 0:
            errors.append(_("{0}: Share Ratio must be greater than 0.").format(who))
        elif share > round(remaining, 2):
            errors.append(
                _("{0}: Share Ratio {1}% is more than the remaining {2}%.").format(who, _pct(share), _pct(remaining))
            )
        else:
            remaining = round(remaining - share, 2)

        # ---- TDS mandatory by default if landlord annual rent > 50,000 (Sec 194-I)
        if doc.get("is_rent") and monthly_rent > 0 and share > 0:
            annual_rent = monthly_rent * (share / 100.0) * 12.0
            if annual_rent > 50000:
                if not row.get("tds_applicable"):
                    row.tds_applicable = 1
                if not flt(row.get("tds_rate")):
                    row.tds_rate = 10.0

        # ---- PAN
        pan = (row.landlord_pan or "").strip().upper()
        row.landlord_pan = pan
        if pan and not PAN_RE.match(pan):
            errors.append(
                _("{0}: Landlord PAN is not valid. It must be 10 characters: 5 letters, 4 digits, 1 letter (for example ABCDE1234F).").format(who)
            )
        elif pan:
            if pan in seen_pans:
                errors.append(
                    _("{0}: Duplicate Landlord PAN {1} (already used by {2}). PAN must be unique.").format(
                        who, pan, seen_pans[pan]
                    )
                )
            else:
                seen_pans[pan] = who

            current_supplier = (row.get("landlord_name") or row.get("supplier") or "").strip()
            if has_supplier_pan_col:
                existing_supp = frappe.db.sql(
                    """
                    SELECT name FROM `tabSupplier`
                    WHERE name != %s
                      AND (UPPER(IFNULL(pan, '')) = %s OR UPPER(IFNULL(tax_id, '')) = %s)
                    LIMIT 1
                    """,
                    (current_supplier, pan, pan),
                )
            else:
                existing_supp = frappe.db.sql(
                    """
                    SELECT name FROM `tabSupplier`
                    WHERE name != %s
                      AND UPPER(IFNULL(tax_id, '')) = %s
                    LIMIT 1
                    """,
                    (current_supplier, pan),
                )
            if existing_supp:
                errors.append(
                    _("{0}: Landlord PAN {1} is already registered to another Supplier ({2}). PAN must be unique.").format(
                        who, pan, existing_supp[0][0]
                    )
                )

        # ---- payment mode details
        mode = row.payment_mode
        if mode == SAHAYOG:
            acc = (row.sahayog_account_no or "").strip()
            row.sahayog_account_no = acc
            if not acc:
                errors.append(_("{0}: Sahayog Savings A/c No is mandatory.").format(who))
            elif not (acc.isascii() and acc.isdigit()):
                errors.append(_("{0}: Sahayog Savings A/c No must contain digits only.").format(who))
            elif len(acc) != 15:
                errors.append(
                    _("{0}: Sahayog Savings A/c No must be exactly 15 digits (you entered {1}).").format(who, len(acc))
                )
        elif mode == NEFT:
            bank = (row.bank_name or "").strip()
            acc = (row.bank_account_no or "").strip()
            ifsc = (row.ifsc_code or "").strip().upper()
            if not ifsc and (row.supplier or row.landlord_name):
                bank_account = frappe.db.get_value("Supplier", row.supplier or row.landlord_name, "default_bank_account")
                if bank_account:
                    ifsc = (frappe.db.get_value("Bank Account", bank_account, "branch_code") or "").strip().upper()
            row.bank_name, row.bank_account_no, row.ifsc_code = bank, acc, ifsc
            if not bank:
                errors.append(_("{0}: Bank Name is mandatory.").format(who))
            if not acc:
                errors.append(_("{0}: Bank Account No is mandatory.").format(who))
            if not ifsc:
                errors.append(_("{0}: IFSC Code is mandatory.").format(who))
            elif not IFSC_RE.match(ifsc):
                errors.append(
                    _("{0}: IFSC Code must be 11 characters: 4 letters, then 0, then 6 letters or digits (for example SBIN0001234).").format(who)
                )

    if doc.get("is_rent") and rows:
        total_share = round(sum(flt(r.share_ratio) for r in rows), 2)
        if total_share != 100.0:
            errors.append(_("Total Share Ratio of all landlords must be exactly 100%. Currently it is {0}%.").format(total_share))

    if errors:
        frappe.throw("<ul>" + "".join("<li>%s</li>" % e for e in errors) + "</ul>", title=_("Landlord Details"))

    # Ensure supplier field is set to landlord_name link
    for row in rows:
        if row.get("landlord_name") and frappe.db.exists("Supplier", row.landlord_name):
            row.supplier = row.landlord_name


@frappe.whitelist()
def create_landlord_supplier(values):
    """Creates a standard ERPNext Supplier with linked Address, Contact and Bank Account."""
    if isinstance(values, str):
        values = frappe.parse_json(values)

    name = (values.get("supplier_name") or "").strip()
    if not name:
        frappe.throw(_("Supplier Name is mandatory."))

    pan = (values.get("pan") or "").strip().upper()
    gender = values.get("gender") or None
    title = (values.get("landlord_title") or "").strip()
    salutation = None
    if title:
        title_lower = title.lower()
        if title_lower in ("mr", "mr."):
            salutation = "Mr"
            if not gender:
                gender = "Male"
        elif title_lower in ("ms", "ms."):
            salutation = "Ms"
            if not gender:
                gender = "Female"
        elif title_lower in ("mrs", "mrs."):
            salutation = "Mrs"
            if not gender:
                gender = "Female"
        else:
            salutation = title

    supplier_type = "Company" if (pan and len(pan) >= 4 and pan[3] in ("C", "F")) else "Individual"
    group = "Landlord" if frappe.db.exists("Supplier Group", "Landlord") else "Services"
    gst_category = "Registered Regular" if values.get("gst_applicable") else "Unregistered"
    gstin = (values.get("landlord_gstin") or "").strip().upper() if values.get("gst_applicable") else None

    supplier_name = name
    suffix = 1
    while frappe.db.exists("Supplier", supplier_name) or frappe.db.get_value("Supplier", {"supplier_name": supplier_name}, "name"):
        supplier_name = f"{name}-{suffix}"
        suffix += 1

    tds_applicable = 1 if values.get("tds_applicable") else 0
    tds_rate = flt(values.get("tds_rate")) if tds_applicable else 0.0

    gst_applicable = 1 if values.get("gst_applicable") else 0
    supp = frappe.get_doc({
        "doctype": "Supplier",
        "supplier_name": supplier_name,
        "supplier_group": group,
        "supplier_type": supplier_type,
        "landlord_title": title or None,
        "tax_id": pan or None,
        "pan": pan or None,
        "gender": gender,
        "gst_category": gst_category,
        "gstin": gstin,
        "gst_applicable": gst_applicable,
        "landlord_gstin": gstin,
        "contact_mobile": (values.get("contact_mobile") or "").strip() or None,
        "contact_email": (values.get("contact_email") or "").strip() or None,
        "landlord_address": (values.get("landlord_address") or "").strip() or None,
        "city": (values.get("city") or "").strip() or None,
        "state": (values.get("state") or "").strip() or None,
        "pincode": (values.get("pincode") or "").strip() or None,
    })
    _append_default_payable_account(supp)
    supp.flags.ignore_permissions = True
    supp.insert()
    supplier_name = supp.name

    # 1. Contact (Title/Salutation, Mobile & Email)
    mobile = (values.get("contact_mobile") or "").strip()
    email = (values.get("contact_email") or "").strip()
    if mobile or email or salutation:
        contact_name = frappe.db.get_value("Dynamic Link", {
            "link_doctype": "Supplier",
            "link_name": supplier_name,
            "parenttype": "Contact"
        }, "parent")

        if not contact_name:
            contact = frappe.get_doc({
                "doctype": "Contact",
                "first_name": name,
                "salutation": salutation or None,
                "gender": gender or None,
                "is_primary_contact": 1,
                "links": [{
                    "link_doctype": "Supplier",
                    "link_name": supplier_name
                }]
            })
            if mobile:
                contact.append("phone_nos", {"phone": mobile, "is_primary_mobile_no": 1})
            if email:
                contact.append("email_ids", {"email_id": email, "is_primary": 1})
            contact.flags.ignore_permissions = True
            contact.insert()
            contact_name = contact.name
        else:
            contact = frappe.get_doc("Contact", contact_name)
            if salutation and not contact.salutation:
                contact.salutation = salutation
            if gender and not contact.gender:
                contact.gender = gender
            if mobile:
                for phone in contact.phone_nos:
                    phone.is_primary_mobile_no = 0
                existing_phone = next((p for p in contact.phone_nos if p.phone == mobile), None)
                if existing_phone:
                    existing_phone.is_primary_mobile_no = 1
                else:
                    contact.append("phone_nos", {"phone": mobile, "is_primary_mobile_no": 1})
            if email:
                for email_row in contact.email_ids:
                    email_row.is_primary = 0
                existing_email = next((e for e in contact.email_ids if e.email_id == email), None)
                if existing_email:
                    existing_email.is_primary = 1
                else:
                    contact.append("email_ids", {"email_id": email, "is_primary": 1})
            contact.flags.ignore_permissions = True
            contact.save()

        frappe.db.set_value("Supplier", supplier_name, {
            "supplier_primary_contact": contact_name,
            "mobile_no": mobile or None,
            "email_id": email or None
        })

    # 2. Address (Address Line, City, State, Pincode)
    landlord_addr = (values.get("landlord_address") or "").strip()
    city = (values.get("city") or "").strip()
    state = (values.get("state") or "").strip()
    pincode = (values.get("pincode") or "").strip()

    if landlord_addr or city:
        addr_name = frappe.db.get_value("Dynamic Link", {
            "link_doctype": "Supplier",
            "link_name": supplier_name,
            "parenttype": "Address"
        }, "parent")

        display_addr = f"{landlord_addr}, {city}" if (landlord_addr and city) else (landlord_addr or city)
        if not addr_name:
            addr = frappe.get_doc({
                "doctype": "Address",
                "address_title": f"{name} - Address",
                "address_type": "Billing",
                "address_line1": landlord_addr[:140] if landlord_addr else (city or "Landlord Address"),
                "city": city or "Not Specified",
                "state": state or None,
                "pincode": pincode or None,
                "country": "India",
                "is_primary_address": 1,
                "links": [{
                    "link_doctype": "Supplier",
                    "link_name": supplier_name
                }]
            })
            addr.flags.ignore_permissions = True
            addr.insert()
            addr_name = addr.name
        else:
            addr = frappe.get_doc("Address", addr_name)
            if landlord_addr:
                addr.address_line1 = landlord_addr[:140]
            if city:
                addr.city = city
            if state:
                addr.state = state
            if pincode:
                addr.pincode = pincode
            addr.flags.ignore_permissions = True
            addr.save()

        frappe.db.set_value("Supplier", supplier_name, {
            "supplier_primary_address": addr_name,
            "primary_address": display_addr
        })

    # 3. Bank Account
    mode = values.get("landlord_payment_mode")
    bank_acc = values.get("sahayog_account_no") if mode == SAHAYOG else values.get("bank_account_no")
    bank_name = "Sahayog Society" if mode == SAHAYOG else ((values.get("bank_name") or "").strip() or "Commercial Bank")
    _sync_supplier_bank_account(
        supplier_name=supplier_name,
        display_name=supplier_name,
        mode=mode,
        bank_name=bank_name,
        bank_acc=bank_acc,
        ifsc_code=values.get("ifsc_code") or None,
    )

    return {"name": supplier_name}


def get_compliance_landlord_suppliers(compliance_name):
    """Return (is_rent, sorted list of linked landlord Supplier IDs) for a Compliance."""
    if not compliance_name:
        return 0, []

    is_rent = frappe.db.get_value("Compliance", compliance_name, "is_rent") or 0
    rows = frappe.get_all(
        "Compliance Landlord Item",
        filters={
            "parent": compliance_name,
            "parenttype": "Compliance",
            "parentfield": "landlords",
        },
        fields=["supplier", "landlord_name"],
    )
    suppliers = sorted({
        (row.landlord_name or row.supplier)
        for row in rows
        if (row.landlord_name or row.supplier)
    })
    return is_rent, suppliers


@frappe.whitelist()
def get_allowed_landlords_for_compliance(compliance):
    """Whitelisted helper for Payment Entry client script to fetch allowed landlord suppliers."""
    is_rent, suppliers = get_compliance_landlord_suppliers(compliance)
    return {"is_rent": bool(is_rent), "suppliers": suppliers}


@frappe.whitelist()
def get_compliance_landlord_payment_amount(compliance, party, posting_date=None):
    """Return effective rent, landlord share ratio, and calculated payable amount for a Compliance + Landlord."""
    if not compliance or not party:
        return {"has_rent": False, "amount": 0.0}

    comp = frappe.db.get_value(
        "Compliance", compliance, ["is_rent", "monthly_rent", "company"], as_dict=True
    )
    if not comp or not comp.is_rent:
        return {"has_rent": False, "amount": 0.0}

    target_date = getdate(posting_date) if posting_date else getdate()
    effective_rent = flt(comp.monthly_rent)

    increments = frappe.get_all(
        "Compliance Rent Increment Item",
        filters={
            "parent": compliance,
            "parenttype": "Compliance",
            "parentfield": "rent_increments",
        },
        fields=["effective_from", "effective_to", "revised_monthly_rent"],
        order_by="effective_from asc",
    )
    for inc in increments:
        if not inc.effective_from or not inc.effective_to:
            continue
        if getdate(inc.effective_from) <= target_date <= getdate(inc.effective_to):
            effective_rent = flt(inc.revised_monthly_rent)
            break

    landlords = frappe.get_all(
        "Compliance Landlord Item",
        filters={
            "parent": compliance,
            "parenttype": "Compliance",
            "parentfield": "landlords",
        },
        fields=["landlord_name", "supplier", "share_ratio"],
    )
    share_ratio = 0.0
    for row in landlords:
        if row.landlord_name == party or row.supplier == party:
            share_ratio = flt(row.share_ratio)
            break

    amount = round(effective_rent * (share_ratio / 100.0), 2) if share_ratio > 0 else 0.0
    paid_to = frappe.db.get_value(
        "Party Account",
        {"parent": party, "parenttype": "Supplier", "company": comp.company},
        "account",
    )
    return {
        "has_rent": True,
        "effective_rent": effective_rent,
        "share_ratio": share_ratio,
        "amount": amount,
        "paid_to": paid_to,
    }


def validate_payment_entry_compliance_landlord(doc, method=None):
    """Ensure Payment Entry with a Compliance pays only to a landlord linked on that Compliance."""
    compliance_name = doc.get("compliance")
    if not compliance_name:
        return

    is_rent, suppliers = get_compliance_landlord_suppliers(compliance_name)
    if not is_rent and not suppliers:
        return

    if is_rent and not suppliers:
        frappe.throw(
            _("Compliance {0} has no landlords configured in the Landlords table.").format(
                frappe.bold(compliance_name)
            ),
            title=_("Invalid Compliance Landlord"),
        )

    if doc.get("party_type") != "Supplier" or doc.get("party") not in suppliers:
        allowed_list = ", ".join(suppliers)
        frappe.throw(
            _(
                "Party {0} is not a linked landlord for Compliance {1}. "
                "Payment can only be made to: {2}."
            ).format(
                frappe.bold(doc.get("party") or _("(Not Set)")),
                frappe.bold(compliance_name),
                allowed_list,
            ),
            title=_("Invalid Compliance Landlord"),
        )
