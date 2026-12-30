"""BRD section 5: roles. Created on every migrate; roles are given to people from the assignments made in the masters."""

import frappe

ROLES = [
    "Compliance Master",           # Master Administrator
    "Compliance Chairman",           # Chairman / Promoter
    "Compliance Executive",          # CEO
    "Compliance Viewer",                # CCC Committee and Chairman's Office
    "Compliance Coordinator",      # Central Compliance Owner / Coordinator
    "Compliance Operations Head",    # Central Hospital Management / Operations Head
    "Compliance Facility Head",          # Unit Head / Hospital Head
    "Department Head",             # Department Head
    "Compliance User", # Responsible Person / Compliance Owner
    "Compliance Checker",           # Evidence Reviewer / Approver
    "Compliance Auditor",            # Auditor / Read-only Reviewer
    "Compliance Project Head",       # Project Head
    "Rent Master",                   # Rent & Lease maker (Multistate company only, see permissions.py)
    "Rent Checker",                  # Rent & Lease checker (Multistate company only, see permissions.py)
]

# doctype -> [(field, role)]
AUTO_ROLES = {
    "Compliance": [
        ("responsible_person", "Compliance User"),
        ("backup_owner", "Compliance User"),
        ("reviewer", "Compliance Checker"),
        ("department_head", "Department Head"),
        ("unit_head", "Compliance Facility Head"),
        ("central_compliance_owner", "Compliance Coordinator"),
    ],
    "Compliance Department": [("department_head", "Department Head")],
    "Compliance Project": [("project_head", "Compliance Project Head")],
}


def setup_roles():
    has_is_compliance = frappe.db.has_column("Role", "is_compliance")
    for role in ROLES:
        if not frappe.db.exists("Role", role):
            doc = {"doctype": "Role", "role_name": role, "desk_access": 1}
            if has_is_compliance:
                doc["is_compliance"] = 1
            frappe.get_doc(doc).insert(ignore_permissions=True)
        elif has_is_compliance and not frappe.db.get_value("Role", role, "is_compliance"):
            # Converge existing sites: seeded compliance roles are always
            # selectable in Compliance Assignment Item.role (is_compliance=1).
            frappe.db.set_value("Role", role, "is_compliance", 1, update_modified=False)
    for doctype, pairs in AUTO_ROLES.items():
        for name in frappe.get_all(doctype, pluck="name"):
            _grant_from(frappe.get_doc(doctype, name), pairs)
    frappe.db.commit()


def _grant(user, role):
    if not user or user in ("Administrator", "Guest"):
        return
    if not frappe.db.get_value("User", user, "enabled"):
        return
    if frappe.db.exists("Has Role", {"parent": user, "parenttype": "User", "role": role}):
        return
    frappe.get_doc({
        "doctype": "Has Role", "parent": user, "parenttype": "User", "parentfield": "roles", "role": role,
    }).insert(ignore_permissions=True)
    frappe.clear_cache(user=user)


def _grant_from(doc, pairs):
    for field, role in pairs:
        _grant(doc.get(field), role)


def sync_roles_for_doc(doc, method=None):
    """doc_events hook: whoever is named as owner / reviewer / head in a master gets the matching role."""
    try:
        _grant_from(doc, AUTO_ROLES.get(doc.doctype, []))
    except Exception:
        frappe.log_error(title="Compliance role sync failed: {0} {1}".format(doc.doctype, doc.name))


def setup_compliance_user_home():
    """Compliance User lands directly on Compliance Request after login.

    Sets Role.home_page (a desk route) for the Compliance User role.
    The old landing -- the "Compliance" app/desktop icon linking to
    /desk/compliance -- 404s ("Page compliance not found") because the
    Compliance master itself is not readable by Compliance User, so the
    desk router falls back to treating "compliance" as a Page.
    Compliance Request is readable by the role, so its list route works.

    Also repairs that Desktop Icon link (to the Compliance Management
    workspace, same as the add_to_apps_screen route in hooks) and drops
    the cached per-user home_page so the change applies immediately.
    """
    if frappe.db.exists("Role", "Compliance User"):
        if frappe.db.get_value("Role", "Compliance User", "home_page") != "/desk/compliance-request":
            frappe.db.set_value(
                "Role", "Compliance User", "home_page", "/desk/compliance-request", update_modified=False
            )
    if frappe.db.exists("Desktop Icon", "Compliance"):
        if frappe.db.get_value("Desktop Icon", "Compliance", "link") != "/desk/compliance-ms/compliance":
            frappe.db.set_value(
                "Desktop Icon", "Compliance", "link", "/desk/compliance-ms/compliance", update_modified=False
            )
    users = frappe.get_all(
        "Has Role", filters={"role": "Compliance User", "parenttype": "User"}, pluck="parent"
    )
    for user in set(users):
        frappe.cache.hdel("home_page", user)
    frappe.db.commit()


