import ipaddress
import random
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


def N(kind, value):
    return Rule(kind, value, True)


class NoResolveTest(unittest.TestCase):
    """A union keeps whatever matches more requests. A rule that resolves matches every request
    the no-resolve rule of the same network does, and those whose host name has to be looked up."""

    def test_of_the_two_spellings_of_one_network_the_resolving_one_stays_with_both_origins(self):
        merged = merge([tag([N(C4, "10.0.0.0/8"), N(C6, "2001:db8::/32")], X),
                        tag([Rule(C4, "10.0.0.0/8"), Rule(C6, "2001:db8::/32")], Y)])
        self.assertEqual(merged, {Rule(C4, "10.0.0.0/8"): (X, Y), Rule(C6, "2001:db8::/32"): (X, Y)})

    def test_networks_are_collapsed_within_one_spelling_only(self):
        merged = merge([tag([Rule(C4, "10.0.0.0/25"), N(C4, "10.0.2.0/25")], X),
                        tag([N(C4, "10.0.0.128/25"), N(C4, "10.0.2.128/25"), Rule(C4, "10.0.1.0/25")], Y)])
        self.assertEqual(list(merged.items()), [
            (Rule(C4, "10.0.0.0/25"), (X,)),               # its neighbour does not resolve: they stay two rules
            (N(C4, "10.0.0.128/25"), (Y,)),
            (Rule(C4, "10.0.1.0/25"), (Y,)),
            (N(C4, "10.0.2.0/24"), (X, Y))])

    def test_a_no_resolve_network_inside_a_resolving_one_is_redundant_and_its_origin_is_kept(self):
        merged = merge([tag([Rule(C4, "10.0.0.0/8")], X),
                        tag([N(C4, "10.1.0.0/16"), N(C4, "10.2.0.0/16"), N(C4, "11.0.0.0/8")], Y)])
        self.assertEqual(merged, {Rule(C4, "10.0.0.0/8"): (X, Y), N(C4, "11.0.0.0/8"): (Y,)})

    def test_it_is_redundant_too_when_only_the_collapsed_resolving_networks_cover_it(self):
        merged = merge([tag([Rule(C4, "10.0.0.0/25")], X), tag([Rule(C4, "10.0.0.128/25")], Y),
                        tag([N(C4, "10.0.0.64/26"), N(C4, "10.0.0.128/26")], "upstream/z/three")])
        self.assertEqual(merged, {Rule(C4, "10.0.0.0/24"): (X, Y, "upstream/z/three")})

    def test_a_no_resolve_network_that_reaches_beyond_the_resolving_ones_stays_whole(self):
        merged = merge([tag([Rule(C4, "10.1.0.0/16")], X), tag([N(C4, "10.0.0.0/8")], Y)])
        self.assertEqual(merged, {N(C4, "10.0.0.0/8"): (Y,), Rule(C4, "10.1.0.0/16"): (X,)})

    def test_of_the_two_spellings_of_one_as_number_the_resolving_one_stays(self):
        asn = Kind.IP_ASN
        merged = merge([tag([N(asn, "13335"), N(asn, "62041")], X), tag([Rule(asn, "13335")], Y)])
        self.assertEqual(merged, {Rule(asn, "13335"): (X, Y), N(asn, "62041"): (X,)})

    def test_merging_what_was_merged_changes_nothing(self):
        once = merge([tag([Rule(C4, "10.0.0.0/9"), N(C4, "10.0.0.0/8"), N(C4, "10.200.0.0/16")], X)])
        self.assertEqual(list(merge([once]).items()), list(once.items()))

    def covered(self, rules, family, *, resolving_only):
        """Every address of the test range that a rule of this family matches."""
        found = set()
        for rule in rules:
            if rule.kind is family and not (resolving_only and rule.no_resolve):
                network = ipaddress.ip_network(rule.value)
                found.update(range(int(network.network_address), int(network.broadcast_address) + 1))
        return found

    def test_random_networks_in_both_spellings_cover_exactly_the_same_addresses_afterwards(self):
        chance = random.Random(20261129)
        bases = {C4: (ipaddress.ip_network("10.0.0.0/20"), 32), C6: (ipaddress.ip_network("2001:db8::/116"), 128)}
        names = [X, Y, "upstream/z/three"]
        for _round in range(300):
            parts = [{} for _name in names]
            for _rule in range(chance.randint(1, 30)):
                family = chance.choice((C4, C6))
                base, bits = bases[family]
                prefix = chance.randint(base.prefixlen, bits)
                offset = chance.randrange(base.num_addresses) >> (bits - prefix) << (bits - prefix)
                network = ipaddress.ip_network((int(base.network_address) + offset, prefix))
                rule = Rule(family, str(network), chance.random() < 0.5)
                index = chance.randrange(len(names))
                parts[index][rule] = (names[index],)
            before = [rule for part in parts for rule in part]
            merged = merge(parts)
            with self.subTest(before=sorted(map(str, before))):
                for family in (C4, C6):
                    # What a request with a known address matches, and what one with only a host name does.
                    for resolving_only in (False, True):
                        self.assertEqual(self.covered(merged, family, resolving_only=resolving_only),
                                         self.covered(before, family, resolving_only=resolving_only))
                    resolving = [ipaddress.ip_network(rule.value) for rule in merged
                                 if rule.kind is family and not rule.no_resolve]
                    literal = [ipaddress.ip_network(rule.value) for rule in merged
                               if rule.kind is family and rule.no_resolve]
                    # Each spelling is as short as it can be, and no no-resolve network says what a resolving one does.
                    self.assertEqual(sorted(resolving), list(ipaddress.collapse_addresses(resolving)))
                    self.assertEqual(sorted(literal), list(ipaddress.collapse_addresses(literal)))
                    self.assertFalse([(inner, outer) for inner in literal for outer in resolving
                                      if inner.subnet_of(outer)])
                # No origin is lost: whatever a list contributed is covered by a rule that names the list.
                for part in parts:
                    for rule, (name,) in part.items():
                        network = ipaddress.ip_network(rule.value)
                        holders = [kept for kept, origins in merged.items()
                                   if kept.kind is rule.kind and name in origins
                                   and network.subnet_of(ipaddress.ip_network(kept.value))
                                   and (rule.no_resolve or not kept.no_resolve)]
                        self.assertTrue(holders, rule)
                self.assertEqual(list(merge([merged]).items()), list(merged.items()))
