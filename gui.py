"""gui.py - Tkinter window.  OWNER: both
Only shows inputs and results. All calculations live in ipcalc/ (no maths here).
"""
import tkinter as tk
from tkinter import ttk, filedialog

from ipcalc.core import parse_cidr, int_to_ip, ip_to_int, prefix_to_mask
from ipcalc.f1_validation import parse_prefix, parse_address_input
from ipcalc.f2_network_info import network_info, binary_view
from ipcalc.f3_fixed_subnetting import split_into_n, split_by_hosts
from ipcalc.f4_vlsm import vlsm_design, parse_requirements
from ipcalc.f5_summarization import summarize
from ipcalc.f6_overlap import ip_in_subnet, find_overlaps, verify_plan
from ipcalc.f7_ipv6 import expand_ipv6, compress_ipv6, split_ipv6_prefix
from ipcalc.f8_export import export_txt, export_csv
from ipcalc.classful import classful_subnet

# ---------- look ----------
BG = "#f4f6f9"
CARD = "#ffffff"
ACCENT = "#1f4e79"
ACCENT_LIGHT = "#dce8f5"
HILITE = "#fff2b3"
OK = "#1e7b34"
ERR = "#b3261e"
MONO = ("Consolas", 10)
UI = ("Segoe UI", 10)


def style_app(root):
    root.configure(bg=BG)
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", font=UI, background=BG)
    s.configure("TFrame", background=BG)
    s.configure("Card.TFrame", background=CARD, relief="solid", borderwidth=1)
    s.configure("TLabel", background=BG)
    s.configure("Card.TLabel", background=CARD)
    s.configure("Key.TLabel", background=CARD, foreground="#555555")
    s.configure("Val.TLabel", background=CARD, font=("Segoe UI", 10, "bold"))
    s.configure("Hint.TLabel", background=BG, foreground="#666666", font=("Segoe UI", 9))
    s.configure("TNotebook", background=BG, borderwidth=0)
    s.configure("TNotebook.Tab", padding=(14, 6), font=("Segoe UI", 10))
    s.map("TNotebook.Tab", background=[("selected", CARD)], foreground=[("selected", ACCENT)])
    s.configure("Accent.TButton", background=ACCENT, foreground="white", padding=(14, 5),
                font=("Segoe UI", 10, "bold"))
    s.map("Accent.TButton", background=[("active", "#2b679e")])
    s.configure("TButton", padding=(10, 4))
    s.configure("Treeview", rowheight=22, font=MONO, background=CARD, fieldbackground=CARD)
    s.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"), background=ACCENT_LIGHT)
    s.configure("TRadiobutton", background=BG)
    s.configure("TLabelframe", background=BG)
    s.configure("TLabelframe.Label", background=BG, foreground=ACCENT, font=("Segoe UI", 10, "bold"))


# ---------- small reusable widgets ----------
class Status(ttk.Label):
    """Bottom bar: green for success, red for errors."""
    def ok(self, msg):
        self.configure(text="  ✔  " + msg, foreground=OK)

    def error(self, msg):
        self.configure(text="  ✖  " + msg, foreground=ERR)


def labelled_entry(parent, row, label, default="", width=28, hint=""):
    ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=4)
    e = ttk.Entry(parent, width=width, font=("Consolas", 11))
    e.insert(0, default)
    e.grid(row=row, column=1, sticky="w", pady=4)
    if hint:
        ttk.Label(parent, text=hint, style="Hint.TLabel").grid(row=row, column=2, sticky="w", padx=8)
    return e


def text_box(parent, height=8, width=40):
    t = tk.Text(parent, height=height, width=width, font=MONO, relief="solid", borderwidth=1,
                wrap="none", padx=6, pady=4)
    return t


def set_text(widget, text):
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", text)
    widget.configure(state="disabled")


