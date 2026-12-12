import ipaddress
import itertools
import random
import re
import time
import unittest
from rr.exclude import apply_drops, apply_excludes, regex_names, wildcard_witness
from rr.match import Matcher, parse_probe
from rr.merge import merge, tag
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

    def test_a_regex_that_only_matches_subdomains_without_spelling_the_suffix_is_caught_by_the_probe(self):
        gone = Rule(S, "foo.com")
        regex = Rule(R, r"^[a-z-]+\.fo+\.com$")          # not foo.com itself, and "foo.com" is nowhere in it
        out = run([regex], [gone])
        self.assertEqual(out.still_matched, ((gone, regex),))
        self.assertEqual(out.witnesses[gone, regex], "rr-excluded.foo.com")

    def test_every_piece_of_a_cut_network_keeps_all_of_its_origins(self):
        both = ("upstream/x/one", "upstream/y/two")
        out = apply_excludes({Rule(C4, "10.0.0.0/8"): both}, [Rule(C4, "10.1.0.0/16")])
        self.assertEqual(len(out.rules), 8)
        self.assertEqual(set(out.rules.values()), {both})

    def test_a_network_is_cut_out_of_both_spellings_and_every_piece_keeps_its_own(self):
        out = run([Rule(C4, "10.0.0.0/15"), Rule(C4, "10.8.0.0/16", True), Rule(C6, "2001:db8::/32", True)],
                  [Rule(C4, "10.0.0.0/16"), Rule(C4, "10.8.0.0/17")])
        self.assertEqual(list(out.rules), [Rule(C4, "10.1.0.0/16"), Rule(C4, "10.8.128.0/17", True),
                                           Rule(C6, "2001:db8::/32", True)])
        self.assertEqual((out.removed, out.unused), (2, ()))

    def test_whether_an_exclusion_line_says_no_resolve_makes_no_difference(self):
        rules = [Rule(C4, "10.0.0.0/15"), Rule(C4, "10.8.0.0/16", True), Rule(C6, "2001:db8::/32"),
                 Rule(Kind.IP_ASN, "13335"), Rule(Kind.IP_ASN, "62041", True)]
        plain = [Rule(C4, "10.0.0.0/8"), Rule(C6, "2001:db8::/33"), Rule(Kind.IP_ASN, "13335"),
                 Rule(Kind.IP_ASN, "62041"), Rule(Kind.IP_ASN, "1"), Rule(C4, "192.0.2.0/24")]
        literal = [Rule(line.kind, line.value, True) for line in plain]
        self.assertEqual(list(run(rules, plain).rules), [Rule(C6, "2001:db8:8000::/33")])
        self.assertEqual(run(rules, literal).rules, run(rules, plain).rules)
        self.assertEqual(run(rules, [*plain, *literal]).rules, run(rules, plain).rules)
        self.assertEqual((run(rules, plain).removed, run(rules, literal).removed), (5, 5))
        # A line that removed nothing is reported the way it was written.
        self.assertEqual(run(rules, plain).unused, (Rule(Kind.IP_ASN, "1"), Rule(C4, "192.0.2.0/24")))
        self.assertEqual(run(rules, literal).unused, (Rule(Kind.IP_ASN, "1", True), Rule(C4, "192.0.2.0/24", True)))

    def test_a_no_resolve_piece_that_a_resolving_one_now_covers_goes_and_leaves_its_origin(self):
        # Before the cut the /8 reaches beyond the /9. After it, it says nothing the /9 does not.
        rules = {Rule(C4, "10.0.0.0/8", True): ("upstream/x/wide",), Rule(C4, "10.0.0.0/9"): ("upstream/x/half",)}
        out = apply_excludes(rules, [Rule(C4, "10.128.0.0/9")])
        self.assertEqual(out.rules, {Rule(C4, "10.0.0.0/9"): ("upstream/x/half", "upstream/x/wide")})
        # A resolving piece is never dropped for a no-resolve one: it matches requests the other does not.
        rules = {Rule(C4, "10.0.0.0/8"): ("upstream/x/wide",), Rule(C4, "10.128.0.0/10", True): ("upstream/x/part",),
                 Rule(C4, "11.0.0.0/8", True): ("upstream/x/other",)}
        out = apply_excludes(rules, [Rule(C4, "10.0.0.0/9")])
        self.assertEqual(out.rules, {Rule(C4, "10.128.0.0/9"): ("upstream/x/part", "upstream/x/wide"),
                                     Rule(C4, "11.0.0.0/8", True): ("upstream/x/other",)})

    def test_random_cuts_leave_exactly_the_addresses_outside_the_excluded_networks_in_each_spelling(self):
        chance = random.Random(20261130)
        base = ipaddress.ip_network("10.0.0.0/21")

        def network():
            prefix = chance.randint(base.prefixlen, 30)
            offset = chance.randrange(base.num_addresses) >> (32 - prefix) << (32 - prefix)
            return ipaddress.ip_network((int(base.network_address) + offset, prefix))

        def addresses(rules, *, resolving_only=False):
            found = set()
            for rule in rules:
                if not (resolving_only and rule.no_resolve):
                    net = ipaddress.ip_network(rule.value)
                    found.update(range(int(net.network_address), int(net.broadcast_address) + 1))
            return found

        for _round in range(300):
            rules = merge([tag([Rule(C4, str(network()), chance.random() < 0.5)
                                for _rule in range(chance.randint(1, 12))], X)])
            holes = [Rule(C4, str(network()), chance.random() < 0.5) for _hole in range(chance.randint(1, 4))]
            out = apply_excludes(rules, holes)
            with self.subTest(rules=list(map(str, rules)), holes=list(map(str, holes))):
                gone = addresses(holes)
                self.assertEqual(addresses(out.rules), addresses(rules) - gone)
                self.assertEqual(addresses(out.rules, resolving_only=True),
                                 addresses(rules, resolving_only=True) - gone)
                resolving = [ipaddress.ip_network(rule.value) for rule in out.rules if not rule.no_resolve]
                self.assertFalse([rule for rule in out.rules if rule.no_resolve
                                  and any(ipaddress.ip_network(rule.value).subnet_of(net) for net in resolving)])

    def test_many_exclusions_on_a_large_set_stay_fast(self):
        rules = [Rule(S, f"site{n}.example.com") for n in range(100_000)]
        excludes = [Rule(S, f"site{n}.example.com") for n in range(0, 100_000, 100)]
        started = time.monotonic()
        out = run(rules, excludes)
        self.assertEqual(len(out.rules), 99_000)
        self.assertLess(time.monotonic() - started, 5)


