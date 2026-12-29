# 分类总表

## 各大类

| 大类 | 含义 | 服务 | 国内 | 国外 | 未定 | 全集 |
|---|---|---|---|---|---|---|
| gfw | 被墙域名 | 0 | 0 | 0 | 0 | gfw/gfw |
| cn | 国内域名 | 0 | 0 | 0 | 0 | cn/apple-cn、cn/cn、cn/domestic、cn/google-cn、cn/tld-cn |
| proxy | 国外常用 | 0 | 0 | 0 | 0 | proxy/proxy、proxy/tld-!cn |
| direct | 直连与局域网 | 0 | 0 | 0 | 0 | direct/direct、direct/lan |
| geoip | IP 网段 | 7 | 7 | 0 | 0 | geoip/cn |
| ai | AI 服务 | 31 | 5 | 26 | 0 | ai/ai、ai/ai-cn |
| streaming | 流媒体与影音 | 159 | 44 | 109 | 6 | streaming/streaming、streaming/streaming-cn、streaming/streaming-eu、streaming/streaming-hk、streaming/streaming-jp、streaming/streaming-kr、streaming/streaming-tw、streaming/streaming-us |
| social | 社交与通讯 | 85 | 18 | 67 | 0 | social/social、social/social-cn |
| games | 游戏 | 89 | 20 | 64 | 5 | games/game-download、games/games、games/games-cn |
| dev | 开发与技术 | 121 | 27 | 93 | 1 | dev/dev、dev/dev-cn |
| tools | 工具与效率 | 79 | 18 | 57 | 4 | — |
| companies | 大厂全家桶 | 199 | 55 | 143 | 1 | companies/cn-expat |
| finance | 金融与支付 | 65 | 14 | 51 | 0 | finance/bank-cn、finance/crypto、finance/finance |
| life | 购物与生活 | 138 | 56 | 71 | 11 | life/shopping |
| news | 新闻与资讯 | 127 | 16 | 106 | 5 | news/news、news/news-cn |
| scholar | 学术与教育 | 68 | 18 | 48 | 2 | scholar/scholar、scholar/scholar-cn |
| network | 网络基础设施 | 193 | 33 | 153 | 7 | network/captcha、network/cdn、network/cdn-cn、network/doh、network/download、network/netdisk、network/netdisk-cn、network/ntp、network/pt、network/speedtest、network/vpn |
| adult | 成人内容 | 82 | 0 | 82 | 0 | adult/adult |
| misc | 还没归类 | 3 | 1 | 0 | 2 | — |

## 每个全集由什么组成

全集可以直接写进配置。它是下面列出的清单、服务和全集的并集。

### adult/adult

规则 6673 条；来源：dler（NONE）、v2fly（MIT）

- upstream/v2fly/category-porn
- 按地区收录本大类的国外服务，共 80 个
- 未按地区自动收录：awempire、illusion

### ai/ai

规则 1496 条；来源：custom（AGPL-3.0）、dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）、viewer12（GPL-2.0）

- upstream/dler/ai-suite
- upstream/sukka/ip/ai
- upstream/sukka/non_ip/ai
- upstream/v2fly/category-ai-!cn
- upstream/v2fly/category-ai-chat-!cn
- upstream/viewer12/overseasai
- upstream/viewer12/overseasai_custom
- upstream/viewer12/overseasai_resolve
- 本大类全部国外服务，共 26 个

### ai/ai-cn

规则 147 条；来源：v2fly（MIT）

- upstream/v2fly/category-ai-cn
- 本大类全部国内服务，共 5 个

### cn/apple-cn

规则 475 条；来源：chinalist（WTFPL）、sukka（AGPL-3.0）、v2fly（MIT）

- upstream/chinalist/apple.china
- upstream/sukka/domainset/apple_cdn
- upstream/sukka/non_ip/apple_cdn
- upstream/sukka/non_ip/apple_cn
- upstream/v2fly/apple@cn

### cn/cn

