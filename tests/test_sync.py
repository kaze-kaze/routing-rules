"""`python3 -m rr sync-check`: may a build made from new upstream snapshots be
published without anyone looking at it?"""

import contextlib
import io
import json
import pathlib
import tempfile
import unittest
from rr.build import build
from rr.cli import main
from rr.sync import (ABNORMAL, BOT, MISSING, MOVED, PASS, PENDING_BRANCH, PUBLISHED, PUSHED, REFUSED, SHOWN_RULES,
                     STAGES, UNDERWAY, WIDE_IPV4, WIDE_IPV6, WIDE_KEYWORD, Limits, SyncError, commit_message, compare,
                     load_snapshot, lock_changes, own_requests, publish_state, push_outcome, read_snapshot,
                     render_report, review_note, rule_reader, wide_reason)

C1, C2, C3 = "1" * 40, "2" * 40, "3" * 40
RULES_UPSTREAM = '''[draft]
folder_priority = []
generic = []
groups = []
ads = []
region_cn = "upstream/v/none-cn"
region_global = "upstream/v/none-global"
'''


def catalog(rulesets, *, schema=2, empty=(), formats=None):
    """rulesets: name -> number of rules. The layer is read off the name, as the build names them.
    formats: name -> what the catalog says each program is given for that rule set."""
    entries = []
    for name, total in sorted(rulesets.items()):
        if name.startswith("upstream/"):
            entry = {"name": name, "layer": "upstream", "source": name.split("/")[1], "total": total}
        else:
            layer = "bundle" if name.split("/")[0] == name.split("/")[1].split("-")[0] else "merged"
            entry = {"name": name, "layer": layer, "total": total}
        if schema == 1:
            del entry["layer"]
        if formats and name in formats:
            entry["formats"] = formats[name]
        entries.append(entry)
    result = {"schema": schema, "rulesets": entries, "empty": list(empty)}
    if schema == 2:
        result.update(folders=[], report={})
    return result


def manifest(commits, *, main_commit="a" * 40):
    return {"schema": 1, "main_commit": main_commit,
            "sources": {source: {"repo": f"o/{source}", "branch": "main", "commit": commit,
                                 "committed_at": "2026-11-29T10:00:04Z", "license": "MIT"}
                        for source, commit in commits.items()}}


def snapshot(rulesets, commits=None, **kwargs):
    commits = commits or {name.split("/")[1]: C1 for name in rulesets if name.startswith("upstream/")}
    schema = kwargs.pop("schema", 2)
    empty = kwargs.pop("empty", ())
    formats = kwargs.pop("formats", None)
    return read_snapshot(catalog(rulesets, schema=schema, empty=empty, formats=formats), manifest(commits, **kwargs))


# What the build writes into the catalog for a rule set every program can be given, and for the
# same rule set once its last network and its last rule sing-box can express are gone.
EVERY_PROGRAM = {"standard": {"path": "standard/ai/openai.list"}, "surge": {"path": "surge/ai/openai.list"},
                 "sing-box": {"path": "sing-box/ai/openai.json", "binary": "sing-box/ai/openai.srs"},
                 "xray": {"site": {"file": "rr-site.dat", "tag": "ai/openai"},
                          "ip": {"file": "rr-ip.dat", "tag": "ai/openai"}}}
FEWER_PROGRAMS = {"standard": {"path": "standard/ai/openai.list"}, "surge": {"path": "surge/ai/openai.list"},
                  "sing-box": {"omitted": {"IP-ASN": 1}},
                  "xray": {"site": {"file": "rr-site.dat", "tag": "ai/openai"}, "omitted": {"IP-ASN": 1}}}
LOST = ("sing-box/ai/openai.json", "sing-box/ai/openai.srs", "xray/rr-ip.dat:ai/openai")


BASE = {"upstream/a/big": 1000, "upstream/a/small": 40, "upstream/b/only": 500,
        "ai/openai": 30, "ai/ai": 1000, "streaming/streaming-kr": 10}


def changed(**totals):
    """BASE with other numbers: a__big=990 is upstream/a/big, ai=500 is the bundle ai/ai."""
    names = {"a__big": "upstream/a/big", "a__small": "upstream/a/small", "b__only": "upstream/b/only",
             "openai": "ai/openai", "ai": "ai/ai", "kr": "streaming/streaming-kr"}
    return {**BASE, **{names[key]: total for key, total in totals.items()}}


class ReadSnapshotTest(unittest.TestCase):
    def test_schema_2_gives_totals_layers_and_the_source_of_every_raw_rule_set(self):
        snap = snapshot(BASE, {"a": C1, "b": C2})
        self.assertEqual(snap.schema, 2)
        self.assertEqual(snap.totals["ai/ai"], 1000)
        self.assertEqual(snap.layers["ai/ai"], "bundle")
        self.assertEqual(snap.layers["ai/openai"], "merged")
        self.assertEqual(snap.layers["upstream/a/big"], "upstream")
        self.assertEqual(snap.sources, {"upstream/a/big": "a", "upstream/a/small": "a", "upstream/b/only": "b"})
        self.assertEqual(snap.commits, {"a": ("o/a", C1), "b": ("o/b", C2)})
        self.assertEqual(snap.main_commit, "a" * 40)

    def test_schema_1_has_the_raw_layer_only_and_needs_no_layer_key(self):
        raw = {name: total for name, total in BASE.items() if name.startswith("upstream/")}
        snap = snapshot(raw, schema=1)
        self.assertEqual(snap.schema, 1)
        self.assertEqual(set(snap.layers.values()), {"upstream"})
        self.assertEqual(snap.sources["upstream/b/only"], "b")

    def test_a_schema_1_entry_without_a_source_takes_it_from_its_name(self):
        data = catalog({"upstream/a/big": 5}, schema=1)
        del data["rulesets"][0]["source"]
        self.assertEqual(read_snapshot(data, manifest({"a": C1})).sources, {"upstream/a/big": "a"})

    def test_the_lists_without_rules_are_kept(self):
        self.assertEqual(snapshot(BASE, empty=["upstream/a/none"]).empty, frozenset({"upstream/a/none"}))

    def test_what_is_not_a_catalog_of_a_known_schema_is_refused(self):
        good = catalog(BASE)
        for broken in ([], {**good, "schema": 3}, {**good, "rulesets": {}},
                       {**good, "rulesets": [{"name": "ai/ai", "layer": "bundle"}]},
                       {**good, "rulesets": [{"name": "ai/ai", "layer": "bundle", "total": "7"}]},
                       {**good, "rulesets": [{"name": "ai/ai", "layer": "other", "total": 7}]},
                       {**good, "rulesets": [{"name": "ai/ai", "total": 7}]},  # schema 2 names the layer
                       {**good, "rulesets": [*good["rulesets"], good["rulesets"][0]]},
                       {key: value for key, value in good.items() if key != "empty"}):
            with self.subTest(broken=str(broken)[:60]), self.assertRaises(SyncError):
                read_snapshot(broken, manifest({"a": C1, "b": C1}))

    def test_what_is_not_a_manifest_is_refused(self):
        for broken in ([], {}, {"sources": []}, {"sources": {"a": {"repo": "o/a"}}},
                       {"sources": {"a": {"repo": "o/a", "commit": 7}}}):
            with self.subTest(broken=broken), self.assertRaises(SyncError):
                read_snapshot(catalog(BASE), broken)


class LoadSnapshotTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def write(self, **files):
        for name, data in files.items():
            (self.dir / f"{name}.json").write_text(data if isinstance(data, str) else json.dumps(data))

    def test_both_files_give_a_snapshot(self):
        self.write(catalog=catalog(BASE), manifest=manifest({"a": C1, "b": C1}))
        self.assertEqual(load_snapshot(self.dir).totals["ai/ai"], 1000)

    def test_nothing_published_yet_is_not_an_error(self):
        self.assertIsNone(load_snapshot(self.dir))
        self.assertIsNone(load_snapshot(self.dir / "not-there"))

    def test_half_a_baseline_is_an_error_not_a_first_publish(self):
        self.write(catalog=catalog(BASE))
        with self.assertRaisesRegex(SyncError, "manifest.json"):
            load_snapshot(self.dir)

    def test_a_file_that_is_not_json_is_an_error(self):
        self.write(catalog="<html>rate limited</html>", manifest=manifest({"a": C1}))
        with self.assertRaisesRegex(SyncError, "catalog.json"):
            load_snapshot(self.dir)

    def test_an_empty_file_is_an_error(self):
        self.write(catalog="", manifest=manifest({"a": C1}))
        with self.assertRaisesRegex(SyncError, "catalog.json"):
            load_snapshot(self.dir)


