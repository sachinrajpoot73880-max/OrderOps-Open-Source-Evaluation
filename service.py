# """Starter order lifecycle and refund service; all data is synthetic."""
# from copy import deepcopy


# def apply_order_event(order: dict, event: dict) -> dict:
#     """Return an updated copy of order.

#     Order keys: order_id, total_paise, status, payment_status, refund_due_paise,
#     refunded_paise, processed_event_ids.
#     """
#     out=deepcopy(order)
#     out.setdefault("payment_status","UNPAID")
#     out.setdefault("refund_due_paise",0)
#     out.setdefault("refunded_paise",0)
#     out.setdefault("processed_event_ids",[])
#     event_id=event.get("event_id")
#     kind=event.get("type")

#     # Deliberate starter defects: duplicate and invalid refund events are not
#     # fully protected, and some transitions need tighter validation.
#     if kind=="payment_confirmed":
#         out["payment_status"]="PAID"
#     elif kind=="restaurant_accepted" and out.get("status")=="PLACED":
#         out["status"]="ACCEPTED"
#     elif kind=="restaurant_rejected" and out.get("status")=="PLACED":
#         out["status"]="REJECTED"
#         if out["payment_status"]=="PAID":
#             out["refund_due_paise"]=out.get("total_paise",0)
#     elif kind=="cancel_requested" and out.get("status") in ("PLACED","ACCEPTED"):
#         out["status"]="CANCELLED"
#         if out["payment_status"]=="PAID":
#             out["refund_due_paise"]=out.get("total_paise",0)
#     elif kind=="dispatch_started" and out.get("status")=="ACCEPTED":
#         out["status"]="OUT_FOR_DELIVERY"
#     elif kind=="order_delivered" and out.get("status")=="OUT_FOR_DELIVERY":
#         out["status"]="DELIVERED"
#     elif kind=="refund_processed":
#         # Bug to find: validate eligibility, positive amount and maximum refund.
#         out["refunded_paise"] += event.get("amount_paise",0)
#         if out["refunded_paise"] >= out.get("refund_due_paise",0):
#             out["payment_status"]="REFUNDED"

#     out["processed_event_ids"].append(event_id)
#     return out


# def reconcile_orders(internal: list[dict], provider: list[dict]) -> dict:
#     """Compare transaction summaries keyed by order_id."""
#     left={r.get("order_id"):r for r in internal}
#     right={r.get("order_id"):r for r in provider}
#     report={"matched":[],"missing_from_provider":[],"missing_from_internal":[],
#             "amount_mismatches":[],"status_mismatches":[]}
#     for key in sorted(set(left)|set(right),key=lambda x:str(x)):
#         if key not in right:
#             report["missing_from_provider"].append(key)
#         elif key not in left:
#             report["missing_from_internal"].append(key)
#         else:
#             a,b=left[key],right[key]
#             if a.get("amount_paise") != b.get("amount_paise"):
#                 report["amount_mismatches"].append(key)
#             # Deliberate starter defect: mismatched statuses may be called matched.
#             else:
#                 report["matched"].append(key)
#     return report


def _to_dict(order):
    # Order kabhi dict hoga, kabhi Order object - dono sambhalo
    if isinstance(order, dict):
        out = dict(order)
    elif hasattr(order, "to_dict"):
        out = order.to_dict()
    else:
        out = dict(order)

    # processed_event_ids ki copy banao, warna original list badal jayegi
    if "processed_event_ids" in out:
        out["processed_event_ids"] = list(out["processed_event_ids"])
    else:
        out["processed_event_ids"] = []

    # total_paise aur amount_paise dono ko ek jaisa rakho
    if "amount_paise" not in out and "total_paise" in out:
        out["amount_paise"] = out["total_paise"]
    if "total_paise" not in out and "amount_paise" in out:
        out["total_paise"] = out["amount_paise"]
    return out

def _get_amount(d):
    return d.get("amount_paise", d.get("total_paise", 0))

VALID_KINDS = {
    "payment_confirmed",
    "restaurant_accepted",
    "restaurant_rejected",
    "cancel_requested",
    "dispatch_started",
    "order_delivered",
    "refund_processed",
}

def apply_order_event(order, event):
    out = _to_dict(order)

    if not isinstance(event, dict):
        return out

    event_id = event.get("event_id")
    kind = event.get("type")

    if not event_id or not kind:
        return out

    # Unknown event ho toh kuch mat badlo, event_id bhi mat jodo
    if kind not in VALID_KINDS:
        return out

    # Duplicate check
    if event_id in out.get("processed_event_ids", []):
        return out

    out["processed_event_ids"].append(event_id)

    if kind == "payment_confirmed":
        if out["payment_status"] == "UNPAID":
            out["payment_status"] = "PAID"

    elif kind == "restaurant_accepted":
        if out["status"] == "PLACED":
            out["status"] = "ACCEPTED"

    elif kind == "restaurant_rejected":
        if out["status"] == "PLACED":
            out["status"] = "REJECTED"
            out["refund_due_paise"] = _get_amount(out)

    elif kind == "cancel_requested":
        if out["status"] in ("PLACED", "ACCEPTED"):
            out["status"] = "CANCELLED"
            if out["payment_status"] == "PAID":
                out["refund_due_paise"] = _get_amount(out)
        
    elif kind == "dispatch_started":
        if out["status"] == "ACCEPTED":
            out["status"] = "OUT_FOR_DELIVERY"

    elif kind == "order_delivered":
        if out["status"] == "OUT_FOR_DELIVERY":
            out["status"] = "DELIVERED"

    elif kind == "refund_processed":
        amount = event.get("amount_paise", 0)
        if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
            return out
        if out["payment_status"] != "PAID":
            return out
        if out["status"] not in ("CANCELLED", "REJECTED"):
            return out
        if out.get("refund_due_paise", 0) <= 0:
            return out
        if out.get("refunded_paise", 0) + amount > out.get("refund_due_paise", 0):
            return out

        out["refunded_paise"] += amount
        if out["refunded_paise"] == out.get("refund_due_paise", 0):
            out["payment_status"] = "REFUNDED"

    return out

def reconcile_orders(internal_orders, provider_records):
    report = {
        "matched": [],
        "missing_from_provider": [],
        "missing_from_internal": [],
        "missing_in_provider": [],
        "missing_in_internal": [],
        "amount_mismatches": [],
        "status_mismatches": [],
    }

    internal = {}
    for order in internal_orders:
        d = _to_dict(order) if isinstance(order, dict) else _to_dict(order)
        # reconcile me dict bhi aa sakta hai jisme to_dict nahi hai
        if isinstance(order, dict):
            d = dict(order)
        internal[d.get("order_id")] = d

    provider = {}
    for rec in provider_records:
        if isinstance(rec, dict):
            provider[rec.get("order_id")] = rec
        elif hasattr(rec, "to_dict"):
            provider[rec.to_dict().get("order_id")] = rec.to_dict()
        else:
            provider[rec.get("order_id")] = rec

    for key in internal:
        if key not in provider:
            report["missing_from_provider"].append(key)
            report["missing_in_provider"].append(key)
            continue

        a = internal[key]
        b = provider[key]

        if _get_amount(a) != _get_amount(b):
            report["amount_mismatches"].append(key)
            continue

        if a.get("status") != b.get("status"):
            report["status_mismatches"].append(key)
            continue

        report["matched"].append(key)

    for key in provider:
        if key not in internal:
            report["missing_from_internal"].append(key)
            report["missing_in_internal"].append(key)
    # Deterministic - sabko sorted kardo
    for k in report:
        report[k] = sorted(report[k])

    return report         
        