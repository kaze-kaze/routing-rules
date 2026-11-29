# 规则库概览

- 规则集：2179 份
- 规则：315733 条
- 空清单：3 份

## 各来源

| 来源 | 规则集 | 规则 |
|---|---|---|
| dler | 66 | 8973 |
| sukka | 58 | 21762 |
| v2fly | 2024 | 131750 |
| gfwlist | 1 | 4424 |
| chinalist | 3 | 109783 |
| gaoyifan | 23 | 33762 |
| chnroutes2 | 1 | 3882 |
| viewer12 | 3 | 1397 |

## 各软件少了的规则

某个软件表达不了的规则类型，不会写进它的文件。下面是所有规则集加起来少了多少条。

| 软件 | 类型 | 条数 |
|---|---|---|
| surge | DOMAIN-REGEX | 424 |
| mihomo | USER-AGENT | 127 |
| mihomo | URL-REGEX | 4 |
| mihomo | AND | 53 |
| sing-box | IP-ASN | 10 |
| sing-box | PROCESS-NAME | 1 |
| sing-box | USER-AGENT | 127 |
| sing-box | URL-REGEX | 4 |
| sing-box | AND | 53 |
| xray | IP-ASN | 10 |
| xray | PROCESS-NAME | 92 |
| xray | USER-AGENT | 127 |
| xray | URL-REGEX | 4 |
| xray | AND | 53 |

## 各软件没有对应文件的规则集数

一条规则都表达不了的规则集，不给这个软件生成文件。

| 软件 | 规则集数 |
|---|---|
| surge | 9 |
| mihomo | 3 |
| sing-box | 3 |
| xray | 3 |

## 解析时没并入的行

- skipped_ip（纯 IP 行）：1 行
- skipped_regex（正则行）：1 行
- skipped_whitelist（白名单行）：33 行

## 规则最多的 10 份

| 规则集 | 规则 |
|---|---|
| upstream/chinalist/accelerated-domains.china | 109506 |
| upstream/v2fly/geolocation-!cn | 26060 |
| upstream/gaoyifan/china46 | 9677 |
| upstream/v2fly/category-companies | 8676 |
| upstream/v2fly/cn | 8571 |
| upstream/v2fly/geolocation-cn | 8540 |
| upstream/v2fly/category-porn | 6665 |
| upstream/gaoyifan/china | 6226 |
| upstream/dler/domestic-ips | 5517 |
| upstream/sukka/domainset/cdn | 4697 |

## 空清单

上游文件里没有任何规则，所以没有生成规则集。

- upstream/gaoyifan/drpeng6
- upstream/sukka/non_ip/apple_cdn
- upstream/sukka/non_ip/global_plus
