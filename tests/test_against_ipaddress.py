"""Cross-check each feature with Python's ipaddress library.
ipaddress is used ONLY here, as an independent reference - never in ipcalc/.
Run from the repo root:  python -m unittest discover tests -v"""
import csv
import ipaddress
import os
import random
import tempfile
import unittest

from ipcalc import core
from ipcalc.f1_validation import parse_address_input, parse_prefix, classify_address, address_type
from ipcalc.f2_network_info import network_info, binary_view
from ipcalc.f3_fixed_subnetting import split_into_n, split_by_hosts
from ipcalc.f4_vlsm import prefix_for_hosts, range_to_blocks, vlsm_design, parse_requirements
from ipcalc.f5_summarization import summarize
from ipcalc.f6_overlap import ip_in_subnet, find_overlaps, verify_plan
from ipcalc.f7_ipv6 import expand_ipv6, compress_ipv6, split_ipv6_prefix
from ipcalc.f8_export import export_txt, export_csv
from ipcalc.classful import classful_subnet

R = random.Random(5)          # fixed seed -> same "random" tests every run


def rand_ip():
    return R.getrandbits(32)


class TestCore(unittest.TestCase):
    def test_ip_roundtrip(self):
        self.assertEqual(core.int_to_ip(core.ip_to_int("192.168.1.1")), "192.168.1.1")

    def test_mask(self):
        self.assertEqual(core.mask_to_prefix(core.ip_to_int("255.255.255.0")), 24)

    def test_all_prefixes(self):
        for p in range(33):
            net = ipaddress.ip_network(f"0.0.0.0/{p}")
            self.assertEqual(core.int_to_ip(core.prefix_to_mask(p)), str(net.netmask))
            self.assertEqual(core.mask_to_prefix(core.prefix_to_mask(p)), p)

    def test_make_subnet_row(self):
        r = core.make_subnet_row("Admin", core.ip_to_int("192.168.0.0"), 26, 50)
        self.assertEqual((r["first"], r["last"], r["broadcast"], r["usable"], r["unused"]),
                         ("192.168.0.1", "192.168.0.62", "192.168.0.63", 62, 12))


# ---------------- Saad: F1, F2, F3, F6 ----------------
class TestF1(unittest.TestCase):
    def test_parse_forms(self):
        for text in ("192.168.10.37/26", "192.168.10.37 255.255.255.192",
                     "192.168.10.37/255.255.255.192", "  192.168.10.37 / 26 "):
            self.assertEqual(parse_address_input(text), (core.ip_to_int("192.168.10.37"), 26))

    def test_parse_prefix_forms(self):
        for t in ("26", "/26", " /26 ", "255.255.255.192"):
            self.assertEqual(parse_prefix(t), 26)

    def test_rejects_bad_input(self):
        bad = ["", "192.168.1/24", "192.168.1.256/24", "192.168.1.1/33", "192.168.1.1",
               "a.b.c.d/8", "192.168.1.1 255.0.255.0", "192.168.1.1/-1", "1.2.3.4.5/8",
               "192.168.1.1 255.255.255.1", "192.168.1.1/２４"]
        for t in bad:
            with self.assertRaises(ValueError, msg=t):
                parse_address_input(t)

    def test_noncontiguous_masks_random(self):
        for _ in range(500):
            m = rand_ip()
            contiguous = format(m, "032b").find("01") == -1
            if contiguous:
                self.assertEqual(parse_prefix(core.int_to_ip(m)), bin(m).count("1"))
            else:
                with self.assertRaises(ValueError):
                    parse_prefix(core.int_to_ip(m))

    def test_class(self):
        cases = {"1.0.0.0": "A", "126.1.1.1": "A", "128.0.0.0": "B", "191.255.0.1": "B",
                 "192.0.0.1": "C", "223.1.1.1": "C", "224.0.0.1": "D", "239.9.9.9": "D",
                 "240.0.0.1": "E", "255.255.255.254": "E"}
        for ip, c in cases.items():
            self.assertEqual(classify_address(core.ip_to_int(ip)), c, ip)

    def test_type_against_ipaddress(self):
        for _ in range(3000):
            n = rand_ip()
            ref = ipaddress.ip_address(n)
            t = address_type(n)
            if ref.is_loopback:
                self.assertEqual(t, "loopback")
            elif ref.is_link_local:
                self.assertEqual(t, "link-local")
            elif ref.is_multicast:
                self.assertEqual(t, "multicast")
            if t == "private":
                self.assertTrue(ref.is_private)
        for ip, t in {"10.1.1.1": "private", "172.16.0.1": "private", "172.31.255.255": "private",
                      "172.32.0.1": "public", "192.168.5.5": "private", "8.8.8.8": "public",
                      "127.0.0.1": "loopback", "169.254.1.1": "link-local"}.items():
            self.assertEqual(address_type(core.ip_to_int(ip)), t, ip)


