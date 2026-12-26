# 推荐配置的域名检查

[`recommended.json`](recommended.json) 只记录分流顺序、策略组代号、Netflix 内置域名和要核对的样本。它不含节点和个人设置，也不会修改客户端配置。

检查从上到下寻找第一条能命中域名的规则。第一条负责下载规则集，接着是 Netflix 内置后缀，再按 `rules` 中剩余的顺序检查。没有域名命中时记为 `fallback`，实际可能按 IP 分流或走兜底。这里不模拟 DNS、IP、进程、User-Agent 和个人添加的规则。

- `critical` 按预期策略组列出域名。只有 Surge 能表达的域名规则从命中预期组变成不命中时，才按分流回归暂停自动发布。缺少配置所需的规则集也要人工查看。
- `watch` 只看变化。已有偏差、用 Python 估算的正则差异和 Netflix 两份后缀名单的差异都只提醒。Netflix 内置规则先匹配，所以还会单独比较 `streaming/netflix` 的 `DOMAIN-SUFFIX`。
- 两个版本都用同一份检查配置。只看当前版本时，检查会列出偏差，不判断是否新增。报告不能确认登录、播放或实际出口。

## 核对顺序

在仓库根目录运行以下命令。第一条读取本地推荐配置，按顺序对照每条规则的 `type`、`value`、`to`，以及 `general.netflix` 中的组和域名集合。第二条直接检查仓库快照，不写配方和发布文件。第三条在构建后与已发布的版本比较，基线准备方法见[本地怎么跑](../README.md#本地怎么跑)。

```bash
python3 -m rr check-profile /path/to/recommended.v3.json
python3 -m rr draft --check --review review.md --routes checks/recommended.json
python3 -m rr sync-check --baseline DIR --routes checks/recommended.json --report report.md
```

外部配置改变后，只把上述公开字段的变化同步到检查文件。核对新顺序和样本预期后再更新 `critical`。自动同步不访问外部配置，检查文件不会自己跟着它更新。

## 需要在客户端调整顺序的例外

下面两段数组是**可选的推荐配置片段**。将数组里的对象插入推荐配置的 `rules` 对应位置，保留原来的首条下载规则。只更新规则集订阅不会应用这些片段。当前检查文件仍按未加例外时的顺序核对，下列域名暂列在 `watch`。

### Sentry 开发文档

在 `upstream/v2fly/category-ads-all` 之前插入这一条。该上游整段匹配 `sentry.io`，这里只放行文档主机，事件上报仍按原规则处理。

```json
[
  {"id":"sentry-docs","label":"Sentry 文档","type":"domain","value":"docs.sentry.io","to":"proxy"}
]
```

### 爱奇艺国际版

在 `streaming/streaming-cn` 之前插入这四条。国内影音包含整个 `iqiyi.com`，后面的国际版规则即使更具体也不会再匹配。前两条覆盖各自的子域，后两条只覆盖指定主机。保留国内站和视频缓存的直连顺序，不提前匹配整份 `streaming/iq` 中的共享网段。

```json
[
  {"id":"iq-intl","label":"爱奇艺国际站","type":"domain-suffix","value":"intl.iqiyi.com","to":"streaming"},
  {"id":"iq-inter","label":"爱奇艺国际版","type":"domain-suffix","value":"inter.iqiyi.com","to":"streaming"},
  {"id":"iq-rcd","label":"爱奇艺国际版推荐","type":"domain","value":"intl-rcd.iqiyi.com","to":"streaming"},
  {"id":"iq-subscription","label":"爱奇艺国际版订阅","type":"domain","value":"intl-subscription.iqiyi.com","to":"streaming"}
]
```

应用后核对 `www.iqiyi.com`、`cache.video.iqiyi.com` 仍然直连，`iq.com` 仍走海外影音。文档例外不应放行 `browser.sentry-cdn.com`。