def host_is_under(host, suffix):
    return host == suffix or host.endswith("." + suffix)


class WildcardAgainstASuffixTest(unittest.TestCase):
    """Whether a DOMAIN-WILDCARD rule matches at least one host an excluded suffix covers: decided, not guessed."""

    def assert_witness(self, pattern, suffix):
        witness = wildcard_witness(pattern, suffix)
        self.assertIsNotNone(witness, (pattern, suffix))
        self.assertEqual(parse_probe(witness), witness)                       # a host name that can exist
        self.assertTrue(host_is_under(witness, suffix), witness)
        self.assertEqual(Matcher([Rule(W, pattern)]).hits(witness), (Rule(W, pattern),))
        return witness

    def test_a_wildcard_that_never_spells_the_suffix_is_still_found(self):
        self.assertEqual(self.assert_witness("*.img.*.sendibm?.com", "sendibm1.com"), "a.img.a.sendibm1.com")
        self.assertEqual(self.assert_witness("cdn.fo?.com", "foo.com"), "cdn.foo.com")
        self.assertEqual(self.assert_witness("cdn-*.foo.com", "foo.com"), "cdn-a.foo.com")
        self.assertEqual(self.assert_witness("*foo.com", "foo.com"), "foo.com")
        self.assertEqual(self.assert_witness("?.?oo.*", "foo.com"), "a.foo.com")
        # The star may also swallow the excluded name itself.
        self.assertEqual(self.assert_witness("notfoo.*", "foo.com"), "notfoo.foo.com")

    def test_a_wildcard_that_only_matches_other_names_is_not(self):
        for pattern, suffix in [("*.notfoo.com", "foo.com"), ("notfoo.c?m", "foo.com"), ("?foo.com", "foo.com"),
                                ("*-foo.com", "foo.com"), ("*.foo.com.cn", "foo.com"), ("foo.com", "a.foo.com"),
                                ("*.fo?.org", "foo.com"), ("cdn.*.foo.co", "foo.com")]:
            with self.subTest(pattern=pattern, suffix=suffix):
                self.assertIsNone(wildcard_witness(pattern, suffix))

    def test_a_witness_is_a_name_that_can_exist(self):
        # 64 characters before the suffix cannot be one label, but they can be two.
        witness = self.assert_witness("?" * 64 + ".foo.com", "foo.com")
        self.assertLessEqual(max(len(label) for label in witness.split(".")), 63)
        self.assertIsNone(wildcard_witness("a" * 64 + ".foo.com", "foo.com"))      # one label of 64: no such host
        self.assertIsNone(wildcard_witness("*." + "a.b" * 90 + ".foo.com", "foo.com"))   # longer than 253 in all
        self.assertIsNone(wildcard_witness("*-.foo.com", "foo.com"))               # a label cannot end with '-'
        self.assertEqual(self.assert_witness("*-?.foo.com", "foo.com"), "a-a.foo.com")

    def test_agrees_with_the_matcher_on_every_small_case(self):
        # Random small patterns over a tiny alphabet, so that hits and misses both happen often.
        # Every host name that could be a witness is tried: the decision must be the same.
        chance = random.Random(20261129)
        letters = "ab-."
        labels = ["a", "b", "ab", "a-b", "ba"]
        prefixes = [""] + ["".join(chars) + "." for size in range(1, 6)
                           for chars in itertools.product(letters, repeat=size)]
        prefixes = [prefix for prefix in prefixes if is_host_name(prefix + "a")]     # whole labels only
        decided = {True: 0, False: 0}
        for _round in range(400):
            pattern = "".join(chance.choice("ab-.*?*?") for _char in range(chance.randint(1, 5)))
            suffix = ".".join(chance.choice(labels) for _label in range(chance.randint(1, 2)))
            matcher = Matcher([Rule(W, pattern)])
            covered = [prefix + suffix for prefix in prefixes if matcher.hits(prefix + suffix)]
            witness = wildcard_witness(pattern, suffix)
            decided[witness is not None] += 1
            with self.subTest(pattern=pattern, suffix=suffix):
                self.assertEqual(witness is not None, bool(covered), covered[:3])
                if witness is not None:
                    self.assertTrue(is_host_name(witness) and host_is_under(witness, suffix), witness)
                    self.assertTrue(matcher.hits(witness), witness)
        self.assertGreater(min(decided.values()), 40, decided)                 # both answers were exercised

    def test_random_hosts_under_the_suffix_are_never_matched_when_the_answer_is_no(self):
        chance = random.Random(7)
        tried = 0
        while tried < 200:
            pattern = "".join(chance.choice("abc-.*?") for _char in range(chance.randint(2, 9)))
            suffix = chance.choice(["foo.com", "a.b.c", "c-a.cc"])
            if wildcard_witness(pattern, suffix) is not None:
                continue
            tried += 1
            matcher = Matcher([Rule(W, pattern)])
            for _host in range(40):
                labels = ["".join(chance.choice("abc-") for _char in range(chance.randint(1, 4)))
                          for _label in range(chance.randint(0, 3))]
                host = ".".join([*labels, suffix])
                if is_host_name(host):
                    self.assertEqual(matcher.hits(host), (), (pattern, host))


