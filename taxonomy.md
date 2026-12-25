# 分类总表

## 各大类

| 大类 | 含义 | 服务 | 国内 | 国外 | 未定 | 全集 |
|---|---|---|---|---|---|---|
| gfw | 被墙域名 | 0 | 0 | 0 | 0 | gfw/gfw |
| cn | 国内域名 | 0 | 0 | 0 | 0 | cn/apple-cn、cn/cn、cn/domestic、cn/google-cn、cn/tld-cn |
| proxy | 国外常用 | 0 | 0 | 0 | 0 | proxy/proxy、proxy/tld-!cn |
| direct | 直连与局域网 | 0 | 0 | 0 | 0 | direct/direct、direct/lan |
| geoip | IP 网段 | 7 | 7 | 0 | 0 | geoip/cn |
| ai | AI 服务 | 30 | 5 | 25 | 0 | ai/ai、ai/ai-cn |
| streaming | 流媒体与影音 | 150 | 44 | 106 | 0 | streaming/streaming、streaming/streaming-cn、streaming/streaming-eu、streaming/streaming-hk、streaming/streaming-jp、streaming/streaming-kr、streaming/streaming-tw、streaming/streaming-us |
| social | 社交与通讯 | 73 | 16 | 57 | 0 | social/social、social/social-cn |
| games | 游戏 | 84 | 19 | 64 | 1 | games/game-download、games/games、games/games-cn |
| dev | 开发与技术 | 109 | 24 | 85 | 0 | dev/dev、dev/dev-cn |
| companies | 大厂全家桶 | 184 | 43 | 141 | 0 | — |
| finance | 金融与支付 | 56 | 11 | 45 | 0 | finance/bank-cn、finance/crypto、finance/finance |
| life | 购物与生活 | 91 | 43 | 48 | 0 | life/shopping |
| news | 新闻与资讯 | 115 | 14 | 101 | 0 | news/news、news/news-cn |
| scholar | 学术与教育 | 57 | 15 | 42 | 0 | scholar/scholar、scholar/scholar-cn |
| network | 网络基础设施 | 138 | 19 | 118 | 1 | network/cdn、network/cdn-cn、network/doh、network/download、network/netdisk、network/netdisk-cn、network/ntp、network/pt、network/speedtest、network/vpn |
| adult | 成人内容 | 80 | 0 | 80 | 0 | adult/adult |
| misc | 还没归类 | 265 | 71 | 154 | 40 | — |

## 每个全集由什么组成

全集可以直接写进配置。它是下面列出的清单、服务和全集的并集。

### adult/adult

规则 6673 条；来源：dler（NONE）、v2fly（MIT）

- upstream/v2fly/category-porn
- 本大类全部国外服务，共 80 个

### ai/ai

规则 1493 条；来源：dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）、viewer12（GPL-2.0）

- upstream/dler/ai-suite
- upstream/sukka/ip/ai
- upstream/sukka/non_ip/ai
- upstream/v2fly/category-ai-!cn
- upstream/v2fly/category-ai-chat-!cn
- upstream/viewer12/overseasai
- upstream/viewer12/overseasai_custom
- upstream/viewer12/overseasai_resolve
- 本大类全部国外服务，共 25 个

### ai/ai-cn

规则 140 条；来源：v2fly（MIT）

- upstream/v2fly/category-ai-cn
- 本大类全部国内服务，共 5 个

### cn/apple-cn

规则 474 条；来源：chinalist（WTFPL）、sukka（AGPL-3.0）、v2fly（MIT）

- upstream/chinalist/apple.china
- upstream/sukka/domainset/apple_cdn
- upstream/sukka/non_ip/apple_cdn
- upstream/sukka/non_ip/apple_cn
- upstream/v2fly/apple@cn

### cn/cn

规则 111023 条；来源：chinalist（WTFPL）、dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

- upstream/chinalist/accelerated-domains.china
- upstream/dler/domestic
- upstream/sukka/ip/domestic
- upstream/sukka/non_ip/domestic
- upstream/v2fly/geolocation-cn