规则 111079 条；来源：chinalist（WTFPL）、dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

- upstream/chinalist/accelerated-domains.china
- upstream/dler/domestic
- upstream/sukka/ip/domestic
- upstream/sukka/non_ip/domestic
- upstream/v2fly/geolocation-cn

### cn/domestic

规则 9006 条；来源：custom（AGPL-3.0）、dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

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

### companies/cn-expat

规则 393 条；来源：v2fly（MIT）

- upstream/v2fly/category-cn-expat

### dev/dev

规则 756 条；来源：sukka（AGPL-3.0）、v2fly（MIT）

- upstream/v2fly/category-container
- upstream/v2fly/category-dev
- 按地区收录本大类的国外服务，共 85 个
- 未按地区自动收录：contentful、localizejs、pastebin、sitepoint、tex、tidelift、translatewiki、twilio

### dev/dev-cn

规则 155 条；来源：v2fly（MIT）

- upstream/v2fly/category-dev-cn
- 按地区收录本大类的国内服务，共 24 个
- 未按地区自动收录：agora、chinaz、discuz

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

规则 419 条；来源：dler（NONE）、v2fly（MIT）

- upstream/dler/crypto
- upstream/v2fly/category-cryptocurrency

### finance/finance

规则 1565 条；来源：dler（NONE）、v2fly（MIT）

- upstream/v2fly/category-bank-jp
- upstream/v2fly/category-bank-mm
- upstream/v2fly/category-cryptocurrency
- upstream/v2fly/category-finance
- 按地区收录本大类的国外服务，共 45 个
- 未按地区自动收录：buymeacoffee、gofundme、liberapay、opencollective、patreon、sber

### games/game-download

规则 517 条；来源：sukka（AGPL-3.0）、v2fly（MIT）

- upstream/sukka/domainset/game-download
- upstream/v2fly/category-game-platforms-download

### games/games

规则 1024 条；来源：dler（NONE）、v2fly（MIT）

- upstream/v2fly/category-enhance-gaming
- upstream/v2fly/category-flight-simulator
- upstream/v2fly/category-games-!cn
- 本大类全部国外服务，共 64 个

### games/games-cn

规则 384 条；来源：v2fly（MIT）

- upstream/v2fly/category-game-accelerator-cn
- upstream/v2fly/category-games-cn
- 按地区收录本大类的国内服务，共 19 个
- 未按地区自动收录：starworld

### geoip/cn

规则 10150 条；来源：chnroutes2（CC-BY-SA-4.0）、dler（NONE）、gaoyifan（MIT）、sukka（CC-BY-SA-2.0）

- upstream/chnroutes2/chnroutes
- upstream/dler/domestic-ips
- upstream/gaoyifan/china-rir
- upstream/gaoyifan/china-rir46
- upstream/gaoyifan/china-rir6
- upstream/sukka/ip/china_ip
- upstream/sukka/ip/china_ip_ipv6

### gfw/gfw

规则 4474 条；来源：gfwlist（LGPL-2.1）

- upstream/gfwlist/gfwlist

### life/shopping

规则 1333 条；来源：v2fly（MIT）

- upstream/v2fly/category-ecommerce

### network/captcha

规则 55 条；来源：v2fly（MIT）

- upstream/v2fly/category-captcha

### network/cdn

规则 4982 条；来源：sukka（AGPL-3.0）、v2fly（MIT）

- upstream/sukka/domainset/cdn
- upstream/sukka/ip/cdn
- upstream/sukka/non_ip/cdn
- upstream/v2fly/category-cdn-!cn

### network/cdn-cn

规则 237 条；来源：sukka（AGPL-3.0）、v2fly（MIT）

- upstream/sukka/non_ip/domestic_cdn
- upstream/v2fly/category-cdn-cn

### network/doh

规则 127 条；来源：v2fly（MIT）

- upstream/v2fly/category-doh

### network/download

规则 1991 条；来源：sukka（AGPL-3.0）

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

