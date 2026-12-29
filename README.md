<div align="center">

# <a name="top"></a>📚 规则总目录

**3,701** 份规则集 · **564,297** 条规则 · **8** 家上游 · 每天自动同步

[怎么引用](#use) · [全集](#bundles) · [按大类找](#folders) · [上游原样](#upstream) · [其他文件](#more)

</div>

[`kaze-kaze/routing-rules`](https://github.com/kaze-kaze/routing-rules) 发布的每一份规则集都列在这套目录里。这一页是全集和各个入口；点进一个大类或一家上游，一行就是一份规则集。

表格里的 `.list` 和 `.srs` 就是可以直接引用的地址：点开是规则内容，右键复制链接就能贴进配置。写着“—”的，是这份规则集里没有那个软件表达得了的规则，所以没有给它的文件。

> 这些页面由构建程序生成，和规则文件同一次发布，不要手改。

## <a name="use"></a>🔗 怎么引用

规则集的名字就是它的路径，比如 `ai/openai`。把名字填进下面的地址：

| 软件 | 地址 |
|---|---|
| Surge | `https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/<名字>.list` |
| Surge 拆分：域名 | `https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge-domainset/<名字>.list`（`DOMAIN-SET`） |
| Surge 拆分：剩下的 | `https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge-ruleset/<名字>.list`（`RULE-SET`） |
| Clash（mihomo） | `https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/<名字>.list` |
| Clash 拆分：域名 | `https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo-domain/<名字>.list`（`behavior: domain`，`format: text`） |
| Clash 拆分：网段 | `https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo-ipcidr/<名字>.list`（`behavior: ipcidr`，`format: text`） |
| Clash 拆分：剩下的 | `https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo-classical/<名字>.list`（`behavior: classical`，`format: text`） |
| sing-box | `https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/<名字>.srs` |
| Xray | `ext:rr-site.dat:<名字>`，网段用 `ext:rr-ip.dat:<名字>`；这两个文件在 [`release-bin` 分支的 `xray/`](https://github.com/kaze-kaze/routing-rules/tree/release-bin/xray) 下。名字里的 `@` 要写成 `_at_` |

Surge 的两个拆分文件每份规则集都有，没有规则的也有；两个都引用上，和整份 `surge/` 文件一样（写法见[仓库首页的“Surge 用拆分文件”](https://github.com/kaze-kaze/routing-rules#surge-用拆分文件)）。

Clash 的三个拆分文件每份规则集都有，没有规则的也有；三个都引用上，和整份 `mihomo/` 文件基本一样（几处差别见[仓库首页的“Clash 用拆分文件”](https://github.com/kaze-kaze/routing-rules#clash-用拆分文件)），Stash 也能用。它们都是文本，`format: text` 一定要写：不写的话 mihomo 按 YAML 读，读不进去。

各个软件的配置怎么写，看[仓库首页的“怎么引用”](https://github.com/kaze-kaze/routing-rules#怎么引用)。

想按名字找某一份：在 GitHub 上打开这个分支，按 `t` 键，输入名字（比如 `netflix`）。

## <a name="bundles"></a>⭐ 全集

可以直接写进配置的大规则集，共 49 份。“内容”一栏是它由什么并起来的，细目见 [`taxonomy.md`](taxonomy.md)。

| 规则集 | 内容 | 规则数 | Surge | Clash | sing-box |
|---|---|--:|:-:|:-:|:-:|
| 🧱 `gfw/gfw` | 1 份上游清单 | 4,474 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/gfw/gfw.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/gfw/gfw.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/gfw/gfw.srs) |
| 🐼 `cn/apple-cn` | 5 份上游清单 | 475 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/cn/apple-cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/cn/apple-cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/cn/apple-cn.srs) |
| 🐼 `cn/cn` | 5 份上游清单 | 111,079 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/cn/cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/cn/cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/cn/cn.srs) |
| 🐼 `cn/domestic` | 4 份上游清单 + 自己加的规则 | 9,006 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/cn/domestic.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/cn/domestic.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/cn/domestic.srs) |
| 🐼 `cn/google-cn` | 2 份上游清单 | 235 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/cn/google-cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/cn/google-cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/cn/google-cn.srs) |
| 🐼 `cn/tld-cn` | 1 份上游清单 | 48 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/cn/tld-cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/cn/tld-cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/cn/tld-cn.srs) |
| 🚀 `proxy/proxy` | 4 份上游清单 | 27,169 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/proxy/proxy.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/proxy/proxy.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/proxy/proxy.srs) |
| 🚀 `proxy/tld-!cn` | 1 份上游清单 | 817 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/proxy/tld-!cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/proxy/tld-!cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/proxy/tld-!cn.srs) |
| 🏠 `direct/direct` | 2 份上游清单 + 自己加的规则 | 304 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/direct/direct.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/direct/direct.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/direct/direct.srs) |
| 🏠 `direct/lan` | 4 份上游清单 | 164 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/direct/lan.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/direct/lan.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/direct/lan.srs) |
| 🧭 `geoip/cn` | 7 份上游清单 | 10,150 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/geoip/cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/geoip/cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/geoip/cn.srs) |
| 🤖 `ai/ai` | 26 个服务 + 8 份上游清单 | 1,496 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/ai/ai.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/ai/ai.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/ai/ai.srs) |
| 🤖 `ai/ai-cn` | 5 个服务 + 1 份上游清单 | 147 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/ai/ai-cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/ai/ai-cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/ai/ai-cn.srs) |
| 🎬 `streaming/streaming` | 111 个服务 + 7 份上游清单 | 2,011 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/streaming/streaming.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/streaming/streaming.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/streaming/streaming.srs) |
| 🎬 `streaming/streaming-cn` | 44 个服务 + 1 份上游清单 | 738 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/streaming/streaming-cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/streaming/streaming-cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/streaming/streaming-cn.srs) |
| 🎬 `streaming/streaming-eu` | 2 份上游清单 | 10 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/streaming/streaming-eu.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/streaming/streaming-eu.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/streaming/streaming-eu.srs) |
| 🎬 `streaming/streaming-hk` | 2 份上游清单 | 36 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/streaming/streaming-hk.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/streaming/streaming-hk.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/streaming/streaming-hk.srs) |
| 🎬 `streaming/streaming-jp` | 2 份上游清单 | 27 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/streaming/streaming-jp.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/streaming/streaming-jp.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/streaming/streaming-jp.srs) |
| 🎬 `streaming/streaming-kr` | 2 份上游清单 | 3 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/streaming/streaming-kr.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/streaming/streaming-kr.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/streaming/streaming-kr.srs) |
| 🎬 `streaming/streaming-tw` | 2 个服务 + 2 份上游清单 | 40 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/streaming/streaming-tw.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/streaming/streaming-tw.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/streaming/streaming-tw.srs) |
| 🎬 `streaming/streaming-us` | 2 份上游清单 | 49 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/streaming/streaming-us.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/streaming/streaming-us.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/streaming/streaming-us.srs) |
| 💬 `social/social` | 58 个服务 + 4 份上游清单 | 1,008 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/social/social.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/social/social.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/social/social.srs) |
| 💬 `social/social-cn` | 16 个服务 + 1 份上游清单 | 234 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/social/social-cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/social/social-cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/social/social-cn.srs) |
| 🎮 `games/game-download` | 2 份上游清单 | 517 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/games/game-download.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/games/game-download.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/games/game-download.srs) |
| 🎮 `games/games` | 64 个服务 + 3 份上游清单 | 1,024 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/games/games.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/games/games.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/games/games.srs) |
| 🎮 `games/games-cn` | 19 个服务 + 2 份上游清单 | 384 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/games/games-cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/games/games-cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/games/games-cn.srs) |
| 💻 `dev/dev` | 85 个服务 + 2 份上游清单 | 756 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/dev/dev.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/dev/dev.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/dev/dev.srs) |
| 💻 `dev/dev-cn` | 24 个服务 + 1 份上游清单 | 155 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/dev/dev-cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/dev/dev-cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/dev/dev-cn.srs) |
| 🏢 `companies/cn-expat` | 1 份上游清单 | 393 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/companies/cn-expat.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/companies/cn-expat.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/companies/cn-expat.srs) |
| 💰 `finance/bank-cn` | 1 份上游清单 | 140 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/finance/bank-cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/finance/bank-cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/finance/bank-cn.srs) |
| 💰 `finance/crypto` | 2 份上游清单 | 419 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/finance/crypto.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/finance/crypto.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/finance/crypto.srs) |
| 💰 `finance/finance` | 45 个服务 + 4 份上游清单 | 1,565 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/finance/finance.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/finance/finance.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/finance/finance.srs) |
| 🛒 `life/shopping` | 1 份上游清单 | 1,333 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/life/shopping.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/life/shopping.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/life/shopping.srs) |
| 📰 `news/news` | 101 个服务 + 3 份上游清单 | 1,646 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/news/news.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/news/news.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/news/news.srs) |
| 📰 `news/news-cn` | 14 个服务 + 3 份上游清单 | 506 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/news/news-cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/news/news-cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/news/news-cn.srs) |
| 🎓 `scholar/scholar` | 42 个服务 + 5 份上游清单 | 682 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/scholar/scholar.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/scholar/scholar.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/scholar/scholar.srs) |
| 🎓 `scholar/scholar-cn` | 15 个服务 + 3 份上游清单 + 自己加的规则 | 330 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/scholar/scholar-cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/scholar/scholar-cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/scholar/scholar-cn.srs) |
| 🌐 `network/captcha` | 1 份上游清单 | 55 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/network/captcha.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/network/captcha.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/network/captcha.srs) |
| 🌐 `network/cdn` | 4 份上游清单 | 4,982 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/network/cdn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/network/cdn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/network/cdn.srs) |
| 🌐 `network/cdn-cn` | 2 份上游清单 | 237 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/network/cdn-cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/network/cdn-cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/network/cdn-cn.srs) |
| 🌐 `network/doh` | 1 份上游清单 | 127 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/network/doh.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/network/doh.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/network/doh.srs) |
| 🌐 `network/download` | 3 份上游清单 | 1,991 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/network/download.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/network/download.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/network/download.srs) |
| 🌐 `network/netdisk` | 1 份上游清单 | 59 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/network/netdisk.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/network/netdisk.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/network/netdisk.srs) |
| 🌐 `network/netdisk-cn` | 1 份上游清单 | 90 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/network/netdisk-cn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/network/netdisk-cn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/network/netdisk-cn.srs) |
| 🌐 `network/ntp` | 1 份上游清单 | 113 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/network/ntp.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/network/ntp.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/network/ntp.srs) |
| 🌐 `network/pt` | 1 份上游清单 | 127 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/network/pt.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/network/pt.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/network/pt.srs) |
| 🌐 `network/speedtest` | 4 份上游清单 | 3,925 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/network/speedtest.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/network/speedtest.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/network/speedtest.srs) |
| 🌐 `network/vpn` | 1 份上游清单 | 69 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/network/vpn.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/network/vpn.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/network/vpn.srs) |
| 🔞 `adult/adult` | 80 个服务 + 1 份上游清单 | 6,673 | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/adult/adult.list) | [.list](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/adult/adult.list) | [.srs](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/adult/adult.srs) |