### cn/domestic

规则 8936 条；来源：custom（AGPL-3.0）、dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

- upstream/dler/domestic
- upstream/sukka/ip/domestic
- upstream/sukka/non_ip/domestic
- upstream/v2fly/geolocation-cn

### cn/google-cn

规则 235 条；来源：chinalist（WTFPL）、v2fly（MIT）

- upstream/chinalist/google.china
- upstream/v2fly/google@cn

### cn/tld-cn

规则 48 条；来源：v2fly（MIT）

- upstream/v2fly/tld-cn

### dev/dev

规则 772 条；来源：sukka（AGPL-3.0）、v2fly（MIT）

- upstream/v2fly/category-container
- upstream/v2fly/category-dev
- 本大类全部国外服务，共 85 个

### dev/dev-cn

规则 155 条；来源：v2fly（MIT）

- upstream/v2fly/category-dev-cn
- 本大类全部国内服务，共 24 个

### direct/direct

规则 304 条；来源：custom（AGPL-3.0）、dler（NONE）、sukka（AGPL-3.0）

- upstream/dler/special
- upstream/sukka/non_ip/direct

### direct/lan

规则 164 条；来源：dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

- upstream/dler/lan
- upstream/sukka/ip/lan
- upstream/sukka/non_ip/lan
- upstream/v2fly/private

### finance/bank-cn

规则 140 条；来源：v2fly（MIT）

- upstream/v2fly/category-bank-cn

### finance/crypto

规则 418 条；来源：dler（NONE）、v2fly（MIT）

- upstream/dler/crypto
- upstream/v2fly/category-cryptocurrency

### finance/finance

规则 1564 条；来源：dler（NONE）、v2fly（MIT）

- upstream/v2fly/category-bank-jp
- upstream/v2fly/category-bank-mm
- upstream/v2fly/category-cryptocurrency
- upstream/v2fly/category-finance
- 本大类全部国外服务，共 45 个

### games/game-download

规则 517 条；来源：sukka（AGPL-3.0）、v2fly（MIT）

- upstream/sukka/domainset/game-download
- upstream/v2fly/category-game-platforms-download

### games/games

规则 1023 条；来源：dler（NONE）、v2fly（MIT）

- upstream/v2fly/category-enhance-gaming
- upstream/v2fly/category-flight-simulator
- upstream/v2fly/category-games-!cn
- 本大类全部国外服务，共 64 个

### games/games-cn

规则 384 条；来源：v2fly（MIT）

- upstream/v2fly/category-game-accelerator-cn
- upstream/v2fly/category-games-cn
- 本大类全部国内服务，共 19 个

### geoip/cn

规则 10140 条；来源：chnroutes2（CC-BY-SA-4.0）、dler（NONE）、gaoyifan（MIT）、sukka（CC-BY-SA-2.0）

- upstream/chnroutes2/chnroutes
- upstream/dler/domestic-ips
- upstream/gaoyifan/china-rir
- upstream/gaoyifan/china-rir46
- upstream/gaoyifan/china-rir6
- upstream/sukka/ip/china_ip
- upstream/sukka/ip/china_ip_ipv6

### gfw/gfw

规则 4434 条；来源：gfwlist（LGPL-2.1）

- upstream/gfwlist/gfwlist

### life/shopping

规则 1333 条；来源：v2fly（MIT）

- upstream/v2fly/category-ecommerce

### network/cdn

规则 4975 条；来源：sukka（AGPL-3.0）、v2fly（MIT）

- upstream/sukka/domainset/cdn
- upstream/sukka/ip/cdn
- upstream/sukka/non_ip/cdn
- upstream/v2fly/category-cdn-!cn

### network/cdn-cn

规则 145 条；来源：sukka（AGPL-3.0）、v2fly（MIT）

- upstream/sukka/non_ip/domestic_cdn
- upstream/v2fly/category-cdn-cn

