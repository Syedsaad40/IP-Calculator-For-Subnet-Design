"""F3 - Fixed-length subnetting.  OWNER: Saad"""
from .core import FULL, int_to_ip, prefix_to_mask, parse_cidr, make_subnet_row

MAX_ROWS = 4096        # never build a table bigger than this (GUI would freeze)


def _parent(parent: str):
    """'192.168.0.0/24' -> (network_int, prefix, broadcast_int). Host bits are cleared."""
    ip, prefix = parse_cidr(parent)
    mask = prefix_to_mask(prefix)
    net = ip & mask
    return net, prefix, net | (~mask & FULL)


def _bits_needed(count: int) -> int:
    """Smallest b with 2^b >= count  (how many bits to borrow)."""
    b = 0
    while (1 << b) < count:
        b += 1
    return b


def _build(parent_net, parent_prefix, new_prefix, count, requested, limit):
    block = 1 << (32 - new_prefix)
    rows = []
    for i in range(min(count, limit)):
        rows.append(make_subnet_row(f"Subnet {i + 1}", parent_net + i * block, new_prefix, requested))
    return rows


def split_into_n(parent: str, n: int, limit: int = MAX_ROWS) -> dict:
    """
    Split parent into N equal subnets. Returns the PLAN dict. CALLED BY: gui, f8, f6
    We borrow b bits where 2^b >= N. If N is not a power of two, the subnets
    we did not need are reported as free space.
    """
    if n < 1:
        raise ValueError("Number of subnets must be at least 1")
    net, prefix, bcast = _parent(parent)
    bits = _bits_needed(n)
    new_prefix = prefix + bits
    if new_prefix > 30:
        raise ValueError(f"/{prefix} cannot be split into {n} subnets: it would need /{new_prefix}, "
                         f"which leaves no usable hosts (max is /30)")
    if n > limit:
        raise ValueError(f"{n} subnets is too many to list (max {limit})")

    rows = _build(net, prefix, new_prefix, n, 0, limit)
    block = 1 << (32 - new_prefix)
    free = [(int_to_ip(net + i * block), new_prefix) for i in range(n, 1 << bits)]

    return {
        "title": f"{int_to_ip(net)}/{prefix} split into {n} equal subnets",
        "parent": f"{int_to_ip(net)}/{prefix}",
        "subnets": rows,
        "free": free,
        "total": n,
        "info": {
            "Bits borrowed": bits,
            "New prefix": f"/{new_prefix} ({int_to_ip(prefix_to_mask(new_prefix))})",
            "Usable hosts per subnet": rows[0]["usable"],
            "Unused subnets": len(free),
        },
    }


def split_by_hosts(parent: str, hosts: int, limit: int = MAX_ROWS) -> dict:
    """
    Subnets that each hold at least H hosts. Returns the PLAN dict. CALLED BY: gui, f8, f6
    Host bits h = smallest with 2^h - 2 >= H, new prefix = 32 - h.
    """
    if hosts < 1:
        raise ValueError("Hosts per subnet must be at least 1")
    net, prefix, bcast = _parent(parent)
    host_bits = _bits_needed(hosts + 2)               # +2 for network and broadcast
    new_prefix = 32 - host_bits
    if new_prefix < prefix:
        raise ValueError(f"{hosts} hosts need a /{new_prefix} block, but {int_to_ip(net)}/{prefix} "
                         f"only has {(1 << (32 - prefix)) - 2} usable hosts")

    count = 1 << (new_prefix - prefix)                # how many subnets fit
    rows = _build(net, prefix, new_prefix, count, hosts, limit)

    info = {
        "New prefix": f"/{new_prefix} ({int_to_ip(prefix_to_mask(new_prefix))})",
        "Number of subnets": f"{count:,}",
        "Usable hosts per subnet": rows[0]["usable"],
    }
    if count > limit:
        info["Note"] = f"Only the first {limit} of {count:,} subnets are listed"

    return {
        "title": f"{int_to_ip(net)}/{prefix} split into subnets of at least {hosts} hosts",
        "parent": f"{int_to_ip(net)}/{prefix}",
        "subnets": rows,
        "free": [],
        "total": count,
        "info": info,
    }
