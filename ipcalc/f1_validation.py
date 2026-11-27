"""F1 - IPv4 input validation and classification.  OWNER: Saad"""
from .core import ip_to_int, int_to_ip, mask_to_prefix, prefix_to_mask


def parse_prefix(text: str) -> int:
    """
    The network prefix typed by the user. Accepts any of:
        '26'   '/26'   '255.255.255.192'
    Returns the prefix length (0-32). Raises ValueError for bad input
    or a non-contiguous mask such as 255.0.255.0.
    CALLED BY: parse_address_input, classful, gui
    """
    text = text.strip()
    if text.startswith("/"):
        text = text[1:].strip()
    if not text:
        raise ValueError("Please enter a network prefix (e.g. /26) or a mask (e.g. 255.255.255.192)")

    if "." in text:                                  # dotted-decimal mask
        mask = ip_to_int(text)
        try:
            return mask_to_prefix(mask)
        except ValueError:
            raise ValueError(f"'{text}' is not a valid subnet mask: the 1-bits must be contiguous "
                             f"(binary {to_binary(mask)})")

    if not (text.isascii() and text.isdigit()):
        raise ValueError(f"'{text}' is not a valid prefix. Use a number from 0 to 32, e.g. /24")
    prefix = int(text)
    prefix_to_mask(prefix)                            # raises if outside 0-32
    return prefix


def parse_address_input(text: str):
    """
    Accept '192.168.10.37/26'  OR  '192.168.10.37 255.255.255.192'
    (also '192.168.10.37/255.255.255.192').
    Returns (ip_int, prefix). Raises ValueError for bad input / non-contiguous mask.
    CALLED BY: f2, f4 (parent input), gui
    """
    text = text.strip()
    if not text:
        raise ValueError("Please enter an IP address")

    if "/" in text:
        addr, pre = text.split("/", 1)
    elif len(text.split()) == 2:
        addr, pre = text.split()
    else:
        raise ValueError("Give the address with a prefix, e.g. 192.168.10.37/26 "
                         "or 192.168.10.37 255.255.255.192")

    return ip_to_int(addr), parse_prefix(pre)


def classify_address(ip_int: int) -> str:
    """
    Return 'A', 'B', 'C', 'D' or 'E' from the first octet. CALLED BY: f2, gui
    Classful rule (RFC 791) = look at the leading bits of the first octet:
        0xxxxxxx -> A (0-127)      10xxxxxx -> B (128-191)   110xxxxx -> C (192-223)
        1110xxxx -> D (224-239)    1111xxxx -> E (240-255)
    0.x.x.x and 127.x.x.x are in class A space but reserved, so usable
    class A is 1-126 (address_type() reports them as special).
    """
    first = (ip_int >> 24) & 0xFF
    if first & 0x80 == 0:       # 0xxxxxxx
        return "A"
    if first & 0xC0 == 0x80:    # 10xxxxxx
        return "B"
    if first & 0xE0 == 0xC0:    # 110xxxxx
        return "C"
    if first & 0xF0 == 0xE0:    # 1110xxxx
        return "D"
    return "E"                  # 1111xxxx


def _in_block(ip_int: int, net: str, prefix: int) -> bool:
    mask = prefix_to_mask(prefix)
    return (ip_int & mask) == (ip_to_int(net) & mask)


def address_type(ip_int: int) -> str:
    """
    'private' (RFC 1918), 'loopback', 'link-local' or 'public',
    plus the other special blocks so nothing is mislabelled as public.
    CALLED BY: f2, gui
    """
    if ip_int == 0xFFFFFFFF:
        return "limited broadcast"
    if _in_block(ip_int, "0.0.0.0", 8):
        return "this network (reserved)"
    if _in_block(ip_int, "127.0.0.0", 8):
        return "loopback"
    if _in_block(ip_int, "169.254.0.0", 16):
        return "link-local"
    if (_in_block(ip_int, "10.0.0.0", 8) or _in_block(ip_int, "172.16.0.0", 12)
            or _in_block(ip_int, "192.168.0.0", 16)):
        return "private"
    if _in_block(ip_int, "224.0.0.0", 4):
        return "multicast"
    if _in_block(ip_int, "240.0.0.0", 4):
        return "reserved (class E)"
    return "public"


def to_binary(n: int) -> str:
    """32-bit number -> '11000000.10101000.00000001.00000001'"""
    bits = format(n, "032b")
    return ".".join(bits[i:i + 8] for i in range(0, 32, 8))


def describe(ip_int: int, prefix: int) -> dict:
    """Everything F1 knows about one address. CALLED BY: gui"""
    return {
        "address": int_to_ip(ip_int),
        "prefix": prefix,
        "mask": int_to_ip(prefix_to_mask(prefix)),
        "class": classify_address(ip_int),
        "type": address_type(ip_int),
    }