规则 3925 条；来源：dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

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
- 按地区收录本大类的国外服务，共 101 个
- 未按地区自动收录：chinapower、pugpig、tsquare、xdty、xingrz

### news/news-cn

规则 506 条；来源：v2fly（MIT）

- upstream/v2fly/category-blog-cn
- upstream/v2fly/category-media-cn
- upstream/v2fly/category-wiki-cn
- 按地区收录本大类的国内服务，共 14 个
- 未按地区自动收录：bjyouth、jianshu

### proxy/proxy

规则 27169 条；来源：dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

- upstream/dler/proxy
- upstream/sukka/non_ip/global
- upstream/sukka/non_ip/global_plus
- upstream/v2fly/geolocation-!cn

### proxy/tld-!cn

规则 817 条；来源：v2fly（MIT）

- upstream/v2fly/tld-!cn

### scholar/scholar

规则 682 条；来源：dler（NONE）、v2fly（MIT）

- upstream/dler/scholar
- upstream/v2fly/category-olympiad-in-informatics
- upstream/v2fly/category-scholar-!cn
- upstream/v2fly/category-scholar-hk
- upstream/v2fly/category-scholar-uk
- 按地区收录本大类的国外服务，共 42 个
- 未按地区自动收录：betterexplained、code、codeforces、egghead、mzed、oreilly

### scholar/scholar-cn

规则 330 条；来源：custom（AGPL-3.0）、v2fly（MIT）

- upstream/v2fly/category-education-cn
- upstream/v2fly/category-mooc-cn
- upstream/v2fly/category-scholar-cn
- 按地区收录本大类的国内服务，共 15 个
- 未按地区自动收录：aisiku、ihuman、jibencaozuo

### social/social

规则 1008 条；来源：dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

- upstream/v2fly/category-communication
- upstream/v2fly/category-forums
- upstream/v2fly/category-social-media-!cn
- upstream/v2fly/category-voip
- 按地区收录本大类的国外服务，共 58 个
- 未按地区自动收录：chatango、disqus、dribbble、fandom、lavteam、miraheze、scp、steemit、wikidot

### social/social-cn

规则 234 条；来源：v2fly（MIT）

- upstream/v2fly/category-social-media-cn
- 按地区收录本大类的国内服务，共 16 个
- 未按地区自动收录：b3log、kechuang

### streaming/streaming

规则 2011 条；来源：custom（AGPL-3.0）、dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

- news/bbc
- news/fox
- news/tvb
- upstream/sukka/ip/stream
- upstream/sukka/non_ip/stream
- upstream/v2fly/category-acg
- upstream/v2fly/category-emby
- upstream/v2fly/category-entertainment
- upstream/v2fly/category-novel
- upstream/v2fly/youku@!cn
- 按地区收录本大类的国外服务，共 108 个
- 未按地区自动收录：ted
- 去掉和这些清单相同的规则：upstream/v2fly/category-games-!cn

### streaming/streaming-cn

规则 738 条；来源：dler（NONE）、sukka（AGPL-3.0）、v2fly（MIT）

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

规则 40 条；来源：custom（AGPL-3.0）、sukka（AGPL-3.0）

- streaming/myvideo
- streaming/ptsplus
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
| attribute variants of v2fly lists | 485 |
| the author's personal lists | 6 |
| ads and telemetry: out of scope | 14 |
| logical rules for one setup, not the list of a service | 2 |
| only the networks announced in BGP; geoip/cn takes the china-rir lists, which add the registered space | 3 |
| v2fly group lists that no bundle uses | 67 |
| the same rules as category-web-archive, which is in news/news | 1 |

## 待归位的

（无）

## 还在 misc 里的

共 3 个：国内 1、国外 0、未定 2

mediascope-ru roborock yadro

## 旧地址

原来的订阅地址和 Xray 分类名可以继续用。修改配方或增减规则时请用新地址。