class CompareTest(unittest.TestCase):
    def problems(self, new, base=BASE, **kwargs):
        return compare(snapshot(base), snapshot(new), **kwargs).problems

    def test_nothing_published_yet_passes(self):
        result = compare(None, snapshot(BASE))
        self.assertEqual(result.problems, ())
        self.assertTrue(result.passes)
        self.assertEqual((result.added, result.removed, result.changed), ((), (), ()))

    def test_the_same_build_passes(self):
        result = compare(snapshot(BASE), snapshot(BASE))
        self.assertTrue(result.passes)
        self.assertEqual((result.added, result.removed, result.changed), ((), (), ()))

    def test_a_source_that_lost_more_than_a_tenth_of_its_rules(self):
        # source a: 1040 -> 930
        (problem,) = self.problems(changed(a__big=890))
        self.assertIn("来源 a ", problem)
        self.assertIn("1040 → 930", problem)
        self.assertIn("少了 10.58%", problem)

    def test_exactly_a_tenth_is_still_fine(self):
        self.assertEqual(self.problems(changed(a__big=896)), ())      # 1040 -> 936, -10.0%
        self.assertEqual(len(self.problems(changed(a__big=895))), 1)  # 1040 -> 935

    def test_a_source_that_grew_by_more_than_three_tenths(self):
        self.assertEqual(self.problems(changed(b__only=650)), ())     # +30.0%
        (problem,) = self.problems(changed(b__only=651))
        self.assertIn("来源 b ", problem)
        self.assertIn("500 → 651", problem)
        self.assertIn("多了 30.20%", problem)

    def test_a_source_is_judged_by_its_total_not_by_one_list(self):
        # one list of source a halves, the source as a whole loses 1.9%
        self.assertEqual(self.problems(changed(a__small=20)), ())

    def test_a_bundle_that_lost_or_gained_too_much(self):
        (drop,) = self.problems(changed(ai=899))
        self.assertIn("全集 ai/ai ", drop)
        self.assertIn("1000 → 899", drop)
        (growth,) = self.problems(changed(ai=1301))
        self.assertIn("全集 ai/ai ", growth)
        self.assertEqual(self.problems(changed(ai=900)), ())
        self.assertEqual(self.problems(changed(ai=1300)), ())

    def test_a_merged_rule_set_may_change_as_it_likes(self):
        result = compare(snapshot(BASE), snapshot(changed(openai=300)))
        self.assertEqual(result.problems, ())
        self.assertEqual([(change.name, change.old, change.new) for change in result.changed],
                         [("ai/openai", 30, 300)])

    def test_a_change_of_fewer_than_twenty_rules_never_counts(self):
        # 10 -> 29 is +190%, 40 -> 21 is -47.5%; neither moves twenty rules
        self.assertEqual(self.problems(changed(kr=29)), ())
        base = {**BASE, "ai/ai": 40}
        self.assertEqual(self.problems({**base, "ai/ai": 21}, base), ())
        self.assertEqual(len(self.problems({**base, "ai/ai": 20}, base)), 1)
        self.assertEqual(len(self.problems(changed(kr=30))), 1)

    def test_the_limits_can_be_set(self):
        strict = Limits(max_drop=1, max_growth=2, min_change=5)
        self.assertEqual(len(self.problems(changed(ai=985), limits=strict)), 1)
        self.assertEqual(len(self.problems(changed(ai=1025), limits=strict)), 1)
        self.assertEqual(self.problems(changed(ai=1020), limits=strict), ())
        self.assertEqual(self.problems(changed(kr=14), limits=strict), ())
        loose = Limits(max_drop=60, max_growth=300, min_change=20)
        self.assertEqual(self.problems(changed(ai=500, b__only=1900), limits=loose), ())

    def test_a_rule_set_that_is_gone_is_a_problem_in_every_layer(self):
        for name in ("upstream/a/small", "ai/openai", "streaming/streaming-kr"):
            with self.subTest(name=name):
                new = {key: total for key, total in BASE.items() if key != name}
                result = compare(snapshot(BASE), snapshot(new))
                self.assertEqual(result.removed, (name,))
                (problem,) = result.problems
                self.assertIn(name, problem)
                self.assertFalse(result.passes)

    def test_a_file_that_is_gone_while_its_rule_set_stays_is_a_problem(self):
        # One rule fewer is far inside the limits and the rule set keeps its name, but two files and
        # a category of an Xray file are no longer made: whoever references them gets nothing.
        result = compare(snapshot(BASE, formats={"ai/openai": EVERY_PROGRAM}),
                         snapshot(changed(openai=29), formats={"ai/openai": FEWER_PROGRAMS}))
        self.assertEqual(result.removed, ())
        self.assertEqual(result.lost, (("ai/openai", LOST),))
        (problem,) = result.problems
        for words in ("ai/openai", *LOST):
            self.assertIn(words, problem)
        self.assertFalse(result.passes)

    def test_a_file_more_is_not_a_problem(self):
        result = compare(snapshot(BASE, formats={"ai/openai": FEWER_PROGRAMS}),
                         snapshot(BASE, formats={"ai/openai": EVERY_PROGRAM}))
        self.assertEqual((result.lost, result.problems), ((), ()))

    def test_the_split_mihomo_files_are_new_addresses_and_kept_like_any_other(self):
        split = {f"mihomo-{behavior}": {"path": f"mihomo-{behavior}/ai/openai.list", "rules": 0}
                 for behavior in ("domain", "ipcidr", "classical")}
        with_split = {**EVERY_PROGRAM, **split}
        # The release that has none of them yet: three new files per rule set are no problem.
        result = compare(snapshot(BASE, formats={"ai/openai": EVERY_PROGRAM}),
                         snapshot(BASE, formats={"ai/openai": with_split}))
        self.assertEqual((result.lost, result.problems), ((), ()))
        # Once published, one of them no longer made is a problem, as for every other file.
        without = {key: value for key, value in with_split.items() if key != "mihomo-ipcidr"}
        result = compare(snapshot(BASE, formats={"ai/openai": with_split}),
                         snapshot(BASE, formats={"ai/openai": without}))
        self.assertEqual(result.lost, (("ai/openai", ("mihomo-ipcidr/ai/openai.list",)),))
        self.assertFalse(result.passes)

    def test_the_files_of_a_rule_set_that_is_gone_are_not_counted_again(self):
        new = {key: total for key, total in BASE.items() if key != "ai/openai"}
        result = compare(snapshot(BASE, formats={"ai/openai": EVERY_PROGRAM}), snapshot(new))
        self.assertEqual((result.removed, result.lost), (("ai/openai",), ()))
        self.assertEqual(len(result.problems), 1)

    def test_what_the_catalog_says_about_files_must_be_readable(self):
        for formats in ("sing-box/ai/openai.srs", {"sing-box": "sing-box/ai/openai.srs"},
                        {"sing-box": {"binary": 7}}, {"xray": {"ip": "rr-ip.dat"}},
                        {"xray": {"ip": {"file": "rr-ip.dat"}}}):
            with self.subTest(formats=formats), self.assertRaises(SyncError):
                snapshot(BASE, formats={"ai/openai": formats})

    def test_a_list_that_lost_all_its_rules_is_gone_too_and_said_to_be_empty(self):
        new = {key: total for key, total in BASE.items() if key != "upstream/a/small"}
        result = compare(snapshot(BASE), snapshot(new, {"a": C1, "b": C1}, empty=["upstream/a/small"]))
        (problem,) = result.problems
        self.assertIn("upstream/a/small", problem)
        self.assertIn("没有规则", problem)

    def test_a_new_rule_set_is_listed_and_is_not_a_problem(self):
        result = compare(snapshot(BASE), snapshot({**BASE, "upstream/a/new": 3, "ai/new": 3}))
        self.assertEqual(result.added, ("ai/new", "upstream/a/new"))
        self.assertTrue(result.passes)

    def test_changes_are_listed_largest_first(self):
        result = compare(snapshot(BASE), snapshot(changed(a__big=995, ai=1020, openai=29)))
        self.assertEqual([(change.name, change.new - change.old) for change in result.changed],
                         [("ai/ai", 20), ("upstream/a/big", -5), ("ai/openai", -1)])

    def test_every_source_is_listed_with_its_commits_and_totals(self):
        result = compare(snapshot(BASE, {"a": C1, "b": C2}),
                         snapshot(changed(a__big=990), {"a": C3, "b": C2}))
        self.assertEqual([(s.id, s.repo, s.old_commit, s.new_commit, s.old_total, s.new_total)
                          for s in result.sources],
                         [("a", "o/a", C1, C3, 1040, 1030), ("b", "o/b", C2, C2, 500, 500)])

    def test_a_source_that_is_new_or_gone_is_listed(self):
        with_c = {**BASE, "upstream/c/x": 5}
        added = compare(snapshot(BASE), snapshot(with_c)).sources[-1]
        self.assertEqual((added.id, added.old_commit, added.new_commit, added.old_total, added.new_total),
                         ("c", None, C1, None, 5))
        gone = compare(snapshot(with_c), snapshot(BASE))
        self.assertEqual([(s.id, s.new_commit, s.new_total) for s in gone.sources if s.id == "c"],
                         [("c", None, None)])
        self.assertFalse(gone.passes)  # its rule sets are gone

    def test_against_a_schema_1_baseline_sources_and_missing_rule_sets_are_still_checked(self):
        raw = {name: total for name, total in BASE.items() if name.startswith("upstream/")}
        old = snapshot(raw, schema=1)
        self.assertTrue(compare(old, snapshot(BASE)).passes)  # merged and bundle are new, which is fine
        self.assertEqual(len(compare(old, snapshot(changed(a__big=800))).problems), 1)
        without = {name: total for name, total in BASE.items() if name != "upstream/b/only"}
        result = compare(old, snapshot(without, {"a": C1, "b": C1}))
        self.assertEqual(result.removed, ("upstream/b/only",))
        self.assertFalse(result.passes)

    def test_a_list_is_newly_pending_only_when_the_published_build_did_not_know_it(self):
        new = snapshot({**BASE, "upstream/a/fresh": 3}, {"a": C1, "b": C1}, empty=["upstream/a/void"])
        old = snapshot(BASE, {"a": C1, "b": C1}, empty=["upstream/a/old-void"])
        result = compare(old, new, pending=[("upstream/a/fresh", "generic name"), ("upstream/a/small", "old"),
                                            ("upstream/a/void", "empty list"), ("upstream/a/old-void", "empty")])
        self.assertEqual(result.pending, (("upstream/a/fresh", "generic name"), ("upstream/a/void", "empty list")))
        self.assertTrue(result.passes)  # waiting for a place is reported, it does not hold anything back


def lines(prefix, count, start=0):
    return [f"DOMAIN,{prefix}{number}.example" for number in range(start, start + count)]


def build_of(contents):
    """A build from its rules: rule set -> lines. Returns (snapshot, how to read the rules of a rule set)."""
    snap = snapshot({name: len(rules) for name, rules in contents.items()})
    return snap, lambda name: frozenset(contents[name])


# What is published in the tests below: two lists of source a, one of source b, a service and two bundles.
PUBLISHED_RULES = {"upstream/a/big": lines("big", 1000), "upstream/a/small": lines("small", 40),
                   "upstream/b/only": lines("only", 500), "ai/openai": lines("openai", 30),
                   "ai/ai": lines("ai", 1000), "direct/direct": [*lines("direct", 299), "IP-CIDR,10.0.0.0/8"]}