def is_host_name(text):
    try:
        return parse_probe(text) == text
    except ValueError:
        return False


class WildcardsAfterAnExclusionTest(unittest.TestCase):
    def test_a_wildcard_left_behind_fails_like_a_keyword_does(self):
        gone = Rule(S, "sendibm1.com")
        wildcard = Rule(W, "*.img.*.sendibm?.com")
        out = run([wildcard, Rule(W, "*.notsendibm1.com"), Rule(S, "example.org")], [gone])
        self.assertEqual(out.still_matched, ((gone, wildcard),))
        self.assertEqual(out.witnesses[gone, wildcard], "a.img.a.sendibm1.com")
        self.assertEqual(out.unused, (gone,))            # the line removed nothing, and it did not take effect either

    def test_a_wildcard_is_no_longer_blamed_for_merely_spelling_the_suffix(self):
        # 'foo.com' is written in the pattern, but every name it matches ends in .foo.com.cn.
        out = run([Rule(W, "*.foo.com.cn")], [Rule(S, "foo.com")])
        self.assertEqual(out.still_matched, ())

    def test_every_pair_has_a_host_name_to_show_when_one_is_known(self):
        gone = Rule(S, "foo.com")
        wider, keyword, wildcard = Rule(S, "com"), Rule(K, "foo"), Rule(W, "cdn.fo?.com")
        out = run([wider, keyword, wildcard], [gone])
        self.assertEqual(out.witnesses, {(gone, wider): "foo.com", (gone, keyword): "foo.com",
                                         (gone, wildcard): "cdn.foo.com"})


