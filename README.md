# nebula-mcp

在 [Codex](#codex) 或 [DeepSeek Harness](#deepseek-harness) 中连接悦数图数据库（NebulaGraph 5.x），执行 GQL。当前 SDK 面向悦数图数据库 5.3，不支持开源版 NebulaGraph 3.x。MCP 安装在运行客户端的机器上，无需部署到数据库服务器。

## Codex

### 安装（推荐：Codex marketplace）

需要 Codex CLI 或 Codex 桌面端、Node.js 18+，以及可访问的悦数图数据库 5.3。插件首次启动会自动准备受管运行时（便携 Python + 当前 Release 的 wheel/依赖），不需要系统 Python 3.10+，也不需要手动运行安装器。

在 Codex 的 **插件** 页面打开已添加的 **codex-marketplace**，找到 **Nebula MCP** 并点击安装、启用。首次启动需要网络，运行时准备通常 1–3 分钟；如果 Codex 提示 MCP 启动超时，稍等后重新打开对话或重启 Codex。尚未添加索引时，见 [codex-marketplace](https://github.com/MuYiYong/codex-marketplace) 的安装说明。

### 升级

`codex-marketplace` 固定插件仓库的完整 commit；升级时先刷新 marketplace 再重新安装：

```bash
codex plugin marketplace upgrade
codex plugin add nebula-mcp@codex-marketplace
```

### 配置连接

1. 在 **Nebula MCP** 插件中选择 **配置悦数连接（打开本机浏览器）**，或在对话中只说「配置悦数连接」。如果 Codex 弹出工具确认，请确认打开浏览器。
2. 默认浏览器会打开一个临时本机页面。填写数据库地址（`HOST:PORT`，多个地址用逗号分隔）、用户名和密码；数据库要求 TLS 时再启用。点击 **测试并保存**。
3. 成功后关闭标签页，回到 Codex 直接查询。不需要重启 MCP，也不需要终端、安装器或编辑配置文件。

重新打开页面时会预填地址、用户名和选项，不会显示密码；密码留空会沿用已保存的密码。只有连接测试通过才会替换当前连接。配置在 Codex 重启和插件更新后仍可用，只保存在本机，不随账号同步。密码请只填在本机设置页。

如果曾按旧版说明注册独立的 `nebula` MCP 条目，它可能优先于市场插件。请先在 Codex 设置中确认启用的是市场插件提供的 `nebula`，再调用「配置悦数连接」。独立条目仍可使用，但配置不会自动迁移。文件权限、已保存的命名环境和独立条目见[高级安装与配置](docs/configuration.md#在-codex-内配置并持久化)。

### 使用

直接输入 GQL：

> 使用 Nebula MCP，执行 MATCH (n) RETURN n LIMIT 20

用自然语言提出查询：

> 使用 Nebula MCP，先查看图和 Schema，再查找指定球员的队友关系。

未选图时，客户端会列出可用图并请你选择；选择后自动继续刚才的查询，不需要重复发送。后续查询沿用所选图。

自然语言、Cypher 或 nGQL 转换可配合客户端的 [gql-query-generator 技能](https://github.com/MuYiYong/nebula-gql-skills)。已有 GQL 可以直接执行，不需要额外安装该技能。

查询结果可显示表格、交互图、图表、PROFILE 和解释。点击点或边查看属性与主键；复制图标复制原始 GQL 并提示“已复制”。自动添加的 PROFILE 不出现在复制的语句中。客户端不支持 MCP Apps 时，仍可查看文本和表格结果。

默认只读。需要写入时，应使用具备相应权限的账号，将 `NEBULA_ALLOW_MUTATIONS` 设为 `true`，重启 MCP，并在每次写入时明确确认。请按业务需要限制数据库账号权限。

### 卸载

```bash
codex plugin remove nebula-mcp@codex-marketplace
```

卸载只删除 Codex 的插件缓存，不会删除共享运行时。若确认 DeepSeek Harness 或其他 Codex 插件也不再使用该运行时，再运行发行安装器 `python3 install.py --uninstall`（Windows 为 `py -3 install.py --uninstall`）。如果添加了多个自定义 MCP 条目，先删除共用此程序的条目，再卸载程序。

### 安装器方式（离线或 Windows 兜底）

如果无法使用 Git marketplace，或需要安装器管理的独立 `nebula` MCP 条目，可以继续使用发行安装器。它需要系统 Python 3.10+：

macOS / Linux：

```bash
curl -fL https://github.com/MuYiYong/nebula-mcp/releases/latest/download/install.py -o install.py
python3 install.py --mode mcp
```

Windows PowerShell：

```powershell
Invoke-WebRequest -Uri "https://github.com/MuYiYong/nebula-mcp/releases/latest/download/install.py" -OutFile install.py
py -3 install.py --mode mcp
```

安装器会校验并安装程序包，将 `nebula` 注册为独立 MCP 服务器。如果未找到 Codex CLI，按安装器输出的命令完成注册。下载或分享固定版本请使用 [GitHub Releases](https://github.com/MuYiYong/nebula-mcp/releases)。

### 常见问题

- **CONFIGURATION_REQUIRED**：在 Codex 中说「配置悦数连接」，然后在本机浏览器填写连接信息。
- **MCP 启动超时**：首次运行需要准备运行时。稍后重试；仍失败见[高级安装与配置](docs/configuration.md#codex-marketplace推荐)。
- **`node` 未找到**：Codex 插件 launcher 需要 Node.js 18+。安装 Node 后重启 Codex，或改用安装器方式。
- **连接失败**：检查数据库服务、端口、网络、TLS 和账号权限，再点 **测试并保存**。市场插件保存成功后无需重启。
- **没有交互图**：语句需要返回点、边或路径；聚合值通常只显示表格或图表。客户端也需要支持 MCP Apps。
- **结果被截断**：仅展示了部分数据，解释和统计也仅针对返回部分；请收紧查询范围。
- **安装时提示同名冲突**：先检查已有条目的启动命令，避免覆盖其他程序的配置。

## DeepSeek Harness

### 安装 DSH 组合包（运行时自动准备）

需要 DeepSeek Harness（DSH）`0.2.2-rc.5` 或符合 `^0.2.2-rc.5` 的更新版本。插件首次启动会自动准备受管运行时（便携 Python + 当前 Release 的 wheel/依赖），不需要系统 Python 3.10+ 或手动运行安装器。

1. 在 DSH 的 **插件 → 实验性插件** 启用 **自定义插件索引**，再到 **发现 → 添加索引源**，填入 [MuYiYong/dsh-marketplace 的索引地址](https://raw.githubusercontent.com/MuYiYong/dsh-marketplace/main/index.json)。搜索并安装 `dsh-nebula-mcp`，设置中显示为 **NebulaGraph**。
2. 首次启动会自动准备运行时：插件下载便携 Python（python-build-standalone），执行当前 Release 的 `install.py --mode runtime --yes`，再下载 wheel 和依赖。首次需要网络，通常 1–3 分钟；已安装受管运行时的机器直接复用。

网络受限或需要更新旧运行时时，从 [最新 Release](https://github.com/MuYiYong/nebula-mcp/releases/latest) 下载 `install.py`，按 [高级安装与配置](docs/configuration.md#dsh-runtime) 校验并运行 `python3 install.py --mode runtime`（需要 Python 3.10+），然后重启 DSH。`--mode runtime` 不检测或修改 Codex 配置；Release 说明里的 `--mode mcp` 是 Codex 入口，DSH 不要用。

### 在 DSH 中连接和测试

1. 打开 **设置 → NebulaGraph**（位于 **Agent 预设** 下方）。每个 DSH 配置档可保存最多 20 个命名的 NebulaGraph 5.x 连接，所有 Agent 预设共享一个当前连接。旧版单连接升级后显示为 `Default`，密码和启用状态保持不变。所有连接默认只读；运行时支持写入时，可逐条打开 **允许写入**。只有当前连接启用写入后才提供写工具，执行受支持的单条 DML 或 DDL 仍需明确确认语句及目标，且受数据库账号权限约束。
2. **连接** 列表的每一行显示连接名称、用户名和数据库地址；用单选按钮选择当前连接，切换立即生效。当前连接由单选选中状态和该连接的强调色区分，不再额外显示“当前”标签。一次只有一个连接注册为 MCP 工具；如果旧实例无法确认退出，不会启动替代实例。
3. 点击连接行展开该连接的设置，在行内编辑名称、地址（`HOST:PORT`，同一集群的多个地址用逗号分隔）、用户名、密码和 TLS；TLS 默认不启用，需要时再勾选。输入停止约半秒后自动保存，密码在离开输入框后保存；展开后可点 **测试连接**，实际登录该连接并显示服务器版本和耗时，测试不会切换当前连接。测试成功后，该连接行的描述会显示 `v版本`（例如 `root · 192.168.15.240:39669 · v5.3.2`）；版本保存在当前 DSH Web 地址的浏览器本地存储，刷新或重启同一地址后仍保留。未测试、测试失败或清除站点数据后显示 `-`，重新测试即可。点击 **新建连接** 会直接在列表末尾出现一行新连接（默认名可改），行摘要随下方名称、用户名和地址实时更新；填写完整并确认密码后自动保存，没有单独的创建/取消按钮。新行也可以先点 **测试连接**（使用当前输入，不落库）；放弃这行草稿点行尾垃圾桶。已有当前连接时不会自动切换，勾选它的单选按钮即可切换；如果还没有当前连接，创建成功会自动启用。每个连接的密码单独保存在本机 DSH 凭据库，不会回显；修改地址、用户名或 TLS 时必须重输该连接的密码。请勿把密码发到对话中。
4. 有修改等待自动保存时，展开其他连接和移除会暂时停用；自动保存完成或放弃后即可继续，单选按钮仍可切换当前连接；点击新建会先提交待保存内容再展开新行。**移除连接** 会删除该连接及其密码；移除当前连接后没有生效的连接，不会自动切换到其他数据库。

连接就绪后，页眉显示当前连接的实际读写权限。旧版运行时仍可查询，但写入开关只能在更新运行时后开启。首次安装后插件会在后台准备运行时，可能需要 1–3 分钟；如果查询工具暂时不可用，先确认已在列表中选中连接，并在 DSH Host 日志中查看 `[nebula-dsh]` 引导信息。MCP 可用不代表数据库已连通；可在连接行内点 **测试连接**，或在会话中挂载 `nebula_graph` 调用 `nebula_test_connection`。Codex 和 DSH 可能共用受管运行时，只停用其中一端时请勿删除共享运行时。

DSH 内置 MCP 客户端当前把工具结果展示为文本，不渲染上游 MCP Apps 的交互图/表；`nebula_render_result` 返回的查询解释、表格文本和结构化结果仍会保留。

[高级安装与配置](https://github.com/MuYiYong/nebula-mcp/blob/main/docs/configuration.md) · [工具用途与兼容性](https://github.com/MuYiYong/nebula-mcp/blob/main/docs/tools.md)