### network/doh

规则 127 条；来源：v2fly（MIT）

- upstream/v2fly/category-doh

### network/download

规则 1992 条；来源：sukka（AGPL-3.0）

- upstream/sukka/domainset/download
- upstream/sukka/ip/download
- upstream/sukka/non_ip/download

### network/netdisk

规则 59 条；来源：v2fly（MIT）

- upstream/v2fly/category-netdisk-!cn

### network/netdisk-cn

规则 90 条；来源：v2fly（MIT）

- upstream/v2fly/category-netdisk-cn

### network/ntp

规则 113 条；来源：v2fly（MIT）

- upstream/v2fly/category-ntp

### network/pt

规则 127 条；来源：v2fly（MIT）

- upstream/v2fly/category-pt

### network/speedtest

规则 3922 条；来源：dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

- upstream/dler/speedtest
- upstream/sukka/domainset/speedtest
- upstream/v2fly/category-speedtest
- upstream/v2fly/speedtest

### network/vpn

规则 69 条；来源：v2fly（MIT）

- upstream/v2fly/category-vpnservices

### news/news

规则 1646 条；来源：dler（NONE）、v2fly（MIT）

- upstream/v2fly/category-media
- upstream/v2fly/category-tech-media
- upstream/v2fly/category-web-archive
- 本大类全部国外服务，共 101 个

### news/news-cn

规则 506 条；来源：v2fly（MIT）

- upstream/v2fly/category-blog-cn
- upstream/v2fly/category-media-cn
- upstream/v2fly/category-wiki-cn
- 本大类全部国内服务，共 14 个

### proxy/proxy

规则 27154 条；来源：dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

- upstream/dler/proxy
- upstream/sukka/non_ip/global
- upstream/sukka/non_ip/global_plus
- upstream/v2fly/geolocation-!cn

### proxy/tld-!cn

规则 817 条；来源：v2fly（MIT）

- upstream/v2fly/tld-!cn

### scholar/scholar

规则 683 条；来源：dler（NONE）、v2fly（MIT）

- upstream/dler/scholar
- upstream/v2fly/category-olympiad-in-informatics
- upstream/v2fly/category-scholar-!cn
- upstream/v2fly/category-scholar-hk
- upstream/v2fly/category-scholar-uk
- 本大类全部国外服务，共 42 个

### scholar/scholar-cn

规则 329 条；来源：custom（AGPL-3.0）、v2fly（MIT）

- upstream/v2fly/category-education-cn
- upstream/v2fly/category-mooc-cn
- upstream/v2fly/category-scholar-cn
- 本大类全部国内服务，共 15 个

### social/social

规则 1003 条；来源：dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

- upstream/v2fly/category-communication
- upstream/v2fly/category-forums
- upstream/v2fly/category-social-media-!cn
- upstream/v2fly/category-voip
- 本大类全部国外服务，共 57 个

### social/social-cn

规则 234 条；来源：v2fly（MIT）

- upstream/v2fly/category-social-media-cn
- 本大类全部国内服务，共 16 个

### streaming/streaming

规则 1984 条；来源：dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

- news/bbc
- news/fox
- news/tvb
- upstream/sukka/ip/stream
- upstream/sukka/non_ip/stream
- upstream/v2fly/category-acg
- upstream/v2fly/category-emby
- upstream/v2fly/category-entertainment
- upstream/v2fly/category-novel
- 本大类全部国外服务，共 106 个
- 去掉和这些清单相同的规则：upstream/v2fly/category-games-!cn

### streaming/streaming-cn

规则 730 条；来源：dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

- upstream/v2fly/category-entertainment-cn
- 本大类全部国内服务，共 44 个
- 去掉和这些清单相同的规则：upstream/v2fly/category-games-cn

### streaming/streaming-eu

规则 10 条；来源：sukka（AGPL-3.0）

- upstream/sukka/ip/stream_eu
- upstream/sukka/non_ip/stream_eu

### streaming/streaming-hk

