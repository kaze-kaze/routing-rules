import pathlib
import tempfile
import unittest
from rr.custom import Custom
from rr.layers import build_layers
from rr.model import Kind, Rule, RuleSet, sort_rules
from rr.rawlayer import BuildError, RawLayer
from rr.recipes import load_recipes
from rr.standard import load_standard

S, C4 = Kind.DOMAIN_SUFFIX, Kind.IP_CIDR
LICENSES = {"v": "MIT", "d": "NONE", "s": "AGPL-3.0"}
UPSTREAM = '''
[draft]
folder_priority = []
generic = []
groups = []
ads = []
region_cn = "upstream/v/geolocation-cn"
region_global = "upstream/v/geolocation-!cn"
'''
STREAMING = '''
[folder]
title = "流媒体与影音"

[bundle.streaming]
services = "global"
members = ["upstream/v/category-entertainment"]
without = ["upstream/v/category-games"]
match = ["www.netflix.com"]
no_match = ["www.bilibili.com"]

[bundle.streaming-cn]
services = "cn"

[bundle.streaming-us]
members = ["upstream/s/ip/stream_us", "streaming/netflix"]

[service.netflix]
region = "global"
sources = ["upstream/v/netflix", "upstream/d/media/netflix"]

[service.bilibili]
region = "cn"
sources = ["upstream/v/bilibili"]
'''
LISTS = {
    "upstream/v/netflix": ["DOMAIN-SUFFIX,netflix.com", "DOMAIN-SUFFIX,nflxvideo.net"],
    "upstream/d/media/netflix": ["DOMAIN-SUFFIX,netflix.com", "IP-CIDR,45.57.0.0/17", "USER-AGENT,Argo*"],
    "upstream/v/bilibili": ["DOMAIN-SUFFIX,bilibili.com"],
    "upstream/v/category-entertainment": ["DOMAIN-SUFFIX,netflix.com", "DOMAIN-SUFFIX,stray.example",
                                          "DOMAIN-SUFFIX,steampowered.com"],
    "upstream/v/category-games": ["DOMAIN-SUFFIX,steampowered.com"],
    "upstream/s/ip/stream_us": [],                      # an upstream list that is empty today
}
NETFLIX_FROM = "upstream/d/media/netflix, upstream/v/netflix"
FORMER_NETFLIX = STREAMING.replace("[service.netflix]\n", '[service.netflix]\nformerly = ["misc/netflix"]\n')


def raw_layer(lists):
    rulesets = tuple(RuleSet(name=name, source=name.split("/")[1], origin=name.removeprefix("upstream/"),
                             rules=load_standard("\n".join(lines), name))
                     for name, lines in sorted(lists.items()) if lines)
    return RawLayer(rulesets=rulesets, empty=tuple(sorted(name for name, lines in lists.items() if not lines)))


class LayersTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.rules = pathlib.Path(self._tmp.name) / "rules"
        self.addCleanup(self._tmp.cleanup)
        self.rules.mkdir()

    def build(self, streaming=STREAMING, lists=LISTS, add=None, exclude=None, upstream=UPSTREAM, drop=None):
        (self.rules / "upstream.toml").write_text(upstream, encoding="utf-8")
        (self.rules / "streaming.toml").write_text(streaming, encoding="utf-8")
        layers = build_layers(raw_layer(lists), load_recipes(self.rules),
                              Custom(add=add or {}, exclude=exclude or {}, drop=drop or {}), LICENSES)
        return layers, {built.ruleset.name: built for built in layers.built}

    def test_a_service_is_the_union_of_its_sources(self):
        layers, by = self.build()
        self.assertEqual([built.ruleset.name for built in layers.built], [
            "streaming/bilibili", "streaming/netflix", "streaming/streaming",
            "streaming/streaming-cn", "streaming/streaming-us"])
        netflix = by["streaming/netflix"]
        self.assertEqual(netflix.ruleset.rules, sort_rules([
            Rule(S, "netflix.com"), Rule(S, "nflxvideo.net"), Rule(C4, "45.57.0.0/17"),
            Rule(Kind.USER_AGENT, "Argo*")]))
        self.assertEqual((netflix.ruleset.layer, netflix.ruleset.source, netflix.ruleset.credits),
                         ("merged", "", (("d", "NONE"), ("v", "MIT"))))
        self.assertEqual(netflix.origins[Rule(S, "netflix.com")],
                         ("upstream/d/media/netflix", "upstream/v/netflix"))
        self.assertEqual((netflix.folder, netflix.region, netflix.members, netflix.excluded),
                         ("streaming", "global", ("upstream/d/media/netflix", "upstream/v/netflix"), 0))
        self.assertEqual((layers.unused_excludes, layers.leaks), ((), ()))

    def test_opting_out_of_selection_by_region_preserves_explicit_and_raw_members(self):
        streaming = FORMER_NETFLIX.replace("[service.netflix]\n", "[service.netflix]\nauto_bundle = false\n")
        _, by = self.build(streaming)
        self.assertEqual(by["streaming/netflix"].region, "global")
        self.assertNotIn("streaming/netflix", by["streaming/streaming"].members)
        self.assertEqual({rule.value for rule in by["streaming/streaming"].ruleset.rules},
                         {"netflix.com", "stray.example"})
        self.assertEqual(by["streaming/streaming-us"].ruleset.rules, by["streaming/netflix"].ruleset.rules)
        self.assertEqual(by["misc/netflix"].ruleset.rules, by["streaming/netflix"].ruleset.rules)

    def test_a_bundle_takes_services_by_region_and_lists_minus_without(self):
        _layers, by = self.build()
        main = by["streaming/streaming"]
        self.assertEqual([rule.value for rule in main.ruleset.rules],
                         ["netflix.com", "nflxvideo.net", "stray.example", "45.57.0.0/17", "Argo*"])
        self.assertEqual(main.origins[Rule(S, "stray.example")], ("upstream/v/category-entertainment",))
        self.assertEqual(main.origins[Rule(S, "netflix.com")], (
            "upstream/d/media/netflix", "upstream/v/category-entertainment", "upstream/v/netflix"))
        self.assertEqual((main.ruleset.layer, main.region, main.members),
                         ("bundle", "global", ("streaming/netflix", "upstream/v/category-entertainment")))
        cn = by["streaming/streaming-cn"]
        self.assertEqual((cn.ruleset.rules, cn.region, cn.members),
                         ((Rule(S, "bilibili.com"),), "cn", ("streaming/bilibili",)))

    def test_an_empty_upstream_list_may_be_referenced(self):
        _layers, by = self.build()
        us = by["streaming/streaming-us"]
        self.assertEqual(us.ruleset.rules, by["streaming/netflix"].ruleset.rules)
        self.assertEqual((us.region, us.members), (None, ("streaming/netflix", "upstream/s/ip/stream_us")))

    def test_a_list_that_is_gone_names_the_file_the_rule_set_and_the_list(self):
        lists = {name: lines for name, lines in LISTS.items() if name != "upstream/v/bilibili"}
        with self.assertRaises(BuildError) as cm:
            self.build(lists=lists)
        self.assertIn("rules/streaming.toml: streaming/bilibili: unknown list upstream/v/bilibili",
                      str(cm.exception))

    def test_an_upstream_list_nobody_placed_is_an_error(self):
        lists = {**LISTS, "upstream/v/newcomer": ["DOMAIN,a.example"]}
        with self.assertRaises(BuildError) as cm:
            self.build(lists=lists)
        self.assertIn("1 upstream list(s) are not placed: upstream/v/newcomer", str(cm.exception))
        self.assertIn("python3 -m rr draft", str(cm.exception))
        self.build(lists=lists, upstream=UPSTREAM + '\n[[keep]]\nmatch = ["upstream/v/new*"]\nwhy = "test"\n')

    def test_an_empty_result_is_an_error(self):
        streaming = STREAMING + '\n[service.ghost]\nregion = "none"\nsources = ["upstream/s/ip/stream_us"]\n'
        with self.assertRaisesRegex(BuildError, "streaming/ghost is empty"):
            self.build(streaming=streaming)

    def test_bundles_may_contain_bundles_but_not_each_other(self):
        nested = STREAMING.replace('members = ["upstream/s/ip/stream_us", "streaming/netflix"]',
                                   'members = ["upstream/s/ip/stream_us", "streaming/streaming-cn"]')
        _layers, by = self.build(streaming=nested)
        self.assertEqual(by["streaming/streaming-us"].ruleset.rules, (Rule(S, "bilibili.com"),))
        looped = nested.replace('[bundle.streaming-cn]\nservices = "cn"',
                                '[bundle.streaming-cn]\nmembers = ["streaming/streaming-us"]')
        with self.assertRaisesRegex(BuildError, "bundle cycle: .*streaming/streaming-cn"):
            self.build(streaming=looped)

    def test_failed_assertions_are_all_reported_with_the_rule_and_where_it_comes_from(self):
        broken = STREAMING.replace('match = ["www.netflix.com"]', 'match = ["www.hulu.com"]') \
                          .replace('no_match = ["www.bilibili.com"]', 'no_match = ["x.nflxvideo.net"]')
        with self.assertRaises(BuildError) as cm:
            self.build(streaming=broken)
        self.assertIn("streaming/streaming: must match 'www.hulu.com' but no rule does", str(cm.exception))
        self.assertIn("streaming/streaming: must not match 'x.nflxvideo.net' but DOMAIN-SUFFIX,nflxvideo.net "
                      "does (from upstream/v/netflix)", str(cm.exception))

    def test_custom_rules_are_a_source_and_exclusions_come_after_the_merge(self):
        layers, by = self.build(
            add={"streaming/netflix": (Rule(S, "fast.example"),)},
            exclude={"streaming/netflix": (Rule(S, "nflxvideo.net"), Rule(S, "absent.example")),
                     "streaming/streaming": (Rule(S, "stray.example"),)})
        netflix = by["streaming/netflix"]
        self.assertEqual([rule.value for rule in netflix.ruleset.rules],
                         ["fast.example", "netflix.com", "45.57.0.0/17", "Argo*"])
        self.assertEqual(netflix.origins[Rule(S, "fast.example")], ("custom/add/streaming/netflix",))
        self.assertEqual(netflix.ruleset.credits, (("custom", "AGPL-3.0"), ("d", "NONE"), ("v", "MIT")))
        self.assertEqual((netflix.excluded, netflix.members), (
            1, ("custom/add/streaming/netflix", "upstream/d/media/netflix", "upstream/v/netflix")))
        # The exclusion on the service is carried into the bundle; the bundle's own comes on top.
        self.assertEqual([rule.value for rule in by["streaming/streaming"].ruleset.rules],
                         ["fast.example", "netflix.com", "45.57.0.0/17", "Argo*"])
        self.assertEqual(layers.unused_excludes, (("streaming/netflix", "DOMAIN-SUFFIX,absent.example"),))
        self.assertEqual(layers.leaks, ())

    def test_a_former_name_copies_the_finished_service_without_joining_its_old_bundle(self):
        (self.rules / "misc.toml").write_text('''
[folder]
title = "其他"

[bundle.misc]
services = "global"
members = ["upstream/v/bilibili"]
''', encoding="utf-8")
        lists = {**LISTS, "upstream/v/netflix": LISTS["upstream/v/netflix"] + ["DOMAIN,mark.example"]}
        layers, by = self.build(
            streaming=FORMER_NETFLIX, lists=lists,
            upstream=UPSTREAM + '\n[markers]\ndrop = ["DOMAIN,mark.example"]\n',
            add={"streaming/netflix": (Rule(S, "fast.example"),)},
            drop={"streaming/netflix": (Rule(Kind.USER_AGENT, "Argo*"),)},
            exclude={"streaming/netflix": (Rule(S, "nflxvideo.net"), Rule(S, "absent.example"))})
        old, current = by["misc/netflix"], by["streaming/netflix"]
        self.assertEqual((old.folder, old.ruleset.layer, old.alias_of), ("misc", "merged", "streaming/netflix"))
        self.assertIsNone(current.alias_of)
        self.assertEqual([rule.value for rule in old.ruleset.rules], ["fast.example", "netflix.com", "45.57.0.0/17"])
        self.assertEqual(old.ruleset.rules, current.ruleset.rules)
        self.assertEqual(old.ruleset.credits, current.ruleset.credits)
        self.assertEqual(old.origins, current.origins)
        self.assertEqual(old.members, current.members)
        self.assertEqual((old.excluded, old.markers_dropped), (2, 1))
        self.assertEqual(layers.unused_excludes, (("streaming/netflix", "DOMAIN-SUFFIX,absent.example"),))
        self.assertEqual(by["misc/misc"].members, ("upstream/v/bilibili",))
        self.assertEqual(by["misc/misc"].ruleset.rules, (Rule(S, "bilibili.com"),))
        self.assertEqual(by["streaming/streaming"].members,
                         ("streaming/netflix", "upstream/v/category-entertainment"))

    def test_a_former_name_cannot_be_a_bundle_member_or_a_custom_target(self):
        streaming = FORMER_NETFLIX.replace('"streaming/netflix"]', '"misc/netflix"]')
        custom = {"misc/netflix": (Rule(S, "nflxvideo.net"),)}
        with self.assertRaises(BuildError) as cm:
            self.build(streaming=streaming, add=custom, exclude=custom, drop=custom)
        self.assertEqual(str(cm.exception).splitlines(), [
            "rules/streaming.toml: streaming/streaming-us: unknown rule set misc/netflix",
            "custom/add/misc/netflix.list: no rule set named misc/netflix",
            "custom/exclude/misc/netflix.list: no rule set named misc/netflix",
            "custom/drop/misc/netflix.list: no rule set named misc/netflix"])

    def test_an_exclusion_that_did_not_take_effect_fails_and_names_the_rule(self):
        with self.assertRaises(BuildError) as cm:
            self.build(exclude={"streaming/netflix": (Rule(S, "video.netflix.com"),)})
        self.assertIn("streaming/netflix: excluded DOMAIN-SUFFIX,video.netflix.com is still matched by "
                      f"DOMAIN-SUFFIX,netflix.com (from {NETFLIX_FROM})", str(cm.exception))

    def test_a_service_exclusion_a_bundle_still_matches_is_reported(self):
        layers, by = self.build(exclude={"streaming/netflix": (Rule(S, "netflix.com"),)})
        self.assertNotIn(Rule(S, "netflix.com"), by["streaming/netflix"].ruleset.rules)
        self.assertNotIn(Rule(S, "netflix.com"), by["streaming/streaming-us"].ruleset.rules)
        # streaming/streaming also gets netflix.com from the v2fly category list.
        self.assertEqual(layers.leaks, (("streaming/netflix", "DOMAIN-SUFFIX,netflix.com", "streaming/streaming"),))

    def test_a_custom_file_for_a_name_that_does_not_exist_is_an_error(self):
        with self.assertRaisesRegex(BuildError, "custom/add/streaming/nope.list: no rule set named streaming/nope"):
            self.build(add={"streaming/nope": (Rule(S, "a.example"),)})
        with self.assertRaisesRegex(BuildError, "custom/exclude/misc/netflix.list: no rule set named misc/netflix"):
            self.build(exclude={"misc/netflix": (Rule(S, "a.example"),)})
        with self.assertRaisesRegex(BuildError, "custom/drop/streaming/x.list: no rule set named streaming/x"):
            self.build(drop={"streaming/x": (Rule(S, "a.example"),)})

    def test_a_regex_that_cannot_be_evaluated_blocks_the_checks(self):
        lists = {**LISTS, "upstream/v/netflix": LISTS["upstream/v/netflix"] + [r"DOMAIN-REGEX,^\pL+\.nflx\.example$"]}
        with self.assertRaisesRegex(BuildError, "cannot be evaluated in Python"):
            self.build(lists=lists)

    def test_marker_rules_are_dropped_from_both_layers_but_not_from_the_raw_layer(self):
        lists = {**LISTS,
                 "upstream/v/netflix": LISTS["upstream/v/netflix"] + ["DOMAIN,mark.example"],
                 "upstream/v/category-entertainment": LISTS["upstream/v/category-entertainment"] + [
                     "DOMAIN,mark.example", "DOMAIN-SUFFIX,mark.example"]}
        marked = UPSTREAM + '\n[markers]\ndrop = ["DOMAIN,mark.example"]\n'
        layers, by = self.build(lists=lists, upstream=marked)
        marker = Rule(Kind.DOMAIN, "mark.example")
        for name in ["streaming/netflix", "streaming/streaming", "streaming/streaming-us"]:
            with self.subTest(name=name):
                self.assertNotIn(marker, by[name].ruleset.rules)
                self.assertNotIn(marker, by[name].origins)
        # Same value, another type: not the marker.
        self.assertIn(Rule(S, "mark.example"), by["streaming/streaming"].ruleset.rules)
        # streaming-us is made of the netflix service: the marker was kept out of it through that member.
        self.assertEqual([by[name].markers_dropped for name in sorted(by)], [0, 1, 1, 0, 1])
        self.assertIn(marker, raw_layer(lists).rulesets[-1].rules)       # upstream/v/netflix itself is untouched
        _layers, plain = self.build(lists=lists)
        self.assertIn(marker, plain["streaming/netflix"].ruleset.rules)   # without [markers] nothing is dropped

    def test_a_rule_set_made_of_nothing_but_marker_rules_is_empty(self):
        lists = {**LISTS, "upstream/s/ip/stream_us": ["DOMAIN,mark.example"]}
        streaming = STREAMING + '\n[service.ghost]\nregion = "none"\nsources = ["upstream/s/ip/stream_us"]\n'
        with self.assertRaisesRegex(BuildError, "streaming/ghost is empty"):
            self.build(streaming=streaming, lists=lists,
                       upstream=UPSTREAM + '\n[markers]\ndrop = ["DOMAIN,mark.example"]\n')

    def test_every_recipe_problem_is_reported_at_once(self):
        streaming = STREAMING.replace('without = ["upstream/v/category-games"]', 'without = ["upstream/v/gone"]') \
                             .replace('"streaming/netflix"]', '"streaming/nobody"]')
        upstream = UPSTREAM + '\n[[pending]]\nlist = "upstream/d/vanished"\nwhy = "x"\n'
        with self.assertRaises(BuildError) as cm:
            self.build(streaming=streaming, upstream=upstream, add={"streaming/nope": ()})
        self.assertEqual(str(cm.exception).splitlines(), [
            "rules/streaming.toml: streaming/streaming: unknown list upstream/v/gone",
            "rules/streaming.toml: streaming/streaming-us: unknown rule set streaming/nobody",
            "rules/upstream.toml: [[pending]]: unknown list upstream/d/vanished",
            "1 upstream list(s) are not placed: upstream/v/category-games; run python3 -m rr draft",
            "custom/add/streaming/nope.list: no rule set named streaming/nope"])

    def test_more_than_ten_unplaced_lists_are_counted_and_cut_short(self):
        lists = {**LISTS, **{f"upstream/v/new{n:02}": ["DOMAIN,a.example"] for n in range(12)}}
        with self.assertRaises(BuildError) as cm:
            self.build(lists=lists)
        self.assertIn("12 upstream list(s) are not placed: upstream/v/new00, ", str(cm.exception))
        self.assertIn("upstream/v/new09, ...; run python3 -m rr draft", str(cm.exception))
        self.assertNotIn("new10", str(cm.exception))

    def test_a_leak_is_judged_by_effect_like_the_exclusion_itself(self):
        # The service drops a suffix and a network; the bundle still has a subdomain of the
        # suffix and a smaller network inside the excluded one, both from the category list.
        lists = {**LISTS, "upstream/v/category-entertainment": LISTS["upstream/v/category-entertainment"] + [
            "DOMAIN,api.nflxvideo.net", "IP-CIDR,45.57.8.0/24"]}
        layers, _by = self.build(lists=lists, exclude={"streaming/netflix": (
            Rule(S, "nflxvideo.net"), Rule(C4, "45.57.0.0/17"), Rule(Kind.USER_AGENT, "Argo*"))})
        self.assertEqual(layers.leaks, (
            ("streaming/netflix", "DOMAIN-SUFFIX,nflxvideo.net", "streaming/streaming"),
            ("streaming/netflix", "IP-CIDR,45.57.0.0/17", "streaming/streaming")))

    def test_a_bundle_that_contains_a_bundle_is_checked_for_leaks_too(self):
        nested = STREAMING.replace('members = ["upstream/s/ip/stream_us", "streaming/netflix"]',
                                   'members = ["upstream/s/ip/stream_us", "streaming/streaming"]')
        layers, _by = self.build(streaming=nested, exclude={"streaming/netflix": (Rule(S, "netflix.com"),)})
        self.assertEqual(layers.leaks, (
            ("streaming/netflix", "DOMAIN-SUFFIX,netflix.com", "streaming/streaming"),
            ("streaming/netflix", "DOMAIN-SUFFIX,netflix.com", "streaming/streaming-us")))

    def test_a_service_named_twice_in_a_bundle_is_a_member_once(self):
        both = STREAMING.replace('members = ["upstream/v/category-entertainment"]',
                                 'members = ["upstream/v/category-entertainment", "streaming/netflix"]')
        _layers, by = self.build(streaming=both)          # selected by `services` and listed in `members`
        self.assertEqual(by["streaming/streaming"].members,
                         ("streaming/netflix", "upstream/v/category-entertainment"))

    def test_a_wildcard_that_still_matches_under_an_excluded_suffix_fails_with_an_example(self):
        lists = {**LISTS, "upstream/v/netflix": LISTS["upstream/v/netflix"] + ["DOMAIN-WILDCARD,*.img.*.nflx?.example"]}
        with self.assertRaises(BuildError) as cm:
            self.build(lists=lists, exclude={"streaming/netflix": (Rule(S, "nflx1.example"),)})
        self.assertIn("streaming/netflix: excluded DOMAIN-SUFFIX,nflx1.example is still matched by "
                      "DOMAIN-WILDCARD,*.img.*.nflx?.example (from upstream/v/netflix): "
                      "it matches a.img.a.nflx1.example\n", str(cm.exception) + "\n")

    def test_exclusions_that_cannot_be_checked_are_listed_and_do_not_fail_the_build(self):
        lists = {**LISTS, "upstream/v/netflix": LISTS["upstream/v/netflix"] + [
            "IP-ASN,2906", r"DOMAIN-REGEX,^(img|cdn)\.(nflx|fast)\.example$"]}
        layers, by = self.build(lists=lists, exclude={
            "streaming/netflix": (Rule(S, "nflxvideo.net"), Rule(C4, "45.57.0.0/17")),
            "streaming/streaming": (Rule(S, "stray.example"),)})
        self.assertNotIn(Rule(C4, "45.57.0.0/17"), by["streaming/netflix"].ruleset.rules)
        self.assertEqual(layers.unverified, (
            ("streaming/netflix", "IP-ASN", 1, 1), ("streaming/netflix", "DOMAIN-REGEX", 1, 1),
            ("streaming/streaming", "DOMAIN-REGEX", 1, 1)))
        self.assertEqual(self.build()[0].unverified, ())

    def test_without_takes_rules_out_of_upstream_lists_only_never_out_of_a_service(self):
        streaming = STREAMING + '\n[service.steam]\nregion = "global"\nsources = ["upstream/v/steam"]\n'
        lists = {**LISTS, "upstream/v/steam": ["DOMAIN-SUFFIX,steampowered.com"]}
        _layers, by = self.build(streaming=streaming, lists=lists)
        # The category list loses the rule (it is in the `without` list); the steam service keeps it.
        self.assertEqual(by["streaming/streaming"].origins[Rule(S, "steampowered.com")], ("upstream/v/steam",))

    def test_a_drop_list_takes_out_the_rule_written_the_same_and_keeps_what_is_under_it(self):
        lists = {**LISTS, "upstream/v/netflix": LISTS["upstream/v/netflix"] + ["DOMAIN,api.netflix.com"]}
        layers, by = self.build(lists=lists, drop={"streaming/netflix": (
            Rule(S, "netflix.com"), Rule(C4, "45.57.0.0/17", True), Rule(S, "absent.example"))})
        netflix = by["streaming/netflix"]
        self.assertEqual([rule.value for rule in netflix.ruleset.rules],
                         ["api.netflix.com", "nflxvideo.net", "Argo*"])
        self.assertEqual(netflix.excluded, 2)
        # Nothing is checked afterwards, and a line that removed nothing is listed with the exclusions.
        self.assertEqual(layers.unused_excludes, (("streaming/netflix", "DOMAIN-SUFFIX,absent.example"),))
        self.assertEqual((layers.leaks, layers.unverified), ((), ()))

    def test_drop_goes_first_so_an_exclusion_is_checked_against_what_it_left(self):
        lists = {**LISTS, "upstream/v/netflix": LISTS["upstream/v/netflix"] + ["DOMAIN-KEYWORD,nflx"]}
        exclude = {"streaming/netflix": (Rule(S, "nflxvideo.net"),)}
        with self.assertRaisesRegex(BuildError, "excluded DOMAIN-SUFFIX,nflxvideo.net is still matched by "
                                                "DOMAIN-KEYWORD,nflx"):
            self.build(lists=lists, exclude=exclude)
        _layers, by = self.build(lists=lists, exclude=exclude,
                                 drop={"streaming/netflix": (Rule(Kind.DOMAIN_KEYWORD, "nflx"),)})
        netflix = by["streaming/netflix"]
        self.assertEqual([rule.value for rule in netflix.ruleset.rules], ["netflix.com", "45.57.0.0/17", "Argo*"])
        self.assertEqual(netflix.excluded, 2)               # one dropped, one excluded

    def test_a_drop_list_works_on_the_merged_rules_so_a_network_swallowed_by_the_dropped_one_goes_too(self):
        # 45.57.8.0/24 from custom/add lies inside 45.57.0.0/17 from upstream: the merge folds it into
        # the /17 first, so dropping the /17 afterwards leaves neither of them.
        add = {"streaming/netflix": (Rule(C4, "45.57.8.0/24"),)}
        _layers, by = self.build(add=add)
        self.assertNotIn(Rule(C4, "45.57.8.0/24"), by["streaming/netflix"].ruleset.rules)
        _layers, by = self.build(add=add, drop={"streaming/netflix": (Rule(C4, "45.57.0.0/17"),)})
        self.assertEqual([rule for rule in by["streaming/netflix"].ruleset.rules if rule.kind is C4], [])
