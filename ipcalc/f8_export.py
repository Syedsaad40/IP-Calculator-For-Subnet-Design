"""F8 - Plan export.  OWNER: Wasay"""
import csv
from datetime import datetime

COLUMNS = ["name", "requested", "network", "prefix", "mask",
           "first", "last", "broadcast", "usable", "unused"]
HEADERS = ["Name", "Requested", "Network", "Prefix", "Mask",
           "First host", "Last host", "Broadcast", "Usable", "Unused"]


def _columns(plan: dict) -> list:
    """Hide Requested/Unused when nothing was requested (classful and equal splits)."""
    if any(r.get("requested") for r in plan["subnets"]):
        return COLUMNS
    return [c for c in COLUMNS if c not in ("requested", "unused")]


def _headers(cols: list) -> list:
    return [HEADERS[COLUMNS.index(c)] for c in cols]


def _cells(row: dict, cols: list = COLUMNS) -> list:
    out = []
    for c in cols:
        v = row.get(c, "")
        if c == "prefix":
            v = f"/{v}"
        out.append(str(v))
    return out


def plan_to_text(plan: dict) -> str:
    """The PLAN dict as a readable, aligned text report. Used by export_txt and the GUI."""
    lines = ["IP Calculator for Subnet Design - CS3001 Group 5",
             f"Generated: {datetime.now():%Y-%m-%d %H:%M}",
             "=" * 60,
             plan.get("title", "Subnet plan"),
             f"Parent network: {plan['parent']}", ""]

    for k, v in plan.get("info", {}).items():
        lines.append(f"  {k + ':':30} {v}")
    if plan.get("info"):
        lines.append("")

    cols = _columns(plan)
    table = [_headers(cols)] + [_cells(r, cols) for r in plan["subnets"]]
    widths = [max(len(row[i]) for row in table) for i in range(len(cols))]
    for n, row in enumerate(table):
        lines.append("  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip())
        if n == 0:
            lines.append("  ".join("-" * w for w in widths))

    total = plan.get("total", len(plan["subnets"]))
    if total > len(plan["subnets"]):
        lines.append(f"... showing {len(plan['subnets'])} of {total:,} subnets")

    lines.append("")
    if plan.get("free"):
        lines.append("Free (unallocated) blocks:")
        for net, p in plan["free"]:
            lines.append(f"  {net}/{p}")
    else:
        lines.append("Free (unallocated) blocks: none")
    return "\n".join(lines) + "\n"


def export_txt(plan: dict, path: str) -> None:
    """Write the PLAN dict (from f3 or f4) as a readable text report. CALLED BY: gui"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(plan_to_text(plan))


def export_csv(plan: dict, path: str) -> None:
    """Write the PLAN dict as a CSV file. CALLED BY: gui"""
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Parent", plan["parent"]])
        for k, v in plan.get("info", {}).items():
            w.writerow([k, v])
        w.writerow([])
        cols = _columns(plan)
        w.writerow(_headers(cols))
        for r in plan["subnets"]:
            w.writerow(_cells(r, cols))
        if plan.get("free"):
            w.writerow([])
            w.writerow(["Free block", "Prefix"])
            for net, p in plan["free"]:
                w.writerow([net, f"/{p}"])
