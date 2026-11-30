# 高级安装与配置

常规安装见 [README](../README.md)：DeepSeek Harness（DSH）通过 [dsh-marketplace](https://github.com/MuYiYong/dsh-marketplace) 安装，可保存多个默认只读的连接，每次仅一个生效；Codex 通过 [codex-marketplace](https://github.com/MuYiYong/codex-marketplace) 安装，可单独配置多套环境。两种客户端共用同一插件仓库 `nebula-mcp` 与同一受管运行时，均面向悦数图数据库（NebulaGraph 5.x），当前 SDK 目标版本为 5.3，不支持开源版 NebulaGraph 3.x。

<a id="dsh-runtime"></a>
## DeepSeek Harness 运行时

DSH `0.2.2-rc.5` 或符合 `^0.2.2-rc.5` 的更新版本，可通过 [MuYiYong/dsh-marketplace](https://github.com/MuYiYong/dsh-marketplace) 安装 `dsh-nebula-mcp`。插件首次启动会自动准备受管运行时（便携 Python + 当前 Release 的 wheel/依赖），不需要手动安装 Python；下面的手动流程适用于网络受限、离线、更新旧版或需要固定运行时的场景。插件会复用已安装的运行时，不会自动升级共享运行时。已有运行时不支持写入时，请从 [最新 Release](https://github.com/MuYiYong/nebula-mcp/releases/latest) 下载并按以下步骤安装，再重启 DSH。

自动引导会下载平台对应的便携 Python 到用户缓存目录（macOS `~/Library/Caches/nebula-mcp-bootstrap`，Linux `$XDG_CACHE_HOME/nebula-mcp-bootstrap`，Windows `%LOCALAPPDATA%\nebula-mcp-bootstrap`），校验 SHA-256，解压后执行 Release 的 `install.py --mode runtime --yes`，安装到下面的受管目录。首次需要网络，通常 1–3 分钟；失败原因会写入 DSH Host 日志（`[nebula-dsh]`），可重载插件重试。

需要手动或离线安装时，从所选 Release 下载 `install.py` 和 `SHA256SUMS`。运行下列命令计算安装器的 SHA-256，与同一 Release 的 `SHA256SUMS` 中 `install.py` 对应的值核对，不一致时不要运行安装器。

macOS / Linux（Linux 上也可用 `sha256sum install.py`）：

```bash
shasum -a 256 install.py
```

Windows PowerShell：

```powershell
Get-FileHash .\install.py -Algorithm SHA256
```

校验一致后，从下载目录运行 `python3 install.py --mode runtime`（macOS / Linux）或 `py -3 .\install.py --mode runtime`（Windows PowerShell）。安装器会按同一发行版的清单校验 wheel。已将同一 Release 的 wheel 和校验清单下载到当前目录时，可加 `--assets .`；该模式不需要 Codex 插件 ZIP，Python 依赖仍需网络、缓存或已配置的镜像。

`--mode runtime` 不检测 Codex，不注册或迁移 Codex 的 MCP 服务器或插件，也不修改 Codex 保存的配置。请以运行 DSH 的同一系统用户安装；Linux 上若设置了 `XDG_DATA_HOME`，安装器与 DSH Host 应使用相同的值。DSH 在下列用户级目录检查安装状态，而不是在工作区内查找：

| 系统 | 运行时目录 |
|---|---|
| macOS | `~/Library/Application Support/nebula-mcp` |
| Linux | `$XDG_DATA_HOME/nebula-mcp`，未设置时为 `~/.local/share/nebula-mcp` |
| Windows | `%LOCALAPPDATA%\nebula-mcp` |

在 DSH **设置** 的 **Agent 预设** 正下方打开 **NebulaGraph**，用连接列表中的单选按钮选择当前连接；每行显示连接名称、用户名、地址和测试版本，点击连接行展开设置，修改后自动保存，密码在离开输入框后保存。展开后可点 **测试连接**，它会实际登录该连接并显示服务器版本和耗时，不会切换当前连接；测试成功后行描述显示 `v版本`，版本保存在当前 DSH Web 地址的浏览器本地存储，刷新或重启同一地址后保留；未测试、测试失败或清除站点数据后显示 `-`。点击 **新建连接** 会直接在列表末尾生成一行新连接，行摘要随下方编辑实时更新；字段完整并确认密码后自动保存，没有单独的创建/取消按钮。新行也可先测试当前输入（不落库）；放弃草稿点行尾垃圾桶。连接就绪后，页眉显示实际读写权限。已保存连接默认只读，可分别开启 **允许写入**；只有当前连接启用且运行时支持时，才会提供写工具。安装或升级运行时后，工具不可用时先确认已选中连接，并按上面的步骤检查安装目录。MCP 可用不代表数据库可达；也可在新对话中挂载 `nebula_graph`，用 `nebula_test_connection` 测试。密码只填在 DSH 设置，保存在本机 DSH 凭据库；请勿在对话内提供密码。完整设置步骤见 [DSH 安装与配置](../README.md#deepseek-harness)。

DSH 当前将 MCP 工具结果展示为文本，不渲染上游 MCP Apps 的交互图/表；查询解释、表格文本和结构化结果仍会保留。

同一系统用户通过本安装器安装 Codex 和 DSH 集成时，两者会共用运行时目录，但各自保存连接配置。只停用 DSH 时，可先在设置中 **移除连接**（删除连接和密码），再卸载 DSH 组合包。不要为停用单个客户端而删除共用目录或使用 Codex 的 `--uninstall`。

## Codex marketplace（推荐）

Codex 侧推荐直接使用独立索引仓库 [MuYiYong/codex-marketplace](https://github.com/MuYiYong/codex-marketplace)。它通过 `git-subdir` 固定 `nebula-mcp` 仓库的 commit，只拉取 `plugins/nebula-mcp` 子目录：

```bash
codex plugin marketplace add MuYiYong/codex-marketplace
codex plugin add nebula-mcp@codex-marketplace
```

要求 Node.js 18+。插件启动命令是 `node bin/launch.mjs`；launcher 与 DSH 共用受管运行时目录，运行时已存在时直接启动，不存在时在后台执行与本安装器相同的运行时准备流程。首次连接如需数分钟，而 Codex 报 MCP 启动超时，可稍后重试或先预热：

```bash
node <插件目录>/bin/launch.mjs --prepare
```

引导日志位于 `~/Library/Caches/nebula-mcp-bootstrap/bootstrap.log`（macOS）、`$XDG_CACHE_HOME/nebula-mcp-bootstrap/bootstrap.log`（Linux）或 `%LOCALAPPDATA%\nebula-mcp-bootstrap\bootstrap.log`（Windows）。升级使用 `codex plugin marketplace upgrade` 后重新 `codex plugin add`；卸载使用 `codex plugin remove nebula-mcp@codex-marketplace`，不会删除共享运行时。

### 在 Codex 内配置并持久化

安装市场插件后，在 Codex 中选择「配置悦数连接（打开本机浏览器）」或只说「配置悦数连接」。无参数工具 `nebula_open_connection_settings` 打开默认浏览器中的临时本机页面，只监听 `127.0.0.1`。在页面点击 **测试并保存**，只有实际连接测试通过才会保存，并立即替换当前会话的连接。首次保存为 `default`；已有连接会预填可编辑字段，密码留空表示保留。页面过期后请在 Codex 中重新打开。旧版保存的命名连接仍可用 `nebula_list_environments` 查看、`nebula_switch_environment` 切换。

| 系统 | 配置文件 |
|---|---|
| macOS | `~/Library/Application Support/nebula-mcp/codex-connections.json` |
| Linux | `$XDG_DATA_HOME/nebula-mcp/codex-connections.json`，默认 `~/.local/share/nebula-mcp/codex-connections.json` |
| Windows | `%LOCALAPPDATA%\nebula-mcp\codex-connections.json` |

文件包含明文密码，写入权限为 `0600`；读取时拒绝符号链接、非常规文件和 POSIX 下 group/world 可读的文件。如果提示 `CONNECTION_FILE_PERMISSIONS`，运行 `chmod 600` 后重试。设置页不是 Codex 原生 MCP 表单；密码只填在浏览器，不要发送到对话。市场插件和独立 MCP 条目的连接配置分别保存。

## 本地分发文件夹

Codex 可下载同一 Release 的完整资产（install.py、wheel、plugin ZIP 和 SHA256SUMS），在该目录运行：

```bash
python3 install.py --assets . --mode mcp
```

Windows 使用 `py -3`。安装器校验本地资产的 SHA-256；Python 依赖仍需网络、缓存或配置好的镜像，此方式不等于完全离线安装。

## Codex 插件模式

常规安装推荐 `--mode mcp`，便于在原生设置中分别配置多个服务器。需要插件模式时运行 `python3 install.py`（不带 `--mode mcp`），Windows 使用 `py -3 install.py`。

默认使用 Codex plugin 模式时，安装器注册 `nebula-mcp@nebula-mcp-local`。没有 Codex CLI 时会输出稍后注册所需的命令。插件条目与独立 MCP 条目是两种入口；只有“服务器”分组中的独立 MCP 条目提供环境变量编辑按钮。已装插件且希望在页面配置时，运行 `python3 install.py --mode mcp` 添加独立条目，然后在 **设置 → MCP servers → nebula → 编辑** 中填写连接字段、保存并选择 **Restart**。同名独立条目优先，不需要禁用插件；删除独立条目后，原插件条目可以重新生效。独立条目不读取市场插件的 `codex-connections.json`。

已有独立 `nebula` 注册不会被默认插件安装替换。需要迁移时运行 `python3 install.py --migrate-to-plugin`；非本安装器管理的同名服务器不会被自动删除。

## 连接配置命令

```bash
python3 install.py --configure
python3 install.py --config-status
python3 install.py --clear-config
```

这些命令只管理名称为 `nebula` 的独立注册：配置使用无回显密码输入，状态只显示字段是否已设置，清除会删除该独立注册。自定义名称的服务器请在原生设置中管理。

新建独立注册时，安装器会预置 `NEBULA_ADDRESSES`、`NEBULA_USERNAME`、`NEBULA_PASSWORD` 三个空字段，以及 `NEBULA_TLS_ENABLED=false`、`NEBULA_CONNECT_TIMEOUT_MS=30000`、`NEBULA_ALLOW_MUTATIONS=false`、`NEBULA_ENVIRONMENT=default`。空字段是可编辑的空值，不是可定制的 placeholder；预填的默认值是已写入的实际参数。升级不会覆盖已管理注册的变量。当前公开的 Codex 插件接口也不允许本项目在原生 MCP 设置页添加复制按钮；另一套服务器需在原生页面新建并配置。

独立注册的连接参数保存在本机 Codex `config.toml`，包含明文密码，不要分享。市场插件的浏览器设置不会把密码传给 Codex，也不会改写 `config.toml`；成功后保存到 `codex-connections.json` 并在重启时自动加载。普通 MCP 模式仍有 `nebula_configure_connection`；未设置 `NEBULA_CONNECTIONS_FILE` 时，其配置只存在于当前进程，传入的工具参数可能被客户端记录。

## 单进程内的多环境配置

市场插件的设置页只编辑当前连接，不新建额外命名环境；旧版已保存的环境仍可列出、切换，并在切换后编辑。需要创建新的多环境配置时，可使用下面的 `NEBULA_ENVIRONMENTS` 或独立的原生 MCP 条目。

原生设置只显示已保存的环境变量，不会根据 MCP 工具自动生成配置字段。已有单连接安装若看不到下面两个字段，需要在同一编辑器中添加。

在同一原生环境变量编辑器中添加 `NEBULA_ENVIRONMENTS`，值为 JSON。每个名称对应一套完整的 `NEBULA_*` 配置，不继承另一环境的地址、账号或写入权限。例如（所有值均为字符串）：

```json
{"dev":{"NEBULA_ADDRESSES":"DEV_HOST:9669","NEBULA_USERNAME":"USER","NEBULA_PASSWORD":"PASSWORD","NEBULA_CONNECT_TIMEOUT_MS":"30000"},"prod":{"NEBULA_ADDRESSES":"PROD_HOST:9669","NEBULA_USERNAME":"USER","NEBULA_PASSWORD":"PASSWORD","NEBULA_ALLOW_MUTATIONS":"false"}}
```

从单连接改为多环境时，可把原有连接字段完整放入 `default` 对象，并设置 `NEBULA_ENVIRONMENT=default`，然后继续添加其他环境。启用 `NEBULA_ENVIRONMENTS` 后，以各环境对象中的连接信息为准；外层的单连接字段不再参与连接，迁移后应移除这些重复字段，避免编辑错位置。

可再设置 `NEBULA_ENVIRONMENT=dev` 作为启动环境；配置多套但不指定默认环境时，先选择再连接，不自动猜测。环境名称支持字母、数字、下划线和连字符。保存后重启 MCP 以加载配置，之后对话中说“列出环境”或“切换到 prod”，即可调用对应工具，无需重启。单套 `NEBULA_ADDRESSES/USERNAME/PASSWORD` 配置仍可使用；其名称取 `NEBULA_ENVIRONMENT`，未指定时为 `default`。

切换成功会建立新 session，清除此前选图及待执行语句；不会把旧环境待执行语句自动移到新环境。历史图仍可查看；切换后执行的查询使用新环境。结果卡片显示所属环境。配置中含密码，应直接填写到原生设置；它仍按 Codex 的本地配置存储方式保存，工具列表和结果不会返回密码。

这两个环境工具不操作 Codex 原生 MCP 服务器开关。marketplace 插件使用命名连接；安装器创建独立 `dev_nebula`、`prod_nebula` 服务器时才需要在原生设置中切换，无需填写 `NEBULA_ENVIRONMENTS`。

## 安装冲突与卸载

传统 MCP 模式升级保留已管理的注册及环境变量。遇到非本安装器的同名条目，应先在 Codex 中检查名称和启动命令。

`--replace-registration` 仅供确认要替换旧注册时使用，会删除旧条目的环境变量，不会合并或恢复；使用前自行保留连接信息。

插件模式卸载先移除插件和本地 marketplace，再删除受管目录；移除失败时保留安装文件以便重试。删除独立 nebula 注册可能重新显露插件同名服务器，若不使用它，请在原生设置中关闭。

## 其他 MCP 客户端

安装 Release 中的 wheel，并将 `nebula-mcp` 设为 STDIO 启动命令，各连接字段作为环境变量传入。Server 不自动读取工作区 .env。完整字段见 [.env.example](../.env.example)。