class RegexesAfterAnExclusionTest(unittest.TestCase):
    """A regular expression fails a build only with a host name to show for it."""

    def test_a_name_under_the_suffix_is_found_from_the_way_the_expression_is_written(self):
        gone = Rule(S, "foo.com")
        for pattern in (r"^cdn[0-9]+\.foo\.com$", r"^(img|cdn)\.(foo|bar)\.com$", r"^cdn\.fo{2}\.com$",
                        r"(?i)^CDN\.FOO\.COM$", r"(\w+)-static-[0-9]+\.foo\.com$", r"-edge[1-3]?\.foo\.com$",
                        r"^(?:a|b)?x\d{2,3}[.](?P<site>foo)\.com$", r"^[^.]+-[A-Za-z0-9]\.foo\.com$"):
            with self.subTest(pattern=pattern):
                regex = Rule(R, pattern)
                out = run([regex], [gone])
                self.assertEqual(out.still_matched, ((gone, regex),))
                witness = out.witnesses[gone, regex]
                self.assertTrue(is_host_name(witness) and host_is_under(witness, "foo.com"), witness)
                self.assertEqual(Matcher([regex]).hits(witness), (regex,), witness)

    def test_spelling_the_suffix_is_not_enough(self):
        # 'foo.com' is written in each of them, but no name they match is under foo.com.
        for pattern in (r"^cdn\.foo\.com\.cn$", r"(^|\.)foo\.com\.hk$", r"^(foo\.com|bar\.net)\.cn$"):
            with self.subTest(pattern=pattern):
                out = run([Rule(S, "foo.com"), Rule(R, pattern)], [Rule(S, "foo.com")])
                self.assertEqual(out.still_matched, ())
                self.assertEqual(out.unverified, ((Kind.DOMAIN_REGEX, 1, 1),))      # said, not failed

    def test_an_expression_that_cannot_be_read_is_left_to_the_report(self):
        # A lookahead, a backreference, a class with a class in it, text that is no expression at all.
        for pattern in (r"^(?=cdn)[a-z]+\d\.foo\.com$", r"^(a)\1\.foo\.com$", r"^[[:alpha:]]+\d\.foo\.com$",
                        r"^cdn(\.foo\.com$", r"^cdn)\.foo\.com$", "^cdn\\"):
            with self.subTest(pattern=pattern):
                out = run([Rule(R, pattern)], [Rule(S, "foo.com")])
                self.assertEqual(out.still_matched, ())
                self.assertEqual(out.unverified, ((Kind.DOMAIN_REGEX, 1, 1),))

    def test_real_shapes_are_read(self):
        # Shapes taken from the upstream lists: each gives at least one name the expression matches.
        for pattern in (r"(^|\.)18tv[1-5]\.com$", r"(^|\.)2024(3[0-9]|4[0-9]|6[0-9]|7[0-9])\.xyz$",
                        r"(^|\.)783([a-z][a-z]?)?\.tv$", r"(\w+)-static-[0-9]+\.cdntogo\.net$",
                        r"(^|\.)69bag[0-1][1-9]?\.com$"):
            with self.subTest(pattern=pattern):
                names = regex_names(Rule(R, pattern))
                self.assertTrue(names)
                for name in names:
                    self.assertTrue(is_host_name(name), name)
                    self.assertTrue(re.search(pattern, name), name)

    def test_many_alternatives_do_not_blow_up(self):
        started = time.perf_counter()
        names = regex_names(Rule(R, r"^" + r"(a|b|c|d|e|f|g|h)?" * 40 + r"\.foo\.com$"))
        self.assertLess(time.perf_counter() - started, 1.0)
        self.assertLessEqual(len(names), 100)

    def test_repetitions_within_repetitions_do_not_blow_up(self):
        started = time.perf_counter()
        deep = "^" + "(" * 8 + "a" + "{63})" * 8 + r"\.foo\.com$"      # 63 ** 8 letters, were it written out
        self.assertEqual(regex_names(Rule(R, deep)), ())
        self.assertLess(time.perf_counter() - started, 1.0)