class InfoPanel(ttk.Frame):
    """Key : value card."""
    def __init__(self, parent, title):
        super().__init__(parent, style="Card.TFrame", padding=10)
        ttk.Label(self, text=title, style="Card.TLabel", foreground=ACCENT,
                  font=("Segoe UI", 11, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        self._rows = []

    def show(self, pairs):
        for w in self._rows:
            w.destroy()
        self._rows = []
        for i, (k, v) in enumerate(pairs, start=1):
            a = ttk.Label(self, text=k, style="Key.TLabel")
            b = ttk.Label(self, text=str(v), style="Val.TLabel")
            a.grid(row=i, column=0, sticky="w", padx=(0, 14), pady=0)
            b.grid(row=i, column=1, sticky="w", pady=0)
            self._rows += [a, b]


class PlanTable(ttk.Frame):
    """Subnet table for any PLAN dict + Verify (F6) + Export (F8) buttons."""
    COLS = [("name", "Name", 150), ("requested", "Req.", 45), ("network", "Network", 112),
            ("prefix", "Prefix", 48), ("mask", "Mask", 135), ("first", "First host", 112),
            ("last", "Last host", 112), ("broadcast", "Broadcast", 112),
            ("usable", "Usable", 75), ("unused", "Unused", 60)]

    def __init__(self, parent, status, hide=()):
        super().__init__(parent)
        self.status = status
        self.plan = None
        cols = [c for c in self.COLS if c[0] not in hide]
        self.keys = [c[0] for c in cols]

        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=self.keys, show="headings", height=6)
        for key, head, w in cols:
            self.tree.heading(key, text=head)
            self.tree.column(key, width=w, minwidth=40, anchor="w", stretch=True)
        self.tree.tag_configure("odd", background="#f7f9fc")
        self.tree.tag_configure("mine", background=HILITE)
        self.tree.tag_configure("free", foreground="#777777")
        self.tree.tag_configure("excl", foreground="#9a9a9a", background="#f0f0f0")
        sy = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sy.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sx = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(xscrollcommand=sx.set)
        sy.pack(side="right", fill="y")

        sx.pack(fill="x")
        self.count = ttk.Label(self, text="", style="Hint.TLabel")
        self.count.pack(fill="x", pady=(4, 0))
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(4, 0))
        ttk.Button(bar, text="Export CSV  (F8)", command=lambda: self.export("csv")).pack(side="right")
        ttk.Button(bar, text="Export TXT  (F8)", command=lambda: self.export("txt")).pack(side="right", padx=6)
        ttk.Button(bar, text="Verify no overlaps  (F6)", command=self.verify).pack(side="right")

    def _values(self, row):
        out = []
        for k in self.keys:
            v = row.get(k, "")
            if k == "prefix":
                v = f"/{v}"
            elif k in ("usable", "unused") and isinstance(v, int):
                v = f"{v:,}"
            out.append(v)
        return out

    def show(self, plan, highlight=None):
        self.plan = plan
        self.tree.delete(*self.tree.get_children())
        target, target_i = None, 0
        for i, row in enumerate(plan["subnets"]):
            if highlight is not None and row["network"] == highlight:
                tag = "mine"
            elif row.get("excluded"):
                tag = "excl"
            else:
                tag = "odd" if i % 2 else ""
            iid = self.tree.insert("", "end", values=self._values(row), tags=(tag,))
            if tag == "mine":
                target, target_i = iid, i
        for net, p in plan.get("free", []):
            vals = {"name": "(free)", "network": net, "prefix": p}
            self.tree.insert("", "end", values=self._values(vals), tags=("free",))
        if target:
            self.tree.selection_set(target)
            if target_i < 8:          # near the top: keep the first rows (e.g. subnet zero) in view
                self.tree.after_idle(lambda: self.tree.yview_moveto(0))
            else:
                self.tree.after_idle(lambda: self.tree.exists(target) and self.tree.see(target))
        shown, total = len(plan["subnets"]), plan.get("total", len(plan["subnets"]))
        txt = f"{shown:,} subnets listed" if shown == total else f"showing first {shown:,} of {total:,} subnets"
        usable = plan.get("usable_subnets", total)
        if usable != total:
            txt += f"  ({usable:,} usable, {total - usable} excluded: subnet zero and all-ones)"
        if plan.get("free"):
            txt += f"  •  {len(plan['free'])} free block(s)"
        self.count.configure(text=txt)
        return target

    def add_row(self, row, tag="mine"):
        self.tree.insert("", "end", values=["..."] * len(self.keys), tags=("free",))
        iid = self.tree.insert("", "end", values=self._values(row), tags=(tag,))
        self.tree.see(iid)
        self.tree.selection_set(iid)

    def verify(self):
        if not self.plan:
            return self.status.error("Calculate a plan first")
        problems = verify_plan(self.plan)
        if problems:
            self.status.error("Problems: " + "; ".join(f"{a} ↔ {b}" for a, b in problems[:5]))
        else:
            self.status.ok(f"Verified: no two subnets overlap and all lie inside {self.plan['parent']}")

    def export(self, kind):
        if not self.plan:
            return self.status.error("Calculate a plan first")
        path = filedialog.asksaveasfilename(defaultextension=f".{kind}",
                                            filetypes=[(kind.upper(), f"*.{kind}")],
                                            initialfile=f"subnet_plan.{kind}")
        if not path:
            return
        try:
            (export_csv if kind == "csv" else export_txt)(self.plan, path)
            self.status.ok(f"Plan saved to {path}")
        except OSError as e:
            self.status.error(f"Could not save: {e}")