规则 36 条；来源：sukka（AGPL-3.0）

- upstream/sukka/ip/stream_hk
- upstream/sukka/non_ip/stream_hk

### streaming/streaming-jp

规则 27 条；来源：sukka（AGPL-3.0）

- upstream/sukka/ip/stream_jp
- upstream/sukka/non_ip/stream_jp

### streaming/streaming-kr

规则 3 条；来源：sukka（AGPL-3.0）

- upstream/sukka/ip/stream_kr
- upstream/sukka/non_ip/stream_kr

### streaming/streaming-tw

规则 38 条；来源：sukka（AGPL-3.0）

- upstream/sukka/ip/stream_tw
- upstream/sukka/non_ip/stream_tw

### streaming/streaming-us

规则 49 条；来源：sukka（AGPL-3.0）

- upstream/sukka/ip/stream_us
- upstream/sukka/non_ip/stream_us

## 每份原料去了哪里

只列 `v2fly` 以外的来源：`v2fly` 的清单绝大多数是自己成为一个同名的服务。

| 原料 | 去向 | 方式 |
|---|---|---|
| upstream/chinalist/accelerated-domains.china | cn/cn | 全集 |
| upstream/chinalist/apple.china | cn/apple-cn | 全集 |
| upstream/chinalist/google.china | cn/google-cn | 全集 |
| upstream/chnroutes2/chnroutes | geoip/cn | 全集 |
| upstream/dler/ai-suite | ai/ai | 全集 |
| upstream/dler/apple | companies/apple | 同名 |
| upstream/dler/apple-push | companies/apple | 别名 |
| upstream/dler/common-port | — | 只留在原料层：logical rules for one setup, not the list of a service |
| upstream/dler/crypto | finance/crypto | 全集 |
| upstream/dler/discord | social/discord | 同名 |
| upstream/dler/domestic | cn/cn | 全集 |
| upstream/dler/domestic | cn/domestic | 全集 |
| upstream/dler/domestic-ips | geoip/cn | 全集 |
| upstream/dler/douyin | streaming/douyin | 同名 |
| upstream/dler/google-fcm | companies/googlefcm | 同名 |
| upstream/dler/httpdns | network/httpdns | 同名 |
| upstream/dler/lan | direct/lan | 全集 |
| upstream/dler/media/abc | streaming/abc | 同名 |
| upstream/dler/media/abema-tv | streaming/abema | 别名 |
| upstream/dler/media/amazon | companies/amazon | 同名 |
| upstream/dler/media/apple-music | streaming/apple-music | 同名 |
| upstream/dler/media/apple-news | companies/apple | 别名 |
| upstream/dler/media/apple-tv | streaming/apple-tvplus | 别名 |
| upstream/dler/media/bahamut | streaming/bahamut | 同名 |
| upstream/dler/media/bbc-iplayer | news/bbc | 别名 |
| upstream/dler/media/bilibili | streaming/bilibili | 同名 |
| upstream/dler/media/dazn | streaming/dazn | 同名 |
| upstream/dler/media/discovery-plus | streaming/discoveryplus | 同名 |
| upstream/dler/media/disney-plus | streaming/disney | 别名 |
| upstream/dler/media/dmm | life/dmm | 同名 |
| upstream/dler/media/encoretvb | news/tvb | 别名 |
| upstream/dler/media/f1-tv | streaming/formula1 | 别名 |
| upstream/dler/media/fox-now | news/fox | 别名 |
| upstream/dler/media/fox-plus | news/fox | 别名 |
| upstream/dler/media/hulu | streaming/hulu | 同名 |
| upstream/dler/media/hulu-japan | streaming/hulu-japan | 同名 |
| upstream/dler/media/iq | streaming/iq | 同名 |
| upstream/dler/media/iqiyi | streaming/iqiyi | 同名 |
| upstream/dler/media/japonx | adult/japonx | 同名 |
| upstream/dler/media/joox | streaming/joox | 同名 |
| upstream/dler/media/kkbox | streaming/kkbox | 同名 |
| upstream/dler/media/kktv | streaming/kktv | 同名 |
| upstream/dler/media/letv | streaming/le | 别名 |
| upstream/dler/media/line-tv | social/line | 别名 |
| upstream/dler/media/max | streaming/hbo | 别名 |
| upstream/dler/media/moo | streaming/moo | 同名 |
| upstream/dler/media/mytv-super | streaming/mytvsuper | 同名 |
| upstream/dler/media/netease-music | streaming/netease-music | 同名 |
| upstream/dler/media/netflix | streaming/netflix | 同名 |
| upstream/dler/media/niconico | streaming/niconico | 同名 |
| upstream/dler/media/pandora | streaming/pandora | 同名 |
| upstream/dler/media/pbs | streaming/pbs | 同名 |
| upstream/dler/media/pornhub | adult/pornhub | 同名 |
| upstream/dler/media/soundcloud | streaming/soundcloud | 同名 |
| upstream/dler/media/spotify | streaming/spotify | 同名 |
| upstream/dler/media/tencent-video | companies/tencent | 别名 |
| upstream/dler/media/viutv | streaming/viu | 别名 |
| upstream/dler/media/wetv | streaming/wetv | 同名 |
| upstream/dler/media/youku | streaming/youku | 同名 |
| upstream/dler/media/youtube | streaming/youtube | 同名 |
| upstream/dler/media/youtube-music | streaming/youtube | 别名 |
| upstream/dler/microsoft | companies/microsoft | 同名 |
| upstream/dler/mihoyo | games/mihoyo | 同名 |
| upstream/dler/paypal | finance/paypal | 同名 |
| upstream/dler/proxy | proxy/proxy | 全集 |
| upstream/dler/scholar | scholar/scholar | 全集 |
| upstream/dler/special | direct/direct | 全集 |
| upstream/dler/speedtest | network/speedtest | 全集 |
| upstream/dler/steam | games/steam | 同名 |
| upstream/dler/telegram | social/telegram | 同名 |
| upstream/dler/tiktok | streaming/tiktok | 同名 |
| upstream/gaoyifan/cernet | geoip/isp/cernet | 同名 |
| upstream/gaoyifan/cernet46 | geoip/isp/cernet | 指定 |
| upstream/gaoyifan/cernet6 | geoip/isp/cernet | 指定 |
| upstream/gaoyifan/china | — | 只留在原料层：only the networks announced in BGP; geoip/cn takes the china-rir lists, which add the registered space |
| upstream/gaoyifan/china-rir | geoip/cn | 全集 |
| upstream/gaoyifan/china-rir46 | geoip/cn | 全集 |
| upstream/gaoyifan/china-rir6 | geoip/cn | 全集 |
| upstream/gaoyifan/china46 | — | 只留在原料层：only the networks announced in BGP; geoip/cn takes the china-rir lists, which add the registered space |
| upstream/gaoyifan/china6 | — | 只留在原料层：only the networks announced in BGP; geoip/cn takes the china-rir lists, which add the registered space |
| upstream/gaoyifan/chinanet | geoip/isp/chinanet | 同名 |
| upstream/gaoyifan/chinanet46 | geoip/isp/chinanet | 指定 |
| upstream/gaoyifan/chinanet6 | geoip/isp/chinanet | 指定 |
| upstream/gaoyifan/cmcc | geoip/isp/cmcc | 同名 |
| upstream/gaoyifan/cmcc46 | geoip/isp/cmcc | 指定 |
| upstream/gaoyifan/cmcc6 | geoip/isp/cmcc | 指定 |
| upstream/gaoyifan/cstnet | geoip/isp/cstnet | 同名 |
| upstream/gaoyifan/cstnet46 | geoip/isp/cstnet | 指定 |
| upstream/gaoyifan/cstnet6 | geoip/isp/cstnet | 指定 |
| upstream/gaoyifan/drpeng | geoip/isp/drpeng | 同名 |
| upstream/gaoyifan/drpeng46 | geoip/isp/drpeng | 指定 |
| upstream/gaoyifan/drpeng6 | geoip/isp/drpeng | 指定 |
| upstream/gaoyifan/googlecn | geoip/isp/googlecn | 同名 |
| upstream/gaoyifan/googlecn46 | geoip/isp/googlecn | 指定 |
| upstream/gaoyifan/googlecn6 | geoip/isp/googlecn | 指定 |
| upstream/gaoyifan/unicom | geoip/isp/unicom | 同名 |
| upstream/gaoyifan/unicom46 | geoip/isp/unicom | 指定 |
| upstream/gaoyifan/unicom6 | geoip/isp/unicom | 指定 |
| upstream/gfwlist/gfwlist | gfw/gfw | 全集 |
| upstream/sukka/domainset/apple_cdn | cn/apple-cn | 全集 |
| upstream/sukka/domainset/cdn | network/cdn | 全集 |
| upstream/sukka/domainset/download | network/download | 全集 |
| upstream/sukka/domainset/game-download | games/game-download | 全集 |
| upstream/sukka/domainset/icloud_private_relay | companies/icloudprivaterelay | 同名 |
| upstream/sukka/domainset/speedtest | network/speedtest | 全集 |
| upstream/sukka/ip/ai | ai/ai | 全集 |
| upstream/sukka/ip/apple_services | companies/apple | 别名 |
| upstream/sukka/ip/cdn | network/cdn | 全集 |
| upstream/sukka/ip/china_ip | geoip/cn | 全集 |
| upstream/sukka/ip/china_ip_ipv6 | geoip/cn | 全集 |
| upstream/sukka/ip/domestic | cn/cn | 全集 |
| upstream/sukka/ip/domestic | cn/domestic | 全集 |
| upstream/sukka/ip/download | network/download | 全集 |
| upstream/sukka/ip/lan | direct/lan | 全集 |
| upstream/sukka/ip/neteasemusic | streaming/netease-music | 同名 |
| upstream/sukka/ip/stream | streaming/streaming | 全集 |
| upstream/sukka/ip/stream_biliintl | streaming/biliintl | 指定 |
| upstream/sukka/ip/stream_eu | streaming/streaming-eu | 全集 |
| upstream/sukka/ip/stream_hk | streaming/streaming-hk | 全集 |
| upstream/sukka/ip/stream_jp | streaming/streaming-jp | 全集 |
| upstream/sukka/ip/stream_kr | streaming/streaming-kr | 全集 |
| upstream/sukka/ip/stream_tw | streaming/streaming-tw | 全集 |
| upstream/sukka/ip/stream_us | streaming/streaming-us | 全集 |
| upstream/sukka/ip/telegram | social/telegram | 同名 |
| upstream/sukka/ip/telegram_asn | social/telegram | 别名 |
| upstream/sukka/ip/teleproto | social/telegram | 别名 |
| upstream/sukka/non_ip/ai | ai/ai | 全集 |
| upstream/sukka/non_ip/apple_cdn | cn/apple-cn | 全集 |
| upstream/sukka/non_ip/apple_cn | cn/apple-cn | 全集 |
| upstream/sukka/non_ip/apple_intelligence | ai/apple-intelligence | 同名 |
| upstream/sukka/non_ip/apple_services | companies/apple | 别名 |
| upstream/sukka/non_ip/cdn | network/cdn | 全集 |
| upstream/sukka/non_ip/cloudmounter | — | 只留在原料层：logical rules for one setup, not the list of a service |
| upstream/sukka/non_ip/direct | direct/direct | 全集 |
| upstream/sukka/non_ip/domestic | cn/cn | 全集 |
| upstream/sukka/non_ip/domestic | cn/domestic | 全集 |
| upstream/sukka/non_ip/domestic_cdn | network/cdn-cn | 全集 |
| upstream/sukka/non_ip/download | network/download | 全集 |
| upstream/sukka/non_ip/gitlab | dev/gitlab | 同名 |
| upstream/sukka/non_ip/global | proxy/proxy | 全集 |
| upstream/sukka/non_ip/global_plus | proxy/proxy | 全集 |
| upstream/sukka/non_ip/lan | direct/lan | 全集 |
| upstream/sukka/non_ip/microsoft | companies/microsoft | 同名 |
| upstream/sukka/non_ip/microsoft_cdn | companies/microsoft-cdn | 同名 |
| upstream/sukka/non_ip/my_direct | — | 只留在原料层：the author's personal lists |
| upstream/sukka/non_ip/my_git | — | 只留在原料层：the author's personal lists |
| upstream/sukka/non_ip/my_plus | — | 只留在原料层：the author's personal lists |
| upstream/sukka/non_ip/my_proxy | — | 只留在原料层：the author's personal lists |
| upstream/sukka/non_ip/my_tw | — | 只留在原料层：the author's personal lists |
| upstream/sukka/non_ip/my_us | — | 只留在原料层：the author's personal lists |
| upstream/sukka/non_ip/neteasemusic | streaming/netease-music | 同名 |
| upstream/sukka/non_ip/sogouinput | companies/sogou | 别名 |
| upstream/sukka/non_ip/stream | streaming/streaming | 全集 |
| upstream/sukka/non_ip/stream_biliintl | streaming/biliintl | 指定 |
| upstream/sukka/non_ip/stream_eu | streaming/streaming-eu | 全集 |
| upstream/sukka/non_ip/stream_hk | streaming/streaming-hk | 全集 |
| upstream/sukka/non_ip/stream_jp | streaming/streaming-jp | 全集 |
| upstream/sukka/non_ip/stream_kr | streaming/streaming-kr | 全集 |
| upstream/sukka/non_ip/stream_tw | streaming/streaming-tw | 全集 |
| upstream/sukka/non_ip/stream_us | streaming/streaming-us | 全集 |
| upstream/sukka/non_ip/telegram | social/telegram | 同名 |
| upstream/viewer12/overseasai | ai/ai | 全集 |
| upstream/viewer12/overseasai_custom | ai/ai | 全集 |
| upstream/viewer12/overseasai_resolve | ai/ai | 全集 |