class TestF2(unittest.TestCase):
    def test_random_networks(self):
        for _ in range(3000):
            n, p = rand_ip(), R.randint(0, 32)
            info = network_info(n, p)
            ref = ipaddress.ip_interface(f"{core.int_to_ip(n)}/{p}").network
            self.assertEqual(info["network"], str(ref.network_address))
            self.assertEqual(info["broadcast"], str(ref.broadcast_address))
            self.assertEqual(info["mask"], str(ref.netmask))
            self.assertEqual(info["wildcard"], str(ref.hostmask))
            self.assertEqual(info["total"], ref.num_addresses)
            hosts = list(ref.hosts()) if p >= 20 else None
            if hosts is not None:
                self.assertEqual(info["usable"], len(hosts))
                self.assertEqual(info["first"], str(hosts[0]))
                self.assertEqual(info["last"], str(hosts[-1]))

    def test_31_32(self):
        i31 = network_info(core.ip_to_int("10.0.0.1"), 31)
        self.assertEqual((i31["first"], i31["last"], i31["usable"]), ("10.0.0.0", "10.0.0.1", 2))
        i32 = network_info(core.ip_to_int("10.0.0.1"), 32)
        self.assertEqual((i32["first"], i32["last"], i32["usable"]), ("10.0.0.1", "10.0.0.1", 1))

    def test_binary(self):
        b = binary_view(core.ip_to_int("192.168.10.37"), 26)
        self.assertEqual(b["address"], "11000000.10101000.00001010.00|100101")
        self.assertEqual(b["mask"], "11111111.11111111.11111111.11|000000")
        self.assertEqual(binary_view(0, 24)["address"], "00000000.00000000.00000000|00000000")


class TestF3(unittest.TestCase):
    def test_split_n_matches_ipaddress(self):
        for _ in range(300):
            p = R.randint(8, 28)
            n = R.randint(1, min(64, 1 << (30 - p)))
            parent = f"{core.int_to_ip(rand_ip())}/{p}"
            plan = split_into_n(parent, n)
            refnet = ipaddress.ip_interface(parent).network
            bits = (n - 1).bit_length()
            ref = list(refnet.subnets(prefixlen_diff=bits))
            self.assertEqual(len(plan["subnets"]), n)
            for row, r in zip(plan["subnets"], ref):
                self.assertEqual(f"{row['network']}/{row['prefix']}", str(r))
                self.assertEqual(row["broadcast"], str(r.broadcast_address))
            self.assertEqual([f"{a}/{b}" for a, b in plan["free"]], [str(x) for x in ref[n:]])
            self.assertEqual(verify_plan(plan), [])

    def test_split_hosts(self):
        plan = split_by_hosts("192.168.1.0/24", 50)
        self.assertEqual(len(plan["subnets"]), 4)
        self.assertTrue(all(r["prefix"] == 26 and r["usable"] >= 50 for r in plan["subnets"]))
        plan = split_by_hosts("10.0.0.0/8", 2)            # 4 million subnets -> capped
        self.assertEqual(plan["total"], 1 << 22)
        self.assertEqual(len(plan["subnets"]), 4096)
        with self.assertRaises(ValueError):
            split_by_hosts("192.168.1.0/24", 300)
        with self.assertRaises(ValueError):
            split_into_n("192.168.1.0/24", 128)           # would need /31