def run(status, fn):
    """Call fn(); show ValueError messages in the status bar instead of crashing."""
    try:
        fn()
    except ValueError as e:
        status.error(str(e))


# ---------- tabs ----------
class ClassfulTab(ttk.Frame):
    """Instructor's requirement: class A/B/C, prefix from user, custom mask, ranges, broadcast."""
    def __init__(self, nb, status):
        super().__init__(nb, padding=12)
        self.status = status
        top = ttk.Frame(self)
        top.pack(fill="x")
        form = ttk.LabelFrame(top, text="Input", padding=10)
        form.pack(side="left", fill="y")
        self.ip = labelled_entry(form, 0, "IP address", "172.16.45.10",
                                 hint="Class A, B or C address")
        self.pre = labelled_entry(form, 1, "Network prefix", "/20",
                                  hint="/n, n, or a mask like 255.255.240.0")
        self.zero = tk.BooleanVar(value=True)
        ttk.Checkbutton(form, text="Exclude subnet zero and all-ones subnet  (usable subnets = 2^n - 2)",
                        variable=self.zero, command=lambda: run(status, self.calc)
                        ).grid(row=2, column=1, columnspan=2, sticky="w", pady=(2, 0))
        ttk.Button(form, text="Calculate subnets", style="Accent.TButton",
                   command=lambda: run(status, self.calc)).grid(row=3, column=1, sticky="w", pady=(6, 0))
        for e in (self.ip, self.pre):
            e.bind("<Return>", lambda _e: run(status, self.calc))
        self.bin = InfoPanel(top, "Binary  (| = network/host boundary)")
        self.bin.pack(side="left", fill="both", expand=True, padx=(10, 0))

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, pady=(10, 0))
        self.info = InfoPanel(body, "Subnetting summary")
        self.info.pack(side="left", fill="y", padx=(0, 10))
        self.table = PlanTable(body, status, hide=("requested", "unused", "mask", "prefix"))
        self.table.pack(side="left", fill="both", expand=True)
        self.calc()

    def calc(self):
        plan = classful_subnet(self.ip.get(), self.pre.get(), exclude_zero=self.zero.get())
        self.info.show(list(plan["info"].items()))
        ip_int = ip_to_int(self.ip.get())
        def_p = int(plan["parent"].split("/")[1])
        new_p = plan["ip_subnet"]["prefix"]
        b_def = binary_view(ip_int, def_p)["mask"]
        b_new = binary_view(ip_int, new_p)["mask"]
        self.bin.show([("Default mask", b_def), ("Custom mask", b_new),
                       ("IP address", binary_view(ip_int, new_p)["address"]),
                       ("Subnet bits", f"{new_p - def_p} borrowed (between /{def_p} and /{new_p})")])
        for lbl in self.bin._rows:
            if lbl.cget("style") == "Val.TLabel":
                lbl.configure(font=("Consolas", 10, "bold"))
        mine = plan["ip_subnet"]
        found = self.table.show(plan, highlight=mine["network"])
        if not found:                     # IP's subnet is beyond the listed rows - add it
            self.table.add_row(mine)
        msg = (f"Class {plan['info']['Address class']}: {plan['info']['Usable subnets']} usable subnets, "
               f"{plan['info']['Usable hosts per subnet']} hosts each. Your IP's subnet is highlighted.")
        if mine.get("excluded"):
            self.status.error(f"Your IP is in an excluded subnet ({mine['name']}). " + msg)
        else:
            self.status.ok(msg)


