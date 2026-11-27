"""F2 - Network information calculator.  OWNER: Saad"""
from .core import FULL, int_to_ip, prefix_to_mask
from .f1_validation import classify_address, address_type


def network_info(ip_int: int, prefix: int) -> dict:
    """
    Return: network, broadcast, wildcard, first host, last host,
    total addresses, usable hosts. Handle /31 and /32.
    CALLED BY: gui, classful
    """
    mask = prefix_to_mask(prefix)
    wildcard = ~mask & FULL               # NOT mask = host part
    network = ip_int & mask               # AND clears the host bits
    broadcast = network | wildcard        # OR sets all host bits to 1
    total = 1 << (32 - prefix)            # 2^(host bits)

    if prefix == 32:                      # a single host route
        first = last = network
        usable = 1
        note = "/32 is a single host address (host route)."
    elif prefix == 31:                    # RFC 3021 point-to-point link
        first, last = network, broadcast
        usable = 2
        note = "/31 point-to-point link (RFC 3021): both addresses are usable, no broadcast."
    else:
        first, last = network + 1, broadcast - 1
        usable = total - 2
        note = ""

    return {
        "address": int_to_ip(ip_int),
        "prefix": prefix,
        "cidr": f"{int_to_ip(network)}/{prefix}",
        "mask": int_to_ip(mask),
        "wildcard": int_to_ip(wildcard),
        "network": int_to_ip(network),
        "broadcast": int_to_ip(broadcast),
        "first": int_to_ip(first),
        "last": int_to_ip(last),
        "total": total,
        "usable": usable,
        "class": classify_address(ip_int),
        "type": address_type(ip_int),
        "note": note,
    }


def _binary_marked(n: int, prefix: int) -> str:
    """Dotted binary with '|' at the network/host boundary."""
    bits = format(n, "032b")
    out = ""
    for i, b in enumerate(bits):
        if i == prefix and 0 < prefix < 32:
            out += "|"
        elif i > 0 and i % 8 == 0:
            out += "."
        out += b
    return out


def binary_view(ip_int: int, prefix: int) -> dict:
    """Address, mask, network in binary with the network/host boundary marked. CALLED BY: gui"""
    mask = prefix_to_mask(prefix)
    network = ip_int & mask
    return {
        "address": _binary_marked(ip_int, prefix),
        "mask": _binary_marked(mask, prefix),
        "network": _binary_marked(network, prefix),
        "broadcast": _binary_marked(network | (~mask & FULL), prefix),
    }
