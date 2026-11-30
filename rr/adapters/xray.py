"""Xray .dat files: rr-site.dat (domains) and rr-ip.dat (networks).

The format is protobuf, defined in Xray-core's common/geodata/geodat.proto:
  GeoSiteList { repeated GeoSite entry = 1 }
  GeoSite     { string code = 1; repeated Domain domain = 2 }
  Domain      { Type type = 1; string value = 2 }   Type: Substr 0, Regex 1, Domain 2, Full 3
  GeoIPList   { repeated GeoIP entry = 1 }
  GeoIP       { string code = 1; repeated CIDR cidr = 2 }
  CIDR        { bytes ip = 1; uint32 prefix = 2 }
The encoder below writes exactly these messages and nothing else.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Mapping, Sequence

from rr.adapters import CAPS, AdapterOutput, split_supported, without_no_resolve
from rr.model import Kind, Rule, RuleSet
from rr.rawlayer import BuildError
from rr.wildcard import wildcard_to_regex

NAME = "xray"
SITE_FILE = "rr-site.dat"
IP_FILE = "rr-ip.dat"

_DOMAIN_TYPES = {Kind.DOMAIN_KEYWORD: 0, Kind.DOMAIN_WILDCARD: 1, Kind.DOMAIN_REGEX: 1,
                 Kind.DOMAIN_SUFFIX: 2, Kind.DOMAIN: 3}
_IP_KINDS = frozenset({Kind.IP_CIDR, Kind.IP_CIDR6})


def xray_tag(name: str) -> str:
    """Category name to use after 'ext:<file>:'. Xray reads '@' as an attribute filter."""
    return name.replace("@", "_at_")


def _varint(number: int) -> bytes:
    out = bytearray()
    while number > 0x7F:
        out.append((number & 0x7F) | 0x80)
        number >>= 7
    out.append(number)
    return bytes(out)


def _length_delimited(field: int, payload: bytes) -> bytes:
    return _varint((field << 3) | 2) + _varint(len(payload)) + payload


def _varint_field(field: int, value: int) -> bytes:
    # proto3: a field holding its default value (0) is not written.
    return _varint(field << 3) + _varint(value) if value else b""


def _domain(rule: Rule) -> bytes:
    value = wildcard_to_regex(rule.value) if rule.kind is Kind.DOMAIN_WILDCARD else rule.value
    return _varint_field(1, _DOMAIN_TYPES[rule.kind]) + _length_delimited(2, value.encode())


def _cidr(rule: Rule) -> bytes:
    network = ipaddress.ip_network(rule.value)
    return _length_delimited(1, network.network_address.packed) + _varint_field(2, network.prefixlen)


def _entry(code: str, items: Sequence[bytes]) -> bytes:
    return _length_delimited(1, code.encode()) + b"".join(_length_delimited(2, item) for item in items)


def _file(entries: Mapping[str, bytes]) -> bytes:
    return b"".join(_length_delimited(1, entries[code]) for code in sorted(entries))


def emit_all(rulesets: Sequence[RuleSet], licenses: Mapping[str, str]) -> AdapterOutput:
    out = AdapterOutput()
    owners: dict[str, str] = {}
    site: dict[str, bytes] = {}
    ip: dict[str, bytes] = {}
    for rs in rulesets:
        tag = xray_tag(rs.name)
        code = tag.upper()  # Xray looks categories up in upper case
        if code in owners:
            raise BuildError(f"Xray category {code} is produced by both {owners[code]} and {rs.name}")
        owners[code] = rs.name
        kept, omitted = split_supported(rs, CAPS[NAME])
        if omitted:
            out.omitted[rs.name] = omitted
        kept = without_no_resolve(rs, kept)  # Xray has no such option
        domains = [_domain(rule) for rule in kept if rule.kind in _DOMAIN_TYPES]
        networks = [_cidr(rule) for rule in kept if rule.kind in _IP_KINDS]
        ref = {}
        if domains:
            site[code] = _entry(code, domains)
            ref["site"] = {"file": SITE_FILE, "tag": tag}
        if networks:
            ip[code] = _entry(code, networks)
            ref["ip"] = {"file": IP_FILE, "tag": tag}
        if ref:
            out.refs[rs.name] = ref
    if site:
        out.files[f"{NAME}/{SITE_FILE}"] = _file(site)
    if ip:
        out.files[f"{NAME}/{IP_FILE}"] = _file(ip)
    return out
