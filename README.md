# routing-rules

自用的分流规则库。规则按大类、小类分好，一份规则集一个 `.list` 文件，Surge 和 Clash 可以直接引用它的远程地址；另有 sing-box 和 Xray 用的格式。每天自动和上游同步一次，见[每日同步](#每日同步)。

规则文件都在 [`release` 分支](https://github.com/kaze-kaze/routing-rules/tree/release)。你现在看到的 `main` 分支放的是生成它们的程序和配方，成品都是构建出来的，不手改。

## 规则目录

**每一份规则集都带链接的完整目录，看[规则总目录](https://github.com/kaze-kaze/routing-rules/blob/release/README.md)**：全集、各个大类的每一个服务、每家上游的每一份清单都在里面，点开就是可以直接引用的地址。

下面是各个大类的入口。点“Surge”或“Clash”进到那个大类的文件夹，里面一个 `.list` 文件就是一份规则集。

| 大类 | 里面是什么 | 打开文件夹 |
|---|---|---|
| `gfw/` 被墙域名 | `gfw` 是 GFW list 的域名近似版，比原始清单命中得多，见[几件要留意的事](#几件要留意的事) | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/gfw) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/gfw) |
| `cn/` 国内域名 | `cn` 是总表；`domestic` 是精选的直连名单，是 `cn` 去掉 felixonmars 那份按 DNS 收录的名单（它是给 DNS 用的，会把一些服务器在境外的网站算进来），名单外的国内网站交给 `geoip/cn` 按地址判断；另有 `apple-cn`、`google-cn`、`tld-cn` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/cn) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/cn) |
| `proxy/` 国外常用 | `proxy` 是总表，另有 `tld-!cn` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/proxy) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/proxy) |
| `direct/` 直连与局域网 | `direct` 是要直连的地址，`lan` 是局域网和私有地址 | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/direct) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/direct) |
| `geoip/` IP 网段 | `cn` 是国内 IP，`isp/` 下是国内各运营商 | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/geoip) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/geoip) |
| `ai/` AI 服务 | `ai` 是海外的全集，`ai-cn` 是国内的；其余一个服务一份，如 `openai`、`anthropic` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/ai) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/ai) |
| `streaming/` 流媒体与影音 | `streaming`、`streaming-cn` 是全集，`streaming-us` 这类按解锁地区分；其余如 `netflix`、`disney`、`spotify` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/streaming) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/streaming) |
| `social/` 社交与通讯 | `social`、`social-cn` 是全集；其余如 `telegram`、`discord` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/social) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/social) |
| `games/` 游戏 | `games`、`games-cn`、`game-download` 是全集；其余如 `steam`、`epicgames` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/games) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/games) |
| `dev/` 开发与技术 | `dev`、`dev-cn` 是全集；其余如 `github`、`docker` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/dev) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/dev) |
| `tools/` 工具与效率 | 办公、设计、字体、搜索、阅读等，按需选用，如 `figma`、`notion`、`wps` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/tools) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/tools) |
| `companies/` 大厂全家桶 | 一家公司一份，如 `google`、`apple`、`microsoft`、`tencent`。另有单独的中国企业海外业务清单 `cn-expat` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/companies) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/companies) |
| `finance/` 金融与支付 | `finance`、`crypto`、`bank-cn` 是全集；其余如 `paypal`、`binance` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/finance) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/finance) |
| `life/` 购物与生活 | `shopping` 是全集；其余如 `ebay`、`airbnb`、`meituan` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/life) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/life) |
| `news/` 新闻与资讯 | `news`、`news-cn` 是全集；其余如 `bbc`、`nytimes` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/news) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/news) |
| `scholar/` 学术与教育 | `scholar`、`scholar-cn` 是全集；其余如 `wikimedia`、`coursera` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/scholar) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/scholar) |
| `network/` 网络基础设施 | 全集有 `cdn`、`cdn-cn`、`download`、`speedtest`、`netdisk`、`netdisk-cn`、`vpn`、`doh`、`ntp`、`pt`、`captcha`；其余如 `cloudflare` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/network) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/network) |
| `adult/` 成人内容 | `adult` 是全集；其余一个站点一份 | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/adult) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/adult) |
| `misc/` 还没归类 | 新增的待分类服务，以及已搬到其他目录的旧订阅地址 | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/misc) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/misc) |
| `upstream/` 上游原样 | 每家上游的每份清单各一份，不合并，按来源分文件夹，如 `upstream/v2fly/openai` | [Surge](https://github.com/kaze-kaze/routing-rules/tree/release/surge/upstream) · [Clash](https://github.com/kaze-kaze/routing-rules/tree/release/mihomo/upstream) |

每个全集由什么组成、旧地址对应哪个新地址，看 [`taxonomy.md`](https://github.com/kaze-kaze/routing-rules/blob/release/taxonomy.md)。已有订阅和 Xray 分类名可以继续用，旧地址与新地址同步更新。目录和概览只数独立的规则集。`manifest.json` 统计全部发布地址，与 `catalog.json` 一一对应，其中的旧地址数记在 `totals.former_addresses`。

`companies/cn-expat` 包含中国企业面向海外的业务和云节点。`network/captcha` 同时包含国内外网站共用的验证服务。这两份清单供单独查找和选用，未整份并入国内或国外总表。验证码尽量跟随登录网站的出口。

找日常使用的办公、设计和阅读软件，先看 `tools/`。代码托管和开发平台归 `dev/`，网络接入、托管和验证服务归 `network/`。`tools/` 只提供单项订阅，放在一起的工具不一定适合走同一条线路。

## 怎么引用

规则集的名字就是它的路径，比如 `ai/openai`、`streaming/netflix`、`cn/cn`。地址的规律：

```
https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/<软件>/<名字>.list
```

`<软件>` 填 `surge` 或 `mihomo`，Clash 用 `mihomo`（它是现在各种 Clash 客户端的内核）。Surge 另有按类型拆开的两个文件，`<软件>` 填 `surge-domainset`、`surge-ruleset`，见下面的 [Surge 用拆分文件](#surge-用拆分文件)。Clash 另有按类型拆开的三个文件，`<软件>` 填 `mihomo-domain`、`mihomo-ipcidr`、`mihomo-classical`，见下面的 [Clash 用拆分文件](#clash-用拆分文件)。这些地址始终指向最新一次发布。

下面都用海外 AI 的全集 `ai/ai` 举例，策略名（`PROXY`、`proxy`）换成你自己配置里的。

### Surge

```
[Rule]
RULE-SET,https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/ai/ai.list,PROXY
```

### Clash（mihomo）

```yaml
rule-providers:
  ai:
    type: http
    behavior: classical
    format: text
    url: "https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/ai/ai.list"
    interval: 86400

rules:
  - RULE-SET,ai,PROXY
```

### Surge 用拆分文件

每份规则集另有两个文件，把域名和其余规则分开：

| 文件 | 里面是什么 | 引用方式 |
|---|---|---|
| `surge-domainset/<名字>.list` | 域名：`DOMAIN` 写成 `example.com`，`DOMAIN-SUFFIX` 写成 `.example.com` | `DOMAIN-SET` |
| `surge-ruleset/<名字>.list` | 剩下的：关键字、通配符、网段、`IP-ASN`、进程名、`USER-AGENT`、端口、逻辑规则等，写法和 `surge/` 文件一样，网段照旧带着上游写的 `no-resolve` | `RULE-SET` |

`DOMAIN-SET` 文件只有域名，一行一个，写起来、看起来都简单。现在的 Surge 加载 `RULE-SET` 时也会把里面的域名建成索引（[Surge 手册 Rule Sets 的 Performance 一节](https://manual.nssurge.com/rules/ruleset.html#performance)），两种写法的性能、内存没有差别，所以平时用整份 `surge/` 文件就行；想要纯域名格式的时候再用拆分文件。两个文件都引用上，和整份 `surge/` 文件效果一样：

```
[Rule]
DOMAIN-SET,https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge-domainset/ai/ai.list,PROXY,extended-matching
RULE-SET,https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge-ruleset/ai/ai.list,PROXY,no-resolve,extended-matching
```

- **每份规则集两个文件都有。** 某一类没有规则时，文件里只有开头几行 `#` 注释，一条规则也没有，比如 `surge-domainset/geoip/cn.list`。所以按上面的规律拼地址，两个都引用，不会缺文件。
- **`DOMAIN-SET` 那行不写 `no-resolve`**：里面只有域名规则，本来就不触发解析。`RULE-SET` 那行的 `no-resolve` 对这份文件里的每条 IP 规则生效，加了就都不触发解析；想完全照上游写的来（有的网段要解析），就不加，见[几件要留意的事](#几件要留意的事)。
- `extended-matching` 让域名规则也拿 TLS 的 SNI 和 HTTP 的 Host 来比，不需要可以不写。
- Surge 表达不了的规则（`DOMAIN-REGEX`）两个文件里都没有，和整份 `surge/` 文件一样，记在 `catalog.json` 里这份规则集的 `surge-ruleset` → `omitted` 下。两个文件各有几条，写在 `surge-domainset`、`surge-ruleset` 下的 `rules`。

依据：Surge 手册的 [Domain-based Rule](https://manual.nssurge.com/rules/domain.html)（`DOMAIN-SET` 文件里，普通的一行精确匹配这个域名，`.` 开头的一行匹配这个域名和它的所有子域名，`#` 或 `//` 开头的是注释）。

### Clash 用拆分文件

每份规则集另有三个文件，把规则按类型分开：

| 文件 | 里面是什么 | `behavior` |
|---|---|---|
| `mihomo-domain/<名字>.list` | 域名：`DOMAIN` 写成 `example.com`，`DOMAIN-SUFFIX` 写成 `+.example.com` | `domain` |
| `mihomo-ipcidr/<名字>.list` | 网段，一行一个，不带 `no-resolve` | `ipcidr` |
| `mihomo-classical/<名字>.list` | 剩下的：关键字、通配符、正则、`IP-ASN`、进程名、端口，写法和 `mihomo/` 文件一样 | `classical` |

`domain` 和 `ipcidr` 两种，Clash 是整份建成一个集合来查的，`classical` 则是一条一条地比。规则多的规则集（比如 `cn/cn` 有十一万条）用拆分文件，占的内存少得多，查得也快，手机上尤其明显。三个文件都引用上，和整份 `mihomo/` 文件的效果一样（差别见下面两条）：

```yaml
rule-providers:
  ai-domain:
    type: http
    behavior: domain
    format: text
    url: "https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo-domain/ai/ai.list"
    interval: 86400
  ai-classical:
    type: http
    behavior: classical
    format: text
    url: "https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo-classical/ai/ai.list"
    interval: 86400
  ai-ipcidr:
    type: http
    behavior: ipcidr
    format: text
    url: "https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo-ipcidr/ai/ai.list"
    interval: 86400

rules:
  - RULE-SET,ai-domain,PROXY
  - RULE-SET,ai-classical,PROXY
  - RULE-SET,ai-ipcidr,PROXY
```

- **每份规则集三个文件都有。** 某一类没有规则时，文件里只有开头几行 `#` 注释，一条规则也没有，比如 `mihomo-domain/geoip/cn.list`。所以按上面的规律拼地址，三个都引用，不会缺文件。
- **纯网段文件写不了 `no-resolve`**，里面的网段都按“要解析”算。不想让它触发解析，在引用它的那一行末尾加：`RULE-SET,ai-ipcidr,PROXY,no-resolve`，见[几件要留意的事](#几件要留意的事)。`IP-ASN` 在 `mihomo-classical/` 里，照旧逐条带着上游写的 `no-resolve`。上游把同一个网段带和不带 `no-resolve` 各写了一行的，这里只有一行，少掉的那行记在 `catalog.json` 里这份规则集的 `mihomo-ipcidr` → `omitted` 下。
- **带通配符的进程名（如 `qbittorrent*`）不在拆分文件里**：Clash 把它写成 `PROCESS-NAME-WILDCARD`，Stash 不认这种写法。它只在整份的 `mihomo/` 文件里；拆分文件少了几条，记在 `catalog.json` 里这份规则集的 `mihomo-classical` → `omitted` 下，和 Clash 本来就表达不了的规则记在一起。

Stash 也能用这三个文件，`behavior`、`format` 照填，不写 `type: http` 这一行（Stash 的文档里没有它，有 `url` 就是远程规则集）。

### sing-box

```json
{
  "route": {
    "rule_set": [
      {
        "type": "remote",
        "tag": "ai",
        "format": "binary",
        "url": "https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/ai/ai.srs"
      }
    ],
    "rules": [
      { "rule_set": "ai", "action": "route", "outbound": "proxy" }
    ]
  }
}
```

### Xray

先把 `rr-site.dat`（要用网段的话还有 `rr-ip.dat`）下载到 Xray 的资源目录，也就是放 `geosite.dat` 的那个目录，然后：

```json
{
  "routing": {
    "rules": [
      {
        "type": "field",
        "domain": ["ext:rr-site.dat:ai/ai"],
        "outboundTag": "proxy"
      },
      {
        "type": "field",
        "ip": ["ext:rr-ip.dat:ai/ai"],
        "outboundTag": "proxy"
      }
    ]
  }
}
```

分类名就是规则集的名字。域名在 `rr-site.dat` 里，网段在 `rr-ip.dat` 里；一份规则集没有网段时，`rr-ip.dat` 里就没有它这个分类，以 `catalog.json` 为准。

## 规则集分三层

规则集分三层，写法完全一样，哪一层都可以直接引用：

| 层 | 是什么 | 名字的写法 | 例子 |
|---|---|---|---|
| 原料层 | 上游的每一份清单，原样转成一份规则集，不做合并 | `upstream/<来源>/<名字>` | `upstream/v2fly/openai`、`upstream/dler/media/netflix` |
| 合成层 | 同一个服务在各家的清单取并集，合成一份 | `<大类>/<服务>` | `ai/openai`、`streaming/netflix`、`social/telegram` |
| 大类层 | 可以直接写进配置的“全集”，由清单、服务和别的全集组成 | `<大类>/<全集>` | `ai/ai`、`cn/cn`、`proxy/proxy`、`streaming/streaming-us` |

合成的原则是**只取并集**：参与合成的任何一家收了这条规则，它就在合成版里。同一个服务在各家名字写法不同时（比如 `Disney Plus` 和 `disney`），靠一张别名表对上。

大类见上面的[规则目录](#规则目录)。每个服务只住在一个大类里。带大类名的全集里，不带后缀的是国外的服务（如 `social/social`），带 `-cn` 的是国内的（如 `social/social-cn`）。`cn/cn` 和 `proxy/proxy` 只由各家整理好的总表组成，不把服务整份扫进去。

原料层的名字是上游原名规整来的：转小写，空格换成连字符，比如 `upstream/sukka/non_ip/ai`、`upstream/gaoyifan/china`。

每份规则集有十种文件：

| 给谁用 | 文件 | 在哪个分支 |
|---|---|---|
| 标准版（一行一条 `类型,值`，不触发解析的 IP 规则行尾多一个 `,no-resolve`） | `standard/<名字>.list` | `release` |
| Surge | `surge/<名字>.list` | `release` |
| Surge 拆分：域名（`DOMAIN-SET`） | `surge-domainset/<名字>.list` | `release` |
| Surge 拆分：剩下的（`RULE-SET`） | `surge-ruleset/<名字>.list` | `release` |
| mihomo（Clash.Meta） | `mihomo/<名字>.list` | `release` |
| mihomo 拆分：域名（`behavior: domain`） | `mihomo-domain/<名字>.list` | `release` |
| mihomo 拆分：网段（`behavior: ipcidr`） | `mihomo-ipcidr/<名字>.list` | `release` |
| mihomo 拆分：剩下的（`behavior: classical`） | `mihomo-classical/<名字>.list` | `release` |
| sing-box 规则集源文件 | `sing-box/<名字>.json` | `release` |
| sing-box 二进制规则集 | `sing-box/<名字>.srs` | `release-bin` |

Xray 用的不是一份规则集一个文件，而是两个大文件，每份规则集是里面的一个分类：

| 文件 | 内容 | 在哪个分支 |
|---|---|---|
| `xray/rr-site.dat` | 全部域名类规则 | `release-bin` |
| `xray/rr-ip.dat` | 全部网段 | `release-bin` |

二进制文件的地址：

```
https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/<名字>.srs
https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/xray/rr-site.dat
https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/xray/rr-ip.dat
```

## 怎么找

都在 `release` 分支：

- 要某一份规则集的地址：看[规则总目录](https://github.com/kaze-kaze/routing-rules/blob/release/README.md)，每份规则集一行，带各个软件的链接；它下面的 `index/` 是各个大类和各家上游的分页。
- 每个大类有什么、每个全集由什么组成、每份上游清单去了哪里：看 [`taxonomy.md`](https://github.com/kaze-kaze/routing-rules/blob/release/taxonomy.md)。
- 总共多少份、每个上游贡献多少、每个软件少了哪些类型：看 [`overview.md`](https://github.com/kaze-kaze/routing-rules/blob/release/overview.md)。
- 每份规则集有多少条、由什么合成、每个软件怎么引用：看 [`catalog.json`](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/catalog.json)。Surge 的两个、Clash 的三个拆分文件各有几条，写在 `surge-domainset`、`surge-ruleset`、`mihomo-domain`、`mihomo-ipcidr`、`mihomo-classical` 下的 `rules`。
- 合成版和全集里每条规则出自哪份上游清单：看 `provenance/<名字>.tsv`，一行一条规则，写着 `类型`、`值`、`出处`；不触发解析的 IP 规则，`值`的末尾带 `,no-resolve`，和标准版里那一行对得上。

## 自己加减规则

想给某份合成版或全集多加几条、或者去掉几条，不要改成品，写在 `custom/` 下：加的写在 `custom/add/<名字>.list`，去掉的写在 `custom/exclude/<名字>.list`。排除是按效果算的：排除之后这份规则集必须真的不再命中它，否则构建失败并指出是哪条规则还盖着。只想去掉一条宽的规则、留着它下面的具体规则（比如去掉整个 `.cn` 的 `DOMAIN-SUFFIX,cn`、留着一个个具体的 `.cn` 网站），写在 `custom/drop/<名字>.list`，它只去掉写法完全相同的那一条，见 [`custom/README.md`](custom/README.md#按字面删掉) 的“按字面删掉”。写法和注意事项见 [`custom/README.md`](custom/README.md)。

原料层永远是上游的原样，不受这几种清单影响。

## 归并关系在哪

哪些上游清单合成哪个服务、每个全集由什么组成，都写在 [`rules/`](rules) 下，不在代码里：

- `rules/<大类>.toml` 里写这个大类的全集（`[bundle.…]`）和服务（`[service.…]`）。搬动已经发布的服务时，把服务段和关联的 `[[added]]` 一起搬走，更新引用和 `custom/` 路径，并把旧全名追加到服务的 `formerly` 里，例如 `formerly = ["misc/figma"]`。旧名只供订阅，编辑和引用配方时用新名。
- 服务的 `region` 决定按地区收录时属于哪一组。只想整理目录、保留地区信息，同时保持原有全集不变时，用 `auto_bundle = false` 退出按地区自动收录。全集显式列在 `members` 里的服务和上游总表仍然生效。
- `rules/upstream.toml`：别名表（`[aliases]`）、故意只留在原料层的清单（`[[keep]]`）、等人处理的清单（`[[pending]]`）。

`rules/` 下只认各大类的配方和 `upstream.toml`。多出别的文件、写了不认识的键，构建都会报错。名字以 `.` 开头的文件除外（比如 Mac 上的 `.DS_Store`、编辑器的临时文件），它们会被忽略。

上游多了新清单时，跑 `python3 -m rr draft`。它按名字把新清单并进已有的服务，或者起草成一个新服务，**只往这些文件的末尾追加**，不改动已经写在里面的内容。有清单没有归位时，构建会失败并提示跑这条命令。

## 几件要留意的事

**名字里带 `@` 的规则集，在 Xray 里的分类名不一样。** Xray 会把 `@` 后面的内容当成属性筛选，所以分类名里的 `@` 都换成了 `_at_`。比如 `upstream/v2fly/apple@cn`，在 Xray 里要写 `ext:rr-site.dat:upstream/v2fly/apple_at_cn`。拿不准就以 `catalog.json` 里这份规则集的 `xray` → `tag` 为准。其他软件的文件名不受影响。

**各个软件支持的规则类型不一样。** 某个软件表达不了的规则不会写进它的文件，所以同一份规则集在不同软件里条数可能不同。少了哪些类型、各多少条，记在 `catalog.json` 里这份规则集对应软件的 `omitted` 下。比如 `upstream/v2fly/openai` 的 Surge 版少 1 条 `DOMAIN-REGEX`。如果一条都表达不了，这个软件就没有这份文件；Surge 的两个、Clash 的三个拆分文件例外，每份规则集都有。另外，进程名规则来自各个上游，桌面程序名和安卓包名的写法混在一起，在 sing-box 和 mihomo 里不一定每条都生效；带通配符的进程名（如 `qbittorrent*`）sing-box 表达不了，Clash 的拆分文件也不收（Stash 不认 `PROCESS-NAME-WILDCARD`），同样记在 `omitted` 里。

**`gfw/gfw` 是 GFW list 的域名近似版，比原始清单命中得多。** 原始清单是写给浏览器扩展的，规则可以细到某个网址；分流规则只认域名，转换时有两处放宽：

- 带路径的条目放宽成了整个域名。清单里只写了 `w3s.link` 的 `/ipfs` 这一段路径，这里是 `DOMAIN-SUFFIX,w3s.link`：这个域名和它的所有子域名都命中。
- 白名单例外没有保留。清单收了 `android.com`，又把 `ci.android.com` 列为例外（`@@` 开头的行）；这里只有 `DOMAIN-SUFFIX,android.com`，`ci.android.com` 照样命中。被跳过的白名单行有多少，见 [`overview.md`](https://github.com/kaze-kaze/routing-rules/blob/release/overview.md) 的“解析时没并入的行”（`skipped_whitelist`）。

所以把 `gfw/gfw` 指向代理时，原本被例外的、或者只有个别路径受限的站点，也会整个走代理。这里没有另做例外清单；个别域名不想跟着走，在自己的配置里把它的规则写在 `gfw/gfw` 这一条前面。

**IP 规则带不带 `no-resolve`，跟随上游。** 请求的目标是域名时，Surge 和 Clash 走到一条 IP 规则（`IP-CIDR`、`IP-CIDR6`、`IP-ASN`）会先解析这个域名，再拿解析出的地址来比。规则行尾带 `,no-resolve` 的不触发解析，只对已经知道地址的请求生效。上游的这一行写了 `no-resolve`，这里的文件里就带着；上游没写，这里也不加。只有网段、没有这个选项的清单（`upstream/gaoyifan/…`、`upstream/chnroutes2/…`）按“要解析”算。几家合成一份时，同一个网段只要有一家是要解析的，合成版里就是要解析的那一条。

所以 `geoip/cn`（国内 IP）和 `direct/lan`（局域网）**会触发解析**，用法等同 `GEOIP,CN`：放在域名规则的后面，前面没接住的域名请求走到这里时才解析。想让某一份规则集整份都不触发解析，在引用它的那一行末尾加 `no-resolve`：

```
# Surge
RULE-SET,https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/geoip/cn.list,DIRECT,no-resolve
```

```yaml
# Clash（mihomo），cn-ip 是 rule-providers 里给它起的名字
rules:
  - RULE-SET,cn-ip,DIRECT,no-resolve
```

依据：Surge 手册的 [Options on the RULE-SET Line](https://manual.nssurge.com/rules/ruleset.html)（加在这一行上的 `no-resolve` 对整份规则集里的每条规则生效）；mihomo 文档的[附加参数 `no-resolve`](https://wiki.metacubex.one/config/rules/#no-resolve) 和[快捷配置](https://wiki.metacubex.one/example/conf/)里的 `RULE-SET,private_ip,直连,no-resolve`。sing-box 和 Xray 没有这个选项，同一个网段的两种写法在它们的文件里是同一条。Clash 的纯网段文件（`mihomo-ipcidr/`）也一样：这种文件写不了 `no-resolve`，里面的网段都按要解析算，要不触发解析就在引用它的那一行加 `no-resolve`。

## 上游和许可证

用了哪些上游、各自锁在哪个提交、是什么许可证，见 `release` 分支的 [`SOURCES.md`](https://github.com/kaze-kaze/routing-rules/blob/release/SOURCES.md)。

- 这个仓库自己的代码、配方和 `custom/` 下自己写的规则是 AGPL-3.0，见 [`LICENSE`](LICENSE)。
- `upstream/` 下是上游文件的原样快照，沿用各自上游的许可证；上游带许可证文件的，一起保存在对应目录里。
- 其中 `dler-io/Rules` 上游没有声明许可证，这里保留出处标注，对方有异议就移除。
- 合成版和全集是几家上游的并集，同一份里可能有不同许可证的内容。每份的文件头部（`# sources:` 一行）和 `catalog.json` 里都列出了它的全部来源和各自的许可证；每条规则出自哪家，见 `provenance/<名字>.tsv`。

## 每日同步

上游的快照每天自动更新一次，不用手工跑。[`sync`](.github/workflows/sync.yml) 这个工作流每天 UTC 11:37（北京时间 19:37）运行；GitHub 的定时任务常会晚几分钟到几十分钟。

它做的事：

1. 取各个上游的最新提交。都没有变化时，仍然复查已有分类和推荐配置里的域名，结果写进运行摘要，然后跳到第 5 步。
2. 有更新时，给新出现的清单找位置（就是 `rr draft`），跑全部测试，构建，再用官方 sing-box 和 Xray 核对成品。
3. 把这一版和线上正在发布的那一版比较，检查分类变化和关键域名最先命中的策略组。
4. 没有异常：把新快照提交到 `main`，由 [`build`](.github/workflows/build.yml) 发布到 `release` 和 `release-bin`。全程不需要人。
5. 最后核对发布有没有跟上，每次运行都做，上游没有变化的那天也做：`main` 的最新提交如果没有一次成功的 `build` 运行，也没有正在排队或运行的，就启动一次 `build` 去发布，并写在这次运行的摘要里。所以哪天推到了 `main`、`build` 却失败了或者没能启动，下一次同步会自己补上。

下面任何一种情况算异常，这一版**不会**自动发布：

- 某个上游来源的原料规则，被删掉的超过线上条数的 10%，或者新增的超过线上条数的 30%；
- 某个全集的规则，被删掉的超过线上条数的 10%，或者新增的超过线上条数的 30%；
- 某份规则集（不论哪一层）新出现了范围极大的规则：IPv4 前缀短于 /8 的网段、IPv6 前缀短于 /16 的网段、只有一段的域名后缀（整个顶级域，比如 `com`）、不到 3 个字符的关键字、能命中多个互不相干域名的关键字、通配符或正则（比如关键字 `com`）。一条这样的规则不改变条数，却能改变一整个地址族或一整个顶级域的去向。线上同名规则集里已经有的不算，只看新出现的；整份都是新的规则集里的也算，第一次要有人看一眼；
- 线上有的规则集在这一版里不见了，不论哪一层；或者规则集还在，但给某个软件的文件不再生成了（比如它只剩下 sing-box 表达不了的规则）。已经发布的地址消失，引用它的配置就取不到文件了；
- [推荐配置](checks/README.md)引用的规则集缺失，或关键域名原本能命中预期组，现在按 Surge 的域名规则命中了其他组或不再命中。含正则的估算、已有偏差、观察域名和 Netflix 后缀名单差异只提醒；
- 找位置、测试、构建、核对里有一步失败。

前两条是拿两边的标准文件逐条比出来的增删，不是只看总数：条数差不多、内容却整体换掉了，同样算。增删不到 20 条的不算：小的全集只有几条规则，加减一个服务就会超过比例。线上的版本没有带标准文件时（很早以前的版本）退回只比条数，前三条变成“条数比线上少了 10% 以上，或者多了 30% 以上”，报告开头会写明。

**异常时去哪里看。** `main` 和线上都不动。新快照的提交放在 `sync/pending` 分支上，并开一个标题是“上游同步需要过目”的 PR，正文里是比较报告，或者失败的是哪一步和它输出的末尾；已经有这个 PR 时更新它的正文。这次运行在 Actions 页面上显示为失败。仓库没有允许 Actions 创建 PR 时，开的是一个同名的 issue，里面有从 `sync/pending` 创建 PR 的链接；第二天还异常，就在这个 issue 下面评论。看过之后：

- 只是增删多了、或者新出现的那条大范围规则确实是上游有意加的，觉得没问题：合并这个 PR，`main` 上的构建会照常发布。
- 有一步失败了：光合并发布不出去，同一步在 `main` 的构建里也会失败，要先修。
- 什么都不做也可以：每天都会重新比较一遍，恢复正常后会自动发布，并把 PR 或 issue 关掉。
- 不要把提交推到 `sync/pending` 上，下一次同步会把这个分支整个覆盖。
- 同步只更新、评论和关闭它自己开的 PR 和 issue，也就是作者是 `github-actions` 机器人的那些。别人用同一个标题开的 issue、从 fork 里同名分支开的 PR，它不会去动，也不会把报告写进去。

**去哪里看每天的分类。** 打开 Actions → `sync` → 某一次运行，查看“分类复查”。`rules/upstream.toml` 中的 `[[pending]]` 和 `misc/` 里的待分类服务会每天提醒。首次写入时用 `since` 记录 UTC 日期，之后显示已等天数。拿不准分类不影响发布。归位后删掉对应的 `[[pending]]`，或把服务从 `misc/` 搬到目标目录并保留旧地址。

新清单先查同名服务和别名。需要创建服务时，优先使用配方里的 `names`，再按 `folder_priority` 查看上游分类。只借用了广告或遥测条目的分类不算。报告列出新增服务、按地区自动收入它的全集、并入已有服务的新清单，以及已有服务的上游分类变化。跨类重叠平时只报总数，新增或变化时才展开。已归类的服务只给出建议，保留人工选择。旧版本缺少分类记录时先建立比较基线。

有更新时，比较报告还列出每个来源的提交和规则增删、新增和消失的规则集、增删最多的 20 份规则集、新出现的范围极大的规则，以及新进“待归位”的清单。触发异常的规则太多时只列前面一部分。

另外两种情况不开 PR，下一次再来。某个上游取不到时（网络、限流，或者上游把仓库、目录挪走了），它留在原来的快照上，其余的照常同步、照常发布；这次运行在 Actions 页面上显示为失败，摘要里写着是哪一个、为什么。同步期间 `main` 有了新提交时放弃这一次，不算失败。

**比较必须有线上的版本可比。** 线上没有 `release` 分支时，同步不会把这一版当成“第一次发布”放行，而是运行失败，并在摘要里说明原因。新仓库第一次要先让 `build` 发布一次：Actions 页面 → `build` → Run workflow（分支选 `main`），或者 `gh workflow run build.yml --ref main`；之后每日同步才有可比的版本。`release` 分支被误删时也一样处理：手动运行一次 `build` 重新发布。

**手动触发一次。** Actions 页面 → `sync` → Run workflow，或者：

```bash
gh workflow run sync.yml
```

## 本地怎么跑

需要 Python 3.12 或更新的版本，只用标准库，不用装任何包。命令都在仓库根目录运行。

```bash
python3 -m rr fetch                    # 把上游快照更新到各自分支的最新提交
python3 -m rr draft                    # 给还没归位的上游清单找位置，追加到 rules/ 下的文件末尾
python3 -m rr draft --check --review review.md --routes checks/recommended.json  # 只读复查分类和当前分流
python3 -m rr check-profile FILE       # 离线核对本地推荐配置的规则顺序和 Netflix 名单
python3 -m rr build --with-binaries    # 构建全部成品到 dist/，并用官方 sing-box 编译 .srs
python3 -m rr verify                   # 用官方 sing-box 和 Xray 检查成品读得进去、匹配得上
python3 -m rr sync-check --baseline DIR  # 拿 dist/ 和线上那一版比较，看能不能不经人看就发布
```

- `fetch` 要访问 GitHub 接口，不带令牌容易被限流，可以这样跑：`GITHUB_TOKEN=$(gh auth token) python3 -m rr fetch`。某个上游取不到时，其余的照常更新，命令最后会列出失败的那几个。每个上游的压缩包、它展开后的总量、从中取用的文件数都有上限（默认 64 MiB、256 MiB、5000 个），超了就不取这个上游，并报出是哪一个、实际多大；确实需要更大时，在 [`sources.toml`](sources.toml) 里给这个来源单独设 `limits`。
- `draft --check` 不写配方。有新清单需要写入时返回 1。加 `--review FILE` 输出分类复查报告，再加 `--routes FILE` 同时检查域名，无需构建发布文件。
- `sync-check` 默认读取仓库里的 [`checks/recommended.json`](checks/recommended.json)，也可以用 `--routes FILE` 指定另一份检查文件。每日同步显式指定这份文件。外部推荐配置更新后，按[域名检查说明](checks/README.md)核对顺序、更新样本。
- `build` 不联网，同样的快照每次构建出来的文件一模一样。不加 `--with-binaries` 就只出文本文件和 Xray 的 `.dat`。配方里写的断言（某个域名必须命中、必须不命中）不满足时构建失败；`verify` 会再用官方 sing-box 把这些断言核对一遍。
- `build --with-binaries` 和 `verify` 第一次运行会从官方 Release 下载 sing-box 和 Xray（版本和校验值锁在 [`tools.toml`](tools.toml)），放在 `.cache/` 下，只支持 Linux x86-64。
- `sync-check` 就是每日同步里做比较的那一步，不联网。`--baseline` 指向一个目录，里面放线上那一版的 `catalog.json`、`manifest.json` 和 `standard/` 目录，比如先 `git fetch origin release`，再 `git archive FETCH_HEAD catalog.json manifest.json standard | tar -x -C DIR`。目录里没有 `standard/` 时只比条数。两个文件都没有时，命令报错退出：没有可以比较的版本；确实还没有发布过、想直接放行，要明确加上 `--first-publish`。报告默认打印出来，加 `--report FILE` 就写成文件。退出码 0 是放行，3 是有异常，其他是用法不对或文件读不了。三个阈值可以改：`--max-drop 10`、`--max-growth 30`（百分比，分别管删掉的和新增的）和 `--min-change 20`（条数）。
- 另有五个命令是给每日同步的工作流用的：`sync-message` 生成那次提交的提交信息，`sync-note` 生成 PR 或 issue 的正文，`sync-pushed` 判断推送到 `main` 的结果（推上去了、被拒绝了、还是 `main` 被别人动过），`sync-published` 根据 `build` 的运行记录判断 `main` 的最新提交发布了没有，`sync-own` 从一批 PR 或 issue 里挑出同步自己开的那些。
- 跑测试：`python3 -m unittest discover -s tests -t . -v`
