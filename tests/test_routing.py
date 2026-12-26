import json
import tempfile
import unittest
from pathlib import Path

from rr.routing import DEFAULT_PROFILE, check_profile, compare_routes


def profile():
    return {
        "rules": [
            {"type": "domain", "value": "raw.githubusercontent.com", "to": "proxy"},
            {"type": "ruleset", "value": "upstream/v2fly/category-ads-all", "to": "ads"},
            {"type": "ruleset", "value": "direct/direct", "to": "direct"},
            {"type": "ruleset", "value": "ai/ai", "to": "ai"},
            {"type": "ruleset", "value": "streaming/netflix", "to": "netflix"},
        ],
        "netflix": {"group": "netflix", "domains": ["netflix.com"]},
        "critical": {"ai": ["api.openai.com"], "direct": ["intranet.example.cn"]},
        "watch": ["raw.githubusercontent.com", "cdn.netflix.com", "chat.example.com"],
    }


def reader(*, ads=(), direct=(), ai=(), netflix=()):
    return {
        "upstream/v2fly/category-ads-all": frozenset(ads),
        "direct/direct": frozenset(direct),
        "ai/ai": frozenset(ai),
        "streaming/netflix": frozenset(netflix),
    }.__getitem__


class RouteTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "profile.json"
        self.write(profile())

    def write(self, value):
        self.path.write_text(json.dumps(value), encoding="utf-8")

    def test_earlier_ruleset_takes_an_ai_host_even_when_its_exact_rule_is_unchanged(self):
        ai = ["DOMAIN,api.openai.com"]
        direct = ["DOMAIN-SUFFIX,example.cn"]
        published = reader(ai=ai, direct=direct)
        proposed = reader(ai=ai, direct=[*direct, "DOMAIN-SUFFIX,openai.com"])
        report = compare_routes(self.path, published, proposed)
        self.assertEqual(len(report.problems), 1)
        problem, = report.problems
        for detail in ("api.openai.com", "ai/ai", "direct/direct", "DOMAIN-SUFFIX,openai.com"):
            self.assertIn(detail, problem)
        self.assertNotIn("Surge", problem)

    def test_existing_miss_and_first_release_miss_are_advisory(self):
        published = reader(ads=["DOMAIN,api.openai.com"])
        proposed = reader(direct=["DOMAIN,api.openai.com"])
        for baseline in (published, None):
            with self.subTest(baseline=baseline):
                report = compare_routes(self.path, baseline, proposed)
                self.assertEqual(report.problems, ())
                output = "\n".join(report.lines)
                self.assertIn("关键域名提醒", output)
                self.assertIn("`intranet.example.cn` 应到 `direct`，`fallback`（按 IP 或兜底）", output)
                self.assertIn("`api.openai.com` 应到 `ai`", output)

    def test_an_added_ruleset_cannot_hide_a_regression_in_the_other_rules(self):
        baseline = {"direct/direct": frozenset(), "ai/ai": frozenset(["DOMAIN,api.openai.com"]),
                    "streaming/netflix": frozenset(["DOMAIN-SUFFIX,netflix.com"])}
        report = compare_routes(self.path, baseline.__getitem__, reader(), before_names=baseline.keys())
        self.assertIn("api.openai.com", report.problems[0])
        self.assertIn("1 份规则集尚未发布", "\n".join(report.lines))

    def test_an_estimated_regex_only_regression_is_advisory(self):
        ai = ["DOMAIN,api.openai.com"]
        published = reader(ai=ai)
        proposed = reader(ai=ai, ads=[r"DOMAIN-REGEX,^api\.openai\.com$"])
        report = compare_routes(self.path, published, proposed)
        self.assertEqual(report.problems, ())
        output = "\n".join(report.lines)
        self.assertIn("`api.openai.com`（含正则估算）", output)
        self.assertIn("upstream/v2fly/category-ads-all", output)

    def test_unevaluated_regex_before_a_match_is_advisory(self):
        ai = ["DOMAIN,api.openai.com"]
        proposed = reader(ai=ai, ads=[r"DOMAIN-REGEX,^\pL+\.openai\.com$"])
        report = compare_routes(self.path, reader(ai=ai), proposed)
        self.assertEqual(report.problems, ())
        self.assertTrue(any("`api.openai.com`（含正则估算）" in line and "无法确定" in line for line in report.lines))

    def test_external_reference_checks_only_public_order_and_netflix(self):
        source = profile()
        reference = self.path.parent / "reference.json"
        data = {"rules": [dict(item, label="unused") for item in source["rules"]],
                "general": {"netflix": source["netflix"], "other": "ignored"}}
        reference.write_text(json.dumps(data))
        check_profile(reference, self.path)
        data["general"]["netflix"]["domains"].append("new.example")
        reference.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "Netflix"):
            check_profile(reference, self.path)
        data["rules"].reverse()
        reference.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "order"):
            check_profile(reference, self.path)

    def test_the_repository_supplies_an_ordered_profile_for_the_daily_workflow(self):
        path = Path(__file__).resolve().parents[1] / DEFAULT_PROFILE
        report = compare_routes(path, None, lambda name: frozenset())
        self.assertTrue(any("chatgpt.com" in line for line in report.lines))
        self.assertTrue(any("Netflix 内置名单" in line for line in report.lines))

    def test_bootstrap_precedes_netflix_and_netflix_precedes_regular_rulesets(self):
        settings = profile()
        settings["netflix"]["domains"].append("githubusercontent.com")
        self.write(settings)
        build = reader(ads=["DOMAIN-SUFFIX,githubusercontent.com", "DOMAIN-SUFFIX,netflix.com"])
        report = compare_routes(self.path, None, build)
        self.assertTrue(any("`raw.githubusercontent.com` `proxy`" in line for line in report.lines))
        self.assertTrue(any("`cdn.netflix.com` `netflix`" in line and "Netflix 内置名单" in line for line in report.lines))

    def test_ordinary_change_includes_rule_changes_with_the_same_target(self):
        published = reader(ai=["DOMAIN-SUFFIX,example.com"])
        proposed = reader(ai=["DOMAIN,chat.example.com"])
        report = compare_routes(self.path, published, proposed)
        self.assertEqual(report.problems, ())
        self.assertTrue(any("`chat.example.com`" in line and "DOMAIN-SUFFIX,example.com" in line
                            and "DOMAIN,chat.example.com" in line for line in report.lines))

    def test_netflix_lists_only_compare_suffixes_and_leave_differences_advisory(self):
        published = reader(netflix=["DOMAIN-SUFFIX,netflix.com"])
        proposed = reader(netflix=["DOMAIN,netflix.com", "DOMAIN-SUFFIX,nflxvideo.net"])
        report = compare_routes(self.path, published, proposed)
        output = "\n".join(report.lines)
        self.assertEqual(report.problems, ())
        self.assertIn("仅在 Netflix 规则集（1 项）\n\n- `nflxvideo.net`", output)
        self.assertIn("仅在 Netflix 内置名单（1 项）\n\n- `netflix.com`", output)

    def test_profile_refuses_path_traversal_bad_host_names_and_unsupported_types(self):
        for index, key, value in ((1, "value", "../private"), (1, "value", "/etc/private"),
                                  (1, "value", "upstream//file"), (1, "value", r"..\private"),
                                  (0, "value", "192.0.2.1"), (0, "value", "bad_host.example"),
                                  (0, "value", "example.org/path"), (0, "type", "ip-cidr")):
            with self.subTest(value=value):
                settings = profile()
                settings["rules"][index][key] = value
                self.write(settings)
                with self.assertRaisesRegex(ValueError, rf"profile\.json: rules\[{index}\]\.{key}"):
                    compare_routes(self.path, None, reader())

    def test_missing_and_invalid_rules_show_the_build_and_ruleset(self):
        with self.assertRaisesRegex(ValueError, r"baseline ruleset upstream/v2fly/category-ads-all"):
            compare_routes(self.path, {}.__getitem__, reader())
        with self.assertRaisesRegex(ValueError, r"current ruleset ai/ai: invalid domain"):
            compare_routes(self.path, None, reader(ai=["DOMAIN,wrong domain.example"]))