| 旧地址 | 新地址 |
|---|---|
| `misc/0x0` | `network/0x0` |
| `misc/1337x` | `network/1337x` |
| `misc/4pda` | `news/4pda` |
| `misc/51job` | `life/51job` |
| `misc/8btc` | `finance/8btc` |
| `misc/accuweather` | `tools/accuweather` |
| `misc/adblock` | `tools/adblock` |
| `misc/adblockplus` | `tools/adblockplus` |
| `misc/addtoany` | `network/addtoany` |
| `misc/adguard` | `tools/adguard` |
| `misc/aerogard` | `life/aerogard` |
| `misc/afdian` | `finance/afdian` |
| `misc/agora` | `dev/agora` |
| `misc/airwick` | `life/airwick` |
| `misc/aisiku` | `scholar/aisiku` |
| `misc/akiko` | `companies/akiko` |
| `misc/amap` | `tools/amap` |
| `misc/amplitude` | `network/amplitude` |
| `misc/aparat` | `streaming/aparat` |
| `misc/aptoide` | `tools/aptoide` |
| `misc/arphic` | `tools/arphic` |
| `misc/auxgroup` | `companies/auxgroup` |
| `misc/avaxhome` | `network/avaxhome` |
| `misc/aviasales` | `life/aviasales` |
| `misc/awempire` | `adult/awempire` |
| `misc/b3log` | `social/b3log` |
| `misc/beisen` | `life/beisen` |
| `misc/betboom` | `games/betboom` |
| `misc/betterexplained` | `scholar/betterexplained` |
| `misc/bitrix` | `tools/bitrix` |
| `misc/bjyouth` | `news/bjyouth` |
| `misc/blender` | `tools/blender` |
| `misc/bmw` | `life/bmw` |
| `misc/bridgestone` | `life/bridgestone` |
| `misc/brightcove` | `network/brightcove` |
| `misc/btdig` | `network/btdig` |
| `misc/buymeacoffee` | `finance/buymeacoffee` |
| `misc/calgoncarbon` | `life/calgoncarbon` |
| `misc/capitalonline` | `network/capitalonline` |
| `misc/casimages` | `network/casimages` |
| `misc/cdek` | `life/cdek` |
| `misc/chatango` | `social/chatango` |
| `misc/cheetahmobile` | `companies/cheetahmobile` |
| `misc/chinapower` | `news/chinapower` |
| `misc/chinaso` | `tools/chinaso` |
| `misc/chinaz` | `dev/chinaz` |
| `misc/clearasil` | `life/clearasil` |
| `misc/cloudconvert` | `tools/cloudconvert` |
| `misc/cloudinary` | `network/cloudinary` |
| `misc/code` | `scholar/code` |
| `misc/codeforces` | `scholar/codeforces` |
| `misc/colorfulclouds` | `tools/colorfulclouds` |
| `misc/comssone` | `news/comssone` |
| `misc/contentful` | `dev/contentful` |
| `misc/ctexcel` | `companies/ctexcel` |
| `misc/decryptipastore` | `tools/decryptipastore` |
| `misc/demonoid` | `network/demonoid` |
| `misc/dettol` | `life/dettol` |
| `misc/dingdatech` | `life/dingdatech` |
| `misc/discuz` | `dev/discuz` |
| `misc/disqus` | `social/disqus` |
| `misc/divar` | `life/divar` |
| `misc/dongjiao` | `life/dongjiao` |
| `misc/dribbble` | `social/dribbble` |
| `misc/dsn-host` | `network/dsn-host` |
| `misc/duckduckgo` | `tools/duckduckgo` |
| `misc/durex` | `life/durex` |
| `misc/dyna` | `tools/dyna` |
| `misc/easylist` | `tools/easylist` |
| `misc/egghead` | `scholar/egghead` |
| `misc/enfa` | `life/enfa` |
| `misc/entermediadb` | `tools/entermediadb` |
| `misc/esri` | `tools/esri` |
| `misc/evernote` | `tools/evernote` |
| `misc/fandom` | `social/fandom` |
| `misc/faststone` | `tools/faststone` |
| `misc/feedly` | `tools/feedly` |
| `misc/figma` | `tools/figma` |
| `misc/filimo` | `streaming/filimo` |
| `misc/finish` | `life/finish` |
| `misc/flibusta` | `scholar/flibusta` |
| `misc/flowus` | `tools/flowus` |
| `misc/focuschina` | `companies/focuschina` |
| `misc/fonbet` | `games/fonbet` |
| `misc/fontexplorer` | `tools/fontexplorer` |
| `misc/fonts` | `tools/fonts` |
| `misc/fontshop` | `tools/fontshop` |
| `misc/fontsinuse` | `tools/fontsinuse` |
| `misc/geetest` | `network/geetest` |
| `misc/gettyimages` | `tools/gettyimages` |
| `misc/getui` | `network/getui` |
| `misc/gfycat` | `network/gfycat` |
| `misc/gismeteo` | `tools/gismeteo` |
| `misc/glyphs` | `tools/glyphs` |
| `misc/gofundme` | `finance/gofundme` |
| `misc/google-registry-tld` | `network/google-registry-tld` |
| `misc/gravatar` | `network/gravatar` |
| `misc/hanyi` | `tools/hanyi` |
| `misc/hcaptcha` | `network/hcaptcha` |
| `misc/hdrezka` | `streaming/hdrezka` |
| `misc/hupun` | `life/hupun` |
| `misc/ihuman` | `scholar/ihuman` |
| `misc/iina` | `tools/iina` |
| `misc/illusion` | `adult/illusion` |
| `misc/imagebam` | `network/imagebam` |
| `misc/imagecurl` | `network/imagecurl` |
| `misc/imageshack` | `network/imageshack` |
| `misc/imagetwist` | `network/imagetwist` |
| `misc/imgbb` | `network/imgbb` |
| `misc/imgur` | `network/imgur` |
| `misc/infrapedia` | `network/infrapedia` |
| `misc/inoreader` | `tools/inoreader` |
| `misc/intsig` | `tools/intsig` |
| `misc/ishumei` | `network/ishumei` |
| `misc/ixbt` | `news/ixbt` |
| `misc/jianshu` | `news/jianshu` |
| `misc/jibencaozuo` | `scholar/jibencaozuo` |
| `misc/jiguang` | `network/jiguang` |
| `misc/jinshuju` | `tools/jinshuju` |
| `misc/jiyukobo` | `tools/jiyukobo` |
| `misc/jushuitan` | `life/jushuitan` |
| `misc/jutongbao` | `companies/jutongbao` |
| `misc/jwplayer` | `network/jwplayer` |
| `misc/kechuang` | `social/kechuang` |
| `misc/keep` | `life/keep` |
| `misc/kindle4rss` | `tools/kindle4rss` |
| `misc/kinopub` | `streaming/kinopub` |
| `misc/kodik` | `streaming/kodik` |
| `misc/kontur` | `tools/kontur` |
| `misc/lagou` | `life/lagou` |
| `misc/lavteam` | `social/lavteam` |
| `misc/liberapay` | `finance/liberapay` |
| `misc/liepin` | `life/liepin` |
| `misc/ligastavok` | `games/ligastavok` |
| `misc/linakesi` | `tools/linakesi` |
| `misc/linguee` | `tools/linguee` |
| `misc/linotype` | `tools/linotype` |
| `misc/localizejs` | `dev/localizejs` |
| `misc/lumion` | `tools/lumion` |
| `misc/lysol` | `life/lysol` |
| `misc/madshi` | `tools/madshi` |
| `misc/magnit` | `life/magnit` |
| `misc/mailru` | `companies/mailru` |
| `misc/maocloud` | `network/maocloud` |
| `misc/mapbox` | `tools/mapbox` |
| `misc/meadjohnson` | `life/meadjohnson` |
| `misc/meduza` | `news/meduza` |
| `misc/meitu` | `tools/meitu` |
| `misc/miaomiaozhe` | `life/miaomiaozhe` |
| `misc/mini` | `life/mini` |
| `misc/miraheze` | `social/miraheze` |
| `misc/moji` | `tools/moji` |
| `misc/monotype` | `tools/monotype` |
| `misc/moonvy` | `tools/moonvy` |
| `misc/morisawa` | `tools/morisawa` |
| `misc/mortein` | `life/mortein` |
| `misc/mosmetro` | `life/mosmetro` |
| `misc/movefree` | `life/movefree` |
| `misc/mucinex` | `life/mucinex` |
| `misc/mvideo` | `life/mvideo` |
| `misc/myfonts` | `tools/myfonts` |
| `misc/myoffice-ru` | `tools/myoffice-ru` |
| `misc/mzed` | `scholar/mzed` |
| `misc/narwal` | `companies/narwal` |
| `misc/netcraze` | `network/netcraze` |
| `misc/notion` | `tools/notion` |
| `misc/nurofen` | `life/nurofen` |
| `misc/nyaa` | `network/nyaa` |
| `misc/okaapps` | `tools/okaapps` |
| `misc/opencollective` | `finance/opencollective` |
| `misc/oreilly` | `scholar/oreilly` |
| `misc/organicmaps` | `tools/organicmaps` |
| `misc/oskelly` | `life/oskelly` |
| `misc/overclockers-ru` | `news/overclockers-ru` |
| `misc/pastebin` | `dev/pastebin` |
| `misc/patreon` | `finance/patreon` |
| `misc/petrochina` | `companies/petrochina` |
| `misc/pingpe` | `network/pingpe` |
| `misc/pingsx` | `network/pingsx` |
| `misc/piratebay` | `network/piratebay` |
| `misc/pixhost` | `network/pixhost` |
| `misc/polocloud` | `network/polocloud` |
| `misc/polyv` | `network/polyv` |
| `misc/positive-technologies` | `network/positive-technologies` |
| `misc/postimages` | `network/postimages` |
| `misc/pstorage` | `network/pstorage` |
| `misc/pugpig` | `news/pugpig` |
| `misc/qianxin` | `network/qianxin` |
| `misc/quip` | `tools/quip` |
| `misc/qweather` | `tools/qweather` |
| `misc/rarbg` | `network/rarbg` |
| `misc/rb` | `companies/rb` |
| `misc/reabble` | `tools/reabble` |
| `misc/realtype` | `tools/realtype` |
| `misc/rsshub` | `tools/rsshub` |
| `misc/rsshub-3rd` | `tools/rsshub-3rd` |
| `misc/sb` | `network/sb` |
| `misc/sber` | `finance/sber` |
| `misc/scaleflex` | `network/scaleflex` |
| `misc/scenesource` | `network/scenesource` |
| `misc/scp` | `social/scp` |
| `misc/servicepipe` | `network/servicepipe` |
| `misc/setapp` | `tools/setapp` |
| `misc/sharethis` | `network/sharethis` |
| `misc/sinopec` | `companies/sinopec` |
| `misc/sitepoint` | `dev/sitepoint` |
| `misc/skyeng` | `scholar/skyeng` |
| `misc/skyworth` | `companies/skyworth` |
| `misc/slideshare` | `tools/slideshare` |
| `misc/smena` | `life/smena` |
| `misc/snapp` | `life/snapp` |
| `misc/snodehome` | `network/snodehome` |
| `misc/sokolov` | `life/sokolov` |
| `misc/spiceworks` | `tools/spiceworks` |
| `misc/startpage` | `tools/startpage` |
| `misc/starworld` | `games/starworld` |
| `misc/steemit` | `social/steemit` |
| `misc/strepsils` | `life/strepsils` |
| `misc/suishouji` | `finance/suishouji` |
| `misc/sumkoo` | `companies/sumkoo` |
| `misc/svp` | `tools/svp` |
| `misc/teambition` | `tools/teambition` |
| `misc/ted` | `streaming/ted` |
| `misc/tendcloud` | `network/tendcloud` |
| `misc/test` | `dev/test` |
| `misc/tex` | `dev/tex` |
| `misc/tidelift` | `dev/tidelift` |
| `misc/tongfang` | `companies/tongfang` |
| `misc/translatewiki` | `dev/translatewiki` |
| `misc/transtelecom` | `network/transtelecom` |
| `misc/tsquare` | `news/tsquare` |
| `misc/twilio` | `dev/twilio` |
| `misc/typenetwork` | `tools/typenetwork` |
| `misc/typography` | `tools/typography` |
| `misc/uc` | `tools/uc` |
| `misc/umeng` | `network/umeng` |
| `misc/vanish` | `life/vanish` |
| `misc/vaptcha` | `network/vaptcha` |
| `misc/veet` | `life/veet` |
| `misc/vokino` | `streaming/vokino` |
| `misc/volvo` | `life/volvo` |
| `misc/weathercn` | `tools/weathercn` |
| `misc/webtype` | `tools/webtype` |
| `misc/whoosh` | `life/whoosh` |
| `misc/wikidot` | `social/wikidot` |
| `misc/wikihow` | `tools/wikihow` |
| `misc/windy` | `tools/windy` |
| `misc/winline` | `games/winline` |
| `misc/wistia` | `network/wistia` |
| `misc/wiwide` | `network/wiwide` |
| `misc/wjx` | `tools/wjx` |
| `misc/wolai` | `tools/wolai` |
| `misc/woolite` | `life/woolite` |
| `misc/wps` | `tools/wps` |
| `misc/x5` | `life/x5` |
| `misc/xdty` | `news/xdty` |
| `misc/xingrz` | `news/xingrz` |
| `misc/youquan` | `companies/youquan` |
| `misc/youzan` | `life/youzan` |
| `misc/yuanbei` | `life/yuanbei` |
| `misc/zendesk` | `tools/zendesk` |
| `misc/zeplin` | `tools/zeplin` |
| `misc/zhangtao` | `network/zhangtao` |
| `misc/zhubajie` | `life/zhubajie` |
| `misc/zoho` | `tools/zoho` |