class TestF6(unittest.TestCase):
    def test_membership_random(self):
        for _ in range(3000):
            ip, net, p = rand_ip(), rand_ip(), R.randint(0, 32)
            if R.random() < 0.5:                          # make half of them members
                m = core.prefix_to_mask(p)
                ip = (net & m) | (ip & ~m & core.FULL)
            sub = f"{core.int_to_ip(net)}/{p}"
            ref = ipaddress.ip_address(ip) in ipaddress.ip_interface(sub).network
            self.assertEqual(ip_in_subnet(core.int_to_ip(ip), sub), ref)

    def test_overlaps_random(self):
        for _ in range(300):
            nets = [f"{core.int_to_ip(R.getrandbits(8) << 24)}/{R.randint(4, 12)}" for _ in range(5)]
            refs = [ipaddress.ip_interface(n).network for n in nets]
            expected = [(nets[i], nets[j]) for i in range(5) for j in range(i + 1, 5)
                        if refs[i].overlaps(refs[j])]
            self.assertEqual(find_overlaps(nets), expected)


# ---------------- Wasay: F4, F5, F7, F8 ----------------
class TestF4(unittest.TestCase):
    def test_prefix_for_hosts(self):
        self.assertEqual([prefix_for_hosts(h) for h in (1, 2, 3, 6, 14, 30, 50, 62, 63, 254)],
                         [30, 30, 29, 29, 28, 27, 26, 26, 25, 24])

    def test_range_to_blocks(self):
        for _ in range(1000):
            a, b = sorted((rand_ip(), rand_ip()))
            ref = ipaddress.summarize_address_range(ipaddress.ip_address(a), ipaddress.ip_address(b))
            mine = [f"{core.int_to_ip(s)}/{p}" for s, p in range_to_blocks(a, b)]
            self.assertEqual(mine, [str(x) for x in ref])
        self.assertEqual(range_to_blocks(0, core.FULL), [(0, 0)])

    def test_proposal_example(self):
        plan = vlsm_design("192.168.0.0/24", [("Admin", 50), ("Lab", 25),
                                              ("Server Room", 10), ("WAN link", 2)])
        got = [(r["name"], f"{r['network']}/{r['prefix']}") for r in plan["subnets"]]
        self.assertEqual(got, [("Admin", "192.168.0.0/26"), ("Lab", "192.168.0.64/27"),
                               ("Server Room", "192.168.0.96/28"), ("WAN link", "192.168.0.112/30")])
        self.assertEqual(plan["free"], [("192.168.0.116", 30), ("192.168.0.120", 29),
                                        ("192.168.0.128", 25)])

    def test_random_vlsm_valid(self):
        for _ in range(300):
            reqs = [(f"N{i}", R.randint(1, 500)) for i in range(R.randint(1, 8))]
            parent = f"{core.int_to_ip(rand_ip())}/{R.randint(16, 24)}"
            try:
                plan = vlsm_design(parent, reqs)
            except ValueError:
                continue
            self.assertEqual(verify_plan(plan), [])
            for r in plan["subnets"]:
                self.assertGreaterEqual(r["usable"], r["requested"])
                ipaddress.ip_network(f"{r['network']}/{r['prefix']}")   # strict: must be aligned
            # used + free covers the parent exactly
            sizes = [1 << (32 - r["prefix"]) for r in plan["subnets"]] + [1 << (32 - p) for _, p in plan["free"]]
            self.assertEqual(sum(sizes), ipaddress.ip_interface(parent).network.num_addresses)

    def test_does_not_fit(self):
        with self.assertRaises(ValueError):
            vlsm_design("192.168.0.0/24", [("A", 200), ("B", 100)])

    def test_parse_requirements(self):
        self.assertEqual(parse_requirements("Admin: 50\nServer Room: 10, WAN link 2"),
                         [("Admin", 50), ("Server Room", 10), ("WAN link", 2)])
        with self.assertRaises(ValueError):
            parse_requirements("Admin: fifty")


