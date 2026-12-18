import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime, today

from sahayog_group.sahayog_group.audit import log_event

CLOSED_STATUS = "Closed / Completed"
EXCEPTION_APPROVED = "Exception Approved"
GO_LIVE_ROLES = {"Compliance Master", "System Manager"}
MIN_OVERRIDE_REASON_LEN = 20


def _is_cleared_for_go_live(status, request_doc):
    """Return True if status is Closed / Completed or a non-expired Exception Approved."""
    if status == CLOSED_STATUS:
        return True
    if status == EXCEPTION_APPROVED and request_doc:
        target = request_doc.get("revised_target_date")
        return not target or getdate(target) >= getdate(today())
    return False


def _get_project_readiness_rows(project_name):
    """Return readiness rows for active, applicable pre-opening compliances linked to a project."""
    if not project_name:
        return []

    compliances = frappe.get_all(
        "Compliance",
        filters={
            "project": project_name,
            "is_active": 1,
            "not_applicable": 0,
            "activates_on_go_live": 0,
        },
        fields=["name", "compliance_name", "department", "predecessor", "is_critical_path"],
        order_by="is_critical_path desc, compliance_name asc",
    )
    if not compliances:
        return []

    comp_names = [c.name for c in compliances]
    requests = frappe.get_all(
        "Compliance Request",
        filters={"compliance": ["in", comp_names]},
        fields=["name", "compliance", "status", "due_date", "responsible_person", "revised_target_date"],
        order_by="creation desc",
    )

    req_map = {}
    for r in requests:
        if r.compliance not in req_map:
            req_map[r.compliance] = r

    comp_title_map = {c.name: c.compliance_name for c in compliances}
    rows = []
    for c in compliances:
        r = req_map.get(c.name)
        status = r.status if r else "Not Scheduled"
        pred_name = comp_title_map.get(c.predecessor, c.predecessor) if c.predecessor else None
        pred_req = req_map.get(c.predecessor) if c.predecessor else None
        pred_status = (pred_req.status if pred_req else "Pending") if c.predecessor else None
        pred_blocked = bool(c.predecessor and not _is_cleared_for_go_live(pred_status, pred_req))
        cleared = _is_cleared_for_go_live(status, r) and not pred_blocked

        rows.append({
            "compliance": c,
            "request": r,
            "status": status,
            "pred_name": pred_name,
            "pred_status": pred_status,
            "pred_blocked": pred_blocked,
            "cleared": cleared,
        })
    return rows


class ComplianceProject(Document):
    def validate(self):
        self.project = (self.project or "").strip()
        exists = frappe.db.exists("Compliance Project", {
            "project": self.project,
            "company": self.company,
            "name": ["!=", self.name],
        })
        if exists:
            frappe.throw(
                _("Project {0} already exists for Company {1}.").format(self.project, self.company)
            )

        self._went_live_from = None
        self._overridden_items = []
        old_status = None if self.is_new() else frappe.db.get_value("Compliance Project", self.name, "go_live_status")
        if self.go_live_status == "Live" and old_status != "Live":
            self._validate_go_live_gate()
            if not self.go_live_date:
                self.go_live_date = today()
            self._went_live_from = old_status or "New"

    def _validate_go_live_gate(self):
        """Enforce role check, hard-block critical/predecessor items, and require reason for non-critical overrides."""
        user_roles = set(frappe.get_roles(frappe.session.user))
        if frappe.session.user != "Administrator" and not (user_roles & GO_LIVE_ROLES):
            frappe.throw(_("Only Compliance Master or System Manager can mark a project as Live."))

        if self.is_new():
            return

        hard_blockers = []
        soft_blockers = []
        for row in _get_project_readiness_rows(self.name):
            if row["cleared"]:
                continue
            reasons = []
            if not _is_cleared_for_go_live(row["status"], row["request"]):
                label = "Exception Expired" if row["status"] == EXCEPTION_APPROVED else row["status"]
                reasons.append(label)
            if row["pred_blocked"]:
                reasons.append("Predecessor Pending")
            entry = f"{row['compliance'].compliance_name} ({', '.join(reasons)})"
            if row["compliance"].is_critical_path or row["pred_blocked"]:
                hard_blockers.append(f"[Critical/Predecessor] {entry}")
            else:
                soft_blockers.append(entry)

        if hard_blockers:
            frappe.throw(
                _("Cannot go Live — {0} critical/predecessor compliance(s) pending: {1}").format(
                    len(hard_blockers), "; ".join(hard_blockers)
                )
            )

        if soft_blockers:
            reason = (self.go_live_override_reason or "").strip()
            if len(reason) < MIN_OVERRIDE_REASON_LEN:
                frappe.throw(
                    _("{0} non-critical compliance(s) pending: {1}. Provide a Go Live Override Reason (min {2} chars) to proceed.").format(
                        len(soft_blockers), "; ".join(soft_blockers), MIN_OVERRIDE_REASON_LEN
                    )
                )
            self._overridden_items = soft_blockers

    def on_update(self):
        if getattr(self, "_went_live_from", None):
            activated = self._activate_ongoing_compliances()
            details = f"Go Live Date: {self.go_live_date}"
            if activated:
                details += f" | Activated ongoing compliances: {activated}"
            if self._overridden_items:
                details += f" | Overridden: {'; '.join(self._overridden_items)}"
            log_event(
                "Project Went Live",
                "Compliance Project",
                self.name,
                old=self._went_live_from,
                new="Live",
                reason=self.go_live_override_reason,
                details=details,
            )
            self._went_live_from = None
            self._overridden_items = []

    def _activate_ongoing_compliances(self):
        """Activate post-opening ongoing compliances linked to this project."""
        ongoing = frappe.get_all(
            "Compliance",
            filters={"project": self.name, "activates_on_go_live": 1, "is_active": 0},
            pluck="name",
        )
        for comp_name in ongoing:
            frappe.db.set_value("Compliance", comp_name, "is_active", 1)
        return len(ongoing)