class ContentTest(unittest.TestCase):
    """With the standard files of both builds the comparison sees which rules came and went,
    not only how many there are."""

    def compare(self, changes, **kwargs):
        old, old_rules = build_of(PUBLISHED_RULES)
        new, new_rules = build_of({**PUBLISHED_RULES, **changes})
        return compare(old, new, baseline_rules=old_rules, current_rules=new_rules, **kwargs)

    def test_former_name_is_checked_for_loss_and_content_but_the_same_change_is_reported_once(self):
        data = catalog({"misc/mix": 1, "tools/mix": 1})
        data["rulesets"][0]["alias_of"] = "tools/mix"
        data["report"]["upstream_folders"] = {"upstream/v/mix": ["tools", "dev"]}
        snap = read_snapshot(data, manifest({}))
        self.assertEqual(snap.upstream_folders["upstream/v/mix"], ("tools", "dev"))

        def old(name):
            return frozenset(["DOMAIN,old.example"])

        def current(name):
            return frozenset(["DOMAIN-SUFFIX,zip"])

        result = compare(snap, snap, baseline_rules=old, current_rules=current)
        self.assertEqual([change.name for change in result.changed], ["tools/mix"])
        self.assertEqual(result.wide[0].names, ("tools/mix",))
        self.assertFalse(result.passes)
        without = snapshot({"tools/mix": 1})
        self.assertEqual(compare(snap, without).removed, ("misc/mix",))
        with self.assertRaisesRegex(SyncError, "former address misc/mix differs"):
            compare(snap, snap, baseline_rules=old,
                    current_rules=lambda name: old(name) if name.startswith("misc/") else current(name))

    def test_the_same_rules_pass_and_nothing_is_listed(self):
        result = self.compare({})
        self.assertTrue(result.contents)
        self.assertEqual((result.problems, result.changed, result.wide, result.churned), ((), (), (), ()))

    def test_a_bundle_whose_rules_were_swapped_is_caught_although_its_count_did_not_move(self):
        swapped = [*lines("ai", 890), *lines("other", 110)]                # 110 of 1000 gone, 110 others instead
        result = self.compare({"ai/ai": swapped})
        (problem,) = result.problems
        self.assertIn("全集 ai/ai ", problem)
        self.assertIn("删掉了 110 条", problem)
        self.assertIn("11.00%", problem)
        self.assertIn("10%", problem)
        self.assertIn("1000 → 1000", problem)
        (change,) = result.changed
        self.assertEqual((change.name, change.old, change.new, change.added, change.removed),
                         ("ai/ai", 1000, 1000, 110, 110))

    def test_a_source_whose_rules_were_swapped_is_caught_too(self):
        # source a: 1040 rules, 105 of one list replaced by 105 others
        result = self.compare({"upstream/a/big": [*lines("big", 895), *lines("new", 105)]})
        (problem,) = result.problems
        self.assertIn("来源 a ", problem)
        self.assertIn("删掉了 105 条", problem)
        self.assertIn("10.10%", problem)
        source = result.sources[0]
        self.assertEqual((source.id, source.old_total, source.new_total, source.added, source.removed),
                         ("a", 1040, 1040, 105, 105))

    def test_a_source_that_had_no_rules_at_all_is_reported_when_it_gets_many(self):
        # Every list of source c was empty in the published build: it is known there, with no rules.
        commits = {"a": C1, "b": C1, "c": C1}
        contents = {**PUBLISHED_RULES, "upstream/c/fresh": lines("fresh", 25)}
        published = snapshot({name: len(rules) for name, rules in PUBLISHED_RULES.items()}, commits)
        built = snapshot({name: len(rules) for name, rules in contents.items()}, commits)
        result = compare(published, built, baseline_rules=lambda name: frozenset(PUBLISHED_RULES[name]),
                         current_rules=lambda name: frozenset(contents[name]))
        (problem,) = result.problems
        self.assertIn("来源 c ", problem)
        self.assertIn("新增了 25 条", problem)
        self.assertIn("线上原来一条也没有", problem)          # there is no share of nothing to give
        self.assertIn("来源 c", render_report(result))

    def test_what_was_added_counts_against_the_growth_limit_whatever_was_removed(self):
        # +301 and -300: the count moves by one, the content by a third
        result = self.compare({"ai/ai": [*lines("ai", 700), *lines("other", 301)]})
        self.assertEqual(len(result.problems), 2)
        removed, added = result.problems
        self.assertIn("删掉了 300 条", removed)
        self.assertIn("新增了 301 条", added)
        self.assertIn("30.10%", added)
        self.assertIn("30%", added)

    def test_the_limits_are_shares_of_the_published_rules_and_exactly_at_the_limit_is_fine(self):
        self.assertEqual(self.compare({"ai/ai": [*lines("ai", 900), *lines("other", 100)]}).problems, ())
        self.assertEqual(len(self.compare({"ai/ai": [*lines("ai", 899), *lines("other", 101)]}).problems), 1)
        self.assertEqual(self.compare({"ai/ai": [*lines("ai", 1000), *lines("other", 300)]}).problems, ())
        self.assertEqual(len(self.compare({"ai/ai": [*lines("ai", 1000), *lines("other", 301)]}).problems), 1)

    def test_fewer_than_twenty_rules_either_way_never_count(self):
        # a third of the service list swapped: 10 rules
        small = {"upstream/a/small": [*lines("small", 21), *lines("new", 19)], "ai/openai": lines("x", 30)}
        self.assertEqual(self.compare(small).problems, ())
        tiny = {**PUBLISHED_RULES, "direct/direct": lines("direct", 40)}
        old, old_rules = build_of(tiny)
        for swapped, problems in ((19, 0), (20, 1)):
            new, new_rules = build_of({**tiny, "direct/direct": [*lines("direct", 40 - swapped), *lines("n", swapped)]})
            result = compare(old, new, baseline_rules=old_rules, current_rules=new_rules)
            self.assertEqual(len(result.problems), problems * 2, swapped)   # 20 of 40 is beyond both limits

    def test_the_limits_can_be_set(self):
        swapped = {"ai/ai": [*lines("ai", 950), *lines("other", 50)]}
        self.assertEqual(self.compare(swapped).problems, ())
        self.assertEqual(len(self.compare(swapped, limits=Limits(max_drop=4, max_growth=4)).problems), 2)
        self.assertEqual(self.compare(swapped, limits=Limits(max_drop=4, max_growth=4, min_change=51)).problems, ())

    def test_a_merged_rule_set_may_change_as_it_likes_and_is_listed_with_what_came_and_went(self):
        result = self.compare({"ai/openai": lines("fresh", 30)})
        self.assertEqual(result.problems, ())
        self.assertEqual([(c.name, c.added, c.removed) for c in result.changed], [("ai/openai", 30, 30)])

    def test_changes_are_listed_by_how_many_rules_came_and_went(self):
        result = self.compare({"ai/ai": [*lines("ai", 995), *lines("o", 5)],          # 5 + 5
                               "ai/openai": [*lines("openai", 30), *lines("o", 7)],    # 7 + 0
                               "upstream/b/only": lines("only", 480)})                 # 0 + 20
        self.assertEqual([c.name for c in result.changed], ["upstream/b/only", "ai/ai", "ai/openai"])

    def test_a_list_that_is_gone_or_new_counts_for_its_source(self):
        contents = {name: rules for name, rules in PUBLISHED_RULES.items() if name != "upstream/a/small"}
        old, old_rules = build_of(PUBLISHED_RULES)
        new, new_rules = build_of({**contents, "upstream/a/fresh": lines("fresh", 400)})
        result = compare(old, new, baseline_rules=old_rules, current_rules=new_rules)
        source = result.sources[0]
        self.assertEqual((source.added, source.removed), (400, 40))
        self.assertEqual(len([p for p in result.problems if p.startswith("来源 a ")]), 1)    # 400 of 1040 added

    def test_what_went_and_came_is_kept_for_the_report_cut_short(self):
        result = self.compare({"ai/ai": [*lines("ai", 700), *lines("other", 301)]})
        (churn,) = result.churned
        self.assertEqual((churn.subject, churn.added, churn.removed), ("全集 ai/ai", 301, 300))
        self.assertEqual(len(churn.added_sample), SHOWN_RULES)
        self.assertEqual(len(churn.removed_sample), SHOWN_RULES)
        self.assertEqual(churn.added_sample[0], ("ai/ai", "DOMAIN,other0.example"))
        self.assertEqual(churn.removed_sample[0], ("ai/ai", "DOMAIN,ai700.example"))

    # rules that are new and very wide

    def test_one_new_rule_that_takes_a_whole_address_family_is_caught_although_no_count_moved(self):
        wide = "IP-CIDR6,::/0"
        result = self.compare({"upstream/a/big": [*lines("big", 999), wide],
                               "direct/direct": [*PUBLISHED_RULES["direct/direct"][1:], wide]})
        (problem,) = result.problems
        self.assertIn(f"`{wide}`", problem)
        self.assertIn("direct/direct", problem)
        self.assertIn("upstream/a/big", problem)
        self.assertIn(f"/{WIDE_IPV6}", problem)
        self.assertEqual([(found.line, found.names) for found in result.wide],
                         [(wide, ("direct/direct", "upstream/a/big"))])
        self.assertFalse(result.passes)

    def test_a_wide_rule_that_is_published_already_in_that_rule_set_is_left_alone(self):
        wide = "DOMAIN-SUFFIX,google"
        published = {**PUBLISHED_RULES, "ai/ai": [*lines("ai", 999), wide]}
        old, old_rules = build_of(published)
        new, new_rules = build_of({**published, "ai/openai": [*lines("openai", 29), wide]})
        self.assertTrue(compare(old, old, baseline_rules=old_rules, current_rules=old_rules).passes)
        result = compare(old, new, baseline_rules=old_rules, current_rules=new_rules)
        self.assertEqual([(found.line, found.names) for found in result.wide], [(wide, ("ai/openai",))])
        self.assertEqual(len(result.problems), 1)

    def test_a_wide_rule_in_a_rule_set_that_is_new_altogether_is_reported_as_well(self):
        result = self.compare({"upstream/a/fresh": ["DOMAIN-SUFFIX,cn", "DOMAIN,a.example"]})
        (found,) = result.wide
        self.assertEqual((found.line, found.names, found.new_sets), ("DOMAIN-SUFFIX,cn", ("upstream/a/fresh",),
                                                                     frozenset({"upstream/a/fresh"})))
        (problem,) = result.problems
        self.assertIn("新的规则集", problem)

    def test_what_counts_as_very_wide(self):
        wide = [f"IP-CIDR,0.0.0.0/{WIDE_IPV4 - 1}", "IP-CIDR,128.0.0.0/1,no-resolve", "IP-CIDR,0.0.0.0/0",
                f"IP-CIDR6,2000::/{WIDE_IPV6 - 1}", "IP-CIDR6,::/0,no-resolve", "DOMAIN-SUFFIX,com",
                "DOMAIN-SUFFIX,xn--fiqs8s", "DOMAIN-KEYWORD," + "a" * (WIDE_KEYWORD - 1), "DOMAIN-KEYWORD,-",
                "DOMAIN-KEYWORD,com", "DOMAIN-KEYWORD,www",   # long enough, and still in names with nothing in common
                "DOMAIN-WILDCARD,*", "DOMAIN-WILDCARD,*.com", "DOMAIN-WILDCARD,*.*", "DOMAIN-WILDCARD,www.*",
                "DOMAIN-REGEX,.*", "DOMAIN-REGEX,\\.com$", "DOMAIN-REGEX,^[a-z0-9.-]+$", "DOMAIN-REGEX,o",
                "DOMAIN-REGEX,^\\pL+$"]                       # cannot be evaluated here: nobody knows its reach
        narrow = [f"IP-CIDR,10.0.0.0/{WIDE_IPV4}", "IP-CIDR,1.2.3.4/32,no-resolve", f"IP-CIDR6,2400::/{WIDE_IPV6}",
                  "IP-CIDR6,2001:db8::/32", "DOMAIN-SUFFIX,example.com", "DOMAIN-SUFFIX,com.cn", "DOMAIN,com",
                  "DOMAIN-KEYWORD," + "a" * WIDE_KEYWORD, "DOMAIN-KEYWORD,google", "DOMAIN-WILDCARD,*.example.com",
                  "DOMAIN-WILDCARD,cdn-*.google.com", "DOMAIN-REGEX,^cdn[0-9]+\\.example\\.com$",
                  "DOMAIN-REGEX,(^|\\.)google\\.[a-z]+$", "IP-ASN,13335", "PROCESS-NAME,*", "USER-AGENT,*",
                  "DEST-PORT,1-65535", "URL-REGEX,.*", "AND,((DOMAIN-SUFFIX,com),(DEST-PORT,443))"]
        for line in wide:
            with self.subTest(wide=line):
                self.assertIsInstance(wide_reason(line), str)
        for line in narrow:
            with self.subTest(narrow=line):
                self.assertIsNone(wide_reason(line))
        self.assertIn(f"/{WIDE_IPV4}", wide_reason(wide[0]))
        self.assertIn(f"{WIDE_KEYWORD} 个字符", wide_reason("DOMAIN-KEYWORD,a"))
        self.assertIn("www.google.com", wide_reason("DOMAIN-WILDCARD,*.com"))
        self.assertIn("www.google.com", wide_reason("DOMAIN-KEYWORD,com"))

    def test_a_line_that_is_no_rule_is_an_error(self):
        for line in ("GEOIP,CN", "IP-CIDR,nope", "DOMAIN-SUFFIX"):
            with self.subTest(line=line), self.assertRaises(SyncError):
                wide_reason(line)

    # without the standard files

    def test_without_the_rules_of_the_published_build_only_the_counts_are_compared(self):
        old, _old_rules = build_of(PUBLISHED_RULES)
        swapped = [*lines("ai", 890), *lines("other", 109), "IP-CIDR6,::/0"]
        new, new_rules = build_of({**PUBLISHED_RULES, "ai/ai": swapped})
        for readers in ({}, {"current_rules": new_rules}):
            result = compare(old, new, **readers)
            self.assertFalse(result.contents)
            self.assertEqual((result.problems, result.wide, result.churned), ((), (), ()))
        fewer = snapshot({**{name: len(rules) for name, rules in PUBLISHED_RULES.items()}, "ai/ai": 500})
        self.assertEqual(len(compare(old, fewer).problems), 1)                              # the counts still are

    def test_the_count_alone_is_still_judged_when_the_rules_are_there(self):
        # 1000 -> 880: all of it removals, so the two ways of counting agree and it is one problem, not two
        (problem,) = self.compare({"ai/ai": lines("ai", 880)}).problems
        self.assertIn("删掉了 120 条", problem)
        self.assertIn("1000 → 880", problem)


class RuleReaderTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def put(self, name, text):
        path = self.dir / "standard" / f"{name}.list"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_a_build_without_standard_files_has_no_rules_to_read(self):
        self.assertIsNone(rule_reader(self.dir, snapshot(BASE)))

    def test_the_rules_of_a_rule_set_are_the_lines_of_its_standard_file(self):
        self.put("ai/openai", "# name: ai/openai\n# rules: 3\nDOMAIN,a.com\nIP-CIDR,10.0.0.0/8,no-resolve\n\n"
                              "URL-REGEX,^https://a/#x\n")
        read = rule_reader(self.dir, snapshot({"ai/openai": 3}))
        self.assertEqual(read("ai/openai"), frozenset({"DOMAIN,a.com", "IP-CIDR,10.0.0.0/8,no-resolve",
                                                       "URL-REGEX,^https://a/#x"}))

    def test_a_file_that_is_missing_or_does_not_hold_what_the_catalog_says_is_an_error(self):
        self.put("ai/openai", "DOMAIN,a.com\nDOMAIN,b.com\n")
        read = rule_reader(self.dir, snapshot({"ai/openai": 3, "ai/ai": 5}))
        with self.assertRaisesRegex(SyncError, "ai/openai.*2.*3"):     # half a file must not look like removals
            read("ai/openai")
        with self.assertRaisesRegex(SyncError, "ai/ai"):
            read("ai/ai")