class TestF5(unittest.TestCase):
    def test_exact(self):
        r = summarize(["192.168.0.0/24", "192.168.1.0/24", "192.168.2.0/24", "192.168.3.0/24"])
        self.assertEqual((r["summary"], r["exact"]), ("192.168.0.0/22", True))

    def test_not_exact(self):
        r = summarize(["192.168.1.0/24", "192.168.2.0/24"])
        self.assertEqual((r["summary"], r["exact"]), ("192.168.0.0/22", False))
        self.assertEqual(r["exact_blocks"], ["192.168.1.0/24", "192.168.2.0/24"])

    def test_random_against_collapse(self):
        for _ in range(500):
            base = rand_ip() & 0xFFFF0000
            nets = [f"{core.int_to_ip(base + (R.randint(0, 255) << 8))}/{R.randint(22, 26)}"
                    for _ in range(R.randint(1, 6))]
            refs = [ipaddress.ip_interface(n).network for n in nets]
            r = summarize(nets)
            collapsed = list(ipaddress.collapse_addresses(refs))
            self.assertEqual(r["exact_blocks"], [str(c) for c in collapsed])
            self.assertEqual(r["exact"], len(collapsed) == 1 and str(collapsed[0]) == r["summary"])
            snet = ipaddress.ip_network(r["summary"])
            self.assertTrue(all(x.subnet_of(snet) for x in refs))
            if snet.prefixlen < 32:        # smallest: neither half alone covers everything
                for half in snet.subnets():
                    self.assertFalse(all(x.subnet_of(half) for x in refs))


class TestF7(unittest.TestCase):
    def test_random_roundtrip(self):
        for _ in range(3000):
            # make lots of zero groups so '::' gets exercised
            groups = [0 if R.random() < 0.5 else R.getrandbits(16) for _ in range(8)]
            n = 0
            for g in groups:
                n = (n << 16) | g
            ref = ipaddress.IPv6Address(n)
            self.assertEqual(expand_ipv6(str(ref)), ref.exploded)
            self.assertEqual(compress_ipv6(ref.exploded), ref.compressed)
            self.assertEqual(compress_ipv6(ref.exploded.upper()), ref.compressed)

    def test_examples(self):
        self.assertEqual(expand_ipv6("2001:db8::1"), "2001:0db8:0000:0000:0000:0000:0000:0001")
        self.assertEqual(compress_ipv6("2001:0db8:0000:0001:0000:0000:0000:0001"), "2001:db8:0:1::1")
        self.assertEqual(compress_ipv6("2001:db8:0:1:1:1:1:1"), "2001:db8:0:1:1:1:1:1")  # single 0 stays
        self.assertEqual(compress_ipv6("::"), "::")
        self.assertEqual(expand_ipv6("::ffff:192.168.1.1"), "0000:0000:0000:0000:0000:ffff:c0a8:0101")
        for bad in ("2001:db8::1::1", "12345::", "1:2:3:4:5:6:7", "1:2:3:4:5:6:7:8:9", "gggg::", ""):
            with self.assertRaises(ValueError, msg=bad):
                expand_ipv6(bad)

    def test_split(self):
        r = split_ipv6_prefix("2001:db8:abcd::/48")
        ref = list(ipaddress.ip_network("2001:db8:abcd::/48").subnets(new_prefix=64))
        self.assertEqual(r["total"], 65536)
        self.assertEqual(r["subnets"], [str(x) for x in ref[:256]])


class TestF8(unittest.TestCase):
    def test_export(self):
        plan = vlsm_design("192.168.0.0/24", [("Admin", 50), ("Lab", 25)])
        with tempfile.TemporaryDirectory() as d:
            t, c = os.path.join(d, "p.txt"), os.path.join(d, "p.csv")
            export_txt(plan, t)
            export_csv(plan, c)
            with open(t, encoding="utf-8") as f:
                text = f.read()
            self.assertIn("192.168.0.0/24", text)
            self.assertIn("Admin", text)
            with open(c, encoding="utf-8") as f:
                rows = list(csv.reader(f))
            self.assertIn(["Admin", "50", "192.168.0.0", "/26", "255.255.255.192", "192.168.0.1",
                           "192.168.0.62", "192.168.0.63", "62", "12"], rows)


