import unittest
from rr.merge import merge, tag
from rr.model import Kind, Rule

D, S, C4, C6 = Kind.DOMAIN, Kind.DOMAIN_SUFFIX, Kind.IP_CIDR, Kind.IP_CIDR6
X, Y = "upstream/x/one", "upstream/y/two"


class MergeTest(unittest.TestCase):
    def test_union_keeps_every_origin_and_orders_like_sort_rules(self):
        a = tag([Rule(S, "a.com"), Rule(C4, "10.0.0.0/25")], X)
        b = tag([Rule(S, "a.com"), Rule(D, "b.com"), Rule(C4, "10.0.0.128/25")], Y)
        merged = merge([a, b])
        self.assertEqual(list(merged.items()), [
            (Rule(D, "b.com"), (Y,)),
            (Rule(S, "a.com"), (X, Y)),
            (Rule(C4, "10.0.0.0/24"), (X, Y))])          # two adjacent /25 became one /24

    def test_overlapping_networks_are_absorbed_and_others_left_alone(self):
        merged = merge([tag([Rule(C4, "10.0.0.0/8")], X),
                        tag([Rule(C4, "10.1.0.0/16"), Rule(C4, "192.168.0.0/24")], Y)])
        self.assertEqual(merged, {Rule(C4, "10.0.0.0/8"): (X, Y), Rule(C4, "192.168.0.0/24"): (Y,)})

    def test_ipv6_is_collapsed_separately_from_ipv4(self):
        merged = merge([tag([Rule(C6, "2001:db8::/33"), Rule(C4, "10.0.0.0/9")], X),
                        tag([Rule(C6, "2001:db8:8000::/33"), Rule(C4, "10.128.0.0/9")], Y)])
        self.assertEqual(merged, {Rule(C4, "10.0.0.0/8"): (X, Y), Rule(C6, "2001:db8::/32"): (X, Y)})

    def test_domains_covered_by_a_suffix_are_not_pruned(self):
        rules = [Rule(S, "foo.com"), Rule(D, "a.foo.com"), Rule(S, "b.foo.com")]
        self.assertEqual(len(merge([tag(rules, X)])), 3)

    def test_the_order_of_the_parts_does_not_matter(self):
        a = tag([Rule(S, "a.com"), Rule(C4, "10.0.0.0/25")], X)
        b = tag([Rule(S, "a.com"), Rule(C4, "10.0.0.128/25")], Y)
        self.assertEqual(list(merge([a, b]).items()), list(merge([b, a]).items()))
