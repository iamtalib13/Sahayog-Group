"""Scope rules (BRD section 5): role + scope. Group roles see everything; the others see only their own records."""

import frappe

GROUP_ROLES = {
    "System Manager", "Compliance Master", "Compliance Chairman", "Compliance Executive",
    "Compliance Viewer", "Compliance Coordinator", "Compliance Operations Head", "Compliance Auditor",
}
# role -> fields on Compliance / Compliance Request that tie a person to a record
OWN_FIELDS = {
    "Compliance User": ("responsible_person", "backup_owner"),
    "Compliance Checker": ("reviewer",),
    "Department Head": ("department_head",),
    "Compliance Facility Head": ("unit_head",),
}
# Rent roles are company-scoped, not person-scoped: their users see every
# Compliance of the Multistate company and nothing else (group roles win).
RENT_ROLES = {"Rent Master", "Rent Checker"}
MULTISTATE_COMPANY = "Sahayog Multistate Credit Co-op Society Pvt Ltd."
HOSPITAL_COMPANY = "Sahayog Super Multispecialty Hospital"
# Seeded standard categories are owned by Administrator (no Employee
# company), so their company cannot be derived from the creator. This map
# is only the fallback for those seeded rows: Rent & Lease is Multistate,
# every other standard category is Hospital. User-created categories are
# scoped by their creator's Employee company instead (see
# category_conditions), so future categories follow whoever creates them.
SEEDED_CATEGORY_COMPANY = {
    "Rent & Lease": MULTISTATE_COMPANY,
    "Doctor License": HOSPITAL_COMPANY,
    "Vehicle": HOSPITAL_COMPANY,
    "Insurance": HOSPITAL_COMPANY,
    "GST": HOSPITAL_COMPANY,
    "Licence": HOSPITAL_COMPANY,
    "Fire Safety": HOSPITAL_COMPANY,
    "Biomedical Waste": HOSPITAL_COMPANY,
    "Pharmacy": HOSPITAL_COMPANY,
    "HR & Labour": HOSPITAL_COMPANY,
    "IT & Digital": HOSPITAL_COMPANY,
}


def _is_group(user):
    return user == "Administrator" or bool(GROUP_ROLES & set(frappe.get_roles(user)))


def _employee_companies(user):
    """Companies from the user's Employee record(s); [] when they have none."""
    if not user or user == "Guest" or not frappe.db.exists("DocType", "Employee"):
        return []
    return [c for c in frappe.get_all("Employee", filters={"user_id": user}, pluck="company") if c]


def _allowed_companies(user):
    """None = unrestricted; otherwise the companies whose records the user may see.

    Group roles are unrestricted. Rent-role users are pinned to the
    Multistate company. Everyone else is pinned to their Employee
    company/companies; users with no Employee record stay unrestricted
    (their existing person scope in _conditions still applies).
    """
    user = user or frappe.session.user
    if _is_group(user):
        return None
    if set(frappe.get_roles(user)) & RENT_ROLES:
        return [MULTISTATE_COMPANY]
    return _employee_companies(user) or None


def _is_company_master(user):
    user = user or frappe.session.user
    return _is_group(user) or bool(set(frappe.get_roles(user)) & RENT_ROLES)


def _linked_log_companies(user):
    """Companies whose linked records the user may see; None = no restriction.

    Unlike _allowed_companies, a group role WITH an Employee record is
    restricted to its own company here (Compliance Master sees only their
    company's logs); group roles without one stay unrestricted. Used for
    doctypes with no `company` field of their own, whose company is derived
    via a link (Compliance Request, department head, category type).
    """
    user = user or frappe.session.user
    if user == "Administrator":
        return None
    roles = set(frappe.get_roles(user))
    if roles & GROUP_ROLES:
        return _employee_companies(user) or None
    if roles & RENT_ROLES:
        return [MULTISTATE_COMPANY]
    return _employee_companies(user) or None


def _alert_company_condition(allowed):
    return "`tabAlert Log`.compliance_request in (select name from `tabCompliance Request` where company in ({0}))".format(
        ", ".join(frappe.db.escape(c) for c in allowed)
    )


def company_conditions(user=None, doctype=None):
    """List scope for every Sahayog doctype carrying a `company` field.

    Registered alongside each doctype's own scope hook in hooks.py; Frappe
    ANDs the returned conditions, so person scope and company scope both
    apply. Doctypes without a `company` field are untouched.
    """
    if not doctype:
        return ""
    meta = frappe.get_meta(doctype)
    if meta.istable or meta.issingle or not meta.has_field("company"):
        return ""
    allowed = _allowed_companies(user)
    if allowed is None:
        return ""
    table = "`tab{0}`".format(doctype)
    if len(allowed) == 1:
        return "{0}.company = {1}".format(table, frappe.db.escape(allowed[0]))
    return "{0}.company in ({1})".format(table, ", ".join(frappe.db.escape(c) for c in allowed))