# ---------------- Classful A / B / C (instructor's requirement) ----------------
class TestClassful(unittest.TestCase):
    def test_against_ipaddress(self):
        for _ in range(500):
            first = R.choice([R.randint(1, 126), R.randint(128, 191), R.randint(192, 223)])
            ip = (first << 24) | R.getrandbits(24)
            default = 8 if first < 128 else 16 if first < 192 else 24
            p = R.randint(default, 30)
            plan = classful_subnet(core.int_to_ip(ip), f"/{p}", limit=64, exclude_zero=False)
            classnet = ipaddress.ip_interface(f"{core.int_to_ip(ip)}/{default}").network
            ref = classnet.subnets(new_prefix=p)
            for row, r in zip(plan["subnets"], ref):
                self.assertEqual(row["network"], str(r.network_address))
                self.assertEqual(row["broadcast"], str(r.broadcast_address))
                self.assertEqual(row["first"], str(r.network_address + 1))
                self.assertEqual(row["last"], str(r.broadcast_address - 1))
            self.assertEqual(plan["total"], 2 ** (p - default))
            mine = ipaddress.ip_network(f"{plan['ip_subnet']['network']}/{p}")
            self.assertIn(ipaddress.ip_address(ip), mine)

    def test_two_power_n_minus_2(self):
        """Default mode = 2^n - 2: subnet zero and all-ones listed but excluded."""
        for _ in range(300):
            first = R.choice([R.randint(1, 126), R.randint(128, 191), R.randint(192, 223)])
            ip = (first << 24) | R.getrandbits(24)
            default = 8 if first < 128 else 16 if first < 192 else 24
            p = R.randint(default + 2, min(30, default + 10))
            n = p - default
            plan = classful_subnet(core.int_to_ip(ip), f"/{p}", limit=1 << 10)
            self.assertEqual(plan["usable_subnets"], 2 ** n - 2)
            self.assertEqual(plan["info"]["Usable subnets"], f"2^{n} - 2 = {2 ** n - 2:,}")
            rows = plan["subnets"]
            ref = list(ipaddress.ip_interface(f"{core.int_to_ip(ip)}/{default}").network.subnets(new_prefix=p))
            self.assertEqual([r["network"] for r in rows], [str(x.network_address) for x in ref])
            self.assertTrue(rows[0]["excluded"] and rows[-1]["excluded"])
            self.assertFalse(any(r["excluded"] for r in rows[1:-1]))
            self.assertEqual(rows[1]["name"], "Subnet 1")
            self.assertEqual(rows[0]["name"], "Subnet 0 (excluded)")
            self.assertEqual(rows[-2]["name"], f"Subnet {2 ** n - 2}")

    def test_class_c_26_example(self):
        plan = classful_subnet("192.168.10.100", "/26")
        usable = [r["network"] for r in plan["subnets"] if not r["excluded"]]
        self.assertEqual(usable, ["192.168.10.64", "192.168.10.128"])
        self.assertEqual(plan["ip_subnet"]["name"], "Subnet 1")
        modern = classful_subnet("192.168.10.100", "/26", exclude_zero=False)
        self.assertEqual(modern["usable_subnets"], 4)
        self.assertEqual(classful_subnet("192.168.10.1", "/24")["usable_subnets"], 1)

    def test_mask_input(self):
        a = classful_subnet("172.16.45.10", "255.255.240.0")
        b = classful_subnet("172.16.45.10", "/20")
        self.assertEqual(a["subnets"], b["subnets"])
        self.assertEqual(a["info"]["Custom subnet mask"], "255.255.240.0 (/20)")
        self.assertEqual(a["ip_subnet"]["network"], "172.16.32.0")

    def test_errors(self):
        for ip, p in [("192.168.1.1", "/20"), ("10.0.0.1", "/7"), ("127.0.0.1", "/24"),
                      ("224.0.0.1", "/24"), ("250.0.0.1", "/24"), ("0.1.1.1", "/16"),
                      ("192.168.1.1", "/31"), ("192.168.1.1", "255.255.0.255"), ("192.168.1.1", ""),
                      ("192.168.1.1", "/25"), ("172.16.0.1", "/17"), ("10.0.0.1", "/9")]:
            with self.assertRaises(ValueError, msg=(ip, p)):
                classful_subnet(ip, p)


if __name__ == "__main__":
    unittest.main()