## <a name="folders"></a>🗂 按大类找

每个大类一页，里面是这个大类的全集和每一个服务。

| 大类 | 文件夹 | 全集 | 服务 | 目录 |
|---|---|--:|--:|---|
| 🧱 **被墙域名** | `gfw/` | 1 | 0 | [全部 1 份 →](index/gfw.md) |
| 🐼 **国内域名** | `cn/` | 5 | 0 | [全部 5 份 →](index/cn.md) |
| 🚀 **国外常用** | `proxy/` | 2 | 0 | [全部 2 份 →](index/proxy.md) |
| 🏠 **直连与局域网** | `direct/` | 2 | 0 | [全部 2 份 →](index/direct.md) |
| 🧭 **IP 网段** | `geoip/` | 1 | 7 | [全部 8 份 →](index/geoip.md) |
| 🤖 **AI 服务** | `ai/` | 2 | 31 | [全部 33 份 →](index/ai.md) |
| 🎬 **流媒体与影音** | `streaming/` | 8 | 159 | [全部 167 份 →](index/streaming.md) |
| 💬 **社交与通讯** | `social/` | 2 | 85 | [全部 87 份 →](index/social.md) |
| 🎮 **游戏** | `games/` | 3 | 89 | [全部 92 份 →](index/games.md) |
| 💻 **开发与技术** | `dev/` | 2 | 121 | [全部 123 份 →](index/dev.md) |
| 🛠️ **工具与效率** | `tools/` | 0 | 79 | [全部 79 份 →](index/tools.md) |
| 🏢 **大厂全家桶** | `companies/` | 1 | 199 | [全部 200 份 →](index/companies.md) |
| 💰 **金融与支付** | `finance/` | 3 | 65 | [全部 68 份 →](index/finance.md) |
| 🛒 **购物与生活** | `life/` | 1 | 138 | [全部 139 份 →](index/life.md) |
| 📰 **新闻与资讯** | `news/` | 2 | 127 | [全部 129 份 →](index/news.md) |
| 🎓 **学术与教育** | `scholar/` | 2 | 68 | [全部 70 份 →](index/scholar.md) |
| 🌐 **网络基础设施** | `network/` | 11 | 193 | [全部 204 份 →](index/network.md) |
| 🔞 **成人内容** | `adult/` | 1 | 82 | [全部 83 份 →](index/adult.md) |
| 🧩 **还没归类** | `misc/` | 0 | 3 | [全部 3 份 →](index/misc.md) · [旧地址 265 个 →](index/misc.md#aliases) |

## <a name="upstream"></a>📦 上游原样

每家上游的每一份清单原样转成一份规则集，不做合并，名字是 `upstream/<来源>/<名字>`，共 2,206 份。

| 来源 | 上游仓库 | 许可证 | 规则集 | 规则数 | 目录 |
|---|---|---|--:|--:|---|
| `dler` | [dler-io/Rules](https://github.com/dler-io/Rules) | 未声明 | 66 | 8,989 | [全部 66 份 →](index/upstream/dler.md) |
| `sukka` | [SukkaLab/ruleset.skk.moe](https://github.com/SukkaLab/ruleset.skk.moe) | AGPL-3.0 · CC-BY-SA-2.0 | 52 | 20,226 | [全部 52 份 →](index/upstream/sukka.md) |
| `v2fly` | [v2fly/domain-list-community](https://github.com/v2fly/domain-list-community) | MIT | 2,054 | 134,594 | [全部 2,054 份 →](index/upstream/v2fly.md) |
| `gfwlist` | [gfwlist/gfwlist](https://github.com/gfwlist/gfwlist) | LGPL-2.1 | 1 | 4,474 | [全部 1 份 →](index/upstream/gfwlist.md) |
| `chinalist` | [felixonmars/dnsmasq-china-list](https://github.com/felixonmars/dnsmasq-china-list) | WTFPL | 3 | 107,888 | [全部 3 份 →](index/upstream/chinalist.md) |
| `gaoyifan` | [gaoyifan/china-operator-ip](https://github.com/gaoyifan/china-operator-ip) | MIT | 26 | 44,246 | [全部 26 份 →](index/upstream/gaoyifan.md) |
| `chnroutes2` | [misakaio/chnroutes2](https://github.com/misakaio/chnroutes2) | CC-BY-SA-4.0 | 1 | 3,856 | [全部 1 份 →](index/upstream/chnroutes2.md) |
| `viewer12` | [viewer12/OverseasAI.list](https://github.com/viewer12/OverseasAI.list) | GPL-2.0 | 3 | 1,397 | [全部 3 份 →](index/upstream/viewer12.md) |

## <a name="more"></a>📎 其他文件

| 文件 | 里面是什么 |
|---|---|
| [`taxonomy.md`](taxonomy.md) | 每个全集由什么组成、每份上游清单去了哪里 |
| [`overview.md`](overview.md) | 总数、各来源贡献多少、各软件少了哪些类型的规则 |
| [`SOURCES.md`](SOURCES.md) | 每家上游锁定在哪个提交、是什么许可证 |
| [`catalog.json`](catalog.json) | 给程序读的完整清单：每份规则集的条数、组成、各软件的文件 |
| `provenance/<名字>.tsv` | 合成版和全集里每条规则出自哪份上游清单 |
| `standard/<名字>.list` | 标准写法（一行一条 `类型,值`），不针对某个软件 |
| `sing-box/<名字>.json` | sing-box 规则集的源文件；编译好的 `.srs` 在 `release-bin` 分支 |

---

<div align="center">

[↑ 回到顶部](#top)

</div>
