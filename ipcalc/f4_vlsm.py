"""F4 - VLSM subnet design.  OWNER: Wasay"""
from .core import FULL, int_to_ip, prefix_to_mask, parse_cidr, make_subnet_row


def prefix_for_hosts(hosts: int) -> int:
    if hosts < 1:
        raise ValueError("Hosts must be at least 1")

    need = hosts + 2                 # network + broadcast addresses
    size = 1
    host_bits = 0
    while size < need:               # find the smallest power of two >= need
        size *= 2
        host_bits += 1

    prefix = 32 - host_bits
    if prefix < 0:
        raise ValueError("Too many hosts for IPv4")
    return prefix


def range_to_blocks(start: int, end: int) -> list:
    """
    Split a free range [start, end] (inclusive) into the fewest valid CIDR blocks.
    Returns [(start_int, prefix), ...]
    At each step take the biggest block that (1) starts on its own boundary
    and (2) does not run past 'end'.
    """
    blocks = []
    while start <= end:
        # (1) largest power of two that 'start' is aligned to: lowest set bit
        size = (start & -start) if start else (1 << 32)
        # (2) shrink until it fits inside the range
        while start + size - 1 > end:
            size >>= 1
        blocks.append((start, 32 - (size.bit_length() - 1)))
        start += size
    return blocks


def parse_requirements(text: str) -> list:
    """
    'Admin: 50\\nLab: 25' or 'Admin 50, Lab 25' -> [('Admin', 50), ('Lab', 25)]
    CALLED BY: gui
    """
    reqs = []
    for line in text.replace(",", "\n").splitlines():
        line = line.strip()
        if not line:
            continue
        if ":" in line:
            name, num = line.rsplit(":", 1)
        elif "=" in line:
            name, num = line.rsplit("=", 1)
        else:
            parts = line.rsplit(None, 1)
            if len(parts) != 2:
                raise ValueError(f"'{line}': write each requirement as  Name: hosts")
            name, num = parts
        name, num = name.strip(), num.strip()
        if not name:
            raise ValueError(f"'{line}': the subnet needs a name")
        if not (num.isascii() and num.isdigit()):
            raise ValueError(f"'{line}': host count must be a whole number")
        reqs.append((name, int(num)))
    if not reqs:
        raise ValueError("Enter at least one requirement, e.g.  Admin: 50")
    return reqs


def vlsm_design(parent: str, requirements: list) -> dict:
    """
    parent: '192.168.0.0/24'   requirements: [('Admin', 50), ('Lab', 25), ...]
    Returns the PLAN dict. Raises ValueError if it does not fit.
    CALLED BY: gui, f8, f6

    1. sort requirements largest first
    2. give each the smallest power-of-two block that fits hosts + 2
    3. allocate blocks one after another from the start of the parent.
       Because sizes only get smaller, every block lands on its own boundary.
    """
    ip, pprefix = parse_cidr(parent)
    pmask = prefix_to_mask(pprefix)
    pnet = ip & pmask
    pend = pnet | (~pmask & FULL)
    psize = pend - pnet + 1

    if not requirements:
        raise ValueError("Enter at least one requirement")
    for name, hosts in requirements:
        if hosts < 1:
            raise ValueError(f"'{name}': hosts must be at least 1")

    # stable sort: equal sizes keep the order the user typed
    ordered = sorted(requirements, key=lambda r: r[1], reverse=True)

    needed = sum(1 << (32 - prefix_for_hosts(h)) for _, h in ordered)
    if needed > psize:
        raise ValueError(f"Does not fit: the requirements need {needed:,} addresses "
                         f"but {int_to_ip(pnet)}/{pprefix} has only {psize:,}. "
                         f"Use a bigger parent network or fewer hosts.")

    rows = []
    nxt = pnet
    for name, hosts in ordered:
        prefix = prefix_for_hosts(hosts)
        if prefix < pprefix:
            raise ValueError(f"'{name}' needs a /{prefix} block, bigger than the parent /{pprefix}")
        rows.append(make_subnet_row(name, nxt, prefix, hosts))
        nxt += 1 << (32 - prefix)

    free = [(int_to_ip(s), p) for s, p in range_to_blocks(nxt, pend)] if nxt <= pend else []
    used = nxt - pnet

    return {
        "title": f"VLSM design for {int_to_ip(pnet)}/{pprefix}",
        "parent": f"{int_to_ip(pnet)}/{pprefix}",
        "subnets": rows,
        "free": free,
        "total": len(rows),
        "info": {
            "Addresses in parent": f"{psize:,}",
            "Addresses allocated": f"{used:,} ({used * 100 / psize:.1f}%)",
            "Addresses free": f"{psize - used:,}",
            "Hosts requested": f"{sum(h for _, h in requirements):,}",
        },
    }
