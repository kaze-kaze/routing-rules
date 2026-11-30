# 自己的增减

合成版和全集是机器从上游合出来的，不要手改成品。想多加几条、或者去掉几条，写在这个文件夹里。上游怎么更新，都冲不掉这里的内容。

## 两种清单

| 想做什么 | 写在哪 |
|---|---|
| 给一份规则集加规则 | `custom/add/<名字>.list` |
| 从一份规则集里去掉规则 | `custom/exclude/<名字>.list` |

`<名字>` 就是规则集的名字，也就是它在成品里的路径，比如：

- 服务 `ai/openai` 对应 `custom/add/ai/openai.list`、`custom/exclude/ai/openai.list`
- 全集 `streaming/streaming` 对应 `custom/exclude/streaming/streaming.list`
- 运营商 `geoip/isp/chinanet` 对应 `custom/exclude/geoip/isp/chinanet.list`

文件内容是标准版的写法，一行一条 `类型,值`，`#` 开头的是注释：

```
# custom/add/ai/openai.list
DOMAIN-SUFFIX,example-ai.com
DOMAIN,api.example-ai.net
IP-CIDR,203.0.113.0/24
```

IP 规则（`IP-CIDR`、`IP-CIDR6`、`IP-ASN`）可以在行尾加 `,no-resolve`，比如 `IP-CIDR,203.0.113.0/24,no-resolve`：这条规则就只对已经知道地址的请求生效，不会为了它去解析域名。不加就是要解析的。它和上游的规则合在一起时，同一个网段只要有一处是要解析的，成品里就是要解析的那一条。

这个文件夹里只认 `README.md`、`add/` 和 `exclude/` 下的 `.list` 文件。多出别的文件，构建会报错。名字以 `.` 开头的文件除外（比如 Mac 上的 `.DS_Store`、编辑器的临时文件），它们会被忽略。

文件名对不上任何一份规则集（打错了，或者那个服务搬到了别的大类），构建也会报错并指出是哪个文件，不会悄悄不生效。

## “加”是怎么算的

`custom/add/` 里的规则当作一个来源，和上游的清单一起取并集。出处记录里，这些规则的出处写的是 `custom/add/<名字>`。

## “减”是按效果算的

排除一个域名或网段之后，这份规则集就必须真的不再命中它，而不是只删掉字面相同的那一行。

| 写了什么 | 去掉什么 |
|---|---|
| `DOMAIN-SUFFIX,foo.com` | `foo.com` 自己、它下面所有子域名的规则、同名的精确域名规则。上游以后新加的子域名也照样去掉 |
| `DOMAIN,foo.com` | 只去掉精确域名 `foo.com` 那一条 |
| `IP-CIDR,10.1.0.0/16` | 把这个网段挖掉，哪怕它已经被并进了更大的网段（会把大网段切开）。带不带 `no-resolve` 的规则都挖；排除清单里这一行自己带不带 `,no-resolve`，效果一样 |
| 其他类型（关键字、进程名等） | 写法完全相同的那一条。`IP-ASN` 同样不看带不带 `no-resolve`，两种写法都去掉 |

去掉之后，构建会检查被排除的域名是不是还被剩下的规则命中。还被命中，**构建就失败**，并指出是哪条规则还盖着它。

举个例子。你在 `custom/exclude/misc/foo.list` 里写了：

```
DOMAIN-SUFFIX,foo.com
```

但这份规则集里还有一条关键字规则 `DOMAIN-KEYWORD,foo`，它照样会命中 `foo.com`。这时构建会失败，报出类似这样的一行：

```
misc/foo: excluded DOMAIN-SUFFIX,foo.com is still matched by DOMAIN-KEYWORD,foo (from upstream/v2fly/foo)
```

怎么办由你定：通常是把那条更宽的规则也排除掉（加一行 `DOMAIN-KEYWORD,foo`），再把真正需要的域名写进 `custom/add/` 加回来。

排除清单里写了、但规则集里本来就没有的行，不算错，会列在成品的 `taxonomy.md` 的“没起作用的排除”里提醒你。

## 有几类规则，排除之后核对不了

上面说的“按效果”检查，对下面几类规则做不到。遇到时构建**不会失败**，但会提醒你：

- **排除了网段，而规则集里还有 `IP-ASN` 规则。** `IP-ASN` 是按 AS 号匹配的，一个 AS 号包含哪些网段，离线查不出来。你挖掉的那个网段，可能照样被某条 `IP-ASN` 命中。
- **排除了域名后缀，而规则集里还有 `DOMAIN-KEYWORD` 规则。** 关键字规则会命中任何带着这个关键字的名字。你排除了 `foo.com`，剩下的 `DOMAIN-KEYWORD,cdn` 照样命中 `cdn.foo.com`。任何关键字都能这样命中任何域名下面的某个子域名，所以构建不因此失败；关键字就出现在被排除的域名里时（比如 `DOMAIN-KEYWORD,foo`），才照常失败。
- **排除了域名，而规则集里还有 `DOMAIN-REGEX` 规则。** 正则可以不写出域名本身就命中它的子域名。构建会拿一个代表“任意子域名”的探针去试，再照着每条正则的写法造几个它能命中的名字来试，比如 `^(img|cdn)\.(foo|bar)\.com$` 会试出 `img.foo.com`。试出来落在被排除域名下面的，照常失败并写出这个名字；试不出来的不算失败，但不保证没有。
- **排除了域名，而规则集里还有 `URL-REGEX` 规则。** 它按完整网址匹配，构建不检查它。
- **排除了域名或网段，而规则集里还有逻辑规则 `AND`。** 逻辑规则里可以套着域名或网段条件，比如 `AND,((DOMAIN-SUFFIX,foo.com),(DEST-PORT,443))`，构建不拆开检查。

提醒出现在三个地方：`python3 -m rr build` 结束时多打印一行；成品的 `overview.md` 和 `taxonomy.md` 各有一张“排除后核对不了的”表，写着是哪份规则集、涉及几行排除、这类规则还剩几条。

怎么办：到 `standard/<名字>.list` 里看一眼剩下的那几条这类规则。和你排除的东西有关的，把那一条也原样写进同一份排除清单（比如加一行 `IP-ASN,62041`），需要的部分再用 `custom/add/` 加回来。都无关的话，这条提醒可以不管。

## 在服务上排除，只管这个服务

每份排除清单只管它自己那一份规则集。

全集（比如 `streaming/streaming`）除了包含一个个服务，还直接放了上游的总表，同一个域名可能从总表那边再进来。所以：你从 `streaming/netflix` 里排除了一个域名，`streaming/netflix` 保证不再命中它，但 `streaming/streaming` 可能照样命中。

想让它从某个全集里也消失，就在那个全集的排除清单里再写一行，比如 `custom/exclude/streaming/streaming.list`。

构建会告诉你哪些排除没有带到全集：

- `python3 -m rr build` 结束时，如果有这种情况，会多打印一行，写明有多少条；
- 成品里的 `overview.md` 和 `taxonomy.md` 都有一张“排除了但全集里还命中的”表，逐条列出是哪份规则集的哪一行、在哪个全集里还命中。

## 不受影响的

原料层（`upstream/…`）永远是上游的原样，这两种清单都不会改变它。