class NetworkInfoTab(ttk.Frame):
    """F1 + F2"""
    def __init__(self, nb, status):
        super().__init__(nb, padding=12)
        self.status = status
        form = ttk.LabelFrame(self, text="Input", padding=10)
        form.pack(fill="x")
        self.ip = labelled_entry(form, 0, "IP address", "192.168.10.37")
        self.pre = labelled_entry(form, 1, "Network prefix", "/26", hint="/n, n, or a dotted mask (255.255.255.192)")
        ttk.Button(form, text="Calculate", style="Accent.TButton",
                   command=lambda: run(status, self.calc)).grid(row=2, column=1, sticky="w", pady=(6, 0))
        for e in (self.ip, self.pre):
            e.bind("<Return>", lambda _e: run(status, self.calc))

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, pady=(10, 0))
        self.info = InfoPanel(body, "Network details")
        self.info.pack(side="left", fill="y", anchor="n")
        self.bin = InfoPanel(body, "Binary view  (| = network/host boundary)")
        self.bin.pack(side="left", fill="both", expand=True, padx=(10, 0), anchor="n")
        self.calc()

    def calc(self):
        ip = ip_to_int(self.ip.get())
        p = parse_prefix(self.pre.get())
        i = network_info(ip, p)
        pairs = [("Address", i["address"]), ("Class", i["class"]), ("Type", i["type"]),
                 ("CIDR", i["cidr"]), ("Subnet mask", i["mask"]), ("Wildcard mask", i["wildcard"]),
                 ("Network address", i["network"]), ("Broadcast address", i["broadcast"]),
                 ("First usable host", i["first"]), ("Last usable host", i["last"]),
                 ("Total addresses", f"{i['total']:,}"), ("Usable hosts", f"{i['usable']:,}")]
        if i["note"]:
            pairs.append(("Note", i["note"]))
        self.info.show(pairs)
        b = binary_view(ip, p)
        self.bin.show([("Address", b["address"]), ("Mask", b["mask"]),
                       ("Network", b["network"]), ("Broadcast", b["broadcast"])])
        for lbl in self.bin._rows:
            if lbl.cget("style") == "Val.TLabel":
                lbl.configure(font=("Consolas", 11, "bold"))
        self.status.ok(f"{i['cidr']}: {i['usable']:,} usable hosts")