## 只留在原料层的

| 原因 | 原料份数 |
|---|---|
| attribute variants of v2fly lists | 477 |
| the author's personal lists | 6 |
| ads and telemetry: out of scope | 14 |
| logical rules for one setup, not the list of a service | 2 |
| only the networks announced in BGP; geoip/cn takes the china-rir lists, which add the registered space | 3 |
| v2fly group lists that no bundle uses | 67 |
| the same rules as category-web-archive, which is in news/news | 1 |

## 待归位的

- upstream/v2fly/category-cn-expat：v2fly group list; add it to a bundle or to [[keep]]
- upstream/v2fly/category-captcha：v2fly group list; add it to a bundle or to [[keep]]

## 还在 misc 里的

共 265 个：国内 71、国外 154、未定 40

0x0 1337x 4pda 51job 8btc accuweather adblock adblockplus addtoany adguard aerogard afdian agora airwick aisiku akiko amap amplitude aparat aptoide arphic auxgroup avaxhome aviasales awempire b3log beisen betboom betterexplained bitrix bjyouth blender bmw bridgestone brightcove btdig buymeacoffee calgoncarbon capitalonline casimages cdek chatango cheetahmobile chinapower chinaso chinaz clearasil cloudconvert cloudinary code codeforces colorfulclouds comssone contentful ctexcel decryptipastore demonoid dettol dingdatech discuz disqus divar dongjiao dribbble dsn-host duckduckgo durex dyna easylist egghead enfa entermediadb esri evernote fandom faststone feedly figma filimo finish flibusta flowus focuschina fonbet fontexplorer fonts fontshop fontsinuse geetest gettyimages getui gfycat gismeteo glyphs gofundme google-registry-tld gravatar hanyi hcaptcha hdrezka hupun ihuman iina illusion imagebam imagecurl imageshack imagetwist imgbb imgur infrapedia inoreader intsig ishumei ixbt jianshu jibencaozuo jiguang jinshuju jiyukobo jushuitan jutongbao jwplayer kechuang keep kindle4rss kinopub kodik kontur lagou lavteam liberapay liepin ligastavok linakesi linguee linotype localizejs lumion lysol madshi magnit mailru maocloud mapbox meadjohnson meduza meitu miaomiaozhe mini miraheze moji monotype moonvy morisawa mortein mosmetro movefree mucinex mvideo myfonts myoffice-ru mzed narwal netcraze notion nurofen nyaa okaapps opencollective oreilly organicmaps oskelly overclockers-ru pastebin patreon petrochina pingpe pingsx piratebay pixhost polocloud polyv positive-technologies postimages pstorage pugpig qianxin quip qweather rarbg rb reabble realtype rsshub rsshub-3rd sb sber scaleflex scenesource scp servicepipe setapp sharethis sinopec sitepoint skyeng skyworth slideshare smena snapp snodehome sokolov spiceworks startpage starworld steemit strepsils suishouji sumkoo svp teambition ted tendcloud test tex tidelift tongfang translatewiki transtelecom tsquare twilio typenetwork typography uc umeng vanish vaptcha veet vokino volvo weathercn webtype whoosh wikidot wikihow windy winline wistia wiwide wjx wolai woolite wps x5 xdty xingrz youquan youzan yuanbei zendesk zeplin zhangtao zhubajie zoho

