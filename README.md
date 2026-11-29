# routing-rules

自用的分流规则库：把选定的上游各自锁在一个版本上，先合成一份统一写法的“标准版”，再从标准版转成各个软件能直接用的规则文件。

成品都是构建出来的，不手改。上游有更新时，要先更新这个仓库里的快照并合并，才会进到成品里。

## 现在有什么

目前建好的是**原料层**：上游的每一份清单，原样转成一份规则集，不做合并。名字的写法是：

```
upstream/<来源>/<名字>
```

比如 `upstream/v2fly/openai`、`upstream/dler/media/netflix`、`upstream/sukka/non_ip/ai`、`upstream/gaoyifan/china`。名字是上游原名规整来的：转小写，空格换成连字符。

每份规则集有五种文件：

| 给谁用 | 文件 | 在哪个分支 |
|---|---|---|
| 标准版（一行一条 `类型,值`） | `standard/<名字>.list` | `release` |
| Surge | `surge/<名字>.list` | `release` |
| mihomo（Clash.Meta） | `mihomo/<名字>.list` | `release` |
| sing-box 规则集源文件 | `sing-box/<名字>.json` | `release` |
| sing-box 二进制规则集 | `sing-box/<名字>.srs` | `release-bin` |

Xray 用的不是一份规则集一个文件，而是两个大文件，每份规则集是里面的一个分类：

| 文件 | 内容 | 在哪个分支 |
|---|---|---|
| `xray/rr-site.dat` | 全部域名类规则 | `release-bin` |
| `xray/rr-ip.dat` | 全部网段 | `release-bin` |

把同一个服务在各家的清单合成一份（比如 `spotify`、`ai`），以及可以直接写进配置的大类（比如 `proxy`、`cn`），会在后续步骤加上。

## 怎么找

- 有哪些规则集、每份有多少条、每个软件怎么引用：看 `release` 分支的 [`catalog.json`](https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/catalog.json)。
- 总共多少份、每个上游贡献多少、每个软件少了哪些类型：看 `release` 分支的 [`overview.md`](https://github.com/kaze-kaze/routing-rules/blob/release/overview.md)。

## 地址怎么写

文本文件：

```
https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/<软件>/<名字>.<后缀>
```

`<软件>` 是 `standard`、`surge`、`mihomo`、`sing-box` 之一；后缀见上面的表。

二进制文件：

```
https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/<名字>.srs
https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/xray/rr-site.dat
https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/xray/rr-ip.dat
```

这些地址始终指向最新一次发布。

## 引用示例

下面都用 `upstream/v2fly/openai` 举例，策略名（`proxy`、`PROXY`）换成你自己配置里的。

### sing-box

```json
{
  "route": {
    "rule_set": [
      {
        "type": "remote",
        "tag": "openai",
        "format": "binary",
        "url": "https://raw.githubusercontent.com/kaze-kaze/routing-rules/release-bin/sing-box/upstream/v2fly/openai.srs"
      }
    ],
    "rules": [
      { "rule_set": "openai", "action": "route", "outbound": "proxy" }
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
        "domain": ["ext:rr-site.dat:upstream/v2fly/openai"],
        "outboundTag": "proxy"
      }
    ]
  }
}
```

网段写成 `"ip": ["ext:rr-ip.dat:<分类名>"]`。

### mihomo

```yaml
rule-providers:
  openai:
    type: http
    behavior: classical
    format: text
    url: "https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/mihomo/upstream/v2fly/openai.list"
    interval: 86400

rules:
  - RULE-SET,openai,PROXY
```

### Surge

```
[Rule]
RULE-SET,https://raw.githubusercontent.com/kaze-kaze/routing-rules/release/surge/upstream/v2fly/openai.list,PROXY
```

## 两件要留意的事

**名字里带 `@` 的规则集，在 Xray 里的分类名不一样。** Xray 会把 `@` 后面的内容当成属性筛选，所以分类名里的 `@` 都换成了 `_at_`。比如 `upstream/v2fly/apple@cn`，在 Xray 里要写 `ext:rr-site.dat:upstream/v2fly/apple_at_cn`。拿不准就以 `catalog.json` 里这份规则集的 `xray` → `tag` 为准。其他软件的文件名不受影响。

**各个软件支持的规则类型不一样。** 某个软件表达不了的规则不会写进它的文件，所以同一份规则集在不同软件里条数可能不同。少了哪些类型、各多少条，记在 `catalog.json` 里这份规则集对应软件的 `omitted` 下。比如 `upstream/v2fly/openai` 的 Surge 版少 1 条 `DOMAIN-REGEX`。如果一条都表达不了，这个软件就没有这份文件。另外，进程名规则来自各个上游，桌面程序名和安卓包名的写法混在一起，在 sing-box 和 mihomo 里不一定每条都生效；带通配符的进程名（如 `qbittorrent*`）sing-box 表达不了，同样记在 `omitted` 里。

## 上游和许可证

用了哪些上游、各自锁在哪个提交、是什么许可证，见 `release` 分支的 [`SOURCES.md`](https://github.com/kaze-kaze/routing-rules/blob/release/SOURCES.md)。

- 这个仓库自己的代码是 AGPL-3.0，见 [`LICENSE`](LICENSE)。
- `upstream/` 下是上游文件的原样快照，沿用各自上游的许可证；上游带许可证文件的，一起保存在对应目录里。
- 其中 `dler-io/Rules` 上游没有声明许可证，这里保留出处标注，对方有异议就移除。

## 本地怎么跑

需要 Python 3.12 或更新的版本，只用标准库，不用装任何包。命令都在仓库根目录运行。

```bash
python3 -m rr fetch                    # 把上游快照更新到各自分支的最新提交
python3 -m rr build --with-binaries    # 构建全部成品到 dist/，并用官方 sing-box 编译 .srs
python3 -m rr verify                   # 用官方 sing-box 和 Xray 检查成品读得进去、匹配得上
```

- `fetch` 要访问 GitHub 接口，不带令牌容易被限流，可以这样跑：`GITHUB_TOKEN=$(gh auth token) python3 -m rr fetch`。某个上游取不到时，其余的照常更新，命令最后会列出失败的那几个。
- `build` 不联网，同样的快照每次构建出来的文件一模一样。不加 `--with-binaries` 就只出文本文件和 Xray 的 `.dat`。
- `build --with-binaries` 和 `verify` 第一次运行会从官方 Release 下载 sing-box 和 Xray（版本和校验值锁在 [`tools.toml`](tools.toml)），放在 `.cache/` 下，只支持 Linux x86-64。
- 跑测试：`python3 -m unittest discover -s tests -t . -v`
