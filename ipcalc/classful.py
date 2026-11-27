"""Classful subnetting for Class A, B and C (instructor's requirement).  OWNER: both

The user gives:  an IP address  +  the network prefix they want (e.g. /26 or 255.255.255.192)
We compute:      class, default mask, classful network, CUSTOM subnet mask, bits borrowed,
                 number of subnets, hosts per subnet, and for EVERY subnet its
                 network address, first/last usable host and broadcast address.

All maths is done with bit operations on 32-bit integers (core.py).
"""
from .core import FULL, ip_to_int, int_to_ip, prefix_to_mask, make_subnet_row
from .f1_validation import classify_address, parse_prefix

# Default (classful) prefix for each class
DEFAULT_PREFIX = {"A": 8, "B": 16, "C": 24}

CLASS_RANGE = {
    "A": "1.0.0.0 - 126.255.255.255",
    "B": "128.0.0.0 - 191.255.255.255",
    "C": "192.0.0.0 - 223.255.255.255",
}


def default_prefix(ip_int: int) -> int:
    """8 / 16 / 24 for class A / B / C. ValueError for D, E and reserved 0.x / 127.x."""
    first = ip_int >> 24
    if first == 0:
        raise ValueError("0.x.x.x is reserved ('this network') and cannot be subnetted")
    if first == 127:
        raise ValueError("127.x.x.x is reserved for loopback and cannot be subnetted")
    cls = classify_address(ip_int)
    if cls == "D":
        raise ValueError("Class D (224-239) is for multicast: it has no network/host part to subnet")
    if cls == "E":
        raise ValueError("Class E (240-255) is reserved for experimental use and cannot be subnetted")
    return DEFAULT_PREFIX[cls]


def classful_subnet(ip_text: str, prefix_text: str, limit: int = 1024,
                    exclude_zero: bool = True) -> dict:
    """
    ip_text:      any address in the network, e.g. '172.16.45.10'
    prefix_text:  the custom prefix the user wants, e.g. '/20', '20' or '255.255.240.0'
    limit:        max subnet rows to list (a class A /30 has 4 million subnets)
    exclude_zero: True  -> usable subnets = 2^n - 2 (RFC 950, as taught in class):
                           subnet zero (subnet bits all 0) and the all-ones subnet
                           (subnet bits all 1) are listed but marked excluded.
                  False -> usable subnets = 2^n (RFC 1878 / modern 'ip subnet-zero').

    Returns a PLAN dict (README format) plus an "info" dict with the summary
    and "ip_subnet" = the row of the subnet that contains the given IP.
    CALLED BY: gui, f8
    """
    ip_int = ip_to_int(ip_text)
    new_prefix = parse_prefix(prefix_text)

    cls = classify_address(ip_int)
    def_prefix = default_prefix(ip_int)

    if new_prefix < def_prefix:
        raise ValueError(f"Class {cls} has a default prefix of /{def_prefix}. A custom subnet "
                         f"mask must be /{def_prefix} or longer (/{new_prefix} would be supernetting).")
    if new_prefix > 30:
        raise ValueError(f"/{new_prefix} leaves no usable hosts in classful subnetting "
                         f"(network + broadcast take both addresses). Use /30 or shorter.")

    borrowed = new_prefix - def_prefix                    # subnet bits taken from the host part
    if exclude_zero and borrowed == 1:
        raise ValueError(f"Borrowing 1 bit gives 2^1 - 2 = 0 usable subnets (subnet zero and the "
                         f"all-ones subnet are excluded). Borrow at least 2 bits: /{def_prefix + 2} "
                         f"or longer for Class {cls}.")

    def_mask = prefix_to_mask(def_prefix)
    custom_mask = prefix_to_mask(new_prefix)
    classful_net = ip_int & def_mask                      # e.g. 172.16.0.0

    host_bits = 32 - new_prefix
    num_subnets = 1 << borrowed                           # 2^borrowed
    block = 1 << host_bits                                # addresses per subnet (block size)
    hosts_per_subnet = block - 2                          # minus network & broadcast
    strict = exclude_zero and borrowed >= 2               # 2^n - 2 rule applies

    def name_of(i):
        """Subnet name; with 2^n - 2 the usable ones are numbered 1 .. 2^n - 2."""
        if borrowed == 0:
            return "Network (no subnetting)"
        if not strict:
            return f"Subnet {i + 1}"
        if i == 0:
            return "Subnet 0 (excluded)"
        if i == num_subnets - 1:
            return f"Subnet {i} (excluded)"
        return f"Subnet {i}"

    def row(i):
        r = make_subnet_row(name_of(i), classful_net + i * block, new_prefix, 0)
        r["excluded"] = strict and (i == 0 or i == num_subnets - 1)
        return r

    # which subnet does the user's IP fall in?  (AND with the custom mask)
    ip_net = ip_int & custom_mask
    ip_index = (ip_net - classful_net) >> host_bits       # 0-based subnet number
    ip_row = row(ip_index)

    rows = [row(i) for i in range(min(num_subnets, limit))]   # subnet i starts at net + i * block

    # The "interesting octet": the octet where the subnet bits end -> block size jump
    octet = min((new_prefix - 1) // 8, 3) if new_prefix > 0 else 0
    increment = 256 - ((custom_mask >> (8 * (3 - octet))) & 0xFF)

    if borrowed == 0:
        count_text = "2^0 = 1 (default mask, no subnetting)"
        usable_subnets = 1
    elif strict:
        usable_subnets = num_subnets - 2
        count_text = f"2^{borrowed} - 2 = {usable_subnets:,}"
    else:
        usable_subnets = num_subnets
        count_text = f"2^{borrowed} = {num_subnets:,}"

    where = f"{ip_row['name']}: {ip_row['network']} - {ip_row['broadcast']}"
    if ip_row["excluded"]:
        which = "subnet zero" if ip_index == 0 else "all-ones subnet"
        where += f"  - the {which}, NOT usable with 2^n - 2"

    info = {
        "IP address": int_to_ip(ip_int),
        "Address class": cls,
        "Class range": CLASS_RANGE[cls],
        "Default mask": f"{int_to_ip(def_mask)} (/{def_prefix})",
        "Classful network": f"{int_to_ip(classful_net)}/{def_prefix}",
        "Custom subnet mask": f"{int_to_ip(custom_mask)} (/{new_prefix})",
        "Wildcard mask": int_to_ip(~custom_mask & FULL),
        "Bits borrowed (subnet bits)": borrowed,
        "Host bits remaining": host_bits,
        "Usable subnets": count_text,
        "Usable hosts per subnet": f"2^{host_bits} - 2 = {hosts_per_subnet:,}",
        "Block size / increment": f"{increment} in octet {octet + 1}",
        "Your IP is in": where,
    }

    return {
        "title": f"Classful subnetting of Class {cls} network {int_to_ip(classful_net)}/{def_prefix}",
        "parent": f"{int_to_ip(classful_net)}/{def_prefix}",
        "subnets": rows,
        "free": [],
        "total": num_subnets,
        "usable_subnets": usable_subnets,
        "info": info,
        "ip_subnet": ip_row,
        "ip_index": ip_index,
    }