# Sidebar items (link_to) hidden from the Compliance User and Compliance
# Checker in the Compliance workspace sidebar: the audit trail belongs to
# reviewers/auditors/masters, and Employee/Company are not compliance
# working surfaces for them.
COMPLIANCE_USER_HIDDEN_SIDEBAR_ITEMS = [
    ("Audit Log", "Compliance Audit Log"),
    ("Employee", "Employee"),
    ("Company", "Company"),
]


def setup_compliance_user_sidebar():
    """Hide Audit Log, Employee & Company sidebar items for Compliance User
    and Compliance Checker only.

    v16 sidebar items have no per-role visibility; DocType items show when
    the user can read the doctype (Compliance User reads scoped audit rows
    and, via the Employee role, Employee -- both intentionally kept for
    direct access). So visibility is controlled with a per-user Custom
    Sidebar layer: a reference row naming the base sidebar item with
    hidden=1. Other roles (incl. group roles / Administrator) keep the
    items, and direct URL/API access is unchanged.

    Converged on every migrate: creates/updates the layer for every
    enabled Compliance User, and drops a layer that only contains these
    hides once its user is no longer a Compliance User.
    """
    from sahayog_group.sahayog_group.permissions import GROUP_ROLES

    module = frappe.db.get_value("Sidebar", "Compliance MS", "module") or "Sahayog Group"
    if not frappe.db.exists("Module Def", module):
        return
    targets = {link_to: label for label, link_to in COMPLIANCE_USER_HIDDEN_SIDEBAR_ITEMS}

    def hidden_row(label, link_to):
        return {
            "type": "Link",
            "link_type": "DocType",
            "link_to": link_to,
            "label": label,
            "hidden": 1,
            "added": 0,
        }

    def is_our_hide(row):
        return (
            not row.get("added")
            and row.get("link_type") == "DocType"
            and row.get("link_to") in targets
            and row.get("hidden")
        )

    cu_users = set()
    for role in ("Compliance User", "Compliance Checker"):
        for user in frappe.get_all(
            "Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent"
        ):
            if user in ("Administrator", "Guest") or user in cu_users:
                continue
            if not frappe.db.get_value("User", user, "enabled"):
                continue
            if GROUP_ROLES & set(frappe.get_roles(user)):
                continue
            cu_users.add(user)

    def ensure_layer(user):
        name = frappe.db.exists("Custom Sidebar", {"module": module, "user": user})
        if not name:
            frappe.get_doc(
                {
                    "doctype": "Custom Sidebar",
                    "module": module,
                    "user": user,
                    "sidebar_items": [
                        hidden_row(label, link_to) for label, link_to in COMPLIANCE_USER_HIDDEN_SIDEBAR_ITEMS
                    ],
                }
            ).insert(ignore_permissions=True)
            return
        doc = frappe.get_doc("Custom Sidebar", name)
        changed = False
        seen = set()
        for row in doc.get("sidebar_items") or []:
            if row.get("added") or row.get("link_type") != "DocType" or row.get("link_to") not in targets:
                continue
            seen.add(row.link_to)
            if not row.hidden:
                row.hidden = 1
                changed = True
        for link_to, label in targets.items():
            if link_to not in seen:
                doc.append("sidebar_items", hidden_row(label, link_to))
                changed = True
        if changed:
            doc.save(ignore_permissions=True)

    for user in cu_users:
        ensure_layer(user)

    # Cleanup: a layer holding ONLY our hides, for a user who is no longer
    # a (non-group) Compliance User, is ours alone -- drop it.
    for name, user in frappe.get_all(
        "Custom Sidebar", filters={"module": module, "user": ["is", "set"]}, fields=["name", "user"]
    ):
        if user in cu_users:
            continue
        rows = frappe.get_all(
            "Sidebar Item",
            filters={"parent": name, "parenttype": "Custom Sidebar"},
            fields=["link_type", "link_to", "hidden", "added"],
        )
        if rows and all(is_our_hide(r) for r in rows):
            frappe.delete_doc("Custom Sidebar", name, ignore_permissions=True, force=True)

    frappe.db.commit()


