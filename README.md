# IP Calculator for Subnet Design (CS3001, Group 5)

Saad (24K-0589) and Abdul Wasay (24K-0744)

## How to run
Requires Python 3.8+ with Tkinter (included with the python.org installer on Windows).

Open the repository folder (the one containing main.py) in VS Code or a terminal, then:
```
python main.py                                  # open the GUI
python -m unittest discover tests -v            # run the cross-check tests
```

## GUI tabs
| Tab                        | What it does                                                         |
|----------------------------|----------------------------------------------------------------------|
| Classful A / B / C         | User enters an IP and the network prefix (/n or mask). Shows class, default mask, custom subnet mask, bits borrowed, usable subnets (2^n - 2 by default: subnet zero and all-ones shown greyed out; a checkbox switches to 2^n), hosts per subnet (2^h - 2), and every subnet's network, first/last host and broadcast. The user's subnet is highlighted. |
| Network Info (F1, F2)      | Validation, class, address type, network/broadcast/wildcard, host range, binary view |
| Fixed-length (F3)          | Split into N equal subnets, or into subnets of at least H hosts      |
| VLSM (F4)                  | Named host requirements -> largest-first plan + free space           |
| Summarization (F5)         | Summary route, and whether it is exact or a larger covering block    |
| Overlap / Membership (F6)  | Is an IP in a subnet? Do any subnets overlap?                        |
| IPv6 (F7)                  | Expand/compress (RFC 5952), divide a prefix into /64s                |
| Export buttons (F8)        | Save any subnet table as TXT or CSV                                  |

## Who owns what
| File                          | Feature                              | Owner  |
|-------------------------------|--------------------------------------|--------|
| ipcalc/core.py                | shared helpers + row format          | shared |
| ipcalc/classful.py            | Class A/B/C subnetting (instructor)  | both   |
| ipcalc/f1_validation.py       | F1                                   | Saad   |
| ipcalc/f2_network_info.py     | F2                                   | Saad   |
| ipcalc/f3_fixed_subnetting.py | F3                                   | Saad   |
| ipcalc/f6_overlap.py          | F6                                   | Saad   |
| ipcalc/f4_vlsm.py             | F4                                   | Wasay  |
| ipcalc/f5_summarization.py    | F5                                   | Wasay  |
| ipcalc/f7_ipv6.py             | F7                                   | Wasay  |
| ipcalc/f8_export.py           | F8                                   | Wasay  |
| gui.py                        | Tkinter window                       | both   |
| tests/test_against_ipaddress.py | cross-check with `ipaddress`       | both   |

## Who calls whom (arrows = "imports from")
- Every f*.py  -> core.py
- f2, classful -> f1 (classify_address, parse_prefix)
- f3, f4, classful -> core.make_subnet_row   (same row format)
- f5           -> f4.range_to_blocks
- f6           -> core helpers only
- f7           -> nothing (own 128-bit helpers)
- f8           -> reads the "plan" dict made by f3, f4 or classful
- gui.py       -> every module

## Rules (keep these)
1. Only edit your own files. Need a change in core.py? Message the other person first.
2. Logic functions RETURN data. They never print() or input().
3. Bad input -> raise ValueError("clear message"). The GUI shows it in the status bar.
4. Every function that makes a subnet table returns the PLAN format below.
5. All calculations use our own bit operations (AND, OR, NOT, shifts) on integers.
   The `ipaddress` module is used ONLY in tests/ to cross-check our results.

## Row format (one subnet)
{"name", "requested", "network", "prefix", "mask",
 "first", "last", "broadcast", "usable", "unused"}

## Plan format (classful, F3 and F4 return this; F6 and F8 read it)
{"parent": "192.168.0.0/24", "subnets": [row, row, ...], "free": [("192.168.0.128", 25), ...],
 "title": "...", "info": {"label": value, ...}, "total": number of subnets}
(`total` can be larger than len(subnets): big tables are capped so the GUI stays fast.)