class ReportTest(unittest.TestCase):
    def report(self, new, base=BASE, old_commits=None, new_commits=None, **kwargs):
        return render_report(compare(snapshot(base, old_commits), snapshot(new, new_commits), **kwargs))

    def test_a_passing_report_says_so_last(self):
        text = self.report(changed(a__big=990), old_commits={"a": C1, "b": C2}, new_commits={"a": C3, "b": C2})
        self.assertTrue(text.startswith("## 上游同步检查\n"))
        self.assertIn("### 结论", text)
        conclusion = text[text.index("### 结论"):]
        self.assertIn("**放行。**", conclusion)
        self.assertNotIn("需要过目", conclusion)
        self.assertTrue(text.endswith("\n"))

    def test_sources_show_old_and_new_commit_in_short_form_with_a_link_to_the_difference(self):
        text = self.report(changed(a__big=990), old_commits={"a": C1, "b": C2},
                           new_commits={"a": C3, "b": C2})
        self.assertIn(f"| a | [`{C1[:12]}` → `{C3[:12]}`](https://github.com/o/a/compare/{C1}...{C3}) "
                      "| 1040 → 1030 | -10（-0.96%） |", text)
        self.assertIn(f"| b | `{C2[:12]}`（没变） | 500 | 0 |", text)

    def test_added_and_removed_rule_sets_are_named(self):
        new = {key: total for key, total in BASE.items() if key != "ai/openai"} | {"upstream/a/new": 7}
        text = self.report(new)
        added = text[text.index("### 新增的规则集"):text.index("### 消失的规则集")]
        removed = text[text.index("### 消失的规则集"):text.index("### 变化最大的规则集")]
        self.assertIn("`upstream/a/new`（原料，7 条）", added)
        self.assertIn("`ai/openai`（合成，线上 30 条）", removed)
        self.assertNotIn("ai/openai", added)

    def test_files_that_are_gone_are_named_under_their_rule_set(self):
        text = render_report(compare(snapshot(BASE, formats={"ai/openai": EVERY_PROGRAM}),
                                     snapshot(changed(openai=29), formats={"ai/openai": FEWER_PROGRAMS})))
        section = text[text.index("### 规则集还在、但不再生成的文件"):text.index("### 变化最大的规则集")]
        self.assertIn("- `ai/openai`：`sing-box/ai/openai.json`、`sing-box/ai/openai.srs`、`xray/rr-ip.dat:ai/openai`",
                      section)
        conclusion = text[text.index("### 结论"):]
        self.assertIn("1. 规则集 ai/openai 还在", conclusion)
        self.assertIn("给某个软件的文件", conclusion)      # the explanation of what counts names this case too

    def test_nothing_added_or_removed_is_said_plainly(self):
        text = self.report(BASE)
        self.assertIn("### 新增的规则集\n\n（无）\n", text)
        self.assertIn("### 消失的规则集\n\n（无）\n", text)
        self.assertIn("### 规则集还在、但不再生成的文件\n\n（无）\n", text)
        self.assertIn("### 变化最大的规则集\n\n（无）\n", text)
        self.assertIn("### 新进“待归位”的清单\n\n（无）\n", text)

    def test_the_largest_changes_are_a_table_cut_at_twenty(self):
        base = {f"upstream/a/l{index:02}": 100 for index in range(30)}
        new = {name: 100 + index for index, name in enumerate(sorted(base))}
        text = self.report(new, base)
        table = text[text.index("### 变化最大的规则集"):text.index("### 新进“待归位”的清单")]
        self.assertIn("29 份", table)                       # l00 did not change
        self.assertEqual(table.count("| `upstream/a/"), 20)
        self.assertIn("| `upstream/a/l29` | 原料 | 100 | 129 | +29（+29.00%） |", table)
        self.assertNotIn("upstream/a/l09`", table)

    def test_long_lists_of_names_are_cut_and_say_how_many_are_left_out(self):
        new = {**BASE, **{f"upstream/a/n{index:03}": 1 for index in range(130)}}
        text = self.report(new)
        added = text[text.index("### 新增的规则集"):text.index("### 消失的规则集")]
        self.assertIn("共 130 份", added)
        self.assertEqual(added.count("- `upstream/a/n"), 100)
        self.assertIn("另有 30 份", added)

    def test_newly_pending_lists_come_with_the_reason(self):
        text = self.report({**BASE, "upstream/a/fresh": 3}, pending=[("upstream/a/fresh", "generic name")])
        self.assertIn("- `upstream/a/fresh`：generic name", text)

    def test_problems_are_numbered_in_the_conclusion_and_the_limits_are_spelled_out(self):
        new = {key: total for key, total in changed(ai=500).items() if key != "upstream/a/small"}
        text = self.report(new)
        conclusion = text[text.index("### 结论"):]
        self.assertIn("**需要过目，不自动发布。**", conclusion)
        self.assertIn("1. 全集 ai/ai ", conclusion)
        self.assertIn("2. 规则集 upstream/a/small ", conclusion)
        self.assertNotIn("放行", conclusion.replace("不自动发布", ""))
        self.assertIn("10%", conclusion)
        self.assertIn("30%", conclusion)
        self.assertIn("20 条", conclusion)

    def test_the_limits_in_the_explanation_are_the_ones_used(self):
        text = self.report(BASE, limits=Limits(max_drop=2.5, max_growth=40, min_change=7))
        conclusion = text[text.index("### 结论"):]
        for expected in ("2.5%", "40%", "7 条"):
            self.assertIn(expected, conclusion)

    def test_very_many_problems_are_cut_in_the_conclusion(self):
        base = {**BASE, **{f"upstream/a/n{index:03}": 1 for index in range(130)}}
        text = render_report(compare(snapshot(base), snapshot(BASE)))
        conclusion = text[text.index("### 结论"):]
        self.assertIn("共 131 处", conclusion)                 # 130 rule sets gone, and source a shrank
        self.assertIn("100. ", conclusion)
        self.assertNotIn("101. ", conclusion)
        self.assertIn("另有 31 处", conclusion)

    def content_report(self, changes, **kwargs):
        old, old_rules = build_of(PUBLISHED_RULES)
        new, new_rules = build_of({**PUBLISHED_RULES, **changes})
        return render_report(compare(old, new, baseline_rules=old_rules, current_rules=new_rules, **kwargs))

    def test_without_the_standard_files_the_report_says_that_only_counts_were_compared(self):
        text = self.report(BASE)
        self.assertIn("没有逐条比较", text)
        self.assertIn("### 新出现的范围极大的规则\n\n没有检查", text)
        self.assertNotIn("### 增删超过上限的", text)
        self.assertNotIn("没有逐条比较", self.content_report({}))

    def test_with_them_sources_and_rule_sets_show_what_came_and_went(self):
        text = self.content_report({"upstream/a/big": [*lines("big", 990), *lines("new", 3)],
                                    "ai/openai": lines("fresh", 30)})
        self.assertIn("| 来源 | 上游提交 | 原料规则数 | 变化 | 新增 | 删掉 |", text)
        self.assertIn("| 1040 → 1033 | -7（-0.67%） | 3 | 10 |", text)
        table = text[text.index("### 变化最大的规则集"):text.index("### 新出现的范围极大的规则")]
        self.assertIn("| 规则集 | 层 | 线上 | 这一版 | 变化 | 新增 | 删掉 |", table)
        self.assertIn("| `ai/openai` | 合成 | 30 | 30 | 0 | 30 | 30 |", table)
        self.assertIn("| `upstream/a/big` | 原料 | 1000 | 993 | -7（-0.70%） | 3 | 10 |", table)
        self.assertLess(table.index("ai/openai"), table.index("upstream/a/big"))   # more came and went
        self.assertIn("### 新出现的范围极大的规则\n\n（无）\n", text)
        self.assertIn("**放行。**", text)

    def test_new_wide_rules_are_listed_with_why_and_where(self):
        sets = {f"upstream/a/w{index:02}": ["DOMAIN-SUFFIX,com", "DOMAIN,a.example"] for index in range(12)}
        text = self.content_report({**sets, "direct/direct": [*PUBLISHED_RULES["direct/direct"], "IP-CIDR,0.0.0.0/1"]})
        section = text[text.index("### 新出现的范围极大的规则"):text.index("### 增删超过上限的")]
        self.assertIn("- `IP-CIDR,0.0.0.0/1`（IPv4 前缀短于 /8）：`direct/direct`", section)
        self.assertIn("- `DOMAIN-SUFFIX,com`（", section)
        self.assertIn("`upstream/a/w00`", section)
        self.assertIn("共 12 份", section)
        self.assertNotIn("upstream/a/w11", section)                       # the names are cut short
        conclusion = text[text.index("### 结论"):]
        self.assertIn("**需要过目，不自动发布。** 共 2 处", conclusion)
        self.assertIn("范围极大", conclusion)

    def test_very_many_new_wide_rules_are_cut(self):
        many = [f"DOMAIN-SUFFIX,tld{index}" for index in range(150)]
        text = self.content_report({"upstream/a/fresh": many})
        section = text[text.index("### 新出现的范围极大的规则"):text.index("### 增删超过上限的")]
        self.assertEqual(section.count("- `DOMAIN-SUFFIX,tld"), 100)
        self.assertIn("另有 50 条", section)

    def test_what_went_beyond_a_limit_is_shown_with_some_of_its_rules(self):
        text = self.content_report({"ai/ai": [*lines("ai", 700), *lines("other", 301)]})
        section = text[text.index("### 增删超过上限的"):text.index("### 新进“待归位”的清单")]
        self.assertIn("全集 ai/ai", section)
        self.assertIn("新增 301 条", section)
        self.assertIn("删掉 300 条", section)
        self.assertIn("`DOMAIN,other0.example`", section)
        self.assertIn("`DOMAIN,ai700.example`", section)
        self.assertEqual(section.count("`DOMAIN,other"), SHOWN_RULES)
        self.assertIn(f"另有 {301 - SHOWN_RULES} 条", section)
        self.assertIn("### 增删超过上限的\n\n（无）\n", self.content_report({}))

    def test_the_explanation_of_what_counts_names_the_new_checks(self):
        conclusion = self.content_report({})
        conclusion = conclusion[conclusion.index("### 结论"):]
        for words in ("被删掉的", "新增的", "范围极大", f"/{WIDE_IPV4}", f"/{WIDE_IPV6}", f"{WIDE_KEYWORD} 个字符"):
            self.assertIn(words, conclusion)

    def test_nothing_published_yet(self):
        text = render_report(compare(None, snapshot(BASE, {"a": C1, "b": C2})))
        self.assertIn("线上还没有发布过", text)
        self.assertIn(f"| a | `{C1[:12]}` | 1040 |", text)
        self.assertIn("**放行。**", text)

    def test_a_schema_1_baseline_is_said_to_have_no_bundles_to_compare(self):
        raw = {name: total for name, total in BASE.items() if name.startswith("upstream/")}
        text = render_report(compare(snapshot(raw, schema=1), snapshot(BASE)))
        self.assertIn("第 1 版", text)
        self.assertIn("没有全集可以比较", text)

    def test_a_name_cannot_break_a_table(self):
        text = self.report({**BASE, "upstream/a/x|y": 30}, {**BASE, "upstream/a/x|y": 3})
        self.assertIn("| `upstream/a/x\\|y` | 原料 | 3 | 30 |", text)


