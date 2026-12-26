# 规则库概览

- 规则集：3683 份（原料 2193、合成 1441、全集 49）
- 规则：565551 条
- 另有 265 个旧地址跟随新地址更新，不重复计数。对应关系见 [分类总表](taxonomy.md#旧地址)。
- 空清单：9 份
- 去掉了标记规则的合成版和全集：5 份（上游作者写在每个文件里的记号，只留在原料层；清单见 `rules/upstream.toml` 的 `[markers]`）

## 各来源

只统计原料层。

| 来源 | 规则集 | 规则 |
|---|---|---|
| dler | 66 | 8989 |
| sukka | 52 | 20443 |
| v2fly | 2041 | 134238 |
| gfwlist | 1 | 4434 |
| chinalist | 3 | 107888 |
| gaoyifan | 26 | 45720 |
| chnroutes2 | 1 | 3847 |
| viewer12 | 3 | 1397 |

## 各软件少了的规则

某个软件表达不了的规则类型，不会写进它的文件。下面是所有规则集加起来少了多少条。

`surge-domainset`、`surge-ruleset` 是 Surge 的拆分文件，两个合起来是一份规则集；Surge 表达不了的规则记在 `surge-ruleset` 下。`mihomo-domain`、`mihomo-ipcidr`、`mihomo-classical` 是 Clash 的拆分文件，三个合起来是一份规则集；三个文件都放不下的规则记在 `mihomo-classical` 下；上游把同一个网段带和不带 `no-resolve` 各写了一行的，纯网段文件里只有一行，少掉的那行记在 `mihomo-ipcidr` 下。

| 软件 | 类型 | 条数 |
|---|---|---|
| surge | DOMAIN-REGEX | 774 |
| surge-domainset | — | 0 |
| surge-ruleset | DOMAIN-REGEX | 774 |
| mihomo | USER-AGENT | 277 |
| mihomo | URL-REGEX | 8 |
| mihomo | AND | 53 |
| mihomo-domain | — | 0 |
| mihomo-ipcidr | — | 0 |
| mihomo-classical | PROCESS-NAME | 2 |
| mihomo-classical | USER-AGENT | 277 |
| mihomo-classical | URL-REGEX | 8 |
| mihomo-classical | AND | 53 |
| sing-box | IP-ASN | 21 |
| sing-box | PROCESS-NAME | 2 |
| sing-box | USER-AGENT | 277 |
| sing-box | URL-REGEX | 8 |
| sing-box | AND | 53 |
| xray | IP-ASN | 21 |
| xray | PROCESS-NAME | 167 |
| xray | USER-AGENT | 277 |
| xray | URL-REGEX | 8 |
| xray | AND | 53 |

## 各软件没有对应文件的规则集数

一条规则都表达不了的规则集，不给这个软件生成文件。Surge 和 Clash 的拆分文件例外：每份规则集都有，没有规则的也生成，文件里只有开头的注释，比如只有 `USER-AGENT` 规则的规则集，Clash 的三个拆分文件都是 0 条。

| 软件 | 规则集数 |
|---|---|
| surge | 8 |
| surge-domainset | 0 |
| surge-ruleset | 0 |
| mihomo | 5 |
| mihomo-domain | 0 |
| mihomo-ipcidr | 0 |
| mihomo-classical | 0 |
| sing-box | 6 |
| xray | 6 |

## 解析时没并入的行

- skipped_ip（纯 IP 行）：1 行
- skipped_regex（正则行）：1 行
- skipped_whitelist（白名单行）：32 行

## 规则最多的 10 份

| 规则集 | 规则 |
|---|---|
| cn/cn | 111023 |
| upstream/chinalist/accelerated-domains.china | 107611 |
| proxy/proxy | 27154 |
| upstream/v2fly/geolocation-!cn | 26159 |
| geoip/cn | 10140 |
| upstream/gaoyifan/china-rir46 | 9667 |
| cn/domestic | 8936 |
| upstream/v2fly/category-companies | 8714 |
| upstream/v2fly/cn | 8704 |
| upstream/v2fly/geolocation-cn | 8673 |

## 空清单

上游文件里没有任何规则，所以没有生成规则集。

- upstream/gaoyifan/drpeng6
- upstream/sukka/ip/stream_eu
- upstream/sukka/ip/stream_hk
- upstream/sukka/ip/stream_jp
- upstream/sukka/ip/stream_kr
- upstream/sukka/ip/stream_tw
- upstream/sukka/ip/stream_us
- upstream/sukka/non_ip/apple_cdn
- upstream/sukka/non_ip/global_plus

## 排除了但全集里还命中的

（无）

## 排除后核对不了的

排除之后，构建会检查被排除的域名和网段是不是真的不再命中。下面这几类规则它查不全：一个 AS 号包含哪些网段，
离线查不出来；关键字规则会命中任何带着这个关键字的名字，包括被排除域名下面的子域名；正则可以不写出域名本身
就命中它的子域名；逻辑规则里可以套着域名或网段条件。所以这些排除不保证完全生效。
要保证生效，把“原因”一栏写的那类规则里相关的那一条，也写进同一份排除清单。

| 规则集 | 原因 | 排除行 | 这类规则还剩 |
|---|---|---|---|
| ai/ai | 排除了域名后缀，但规则集里还有关键字规则，名字里带着关键字的子域名仍会命中（`DOMAIN-KEYWORD`） | 34 | 10 |
| ai/ai | 排除了域名，但规则集里还有正则规则（`DOMAIN-REGEX`） | 37 | 1 |
| ai/ai | 排除了域名，但规则集里还有按网址匹配的正则规则（`URL-REGEX`） | 37 | 1 |
| direct/direct | 排除了域名后缀，但规则集里还有关键字规则，名字里带着关键字的子域名仍会命中（`DOMAIN-KEYWORD`） | 1 | 9 |
| streaming/disney | 排除了域名，但规则集里还有正则规则（`DOMAIN-REGEX`） | 1 | 1 |
| streaming/streaming | 排除了域名后缀，但规则集里还有关键字规则，名字里带着关键字的子域名仍会命中（`DOMAIN-KEYWORD`） | 1 | 14 |
| streaming/streaming | 排除了域名，但规则集里还有正则规则（`DOMAIN-REGEX`） | 1 | 7 |
