"""F6 - Overlap and membership checking.  OWNER: Saad"""
from .core import FULL, ip_to_int, parse_cidr, prefix_to_mask


def _range(subnet: str):
    """'a.b.c.d/p' -> (first_int, last_int) of the whole block."""
    ip, p = parse_cidr(subnet)
    mask = prefix_to_mask(p)
    start = ip & mask
    return start, start | (~mask & FULL)


def ip_in_subnet(ip: str, subnet: str) -> bool:
    """
    Is this IP inside this 'a.b.c.d/p' subnet? CALLED BY: gui
    Same test a router does: (IP AND mask) == (network AND mask)
    """
    ip_int = ip_to_int(ip)
    net, p = parse_cidr(subnet)
    mask = prefix_to_mask(p)
    return (ip_int & mask) == (net & mask)


def find_overlaps(subnets: list) -> list:
    """
    Given ['a/p', 'b/p', ...] return the list of overlapping pairs. CALLED BY: gui, tests
    Two blocks overlap if  startA <= endB  and  startB <= endA.
    (With CIDR blocks that always means one is inside the other.)
    """
    items = [(s.strip(), _range(s)) for s in subnets if s.strip()]
    pairs = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            (a, (sa, ea)), (b, (sb, eb)) = items[i], items[j]
            if sa <= eb and sb <= ea:
                pairs.append((a, b))
    return pairs


def verify_plan(plan: dict) -> list:
    """
    Run find_overlaps on a plan from f3 or f4. Empty list = good. CALLED BY: gui
    Also flags any subnet that falls outside the parent network.
    """
    nets = [f"{r['network']}/{r['prefix']}" for r in plan["subnets"]]
    problems = find_overlaps(nets)
    ps, pe = _range(plan["parent"])
    for n in nets:
        s, e = _range(n)
        if s < ps or e > pe:
            problems.append((n, f"outside parent {plan['parent']}"))
    return problems