class FixedTab(ttk.Frame):
    """F3"""
    def __init__(self, nb, status):
        super().__init__(nb, padding=12)
        self.status = status
        form = ttk.LabelFrame(self, text="Input", padding=10)
        form.pack(fill="x")
        self.parent = labelled_entry(form, 0, "Parent network", "192.168.1.0/24", hint="CIDR or 'address mask'")
        self.mode = tk.StringVar(value="n")
        r = ttk.Frame(form)
        r.grid(row=1, column=1, columnspan=2, sticky="w")
        ttk.Radiobutton(r, text="Number of subnets (N)", variable=self.mode, value="n").pack(side="left")
        ttk.Radiobutton(r, text="Hosts per subnet (H)", variable=self.mode, value="h").pack(side="left", padx=12)
        self.value = labelled_entry(form, 2, "N or H", "6", width=10)
        ttk.Button(form, text="Split", style="Accent.TButton",
                   command=lambda: run(status, self.calc)).grid(row=3, column=1, sticky="w", pady=(6, 0))
        for e in (self.parent, self.value):
            e.bind("<Return>", lambda _e: run(status, self.calc))

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, pady=(10, 0))
        self.info = InfoPanel(body, "Summary")
        self.info.pack(side="left", fill="y", padx=(0, 10), anchor="n")
        self.table = PlanTable(body, status, hide=("unused",))
        self.table.pack(side="left", fill="both", expand=True)

    def calc(self):
        ip, p = parse_address_input(self.parent.get())
        parent = f"{int_to_ip(ip)}/{p}"
        v = self.value.get().strip()
        if not (v.isascii() and v.isdigit()):
            raise ValueError("N / H must be a whole number")
        plan = split_into_n(parent, int(v)) if self.mode.get() == "n" else split_by_hosts(parent, int(v))
        self.info.show([("Parent", plan["parent"])] + list(plan["info"].items()))
        self.table.show(plan)
        self.status.ok(plan["title"])


class VLSMTab(ttk.Frame):
    """F4"""
    def __init__(self, nb, status):
        super().__init__(nb, padding=12)
        self.status = status
        form = ttk.LabelFrame(self, text="Input", padding=10)
        form.pack(fill="x")
        self.parent = labelled_entry(form, 0, "Parent network", "192.168.0.0/24")
        ttk.Label(form, text="Requirements").grid(row=1, column=0, sticky="nw", pady=4)
        self.reqs = text_box(form, height=4, width=30)
        self.reqs.insert("1.0", "Admin: 50\nLab: 25\nServer Room: 10\nWAN link: 2")
        self.reqs.grid(row=1, column=1, sticky="w", pady=4)
        ttk.Label(form, text="One per line:  Name: hosts\nThey are placed largest first.",
                  style="Hint.TLabel").grid(row=1, column=2, sticky="nw", padx=8, pady=4)
        ttk.Button(form, text="Design VLSM plan", style="Accent.TButton",
                   command=lambda: run(status, self.calc)).grid(row=2, column=1, sticky="w", pady=(6, 0))

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, pady=(10, 0))
        self.info = InfoPanel(body, "Summary")
        self.info.pack(side="left", fill="y", padx=(0, 10), anchor="n")
        self.table = PlanTable(body, status)
        self.table.pack(side="left", fill="both", expand=True)

    def calc(self):
        ip, p = parse_address_input(self.parent.get())
        plan = vlsm_design(f"{int_to_ip(ip)}/{p}", parse_requirements(self.reqs.get("1.0", "end")))
        self.info.show([("Parent", plan["parent"])] + list(plan["info"].items()))
        self.table.show(plan)
        self.status.ok(f"{len(plan['subnets'])} subnets allocated, {len(plan['free'])} free block(s) left")


class SummaryTab(ttk.Frame):
    """F5"""
    def __init__(self, nb, status):
        super().__init__(nb, padding=12)
        self.status = status
        form = ttk.LabelFrame(self, text="Networks to summarize (one per line)", padding=10)
        form.pack(fill="x")
        self.nets = text_box(form, height=6, width=30)
        self.nets.insert("1.0", "192.168.0.0/24\n192.168.1.0/24\n192.168.2.0/24\n192.168.3.0/24")
        self.nets.grid(row=0, column=0, sticky="w")
        ttk.Label(form, text="Try removing one line to see a\nnon-exact (larger covering) summary.",
                  style="Hint.TLabel").grid(row=0, column=1, sticky="nw", padx=10)
        ttk.Button(form, text="Summarize", style="Accent.TButton",
                   command=lambda: run(status, self.calc)).grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.info = InfoPanel(self, "Summary route")
        self.info.pack(fill="x", pady=(10, 0), anchor="n")

    def calc(self):
        r = summarize(self.nets.get("1.0", "end").splitlines())
        pairs = [("Summary route", f"{r['summary']}   (mask {r['mask']})"),
                 ("Exact?", "YES - covers exactly the given networks" if r["exact"]
                  else f"NO - also covers {r['extra']:,} extra address(es)"),
                 ("Addresses in inputs", f"{r['covered']:,}"),
                 ("Addresses in summary", f"{r['summary_size']:,}"),
                 ("Contiguous inputs", "yes" if r["contiguous"] else "no")]
        if r["gaps"]:
            pairs.append(("Gaps", ", ".join(r["gaps"][:4]) + (" ..." if len(r["gaps"]) > 4 else "")))
        if not r["exact"]:
            pairs.append(("Exact aggregation", ", ".join(r["exact_blocks"][:6])
                          + (" ..." if len(r["exact_blocks"]) > 6 else "")))
        self.info.show(pairs)
        (self.status.ok if r["exact"] else self.status.error)(
            f"Summary {r['summary']} is " + ("exact" if r["exact"] else "a larger covering block"))