class UnverifiableTest(unittest.TestCase):
    """What cannot be checked offline is said out loud; it is never silently counted as fine."""

    # The lookahead keeps the probe out and is beyond what the sampler reads.
    ASN, REGEX = Rule(Kind.IP_ASN, "62041"), Rule(R, r"^(?=img|cdn)[a-z]+\.(foo|bar)\.com$")

    def test_networks_excluded_while_as_numbers_remain(self):
        out = run([Rule(C4, "91.108.4.0/22"), self.ASN, Rule(Kind.IP_ASN, "59930")],
                  [Rule(C4, "91.108.4.0/24"), Rule(C6, "2001:db8::/32"), Rule(S, "example.com")])
        self.assertEqual(out.unverified, ((Kind.IP_ASN, 2, 2),))        # two network lines, two IP-ASN rules left

    def test_domains_excluded_while_regular_expressions_remain(self):
        out = run([Rule(S, "foo.com"), self.REGEX, self.ASN], [Rule(S, "foo.com"), Rule(D, "x.foo.com")])
        self.assertEqual(out.still_matched, ())                         # no name could be found for it
        self.assertEqual(out.unverified, ((Kind.DOMAIN_REGEX, 2, 1),))

    def test_domains_or_networks_excluded_while_logical_rules_remain(self):
        logical = Rule(Kind.AND, "((DOMAIN-SUFFIX,foo.com),(DEST-PORT,443))")
        # A logical rule can nest a domain condition or a network condition: either kind of line is in doubt.
        self.assertEqual(run([Rule(S, "foo.com"), logical], [Rule(S, "foo.com")]).unverified, ((Kind.AND, 1, 1),))
        self.assertEqual(run([Rule(C4, "10.0.0.0/8"), logical], [Rule(C4, "10.0.0.0/8")]).unverified,
                         ((Kind.AND, 1, 1),))

    def test_domains_excluded_while_url_patterns_remain(self):
        url = Rule(Kind.URL_REGEX, r"^https://cdn\.foo\.com/")
        self.assertEqual(run([Rule(S, "foo.com"), url], [Rule(S, "foo.com")]).unverified, ((Kind.URL_REGEX, 1, 1),))
        self.assertEqual(run([Rule(C4, "10.0.0.0/8"), url], [Rule(C4, "10.0.0.0/8")]).unverified, ())

    def test_suffixes_excluded_while_keywords_remain(self):
        # Every keyword matches some name under every suffix (cdn.foo.com here), so it cannot fail the build.
        out = run([Rule(S, "foo.com"), Rule(K, "cdn")], [Rule(S, "foo.com"), Rule(D, "x.foo.com")])
        self.assertEqual(out.still_matched, ())
        self.assertEqual(out.unverified, ((Kind.DOMAIN_KEYWORD, 1, 1),))    # the suffix line only
        # An exact domain is one name: a keyword either matches it, which fails, or it does not.
        self.assertEqual(run([Rule(K, "cdn")], [Rule(D, "x.foo.com")]).unverified, ())

    def test_an_as_number_left_in_either_spelling_is_reported(self):
        out = run([Rule(C4, "91.108.4.0/22"), Rule(Kind.IP_ASN, "62041", True)], [Rule(C4, "91.108.4.0/24")])
        self.assertEqual(out.unverified, ((Kind.IP_ASN, 1, 1),))

    def test_nothing_is_reported_when_the_kinds_do_not_meet(self):
        self.assertEqual(run([self.ASN, self.REGEX], [Rule(K, "foo")]).unverified, ())
        self.assertEqual(run([self.ASN], [Rule(S, "foo.com")]).unverified, ())
        self.assertEqual(run([self.REGEX], [Rule(C4, "10.0.0.0/8")]).unverified, ())
        # A rule that is itself excluded is not left, so there is nothing to wonder about.
        self.assertEqual(run([self.ASN, Rule(C4, "10.0.0.0/8")], [self.ASN, Rule(C4, "10.0.0.0/8")]).unverified, ())