class SyncCheckCommandTest(unittest.TestCase):
    """The workflow branches on the exit code: 0 publish, 3 ask a person, anything else is a failure."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        (self.root / "rules").mkdir()
        (self.root / "rules/upstream.toml").write_text(RULES_UPSTREAM)

    def put(self, where, rulesets, commits=None, **kwargs):
        target = self.root / where
        target.mkdir(parents=True, exist_ok=True)
        commits = commits or {name.split("/")[1]: C1 for name in rulesets if name.startswith("upstream/")}
        (target / "catalog.json").write_text(json.dumps(catalog(rulesets, **kwargs)))
        (target / "manifest.json").write_text(json.dumps(manifest(commits)))

    def run_check(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.chdir(self.root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(["sync-check", "--baseline", "baseline", "--out", "dist", "--report", "report.md",
                             *extra])
            except SystemExit as exc:  # argparse
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def test_the_exit_codes_do_not_collide_with_those_of_a_failure(self):
        self.assertEqual((PASS, ABNORMAL), (0, 3))

    def test_domain_regression_holds_a_sync_while_existing_pending_lists_stay_visible(self):
        from tests.test_routing import profile
        checks = self.root / "checks"
        checks.mkdir()
        (checks / "recommended.json").write_text(json.dumps(profile()))
        with (self.root / "rules/upstream.toml").open("a") as out:
            out.write('\n[[pending]]\nlist = "upstream/a/small"\nwhy = "not placed"\nsince = 2026-01-03\n')
        rules = {"upstream/a/small": ["DOMAIN,old.example"],
                 "upstream/v2fly/category-ads-all": ["DOMAIN,ad.example"],
                 "ai/ai": ["DOMAIN,api.openai.com"], "direct/direct": ["DOMAIN-SUFFIX,example.cn"],
                 "streaming/netflix": ["DOMAIN-SUFFIX,netflix.com"]}
        self.put_rules("baseline", rules)
        self.put_rules("dist", {**rules, "direct/direct": [*rules["direct/direct"], "DOMAIN,api.openai.com"]})
        code, out, err = self.run_check()
        self.assertEqual(code, ABNORMAL, err)
        self.assertIn("api.openai.com", out)
        report = (self.root / "report.md").read_text()
        self.assertIn("关键域名回归 1 项", report)
        self.assertIn("`upstream/a/small`（2026-01-03 首次发现", report)
        self.assertIn("不自动发布", report)
        self.assertEqual(self.run_check("--routes", "missing.json")[0], 1)

    def test_a_missing_profile_ruleset_still_opens_the_normal_review_path(self):
        from tests.test_routing import profile
        (self.root / "profile.json").write_text(json.dumps(profile()))
        published = {"upstream/v2fly/category-ads-all": ["DOMAIN,ad.example"],
                     "ai/ai": ["DOMAIN,api.openai.com"], "direct/direct": ["DOMAIN-SUFFIX,example.cn"],
                     "streaming/netflix": ["DOMAIN-SUFFIX,netflix.com"]}
        self.put_rules("baseline", published)
        self.put_rules("dist", {key: value for key, value in published.items() if not key.startswith("upstream/")})
        code, out, err = self.run_check("--routes", "profile.json")
        self.assertEqual(code, ABNORMAL, err)
        self.assertIn("category-ads-all", out)
        self.assertIn("缺少规则集", (self.root / "report.md").read_text())

    def test_a_build_like_the_published_one_passes_and_the_report_is_written(self):
        self.put("baseline", BASE)
        self.put("dist", changed(a__big=990))
        code, out, err = self.run_check()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("sync-check: pass", out)
        report = (self.root / "report.md").read_text(encoding="utf-8")
        self.assertIn("**放行。**", report)
        self.assertIn("upstream/a/big", report)

    def test_a_problem_exits_with_3_and_the_report_is_still_written(self):
        self.put("baseline", BASE)
        self.put("dist", changed(ai=500))
        code, out, _err = self.run_check()
        self.assertEqual(code, 3)
        self.assertIn("sync-check: 1 problem(s)", out)
        self.assertIn("全集 ai/ai ", out)
        self.assertIn("**需要过目，不自动发布。**", (self.root / "report.md").read_text(encoding="utf-8"))

    def test_without_a_baseline_the_comparison_is_refused(self):
        # A release branch that was deleted by mistake must not look like a repository that never published.
        self.put("dist", BASE)
        for baseline in (None, "empty"):
            if baseline:
                (self.root / "baseline").mkdir()
            code, out, err = self.run_check()
            self.assertEqual(code, 1)
            self.assertNotIn("pass", out)
            self.assertIn("error:", err)
            self.assertIn("baseline", err)
            self.assertIn("--first-publish", err)
            self.assertFalse((self.root / "report.md").exists())

    def test_a_first_publish_has_to_be_asked_for_by_name(self):
        self.put("dist", BASE)
        code, out, _err = self.run_check("--first-publish")
        self.assertEqual(code, 0)
        self.assertIn("sync-check: pass", out)
        self.assertIn("线上还没有发布过", (self.root / "report.md").read_text(encoding="utf-8"))

    def test_asking_for_a_first_publish_does_not_switch_the_comparison_off(self):
        self.put("baseline", BASE)
        self.put("dist", changed(ai=500))
        code, _out, _err = self.run_check("--first-publish")
        self.assertEqual(code, 3)
        self.assertIn("全集 ai/ai ", (self.root / "report.md").read_text(encoding="utf-8"))
        # And half a baseline stays an error.
        (self.root / "baseline/manifest.json").unlink()
        self.assertEqual(self.run_check("--first-publish")[0], 1)

    def put_rules(self, where, contents):
        """A build with its standard files: rule set -> lines."""
        self.put(where, {name: len(rules) for name, rules in contents.items()})
        for name, rules in contents.items():
            path = self.root / where / "standard" / f"{name}.list"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"# name: {name}\n# rules: {len(rules)}\n" + "".join(line + "\n" for line in rules))

    def test_with_the_standard_files_of_both_builds_the_rules_themselves_are_compared(self):
        self.put_rules("baseline", PUBLISHED_RULES)
        self.put_rules("dist", PUBLISHED_RULES)
        code, out, err = self.run_check()
        self.assertEqual((code, err), (0, ""))
        report = (self.root / "report.md").read_text(encoding="utf-8")
        self.assertNotIn("没有逐条比较", report)
        # One line of a list and of a bundle is another: no count moves, and it does not pass.
        wide = "IP-CIDR6,::/0"
        self.put_rules("dist", {**PUBLISHED_RULES, "upstream/a/big": [*lines("big", 999), wide],
                                "direct/direct": [*PUBLISHED_RULES["direct/direct"][1:], wide]})
        code, out, _err = self.run_check()
        self.assertEqual(code, 3)
        self.assertIn(wide, out)
        report = (self.root / "report.md").read_text(encoding="utf-8")
        self.assertIn(f"- `{wide}`（IPv6 前缀短于 /{WIDE_IPV6}）：`direct/direct`、`upstream/a/big`", report)

    def test_a_published_build_without_standard_files_is_compared_by_its_counts_and_the_report_says_so(self):
        self.put("baseline", {name: len(rules) for name, rules in PUBLISHED_RULES.items()})
        self.put_rules("dist", {**PUBLISHED_RULES, "direct/direct": [*PUBLISHED_RULES["direct/direct"][1:],
                                                                    "IP-CIDR6,::/0"]})
        code, _out, _err = self.run_check()
        self.assertEqual(code, 0)
        self.assertIn("没有逐条比较", (self.root / "report.md").read_text(encoding="utf-8"))

    def test_standard_files_that_do_not_fit_their_catalog_are_an_error(self):
        self.put_rules("baseline", PUBLISHED_RULES)
        self.put_rules("dist", PUBLISHED_RULES)
        (self.root / "baseline/standard/ai/ai.list").write_text("DOMAIN,half.example\n")     # half fetched
        code, _out, err = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("ai/ai", err)
        self.put_rules("baseline", PUBLISHED_RULES)
        (self.root / "dist/standard/ai/openai.list").unlink()
        code, _out, err = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("ai/openai", err)

    def test_a_build_without_standard_files_cannot_be_checked_against_a_baseline_that_has_them(self):
        self.put_rules("baseline", PUBLISHED_RULES)
        self.put("dist", {name: len(rules) for name, rules in PUBLISHED_RULES.items()})
        code, _out, err = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("standard", err)

    def test_a_missing_build_is_an_error_and_neither_pass_nor_problem(self):
        self.put("baseline", BASE)
        code, _out, err = self.run_check()
        self.assertNotIn(code, (0, 3))
        self.assertIn("error:", err)
        self.assertIn("dist", err)
        self.assertFalse((self.root / "report.md").exists())

    def test_a_baseline_that_cannot_be_read_is_an_error(self):
        self.put("dist", BASE)
        (self.root / "baseline").mkdir()
        (self.root / "baseline/catalog.json").write_text("not json")
        (self.root / "baseline/manifest.json").write_text("{}")
        code, _out, err = self.run_check()
        self.assertNotIn(code, (0, 3))
        self.assertIn("catalog.json", err)

    def test_wrong_usage_is_an_error(self):
        self.put("dist", BASE)
        self.put("baseline", BASE)
        self.assertEqual(self.run_check()[0], 0)
        for extra in (["--max-drop", "ten"], ["--max-growth", "-1"], ["--min-change", "1.5"], ["--nonsense"]):
            with self.subTest(extra=extra):
                code, _out, _err = self.run_check(*extra)
                self.assertNotIn(code, (0, 3))

    def test_the_limits_are_options(self):
        self.put("baseline", BASE)
        self.put("dist", changed(ai=950))
        self.assertEqual(self.run_check()[0], 0)
        self.assertEqual(self.run_check("--max-drop", "4")[0], 3)
        self.assertEqual(self.run_check("--max-drop", "4", "--min-change", "51")[0], 0)
        self.put("dist", changed(ai=1100))
        self.assertEqual(self.run_check("--max-growth", "9.5")[0], 3)

    def test_newly_pending_lists_are_read_from_the_recipes(self):
        with (self.root / "rules/upstream.toml").open("a", encoding="utf-8") as recipe:
            recipe.write('\n[[pending]]\nlist = "upstream/a/fresh"\nwhy = "generic name; place it by hand"\n')
        self.put("baseline", BASE)
        self.put("dist", {**BASE, "upstream/a/fresh": 3})
        code, _out, _err = self.run_check()
        self.assertEqual(code, 0)
        self.assertIn("- `upstream/a/fresh`：generic name; place it by hand",
                      (self.root / "report.md").read_text(encoding="utf-8"))

    def test_the_report_directory_is_made_when_it_is_missing(self):
        self.put("dist", BASE)
        self.put("baseline", BASE)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.chdir(self.root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["sync-check", "--baseline", "baseline", "--out", "dist", "--report", "deep/er/report.md"])
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "deep/er/report.md").is_file())


class RealCatalogTest(unittest.TestCase):
    """The catalog the build writes today must be one the comparison can read."""

    def test_the_catalog_of_a_real_build_is_understood(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            (repo / "upstream/t").mkdir(parents=True)
            (repo / "rules").mkdir()
            (repo / "sources.toml").write_text(
                '[sources.t]\nrepo = "o/r"\nbranch = "main"\nlicense = "MIT"\nlicense_files = []\n'
                '[[sources.t.lists]]\nroot = ""\ninclude = ["*.list"]\nexclude = []\n'
                'parser = "surge"\nstrip_suffix = ".list"\n')
            (repo / "sources.lock.json").write_text(json.dumps({"t": {
                "repo": "o/r", "branch": "main", "commit": C1, "committed_at": "2026-11-24T14:55:41Z",
                "files": 2}}))
            (repo / "upstream/t/Mix.list").write_text("DOMAIN-SUFFIX,example.com\nIP-CIDR,10.0.0.0/8,no-resolve\n")
            (repo / "upstream/t/Empty.list").write_text("# nothing\n")
            (repo / "rules/upstream.toml").write_text(
                RULES_UPSTREAM + '\n[[keep]]\nmatch = ["upstream/t/empty"]\nwhy = "test"\n')
            (repo / "rules/misc.toml").write_text(
                '[folder]\ntitle = "x"\n\n[bundle.all]\nmembers = ["misc/mix"]\n\n'
                '[service.mix]\nregion = "global"\nsources = ["upstream/t/mix"]\n')
            build(repo, repo / "dist", main_commit="c" * 40)
            snap = load_snapshot(repo / "dist")
            # The standard files the build writes are what the comparison reads rule by rule.
            read = rule_reader(repo / "dist", snap)
            rules = {name: read(name) for name in snap.totals}
            same = compare(snap, snap, baseline_rules=read, current_rules=read)
        self.assertEqual(rules, dict.fromkeys(snap.totals, frozenset({"DOMAIN-SUFFIX,example.com",
                                                                     "IP-CIDR,10.0.0.0/8,no-resolve"})))
        self.assertTrue(same.contents and same.passes)
        self.assertEqual(snap.schema, 2)
        self.assertEqual(snap.main_commit, "c" * 40)
        self.assertEqual(snap.layers, {"misc/all": "bundle", "misc/mix": "merged", "upstream/t/mix": "upstream"})
        self.assertEqual(snap.totals, {"misc/all": 2, "misc/mix": 2, "upstream/t/mix": 2})
        self.assertEqual(snap.sources, {"upstream/t/mix": "t"})
        self.assertEqual(snap.empty, frozenset({"upstream/t/empty"}))
        self.assertEqual(snap.commits, {"t": ("o/r", C1)})
        self.assertTrue(compare(snap, snap).passes)


def lock(**commits):
    return {source: {"repo": f"o/{source}", "branch": "main", "commit": commit,
                     "committed_at": "2026-11-29T10:00:04Z", "files": 2, "spec": "s"}
            for source, commit in commits.items()}


class CommitMessageTest(unittest.TestCase):
    def test_the_sources_that_moved_are_named_with_old_and_new_commit(self):
        message = commit_message(lock(a=C1, b=C2, c=C1), lock(a=C3, b=C2, c=C2))
        self.assertEqual(message, "sync: upstream snapshots of a, c\n\n"
                                  f"a: {C1[:12]} -> {C3[:12]} (o/a)\n"
                                  f"c: {C1[:12]} -> {C2[:12]} (o/c)\n")

    def test_a_source_without_a_snapshot_so_far_is_new(self):
        message = commit_message(lock(a=C1), lock(a=C1, b=C2))
        self.assertEqual(message, f"sync: upstream snapshots of b\n\nb: new -> {C2[:12]} (o/b)\n")

    def test_many_sources_are_counted_in_the_subject_and_still_listed(self):
        ids = [f"source{index:02}" for index in range(8)]
        message = commit_message(lock(**dict.fromkeys(ids, C1)), lock(**dict.fromkeys(ids, C2)))
        subject, blank, *body = message.splitlines()
        self.assertEqual((subject, blank), ("sync: upstream snapshots of 8 sources", ""))
        self.assertEqual(len(body), 8)
        self.assertLessEqual(max(map(len, message.splitlines())), 72)

    def test_a_snapshot_taken_again_at_the_same_commit_has_a_message_too(self):
        message = commit_message(lock(a=C1), lock(a=C1))
        self.assertEqual(message.splitlines()[0], "sync: upstream snapshots taken again")
        self.assertIn("No upstream commit changed", message)

    def test_the_command_compares_the_lock_before_with_the_one_in_the_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "before.json").write_text(json.dumps(lock(a=C1, b=C2)))
            (root / "sources.lock.json").write_text(json.dumps(lock(a=C3, b=C2)))
            out = io.StringIO()
            with contextlib.chdir(root), contextlib.redirect_stdout(out):
                code = main(["sync-message", "--before", "before.json"])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), f"sync: upstream snapshots of a\n\na: {C1[:12]} -> {C3[:12]} (o/a)\n")


OK = dict.fromkeys((name for name, _label in STAGES), "success")
REPORT = "## 上游同步检查\n\n### 结论\n\n**需要过目，不自动发布。** 共 1 处：\n\n1. 全集 ai/ai 的规则数少了\n"


class ReviewNoteTest(unittest.TestCase):
    def test_the_stages_are_the_steps_of_the_workflow_in_order(self):
        self.assertEqual([name for name, _label in STAGES], ["draft", "test", "build", "verify"])
        self.assertEqual(PENDING_BRANCH, "sync/pending")

    def test_the_first_stage_that_failed_is_named_with_the_end_of_its_output(self):
        output = "".join(f"line {number}\n" for number in range(1, 101))
        note = review_note(outcomes={"draft": "success", "test": "failure", "build": "skipped", "verify": "skipped"},
                           logs={"test": output, "draft": "draft: 0 change(s)\n"})
        self.assertIn("没有自动发布", note)
        self.assertIn("`sync/pending`", note)
        self.assertIn("测试", note.split("###")[0])
        self.assertNotIn("构建", note.split("###")[0])
        tail = note[note.index("### 失败输出的末尾"):]
        self.assertIn("```text\nline 61\n", tail)
        self.assertIn("line 100\n```", tail)
        self.assertNotIn("line 60\n", tail)
        self.assertNotIn("draft: 0 change(s)", note)

    def test_every_stage_can_be_the_one_that_failed(self):
        for position, (name, label) in enumerate(STAGES):
            outcomes = {stage: ("success" if index < position else "failure" if index == position else "skipped")
                        for index, (stage, _label) in enumerate(STAGES)}
            with self.subTest(stage=name):
                self.assertIn(label, review_note(outcomes=outcomes, logs={}).split("###")[0])

    def test_a_failed_stage_without_output_says_so(self):
        note = review_note(outcomes={**OK, "build": "failure", "verify": "skipped"}, logs={})
        self.assertIn("没有留下输出", note)
        self.assertNotIn("```", note)

    def test_a_comparison_that_found_something_is_the_reason_when_no_stage_failed(self):
        note = review_note(outcomes=OK, logs={}, report=REPORT)
        self.assertIn("和线上的版本比较", note.split("###")[0])
        self.assertIn(REPORT.rstrip(), note)
        self.assertNotIn("### 失败输出的末尾", note)

    def test_only_a_failure_is_a_failure(self):
        for outcomes in ({}, dict.fromkeys(OK, "skipped"), dict.fromkeys(OK, "cancelled")):
            with self.subTest(outcomes=outcomes):
                note = review_note(outcomes=outcomes, logs={"draft": "noise\n"}, report=REPORT)
                self.assertIn("和线上的版本比较", note.split("###")[0])
                self.assertNotIn("noise", note)

    def test_when_nothing_explains_it_the_run_is_where_to_look(self):
        note = review_note(outcomes=OK, logs={}, run_url="https://github.com/o/r/actions/runs/7")
        self.assertIn("没能确定", note)
        self.assertIn("https://github.com/o/r/actions/runs/7", note)

    def test_without_a_report_the_upstream_updates_are_listed(self):
        moved = lock_changes(lock(a=C1, b=C2), lock(a=C3, b=C2, c=C2))
        note = review_note(outcomes={**OK, "verify": "failure"}, logs={}, updates=moved)
        section = note[note.index("### 上游更新"):note.index("### 失败输出的末尾")]
        self.assertIn(f"- a：[`{C1[:12]}` → `{C3[:12]}`](https://github.com/o/a/compare/{C1}...{C3})\n", section)
        self.assertIn(f"- c：新来源，`{C2[:12]}`\n", section)
        self.assertNotIn("- b", section)

    def test_with_a_report_the_updates_are_not_said_twice(self):
        moved = lock_changes(lock(a=C1), lock(a=C3))
        self.assertNotIn("### 上游更新", review_note(outcomes=OK, logs={}, report=REPORT, updates=moved))

    def test_a_pull_request_says_to_merge_it_and_an_issue_links_to_opening_one(self):
        link = "https://github.com/o/r/compare/main...sync/pending?expand=1"
        pull = review_note(outcomes=OK, logs={}, report=REPORT)
        issue = review_note(outcomes=OK, logs={}, report=REPORT, pr_url=link)
        self.assertIn("合并这个 PR", pull)
        self.assertNotIn("compare/main", pull)
        self.assertIn(f"]({link})并合并", issue)
        self.assertNotIn("合并这个 PR", issue)
        for note in (pull, issue):
            self.assertIn("不要把提交推回 `sync/pending`", note)

    def test_a_failed_stage_is_not_something_to_merge_as_it_is(self):
        link = "https://github.com/o/r/compare/main...sync/pending?expand=1"
        failed = {**OK, "test": "failure", "build": "skipped", "verify": "skipped"}
        pull = review_note(outcomes=failed, logs={"test": "FAILED (failures=1)\n"})
        issue = review_note(outcomes=failed, logs={"test": "FAILED (failures=1)\n"}, pr_url=link)
        for note in (pull, issue, review_note(outcomes=OK, logs={})):
            self.assertNotIn("看过觉得没问题", note)
            self.assertIn("光合并是发布不出去的", note)
            self.assertIn("不要把提交推回 `sync/pending`", note)
        self.assertIn(f"]({link})，先不要合并", issue)  # the issue still says where a pull request can be opened
        self.assertNotIn("compare/main", pull)

    def test_credentials_in_the_output_are_not_passed_on(self):
        token = "ghs_" + "A1b2" * 10
        output = (f"fatal: unable to access 'https://x-access-token:{token}@github.com/o/r.git/'\n"
                  f"Authorization: Bearer {token}\npat github_pat_{'9z' * 20}\n")
        note = review_note(outcomes={**OK, "verify": "failure"}, logs={"verify": output})
        self.assertNotIn(token, note)
        self.assertNotIn("github_pat_9z", note)
        self.assertIn("https://<credentials>@github.com/o/r.git/", note)

    def test_backticks_and_colour_codes_in_the_output_cannot_break_the_note(self):
        output = "ok\n````\n\x1b[31mFAILED\x1b[0m (failures=1)\n"
        note = review_note(outcomes={**OK, "test": "failure"}, logs={"test": output})
        self.assertIn("`````text\nok\n````\nFAILED (failures=1)\n`````", note)

    def test_very_long_lines_and_very_long_reports_are_cut(self):
        note = review_note(outcomes={**OK, "build": "failure"}, logs={"build": "x" * 100_000 + "\nend\n"})
        self.assertLess(len(note), 6000)
        self.assertIn("end\n```", note)
        long_report = "## 上游同步检查\n\n" + "".join(f"- `upstream/a/n{index}`\n" for index in range(9000))
        note = review_note(outcomes=OK, logs={}, report=long_report)
        self.assertLess(len(note), 60_000)  # GitHub refuses a body of more than 65536 characters
        self.assertIn("报告太长", note)
        self.assertIn("### 接下来", note)

    def test_a_report_that_is_one_endless_line_is_cut_as_well(self):
        note = review_note(outcomes=OK, logs={}, report="x" * 200_000)
        self.assertLess(len(note), 60_000)
        self.assertIn("报告太长", note)
        self.assertIn("### 接下来", note)

    def note_command(self, root, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.chdir(root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(["sync-note", *args])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def test_the_command_reads_outcomes_logs_report_and_locks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "logs").mkdir()
            (root / "logs/build.log").write_text("error: misc/x is empty\n")
            (root / "logs/lock.json").write_text(json.dumps(lock(a=C1)))
            (root / "sources.lock.json").write_text(json.dumps(lock(a=C3)))
            code, out, err = self.note_command(
                root, "--stage", "draft=success", "--stage", "test=success", "--stage", "build=failure",
                "--stage", "verify=", "--logs", "logs", "--report", "logs/report.md",
                "--before", "logs/lock.json", "--run-url", "https://github.com/o/r/actions/runs/7")
            self.assertEqual((code, err), (0, ""))
            self.assertIn("error: misc/x is empty", out)
            self.assertIn(f"- a：[`{C1[:12]}` → `{C3[:12]}`](https://github.com/o/a/compare/{C1}...{C3})", out)
            self.assertIn("actions/runs/7", out)
            (root / "logs/report.md").write_text(REPORT)
            code, out, _err = self.note_command(root, *(f"--stage={name}=success" for name, _label in STAGES),
                                                "--logs", "logs", "--report", "logs/report.md",
                                                "--pr-url", "https://github.com/o/r/compare/main...sync/pending")
            self.assertEqual(code, 0)
            self.assertIn("全集 ai/ai", out)
            self.assertIn("](https://github.com/o/r/compare/main...sync/pending)", out)

    def test_the_command_refuses_a_stage_or_an_outcome_it_does_not_know(self):
        with tempfile.TemporaryDirectory() as tmp:
            for stage in ("deploy=failure", "build", "build=broken"):
                with self.subTest(stage=stage):
                    code, _out, err = self.note_command(pathlib.Path(tmp), "--stage", stage, "--logs", ".")
                    self.assertEqual(code, 2)
                    self.assertIn("--stage", err)


class PushOutcomeTest(unittest.TestCase):
    """After a push that reported an error, where main is now says what became of it."""

    def test_main_at_the_commit_means_the_push_arrived_whatever_the_client_was_told(self):
        self.assertEqual(push_outcome(base=C1, commit=C2, head=C2), PUSHED)

    def test_main_where_it_was_means_the_push_was_refused(self):
        self.assertEqual(push_outcome(base=C1, commit=C2, head=C1), REFUSED)

    def test_main_anywhere_else_means_somebody_else_moved_it(self):
        self.assertEqual(push_outcome(base=C1, commit=C2, head=C3), MOVED)

    def test_what_is_not_a_commit_id_is_an_error_not_a_guess(self):
        for base, commit, head in [(C1, C2, ""), (C1, C2, "main"), ("", C2, C2), (C1, C2[:12], C2), (C1, C1, C1)]:
            with self.subTest(base=base, commit=commit, head=head), self.assertRaises(SyncError):
                push_outcome(base=base, commit=commit, head=head)

    def test_the_command_prints_the_word_the_workflow_branches_on(self):
        for head, word in ((C2, "pushed"), (C1, "refused"), (C3, "moved")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(["sync-pushed", "--base", C1, "--commit", C2, "--head", head])
            self.assertEqual((code, out.getvalue()), (0, word + "\n"))
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["sync-pushed", "--base", C1, "--commit", C2, "--head", ""]), 1)
        self.assertEqual(out.getvalue(), "")


def run(head=C2, status="completed", conclusion="success", event="workflow_dispatch", branch="main", **more):
    """One run of the build workflow, as the API lists it."""
    return {"id": 1, "head_sha": head, "head_branch": branch, "event": event, "status": status,
            "conclusion": conclusion if status == "completed" else None, **more}


def runs(*items):
    return {"total_count": len(items), "workflow_runs": list(items)}


class PublishStateTest(unittest.TestCase):
    """Has the newest commit of main been published? The runs of the build workflow say."""

    def test_a_successful_build_of_the_commit_means_it_is_published(self):
        self.assertEqual(publish_state(C2, runs(run())), (PUBLISHED, 0))
        self.assertEqual(publish_state(C2, runs(run(event="push"))), (PUBLISHED, 0))
        # An earlier failure, or a rerun still going, does not take that back.
        self.assertEqual(publish_state(C2, runs(run(conclusion="failure"), run(), run(status="queued"))),
                         (PUBLISHED, 1))

    def test_a_build_that_is_waiting_or_running_is_left_to_finish(self):
        for status in ("queued", "in_progress", "pending", "requested", "waiting"):
            with self.subTest(status=status):
                self.assertEqual(publish_state(C2, runs(run(status=status))), (UNDERWAY, 0))
        self.assertEqual(publish_state(C2, runs(run(conclusion="failure"), run(status="queued"))), (UNDERWAY, 1))

    def test_no_run_at_all_means_nothing_ever_started_to_publish_it(self):
        self.assertEqual(publish_state(C2, runs()), (MISSING, 0))

    def test_runs_that_ended_any_other_way_do_not_count_and_are_counted(self):
        ended = [run(conclusion=conclusion) for conclusion in ("failure", "cancelled", "timed_out", "skipped",
                                                              "startup_failure", "action_required", "neutral")]
        self.assertEqual(publish_state(C2, runs(*ended)), (MISSING, len(ended)))

    def test_only_builds_of_this_commit_on_main_that_could_publish_count(self):
        others = [run(head=C1), run(head=C3, status="in_progress"),          # another commit
                  run(event="pull_request"), run(event="pull_request", status="queued"),  # never publishes
                  run(branch="sync/pending"), run(branch="review-fixes", status="queued")]
        self.assertEqual(publish_state(C2, runs(*others)), (MISSING, 0))
        self.assertEqual(publish_state(C2, runs(*others, run(event="push"))), (PUBLISHED, 0))

    def test_an_answer_that_is_not_a_list_of_runs_is_an_error_not_a_reason_to_build(self):
        for broken in ([], {}, {"message": "Not Found"}, {"workflow_runs": {}}, {"workflow_runs": ["x"]},
                       {"workflow_runs": [{"head_sha": C2}]}, {"workflow_runs": [run(status=7)]}, "<html>"):
            with self.subTest(broken=broken), self.assertRaises(SyncError):
                publish_state(C2, broken)
        with self.assertRaises(SyncError):
            publish_state("main", runs())

    def test_the_command_prints_the_state_and_how_many_runs_ended_without_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "runs.json"
            for answer, printed in ((runs(run()), "published 0\n"), (runs(run(status="queued")), "underway 0\n"),
                                    (runs(run(conclusion="failure"), run(conclusion="cancelled")), "missing 2\n")):
                path.write_text(json.dumps(answer))
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = main(["sync-published", "--head", C2, "--runs", str(path)])
                self.assertEqual((code, out.getvalue()), (0, printed))
            for text in ("<html>rate limited</html>", "", json.dumps({"message": "Bad credentials"})):
                path.write_text(text)
                with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(main(["sync-published", "--head", C2, "--runs", str(path)]), 1)
                self.assertEqual(out.getvalue(), "")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["sync-published", "--head", C2, "--runs", str(path.with_name("none"))]), 1)


TITLE = "上游同步需要过目"
BY_BOT = {"is_bot": True, "login": BOT}
BY_PERSON = {"is_bot": False, "login": "somebody"}


def issue(number, author=BY_BOT, title=TITLE):
    """An issue as `gh issue list --json number,title,author` lists it."""
    return {"number": number, "title": title, "author": author}


def pull(number, author=BY_BOT, fork=False):
    """A pull request as `gh pr list --json number,author,isCrossRepository` lists it."""
    return {"number": number, "author": author, "isCrossRepository": fork}


class OwnRequestsTest(unittest.TestCase):
    """The workflow closes, updates and comments on what it opened itself, and on nothing else."""

    def test_an_issue_is_ours_when_the_bot_opened_it_under_the_title(self):
        self.assertEqual(own_requests([issue(31), issue(30)], title=TITLE), (31, 30))

    def test_an_issue_somebody_else_opened_under_the_same_title_is_not_touched(self):
        listing = [issue(7, BY_PERSON), issue(8, {"is_bot": True, "login": "app/dependabot"}),
                   issue(9, {"is_bot": False, "login": BOT}),           # a person who took that name
                   issue(10, {"is_bot": False, "login": "github-actions"}), issue(30)]
        self.assertEqual(own_requests(listing, title=TITLE), (30,))

    def test_an_issue_of_the_bot_under_another_title_is_not_touched(self):
        self.assertEqual(own_requests([issue(5, title="上游同步需要过目 "), issue(6, title="Something else")],
                                      title=TITLE), ())

    def test_a_pull_request_is_ours_when_the_bot_opened_it_from_this_repository(self):
        listing = [pull(12), pull(13, BY_PERSON),                       # a person opened one from the same branch
                   pull(14, BY_PERSON, fork=True), pull(15, fork=True)]  # a branch of the same name in a fork
        self.assertEqual(own_requests(listing), (12,))

    def test_nothing_listed_is_nothing_ours(self):
        self.assertEqual(own_requests([]), ())
        self.assertEqual(own_requests([], title=TITLE), ())

    def test_an_answer_that_is_not_such_a_list_is_an_error_not_an_empty_list(self):
        for broken in ({}, None, "12", [12], [{"number": "12", "author": BY_BOT}], [{"number": 12}],
                       [{"number": 12, "author": "app/github-actions"}], [{"author": BY_BOT}]):
            with self.subTest(broken=broken), self.assertRaises(SyncError):
                own_requests(broken)
        with self.assertRaises(SyncError):                 # asked by title, answered without titles
            own_requests([pull(12)], title=TITLE)

    def test_the_command_prints_the_numbers_one_per_line_or_only_the_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "list.json"
            path.write_text(json.dumps([issue(7, BY_PERSON), issue(31), issue(30)]))
            for extra, printed in (((), "31\n30\n"), (("--first",), "31\n")):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = main(["sync-own", "--listing", str(path), "--title", TITLE, *extra])
                self.assertEqual((code, out.getvalue()), (0, printed))
            path.write_text(json.dumps([pull(13, BY_PERSON), pull(12)]))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(main(["sync-own", "--listing", str(path), "--first"]), 0)
            self.assertEqual(out.getvalue(), "12\n")
            path.write_text("")                                         # gh failed half way
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["sync-own", "--listing", str(path)]), 1)
            self.assertEqual(out.getvalue(), "")