## 标记还没定的服务

这些服务照常生成，但不进本大类的国内、国外两个全集。

- games（1 个）：mihoyo
- network（1 个）：httpdns
- misc（40 个）：4pda aparat aviasales betboom bitrix cdek comssone ctexcel divar dsn-host filimo flibusta fonbet gismeteo hdrezka ixbt kinopub kodik kontur ligastavok magnit meduza mosmetro mvideo myoffice-ru netcraze oskelly overclockers-ru polocloud positive-technologies servicepipe skyeng smena snapp sokolov test transtelecom vokino whoosh winline

## 没起作用的排除

（无）

## 排除了但全集里还命中的

（无）

## 排除后核对不了的

排除之后，构建会检查被排除的域名和网段是不是真的不再命中。下面这几类规则它查不全：一个 AS 号包含哪些网段，
离线查不出来；关键字规则会命中任何带着这个关键字的名字，包括被排除域名下面的子域名；正则可以不写出域名本身
就命中它的子域名；逻辑规则里可以套着域名或网段条件。所以这些排除不保证完全生效。
要保证生效，把“原因”一栏写的那类规则里相关的那一条，也写进同一份排除清单。

| 规则集 | 原因 | 排除行 | 这类规则还剩 |
|---|---|---|---|
| ai/ai | 排除了域名后缀，但规则集里还有关键字规则，名字里带着关键字的子域名仍会命中（`DOMAIN-KEYWORD`） | 29 | 10 |
| ai/ai | 排除了域名，但规则集里还有正则规则（`DOMAIN-REGEX`） | 29 | 1 |
| ai/ai | 排除了域名，但规则集里还有按网址匹配的正则规则（`URL-REGEX`） | 29 | 1 |
| direct/direct | 排除了域名后缀，但规则集里还有关键字规则，名字里带着关键字的子域名仍会命中（`DOMAIN-KEYWORD`） | 1 | 9 |
| streaming/disney | 排除了域名，但规则集里还有正则规则（`DOMAIN-REGEX`） | 1 | 1 |
| streaming/streaming | 排除了域名后缀，但规则集里还有关键字规则，名字里带着关键字的子域名仍会命中（`DOMAIN-KEYWORD`） | 1 | 14 |
| streaming/streaming | 排除了域名，但规则集里还有正则规则（`DOMAIN-REGEX`） | 1 | 7 |