class OverlapTab(ttk.Frame):
    """F6"""
    def __init__(self, nb, status):
        super().__init__(nb, padding=12)
        self.status = status
        m = ttk.LabelFrame(self, text="Membership: is this IP in this subnet?", padding=10)
        m.pack(fill="x")
        self.ip = labelled_entry(m, 0, "IP address", "192.168.0.77")
        self.sub = labelled_entry(m, 1, "Subnet", "192.168.0.64/27")
        ttk.Button(m, text="Check", style="Accent.TButton",
                   command=lambda: run(status, self.member)).grid(row=2, column=1, sticky="w", pady=(6, 0))
        self.member_out = ttk.Label(m, text="", font=("Segoe UI", 11, "bold"))
        self.member_out.grid(row=3, column=0, columnspan=3, sticky="w", pady=(8, 0))

        o = ttk.LabelFrame(self, text="Overlap: do any of these subnets overlap? (one per line)", padding=10)
        o.pack(fill="both", expand=True, pady=(10, 0))
        self.nets = text_box(o, height=7, width=30)
        self.nets.insert("1.0", "10.0.0.0/24\n10.0.1.0/24\n10.0.0.128/25\n10.0.2.0/23")
        self.nets.grid(row=0, column=0, sticky="nw")
        ttk.Button(o, text="Check overlaps", style="Accent.TButton",
                   command=lambda: run(status, self.overlap)).grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.over_out = text_box(o, height=7, width=60)
        self.over_out.grid(row=0, column=1, rowspan=2, sticky="nsew", padx=(10, 0))
        o.columnconfigure(1, weight=1)

    def member(self):
        yes = ip_in_subnet(self.ip.get(), self.sub.get())
        ip_int, p = ip_to_int(self.ip.get()), parse_cidr(self.sub.get())[1]
        net = int_to_ip(ip_int & prefix_to_mask(p))
        msg = (f"YES - {self.ip.get().strip()} is inside {self.sub.get().strip()}" if yes else
               f"NO - {self.ip.get().strip()} AND mask = {net}, which is a different network")
        self.member_out.configure(text=msg, foreground=OK if yes else ERR)
        self.status.ok("Membership checked with (IP AND mask) == network")

    def overlap(self):
        nets = [n for n in self.nets.get("1.0", "end").splitlines() if n.strip()]
        pairs = find_overlaps(nets)
        if pairs:
            set_text(self.over_out, "Overlapping pairs:\n" + "\n".join(f"  {a}  ↔  {b}" for a, b in pairs))
            self.status.error(f"{len(pairs)} overlapping pair(s) found")
        else:
            set_text(self.over_out, "No overlaps - these subnets can be used together.")
            self.status.ok("No overlaps")


