"""F7 - IPv6 prefix handling.  OWNER: Wasay
No dependency on core.py (IPv4 helpers). Uses its own 128-bit helpers."""

FULL128 = (1 << 128) - 1
HEX = set("0123456789abcdefABCDEF")


def _v4_tail_to_groups(text: str) -> list:
    """'192.168.1.1' at the end of an IPv6 address -> two 16-bit groups."""
    parts = text.split(".")
    if len(parts) != 4 or not all(p.isascii() and p.isdigit() and int(p) <= 255 for p in parts):
        raise ValueError(f"'{text}' is not a valid embedded IPv4 address")
    a, b, c, d = (int(p) for p in parts)
    return [(a << 8) | b, (c << 8) | d]


def _parse_groups(part: str) -> list:
    if part == "":
        return []
    groups = []
    pieces = part.split(":")
    for i, g in enumerate(pieces):
        if "." in g and i == len(pieces) - 1:
            groups += _v4_tail_to_groups(g)
            continue
        if not (1 <= len(g) <= 4) or not set(g) <= HEX:
            raise ValueError(f"'{g}' is not a valid IPv6 group (1-4 hex digits)")
        groups.append(int(g, 16))
    return groups


def ipv6_to_int(text: str) -> int:
    """'2001:db8::1' -> 128-bit integer. ValueError if bad."""
    text = text.strip()
    if not text:
        raise ValueError("Please enter an IPv6 address")
    if text.count("::") > 1:
        raise ValueError("'::' can appear only once in an IPv6 address")

    if "::" in text:
        left, right = text.split("::")
        lg, rg = _parse_groups(left), _parse_groups(right)
        missing = 8 - len(lg) - len(rg)
        if missing < 1:
            raise ValueError("Too many groups for '::' to stand for")
        groups = lg + [0] * missing + rg
    else:
        groups = _parse_groups(text)
        if len(groups) != 8:
            raise ValueError(f"An IPv6 address has 8 groups, this one has {len(groups)}")

    n = 0
    for g in groups:
        n = (n << 16) | g
    return n


def _groups(n: int) -> list:
    return [(n >> (16 * (7 - i))) & 0xFFFF for i in range(8)]


def int_to_ipv6_full(n: int) -> str:
    return ":".join(f"{g:04x}" for g in _groups(n))


def int_to_ipv6_short(n: int) -> str:
    """
    RFC 5952 rules:
      - lowercase, leading zeros in each group removed
      - the LONGEST run of 2+ zero groups becomes '::' (first one if tied)
      - a single zero group is NOT shortened to '::'
    """
    g = _groups(n)
    best_start, best_len = -1, 0
    i = 0
    while i < 8:
        if g[i] == 0:
            j = i
            while j < 8 and g[j] == 0:
                j += 1
            if j - i > best_len:
                best_start, best_len = i, j - i
            i = j
        else:
            i += 1

    hexes = [f"{x:x}" for x in g]
    if best_len < 2:
        return ":".join(hexes)
    left = ":".join(hexes[:best_start])
    right = ":".join(hexes[best_start + best_len:])
    return f"{left}::{right}"


def expand_ipv6(text: str) -> str:
    """'2001:db8::1' -> full 8-group form. CALLED BY: gui"""
    return int_to_ipv6_full(ipv6_to_int(text))


def compress_ipv6(text: str) -> str:
    """Full form -> shortest form (RFC 5952). CALLED BY: gui"""
    return int_to_ipv6_short(ipv6_to_int(text))


def parse_ipv6_prefix(text: str):
    """'2001:db8:abcd::/48' -> (network_int, prefix)"""
    if "/" not in text:
        raise ValueError("Use the form address/prefix, e.g. 2001:db8:abcd::/48")
    addr, pre = text.strip().split("/", 1)
    pre = pre.strip()
    if not (pre.isascii() and pre.isdigit()) or not 0 <= int(pre) <= 128:
        raise ValueError("IPv6 prefix must be a number from 0 to 128")
    p = int(pre)
    mask = (FULL128 << (128 - p)) & FULL128
    return ipv6_to_int(addr) & mask, p


def split_ipv6_prefix(prefix_text: str, new_prefix: int = 64, limit: int = 256) -> dict:
    """
    '2001:db8:abcd::/48' -> the /64 subnets inside it.
    Use 'limit' so the GUI does not freeze (a /48 has 65,536 /64s).
    Returns {"parent", "new_prefix", "total", "subnets": [str, ...]}. CALLED BY: gui
    """
    net, p = parse_ipv6_prefix(prefix_text)
    if not p <= new_prefix <= 128:
        raise ValueError(f"New prefix must be between /{p} and /128")
    total = 1 << (new_prefix - p)
    step = 1 << (128 - new_prefix)
    subnets = [f"{int_to_ipv6_short(net + i * step)}/{new_prefix}" for i in range(min(total, limit))]
    return {
        "parent": f"{int_to_ipv6_short(net)}/{p}",
        "new_prefix": new_prefix,
        "bits_borrowed": new_prefix - p,
        "total": total,
        "subnets": subnets,
    }