def company_has_permission(doc, ptype=None, user=None, debug=False):
    """Document-level twin of company_conditions: deny other-company records."""
    user = user or frappe.session.user
    if _is_group(user) or ptype == "create" or doc.is_new():
        return True
    allowed = _allowed_companies(user)
    if allowed is None:
        return True
    return doc.get("company") in allowed


def category_conditions(user=None):
    allowed = _linked_log_companies(user)
    if allowed is None:
        return ""
    companies = ", ".join(frappe.db.escape(c) for c in allowed)
    # A category belongs to its creator's company: visible only when the
    # creator (owner) is an employee of an allowed company. So a Hospital
    # Compliance Master creating a category never leaks it to Multistate
    # rent users, and a Rent Master creating one stays inside Multistate.
    creator_cond = (
        "`tabCompliance Category`.owner in (select user_id from `tabEmployee` "
        "where company in ({0}) and user_id is not null)".format(companies)
    )
    # Seeded standard categories (owner Administrator) have no creator
    # company; keep them visible to their mapped company only.
    seeded = [t for t, c in SEEDED_CATEGORY_COMPANY.items() if c in allowed]
    if not seeded:
        return creator_cond
    seeded_cond = "`tabCompliance Category`.owner = 'Administrator' and `tabCompliance Category`.category in ({0})".format(
        ", ".join(frappe.db.escape(t) for t in seeded)
    )
    return "({0} or ({1}))".format(creator_cond, seeded_cond)


def category_has_permission(doc, ptype=None, user=None, debug=False):
    user = user or frappe.session.user
    if ptype == "create" or doc.is_new():
        return True
    allowed = _linked_log_companies(user)
    if allowed is None:
        return True
    if any(c in allowed for c in _employee_companies(doc.get("owner"))):
        return True
    if doc.get("owner") == "Administrator":
        return SEEDED_CATEGORY_COMPANY.get(doc.get("category")) in allowed
    return False


def department_conditions(user=None):
    """Department list scope via the department head's Employee company.

    Departments whose head has no Employee record (or no head) cannot be
    attributed to a company and stay visible to everyone.
    """
    allowed = _linked_log_companies(user)
    if allowed is None:
        return ""
    companies = ", ".join(frappe.db.escape(c) for c in allowed)
    return (
        "(`tabCompliance Department`.department_head is null"
        " or `tabCompliance Department`.department_head = ''"
        " or `tabCompliance Department`.department_head in (select user_id from `tabEmployee` where company in ({0}))"
        " or `tabCompliance Department`.department_head not in (select user_id from `tabEmployee` where user_id is not null))"
    ).format(companies)


def department_has_permission(doc, ptype=None, user=None, debug=False):
    user = user or frappe.session.user
    if ptype == "create" or doc.is_new():
        return True
    allowed = _linked_log_companies(user)
    if allowed is None:
        return True
    head = doc.get("department_head")
    if not head:
        return True
    head_companies = [
        c for c in frappe.get_all("Employee", filters={"user_id": head}, pluck="company") if c
    ]
    return not head_companies or any(c in allowed for c in head_companies)


def _conditions(doctype, user):
    user = user or frappe.session.user
    if _is_group(user):
        return ""
    roles = set(frappe.get_roles(user))
    esc = frappe.db.escape(user)
    table = "`tab{0}`".format(doctype)
    parts = []
    if doctype == "Compliance":
        if roles & RENT_ROLES:
            return "{0}.company = {1}".format(table, frappe.db.escape(MULTISTATE_COMPANY))
        # Compliance masters carry no responsible/reviewer columns; scope them
        # through the Assignments child table instead.
        scoped_roles = roles & set(OWN_FIELDS)
        if scoped_roles:
            role_list = ", ".join(frappe.db.escape(r) for r in scoped_roles)
            parts.append(
                "{0}.name in (select parent from `tabCompliance Assignment Item` "
                "where user = {1} and role in ({2}))".format(table, esc, role_list)
            )
    else:
        for role, fields in OWN_FIELDS.items():
            if role in roles:
                parts += ["{0}.{1} = {2}".format(table, f, esc) for f in fields]
    if "Compliance Project Head" in roles:
        parts.append("{0}.project in (select name from `tabCompliance Project` where project_head = {1})".format(table, esc))
    return "(" + " or ".join(parts) + ")" if parts else "1 = 0"


def request_conditions(user=None):
    return _conditions("Compliance Request", user)


def compliance_conditions(user=None):
    return _conditions("Compliance", user)


def project_conditions(user=None):
    user = user or frappe.session.user
    if _is_group(user):
        return ""
    if "Compliance Project Head" in set(frappe.get_roles(user)):
        return "`tabCompliance Project`.project_head = {0}".format(frappe.db.escape(user))
    return "1 = 0"