@frappe.whitelist()
def request_go_live(project_name):
    """Allow Project Head (or Compliance Master/System Manager) to request Go-Live approval."""
    doc = frappe.get_doc("Compliance Project", project_name)
    if doc.go_live_status == "Live":
        frappe.throw(_("Project is already Live."))

    user_roles = set(frappe.get_roles(frappe.session.user))
    is_master = frappe.session.user == "Administrator" or bool(user_roles & GO_LIVE_ROLES)
    if doc.project_head != frappe.session.user and not is_master:
        frappe.throw(_("Only the assigned Project Head or Compliance Master can request Go-Live."))

    frappe.db.set_value("Compliance Project", doc.name, {
        "go_live_requested_by": frappe.session.user,
        "go_live_requested_on": now_datetime(),
    })
    log_event(
        "Status Changed",
        "Compliance Project",
        doc.name,
        old=doc.go_live_status,
        new=doc.go_live_status,
        details=f"Go-Live readiness requested by {frappe.session.user}",
    )

    masters = frappe.get_all(
        "Has Role",
        filters={"role": "Compliance Master", "parenttype": "User"},
        pluck="parent",
    )
    for master in set(masters):
        if master == frappe.session.user or not frappe.db.get_value("User", master, "enabled"):
            continue
        frappe.get_doc({
            "doctype": "Notification Log",
            "subject": _("Go-Live Requested: {0}").format(doc.project),
            "for_user": master,
            "type": "Alert",
            "document_type": "Compliance Project",
            "document_name": doc.name,
        }).insert(ignore_permissions=True)

    return {"requested_by": frappe.session.user}


@frappe.whitelist()
def get_project_readiness_html(project_name):
    """Render milestone dependency & critical path readiness table for project."""
    if not project_name:
        return ""

    data_rows = _get_project_readiness_rows(project_name)
    if not data_rows:
        return "<div class='text-muted' style='padding:15px;'>" + _("No compliances linked to this project yet.") + "</div>"

    color_map = {
        CLOSED_STATUS: "green",
        "In Progress": "blue",
        "Application Submitted": "blue",
        "Awaiting Authority / Third Party": "amber",
        "Blocked / At Risk": "red",
        "Overdue": "red",
        "Completion Submitted": "purple",
        "Exception Approved": "cyan",
    }

    rows = []
    for item in data_rows:
        c = item["compliance"]
        r = item["request"]
        status = item["status"]
        due_date = str(r.due_date) if r and r.due_date else "-"
        responsible = r.responsible_person if r and r.responsible_person else "-"

        if c.predecessor:
            if item["pred_blocked"]:
                pred_label = f"<span style='color:var(--red-500); font-weight:600;'>⚠ {item['pred_name']} ({item['pred_status']})</span>"
            else:
                pred_label = f"<span style='color:var(--green-500);'>✓ {item['pred_name']}</span>"
        else:
            pred_label = "-"

        badge_color = color_map.get(status, "gray")
        badge_html = f"<span class='indicator-pill {badge_color}'>{status}</span>"

        cp_badge = "<span class='indicator-pill red'>Critical Path</span>" if c.is_critical_path else "<span class='text-muted'>Standard</span>"
        if item["pred_blocked"] and status != CLOSED_STATUS:
            badge_html += " <span class='badge bg-warning text-dark' title='Predecessor not completed'>Predecessor Pending</span>"

        req_link = f"<a href='/app/compliance-request/{r.name}'>{r.name}</a>" if r else "-"

        rows.append(f"""
            <tr>
                <td><b><a href='/app/compliance/{c.name}'>{c.compliance_name}</a></b></td>
                <td>{c.department or '-'}</td>
                <td>{cp_badge}</td>
                <td>{pred_label}</td>
                <td>{due_date}</td>
                <td>{responsible}</td>
                <td>{badge_html}</td>
                <td>{req_link}</td>
            </tr>
        """)

    html = f"""
    <div style="border:1px solid var(--border-color); border-radius:8px; overflow:hidden; margin: 10px 0;">
        <table class="table table-bordered table-sm" style="margin:0; font-size:12px;">
            <thead style="background:var(--table-header-bg, #f8f9fa);">
                <tr>
                    <th>{_('Compliance / Milestone')}</th>
                    <th>{_('Department')}</th>
                    <th>{_('Type')}</th>
                    <th>{_('Predecessor Dependency')}</th>
                    <th>{_('Due Date')}</th>
                    <th>{_('Responsible Person')}</th>
                    <th>{_('Status')}</th>
                    <th>{_('Active Request')}</th>
                </tr>
            </thead>
            <tbody>
                {''.join(rows)}
            </tbody>
        </table>
    </div>
    """
    return html
