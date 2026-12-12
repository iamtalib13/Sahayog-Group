import frappe
from frappe.utils import add_days, add_months, getdate, nowdate, flt

FREQ_MONTHS_MAP = {
    "Every 11 Months": 11,
    "Annual": 12,
    "Every 2 Years": 24,
    "Every 3 Years": 36,
    "Every 5 Years": 60,
}


def generate_rent_increments(doc):
    """
    Pre-generates rent increment schedule based on agreement terms:
    - start_date (Agreement start date)
    - end_date (Agreement end date)
    - monthly_rent (Initial rent as per agreement)
    - increment_type ('Percentage' or 'Amount')
    - increment_percentage or increment_amount
    - increment_frequency ('Annual', etc.)
    """
    if not doc.get("is_rent"):
        return

    start_date = doc.get("start_date")
    end_date = doc.get("end_date")
    initial_rent = flt(doc.get("monthly_rent"))
    inc_type = doc.get("increment_type") or "Percentage"
    inc_pct = flt(doc.get("increment_percentage"))
    inc_amt = flt(doc.get("increment_amount"))
    freq = doc.get("increment_frequency") or "Annual"

    if freq == "Custom":
        months_step = int(doc.get("custom_increment_months") or 0)
    else:
        months_step = FREQ_MONTHS_MAP.get(freq, 12)

    doc.set("rent_increments", [])

    if not start_date or not end_date or initial_rent <= 0 or months_step <= 0:
        doc.set("next_increment_date", None)
        return

    start_d = getdate(start_date)
    end_d = getdate(end_date)
    if start_d >= end_d:
        return

    # First period is at initial rent
    current_rent = initial_rent
    cur_start = start_d

    # Calculate intervals
    while cur_start < end_d:
        next_date = add_months(cur_start, months_step)
        if next_date > end_d:
            cur_end = end_d
        else:
            cur_end = add_days(next_date, -1)

        # For periods after initial period, rent is escalated
        if cur_start == start_d:
            doc.append("rent_increments", {
                "effective_from": cur_start,
                "effective_to": cur_end,
                "increment_type": inc_type,
                "increment_value": 0,
                "revised_monthly_rent": current_rent
            })
        else:
            if inc_type == "Percentage":
                inc_val = inc_pct
                current_rent = round(current_rent * (1.0 + (inc_pct / 100.0)), 2)
            else:
                inc_val = inc_amt
                current_rent = round(current_rent + inc_amt, 2)

            doc.append("rent_increments", {
                "effective_from": cur_start,
                "effective_to": cur_end,
                "increment_type": inc_type,
                "increment_value": inc_val,
                "revised_monthly_rent": current_rent
            })

        cur_start = next_date

    # Next escalation date (BRD Sec 9): first period starting after today.
    today = getdate(nowdate())
    doc.set("next_increment_date", next(
        (r.effective_from for r in doc.get("rent_increments") or [] if getdate(r.effective_from) > today),
        None,
    ))