## 标记还没定的服务

这些服务照常生成，但不进本大类的国内、国外两个全集。

- streaming（6 个）：aparat filimo hdrezka kinopub kodik vokino
- games（5 个）：betboom fonbet ligastavok mihoyo winline
- dev（1 个）：test
- tools（4 个）：bitrix gismeteo kontur myoffice-ru
- companies（1 个）：ctexcel
- life（11 个）：aviasales cdek divar magnit mosmetro mvideo oskelly smena snapp sokolov whoosh
- news（5 个）：4pda comssone ixbt meduza overclockers-ru
- scholar（2 个）：flibusta skyeng
- network（7 个）：dsn-host httpdns netcraze polocloud positive-technologies servicepipe transtelecom
- misc（2 个）：mediascope-ru yadro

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
| ai/ai | 排除了域名后缀，但规则集里还有关键字规则，名字里带着关键字的子域名仍会命中（`DOMAIN-KEYWORD`） | 34 | 10 |
| ai/ai | 排除了域名，但规则集里还有正则规则（`DOMAIN-REGEX`） | 37 | 1 |
| ai/ai | 排除了域名，但规则集里还有按网址匹配的正则规则（`URL-REGEX`） | 37 | 1 |
| direct/direct | 排除了域名后缀，但规则集里还有关键字规则，名字里带着关键字的子域名仍会命中（`DOMAIN-KEYWORD`） | 1 | 9 |
| streaming/disney | 排除了域名，但规则集里还有正则规则（`DOMAIN-REGEX`） | 1 | 1 |
| streaming/streaming | 排除了域名后缀，但规则集里还有关键字规则，名字里带着关键字的子域名仍会命中（`DOMAIN-KEYWORD`） | 1 | 14 |
| streaming/streaming | 排除了域名，但规则集里还有正则规则（`DOMAIN-REGEX`） | 1 | 7 |