class DropTest(unittest.TestCase):
    """custom/drop/: only the rule written the same goes, and nothing is checked afterwards."""

    def test_a_suffix_line_takes_only_itself_never_the_rules_under_it(self):
        rules = [Rule(S, "cn"), Rule(S, "com.cn"), Rule(S, "baidu.cn"), Rule(D, "www.gov.cn"), Rule(D, "cn"),
                 Rule(K, "cn"), Rule(R, r"^.+\.awsdns-cn-[0-9]+\.cn$")]
        out = apply_drops(tag(rules, X), [Rule(S, "cn")])
        self.assertEqual(list(out.rules), rules[1:])        # what is under it, and other kinds, stay
        self.assertEqual((out.removed, out.unused), (1, ()))
        self.assertEqual(out.rules[Rule(S, "baidu.cn")], (X,))

    def test_an_ip_rule_goes_in_either_spelling_and_a_network_is_never_cut(self):
        rules = [Rule(C4, "10.0.0.0/8", True), Rule(C4, "10.1.0.0/16"), Rule(C6, "2001:db8::/32"),
                 Rule(Kind.IP_ASN, "13335"), Rule(Kind.IP_ASN, "62041", True)]
        lines = [Rule(C4, "10.0.0.0/8"), Rule(C6, "2001:db8::/33"), Rule(Kind.IP_ASN, "13335", True),
                 Rule(Kind.IP_ASN, "62041")]
        out = apply_drops(tag(rules, X), lines)
        # 10.1.0.0/16 lies inside the dropped /8 and stays whole; a /33 is not the /32 written in the set.
        # (In a build the merge comes first and has usually folded such a network into the /8 already.)
        self.assertEqual(list(out.rules), [Rule(C4, "10.1.0.0/16"), Rule(C6, "2001:db8::/32")])
        self.assertEqual((out.removed, out.unused), (3, (Rule(C6, "2001:db8::/33"),)))

    def test_lines_that_removed_nothing_are_reported_once_as_written(self):
        out = apply_drops(tag([Rule(K, "foo"), Rule(S, "foo.com")], X),
                          [Rule(S, "a.foo.com"), Rule(K, "foo"), Rule(C4, "192.0.2.0/24", True),
                           Rule(S, "a.foo.com")])
        self.assertEqual(list(out.rules), [Rule(S, "foo.com")])
        self.assertEqual(out.unused, (Rule(S, "a.foo.com"), Rule(C4, "192.0.2.0/24", True)))