def check_users():
    """Read-only: print the Compliance roles (and System Manager) of every active user."""
    for user in frappe.get_all("User", filters={"enabled": 1, "user_type": "System User"}, pluck="name"):
        roles = [x for x in frappe.get_roles(user) if x.startswith("Compliance") or x == "System Manager"]
        print(user, "->", roles)


def remove_system_manager(users):
    """Take System Manager away from the given users only (so they see only what their Compliance roles allow)."""
    for user in users:
        if user in ("Administrator", "Guest"):
            print("skipped", user)
            continue
        for row in frappe.get_all("Has Role", filters={"parent": user, "parenttype": "User", "role": "System Manager"}, pluck="name"):
            frappe.delete_doc("Has Role", row, ignore_permissions=True, force=True)
        frappe.clear_cache(user=user)
        print("System Manager removed from", user)
    frappe.db.commit()

RENT_USER_HIDDEN_SIDEBAR_ITEMS = [
	("Department", "Compliance Department"),
	("Alert Log", "Alert Log"),
]


def setup_rent_user_sidebar():
	"""Hide Department sidebar item for Rent Master and Rent Checker."""
	module = frappe.db.get_value("Sidebar", "Compliance MS", "module") or "Sahayog Group"
	if not frappe.db.exists("Module Def", module):
		return
	targets = {link_to: label for label, link_to in RENT_USER_HIDDEN_SIDEBAR_ITEMS}

	def hidden_row(label, link_to):
		return {"type": "Link", "link_type": "DocType", "link_to": link_to, "label": label, "hidden": 1, "added": 0}

	def is_our_hide(row):
		return not row.get("added") and row.get("link_type") == "DocType" and row.get("link_to") in targets and row.get("hidden")

	users = set()
	for role in ("Rent Master", "Rent Checker"):
		for user in frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent"):
			if user in ("Administrator", "Guest") or not frappe.db.get_value("User", user, "enabled"):
				continue
			users.add(user)

	def ensure_layer(user):
		name = frappe.db.exists("Custom Sidebar", {"module": module, "user": user})
		if not name:
			frappe.get_doc({
				"doctype": "Custom Sidebar", "module": module, "user": user,
				"sidebar_items": [hidden_row(label, link_to) for label, link_to in RENT_USER_HIDDEN_SIDEBAR_ITEMS],
			}).insert(ignore_permissions=True)
			return
		doc = frappe.get_doc("Custom Sidebar", name)
		seen = set()
		changed = False
		for row in doc.get("sidebar_items") or []:
			if row.get("added") or row.get("link_type") != "DocType" or row.get("link_to") not in targets:
				continue
			seen.add(row.link_to)
			if not row.hidden:
				row.hidden = 1
				changed = True
		for link_to, label in targets.items():
			if link_to not in seen:
				doc.append("sidebar_items", hidden_row(label, link_to))
				changed = True
		if changed:
			doc.save(ignore_permissions=True)

	for user in users:
		ensure_layer(user)

	for layer in frappe.get_all("Custom Sidebar", filters={"module": module}, fields=["name", "user"]):
		if layer.user in users or not layer.user:
			continue
		doc = frappe.get_doc("Custom Sidebar", layer.name)
		kept = [r for r in (doc.get("sidebar_items") or []) if not is_our_hide(r)]
		if len(kept) == len(doc.get("sidebar_items") or []):
			continue
		if kept:
			doc.set("sidebar_items", kept)
			doc.save(ignore_permissions=True)
		else:
			frappe.delete_doc("Custom Sidebar", layer.name, ignore_permissions=True, force=True)