class IPv6Tab(ttk.Frame):
    """F7"""
    def __init__(self, nb, status):
        super().__init__(nb, padding=12)
        self.status = status
        a = ttk.LabelFrame(self, text="Expand / compress an IPv6 address (RFC 5952)", padding=10)
        a.pack(fill="x")
        self.addr = labelled_entry(a, 0, "IPv6 address", "2001:0db8:0000:0000:0000:ff00:0042:8329", width=45)
        ttk.Button(a, text="Convert", style="Accent.TButton",
                   command=lambda: run(status, self.convert)).grid(row=1, column=1, sticky="w", pady=(6, 0))
        self.addr.bind("<Return>", lambda _e: run(status, self.convert))
        self.conv = InfoPanel(a, "Result")
        self.conv.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(8, 0))

        s = ttk.LabelFrame(self, text="Divide an IPv6 prefix into equal subnets", padding=10)
        s.pack(fill="both", expand=True, pady=(10, 0))
        self.prefix = labelled_entry(s, 0, "Prefix", "2001:db8:abcd::/48", width=45)
        ttk.Label(s, text="New prefix").grid(row=1, column=0, sticky="w")
        self.newp = ttk.Spinbox(s, from_=1, to=128, width=6, font=("Consolas", 11))
        self.newp.set(64)
        self.newp.grid(row=1, column=1, sticky="w", pady=4)
        ttk.Button(s, text="Split", style="Accent.TButton",
                   command=lambda: run(status, self.split)).grid(row=2, column=1, sticky="w", pady=(6, 0))
        self.out = text_box(s, height=10, width=60)
        self.out.grid(row=3, column=0, columnspan=3, sticky="nsew", pady=(8, 0))
        s.columnconfigure(2, weight=1)
        s.rowconfigure(3, weight=1)

    def convert(self):
        self.conv.show([("Expanded", expand_ipv6(self.addr.get())),
                        ("Compressed", compress_ipv6(self.addr.get()))])
        for lbl in self.conv._rows:
            if lbl.cget("style") == "Val.TLabel":
                lbl.configure(font=("Consolas", 11, "bold"))
        self.status.ok("Converted")

    def split(self):
        v = self.newp.get().strip()
        if not v.isdigit():
            raise ValueError("New prefix must be a number")
        r = split_ipv6_prefix(self.prefix.get(), int(v))
        head = (f"{r['parent']} -> /{r['new_prefix']}: borrowed {r['bits_borrowed']} bits = "
                f"{r['total']:,} subnets")
        if r["total"] > len(r["subnets"]):
            head += f" (showing first {len(r['subnets'])})"
        set_text(self.out, head + "\n\n" + "\n".join(f"{i + 1:>5}.  {n}" for i, n in enumerate(r["subnets"])))
        self.status.ok(head)


# ---------- main window ----------
def build_app():
    root = tk.Tk()
    root.title("IP Calculator for Subnet Design - CS3001 Group 5")
    root.geometry("1280x720")
    root.minsize(1100, 660)
    style_app(root)

    header = tk.Frame(root, bg=ACCENT, padx=16, pady=10)
    header.pack(fill="x")
    tk.Label(header, text="IP Calculator for Subnet Design", bg=ACCENT, fg="white",
             font=("Segoe UI", 16, "bold")).pack(side="left")
    tk.Label(header, text="CS3001 Computer Networks  •  Group 5  •  Saad (24K-0589) & Abdul Wasay (24K-0744)",
             bg=ACCENT, fg="#cfe0f3", font=("Segoe UI", 10)).pack(side="right")

    status = Status(root, text="", anchor="w", font=("Segoe UI", 10), padding=(6, 4))
    status.pack(side="bottom", fill="x")

    nb = ttk.Notebook(root)
    nb.pack(fill="both", expand=True, padx=10, pady=10)
    tabs = [("Classful A / B / C", ClassfulTab), ("Network Info  (F1, F2)", NetworkInfoTab),
            ("Fixed-length  (F3)", FixedTab), ("VLSM  (F4)", VLSMTab),
            ("Summarization  (F5)", SummaryTab), ("Overlap / Membership  (F6)", OverlapTab),
            ("IPv6  (F7)", IPv6Tab)]
    for title, cls in tabs:
        nb.add(cls(nb, status), text=title)

    status.ok("Ready. Start with the Classful A / B / C tab: enter an IP and the network prefix.")
    return root, nb, status


def main():
    root, _, _ = build_app()
    root.mainloop()


if __name__ == "__main__":
    main()
