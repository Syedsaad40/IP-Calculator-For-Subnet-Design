"""F5 - Route summarization (supernetting).  OWNER: Wasay"""
from .core import FULL, parse_cidr, int_to_ip, prefix_to_mask
from .f4_vlsm import range_to_blocks


def summarize(networks: list) -> dict:
    """
    networks: ['192.168.0.0/24', '192.168.1.0/24', ...]
    Returns {"summary": "192.168.0.0/23", "exact": True/False, ...}.
    exact=False means the summary also covers extra addresses.
    CALLED BY: gui

    Method: the summary prefix = number of leading bits that the lowest
    address and the highest address have in common (XOR them, the first
    1-bit is where they start to differ).
    """
    nets = [n.strip() for n in networks if n.strip()]
    if len(nets) < 1:
        raise ValueError("Enter at least one network")

    ranges, inputs = [], []
    for text in nets:
        ip, p = parse_cidr(text)
        mask = prefix_to_mask(p)
        start = ip & mask
        ranges.append((start, start | (~mask & FULL)))
        inputs.append(f"{int_to_ip(start)}/{p}")

    low = min(s for s, _ in ranges)
    high = max(e for _, e in ranges)

    common = 32 - (low ^ high).bit_length()       # leading bits in common
    smask = prefix_to_mask(common)
    snet = low & smask
    ssize = 1 << (32 - common)

    # merge overlapping / touching ranges to count what is really covered
    merged = []
    for s, e in sorted(ranges):
        if merged and s <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    covered = sum(e - s + 1 for s, e in merged)

    # exact list of blocks for the same address space (best possible aggregation)
    exact_blocks = []
    for s, e in merged:
        exact_blocks += [f"{int_to_ip(b)}/{p}" for b, p in range_to_blocks(s, e)]

    gaps = [(merged[i][1] + 1, merged[i + 1][0] - 1) for i in range(len(merged) - 1)]
    return {
        "summary": f"{int_to_ip(snet)}/{common}",
        "mask": int_to_ip(smask),
        "exact": covered == ssize,
        "covered": covered,
        "summary_size": ssize,
        "extra": ssize - covered,
        "contiguous": len(merged) == 1,
        "gaps": [f"{int_to_ip(a)} - {int_to_ip(b)}" for a, b in gaps],
        "exact_blocks": exact_blocks,
        "inputs": inputs,
    }