def alert_log_conditions(user=None):
    user = user or frappe.session.user
    roles = set(frappe.get_roles(user))
    if roles & {"Rent Master", "Rent Checker"} and not (roles & (GROUP_ROLES - {"Rent Master", "Rent Checker"})):
        return "1 = 0"
    allowed = _linked_log_companies(user)
    company_cond = _alert_company_condition(allowed) if allowed is not None else ""
    if allowed is not None and _is_company_master(user):
        return company_cond
    if _is_group(user):
        return ""
    esc = frappe.db.escape(user)
    own = "`tabAlert Log`.recipient = {0}".format(esc)
    req = _conditions("Compliance Request", user)
    if req and req != "1 = 0":
        own = "({0} or `tabAlert Log`.compliance_request in (select name from `tabCompliance Request` where {1}))".format(own, req)
    return "({0} and {1})".format(own, company_cond) if company_cond else own


def alert_log_has_permission(doc, ptype=None, user=None, debug=False):
    """Document-level twin of alert_log_conditions."""
    user = user or frappe.session.user
    roles = set(frappe.get_roles(user))
    if roles & {"Rent Master", "Rent Checker"} and not (roles & (GROUP_ROLES - {"Rent Master", "Rent Checker"})):
        return False
    if ptype == "create" or doc.is_new():
        return True
    allowed = _linked_log_companies(user)
    req_company = (
        frappe.db.get_value("Compliance Request", doc.compliance_request, "company")
        if doc.get("compliance_request")
        else None
    )
    if allowed is not None and _is_company_master(user):
        return req_company in allowed
    if _is_group(user):
        return True
    if allowed is not None and req_company not in allowed:
        return False
    if doc.get("recipient") == user:
        return True
    if doc.get("compliance_request"):
        return bool(frappe.has_permission("Compliance Request", "read", doc.compliance_request, user=user))
    return False


def has_permission(doc, ptype=None, user=None, debug=False):
    """Document level check: opening a record that is outside the user's scope is denied."""
    user = user or frappe.session.user
    if _is_group(user) or ptype == "create" or doc.is_new():
        return True
    roles = set(frappe.get_roles(user))
    if doc.doctype == "Compliance":
        if roles & RENT_ROLES:
            return doc.get("company") == MULTISTATE_COMPANY
        scoped_roles = roles & set(OWN_FIELDS)
        if scoped_roles and any(
            row.user == user and row.role in scoped_roles for row in (doc.get("assignments") or [])
        ):
            return True
        if "Compliance Project Head" in roles and doc.get("project"):
            if frappe.db.get_value("Compliance Project", doc.get("project"), "project_head") == user:
                return True
        return False
    for role, fields in OWN_FIELDS.items():
        if role in roles and any(doc.get(f) == user for f in fields):
            return True
    if "Compliance Project Head" in roles and doc.get("project"):
        if frappe.db.get_value("Compliance Project", doc.get("project"), "project_head") == user:
            return True
    return False


def project_has_permission(doc, ptype=None, user=None, debug=False):
    user = user or frappe.session.user
    if _is_group(user) or ptype == "create" or doc.is_new():
        return True
    return "Compliance Project Head" in set(frappe.get_roles(user)) and doc.get("project_head") == user




# ---- BRD additions: audit log, evidence versions follow the scope of their Compliance Request ----
def _linked_conditions(doctype, user):
    user = user or frappe.session.user
    allowed = _linked_log_companies(user)
    company_cond = (
        "`tab{0}`.compliance_request in (select name from `tabCompliance Request` where company in ({1}))".format(
            doctype, ", ".join(frappe.db.escape(c) for c in allowed)
        )
        if allowed is not None
        else ""
    )
    if allowed is not None and _is_company_master(user):
        return company_cond
    if _is_group(user):
        return ""
    req = _conditions("Compliance Request", user)
    if req == "1 = 0":
        return "1 = 0"
    linked = "`tab{0}`.compliance_request in (select name from `tabCompliance Request` where {1})".format(doctype, req)
    return "({0} and {1})".format(linked, company_cond) if company_cond else linked


def audit_log_conditions(user=None):
    return _linked_conditions("Compliance Audit Log", user)


def version_conditions(user=None):
    return _linked_conditions("Evidence File Version", user)


def linked_has_permission(doc, ptype=None, user=None, debug=False):
    user = user or frappe.session.user
    if ptype == "create" or doc.is_new():
        return True
    allowed = _linked_log_companies(user)
    req_company = (
        frappe.db.get_value("Compliance Request", doc.compliance_request, "company")
        if doc.get("compliance_request")
        else None
    )
    if allowed is not None and _is_company_master(user):
        return req_company in allowed
    if allowed is not None and req_company not in allowed:
        return False
    if _is_group(user):
        return True
    if doc.get("compliance_request"):
        return bool(frappe.has_permission("Compliance Request", "read", doc.compliance_request, user=user))
    return False

