import time
import unittest
from rr.exclude import apply_excludes
from rr.merge import tag
from rr.model import Kind, Rule

D, S, K, W, R = Kind.DOMAIN, Kind.DOMAIN_SUFFIX, Kind.DOMAIN_KEYWORD, Kind.DOMAIN_WILDCARD, Kind.DOMAIN_REGEX
C4, C6 = Kind.IP_CIDR, Kind.IP_CIDR6
X = "upstream/x/one"


def run(rules, excludes):
    return apply_excludes(tag(rules, X), excludes)


class ExcludeTest(unittest.TestCase):
    def test_a_suffix_takes_its_subdomain_rules_and_its_exact_rule_with_it(self):
        out = run([Rule(S, "foo.com"), Rule(S, "a.foo.com"), Rule(D, "foo.com"), Rule(D, "x.y.foo.com"),
                   Rule(S, "notfoo.com"), Rule(K, "bar")], [Rule(S, "foo.com")])
        self.assertEqual(list(out.rules), [Rule(S, "notfoo.com"), Rule(K, "bar")])
        self.assertEqual((out.removed, out.unused, out.still_matched), (4, (), ()))

    def test_what_still_covers_an_excluded_suffix_is_named(self):
        gone = Rule(S, "foo.com")
        left = [Rule(S, "com"), Rule(K, "foo"), Rule(W, "cdn-*.foo.com"), Rule(R, r"^cdn[0-9]+\.foo\.com$")]
        out = run([gone, Rule(R, r"(^|\.)notfoo\.com$"), *left], [gone])
        self.assertEqual(out.still_matched, tuple((gone, rule) for rule in left))

    def test_excluding_an_exact_domain_only_removes_that_rule(self):
        out = run([Rule(D, "foo.com"), Rule(D, "a.foo.com"), Rule(S, "foo.com")], [Rule(D, "foo.com")])
        self.assertEqual(list(out.rules), [Rule(D, "a.foo.com"), Rule(S, "foo.com")])
        self.assertEqual(out.still_matched, ((Rule(D, "foo.com"), Rule(S, "foo.com")),))

    def test_a_network_is_cut_out_of_a_larger_one_and_the_pieces_keep_the_origin(self):
        out = run([Rule(C4, "10.0.0.0/8")], [Rule(C4, "10.1.0.0/16")])
        self.assertEqual(sorted(rule.value for rule in out.rules), sorted([
            "10.0.0.0/16", "10.2.0.0/15", "10.4.0.0/14", "10.8.0.0/13",
            "10.16.0.0/12", "10.32.0.0/11", "10.64.0.0/10", "10.128.0.0/9"]))
        self.assertEqual(set(out.rules.values()), {(X,)})
        self.assertEqual((out.removed, out.still_matched), (1, ()))

    def test_a_network_swallows_the_smaller_ones_inside_it(self):
        out = run([Rule(C4, "10.1.0.0/16"), Rule(C4, "10.2.0.0/16"), Rule(C4, "11.0.0.0/8")],
                  [Rule(C4, "10.0.0.0/8")])
        self.assertEqual(list(out.rules), [Rule(C4, "11.0.0.0/8")])
        self.assertEqual(out.removed, 2)

    def test_address_families_do_not_touch_each_other(self):
        out = run([Rule(C4, "10.0.0.0/8"), Rule(C6, "2001:db8::/32")], [Rule(C6, "2001:db8::/33")])
        self.assertEqual(list(out.rules), [Rule(C4, "10.0.0.0/8"), Rule(C6, "2001:db8:8000::/33")])

    def test_other_kinds_are_removed_when_written_the_same_and_misses_are_reported(self):
        out = run([Rule(K, "foo"), Rule(Kind.PROCESS_NAME, "Telegram")],
                  [Rule(K, "foo"), Rule(K, "nope"), Rule(S, "absent.com"), Rule(C4, "192.0.2.0/24")])
        self.assertEqual(list(out.rules), [Rule(Kind.PROCESS_NAME, "Telegram")])
        self.assertEqual(out.unused, (Rule(K, "nope"), Rule(S, "absent.com"), Rule(C4, "192.0.2.0/24")))

    def test_a_regex_that_names_a_hyphenated_domain_is_caught(self):
        gone = Rule(S, "my-site.com")
        regex = Rule(R, r"^cdn[0-9]+\.my-site\.com$")        # the hyphen is not escaped, the dots are
        out = run([gone, regex, Rule(R, r"^cdn\.not-my-site\.com$")], [gone])
        self.assertEqual(out.still_matched, ((gone, regex),))

    def test_a_line_is_unused_only_when_it_touches_none_of_the_given_rules(self):
        out = run([Rule(S, "x.a.foo.com"), Rule(C4, "10.1.2.0/24")],
                  [Rule(S, "foo.com"), Rule(S, "a.foo.com"), Rule(C4, "10.0.0.0/8"), Rule(C4, "10.1.0.0/16")])
        self.assertEqual((list(out.rules), out.removed, out.unused), ([], 2, ()))

    def test_a_piece_that_lands_on_an_existing_network_keeps_both_origins(self):
        rules = {Rule(C4, "10.0.0.0/8"): ("upstream/x/wide",), Rule(C4, "10.0.0.0/9"): ("upstream/x/half",)}
        out = apply_excludes(rules, [Rule(C4, "10.128.0.0/9")])
        self.assertEqual(out.rules, {Rule(C4, "10.0.0.0/9"): ("upstream/x/half", "upstream/x/wide")})
        self.assertEqual(out.removed, 1)

    def test_many_exclusions_on_a_large_set_stay_fast(self):
        rules = [Rule(S, f"site{n}.example.com") for n in range(100_000)]
        excludes = [Rule(S, f"site{n}.example.com") for n in range(0, 100_000, 100)]
        started = time.monotonic()
        out = run(rules, excludes)
        self.assertEqual(len(out.rules), 99_000)
        self.assertLess(time.monotonic() - started, 5)
