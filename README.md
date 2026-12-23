# Tailorbird Rig

[简体中文](README.md) | [English](README.en.md)

**面向 AI agent 协作的本地设计评审 harness：新建界面、多尺寸看稿、交接问题、发布版本，并在原标签页更新。**

Local design review harness for AI-assisted UI design, persistent visual feedback, versioned revisions, and reproducible Lottie authoring.

框架提供稳定的评审工具；设计项目独立配置页面、目标尺寸、素材和版本；设计 agent 负责分析需求、生成界面和处理反馈。框架不会自行调用模型、读取聊天或向其他会话发消息。

本仓库只包含通用框架、合成示例、测试与文档。实际产品的设计稿、角色素材、项目配置、批注和上传图片由使用者在独立工作区保存，不随框架发布。

## 快速开始

要求 Python 3.10+，运行依赖 Pillow 10+。无前端构建步骤，Lottie 播放器随包提供，无 CDN 依赖。

```sh
git clone https://github.com/Namunaka/tailorbird-rig.git
cd tailorbird-rig
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .

tailorbird-rig init workspaces/demo
tailorbird-rig check workspaces/demo/rig.json
tailorbird-rig start workspaces/demo/rig.json --port 18766
```

浏览器打开 [http://127.0.0.1:18766/](http://127.0.0.1:18766/)。`start` 后台启动或复用匹配的服务，不打开新标签页；日志和 PID 在项目 `.rig/` 下。前台运行使用 `tailorbird-rig serve workspaces/demo/rig.json --port 18766`，按 Ctrl+C 停止。

服务仅监听本机，一个反馈目录只允许一个 HTTP 服务；不同项目使用不同端口。不提供多人远程托管或登录账户。

初始化包含 3 个页面状态、7 个尺寸/形态、21 张合成图片及一个 Lottie 动画。示例尺寸是**合成布局夹具**，不代表厂商设备参数。真实项目应核验物理尺寸、逻辑单位、安全区及折叠形态，见 [尺寸配置示例](docs/device-presets.json)。

## 看稿与反馈

1. 左侧选择页面，上方选择目标尺寸或折叠形态，可打开原图、切换历史版本。
2. 在右侧打开当前页的技术文档、确认设计和查看项目进度。
3. 将新反馈和截图直接发给对话。已有问题可通过「复制待处理问题」或「下载问题交接」交给设计 agent。
4. Agent 处理反馈，记录结果与证据，并保存同版内部修订；明确定稿后才开启下一设计版。
5. 跟随最新版的网页在原标签页更新，继续验稿。

已有问题保留**页面 × 尺寸 × 版本**、源图 SHA256、附件与稳定编号，可从问题记录和交接入口查看。

当前页面与机型有有效 Alpha 证据时，中央区域左侧显示设计稿、右侧显示模拟器截图，均可打开原图。窄屏上下排列。

每个页面按钮分为两条进度。上半按机型填充设计确认，待修改标红，待复查标黄。下半按机型填充深绿的开发测试进度。右侧「检查确认」只确认当前页面与当前机型。右侧总进度按全部页面 × 机型计算。发布新版时，已确认且实际设计发生变化的页面与机型转为黄色待复查，其他已确认组合保留绿色。重新确认后黄色恢复绿色。技术文档、测试报告和开发进度更新或刷新页面均保留设计确认。规格和用例变化使对应开发测试需重测。

右侧「技术文档」把当前设计和按功能编号的开发规格、测试用例放在一起。将评审页的交接清单发给 AI，会带上当前页和待处理问题对应的文档。AI 先用测试复现目标行为的缺口，再实现直到测试通过并跑回归。启用 `require_technical_docs` 的项目在发布新增或改动的设计页时，需要同步补齐技术规格和测试。详见 [功能契约](docs/feature-contract.md)。

## 新建界面与跨会话接续

给已有项目新增界面的示例指令：

> 使用 Tailorbird Rig，为 `workspaces/demo/rig.json` 新增「计划详情」界面。先读取现有设计和需求，覆盖项目配置的目标尺寸及折叠形态，保留已有页面，将新页面加入目录，发布新版本并沿用原看稿地址。只修改项目层。

新产品使用独立工作区：

> 使用 Tailorbird Rig 为新产品创建独立设计工作区，设计欢迎页与资料填写页。配置、设计、问题记录和版本与其他产品隔离。

新会话可从运行中网页的 `/api/handoff` 获取配置绝对路径、当前版本、待处理问题、坐标和附图路径。**最可靠的交接是复制网页上的问题清单，并附网页地址**。截图本身没有可靠的定位信息；新会话必须能访问相应文件和本机服务。换电脑需要自行迁移工作区和素材。

交接示例：

> 读取这份 Tailorbird Rig 交接，定位原项目，按原问题号逐项处理。保留认可的设计，验证后发布新版本，保持原地址与标签页，不修改框架核心。

Agent 处理约定见 [AGENTS.md](AGENTS.md)。

## 接入自己的设计

```text
workspaces/demo/
├── rig.json
├── designs/
│   ├── v1/
│   │   ├── coverage.json
│   │   ├── screens/phone/welcome.png
│   │   └── animations/feedback/animation.json
│   └── v2/...
└── .rig/                 # 批注、问题、附件、服务日志
```

最小 `rig.json`：

```json
{
  "schema_version": 1,
  "id": "demo",
  "title": "示例产品设计",
  "current_revision": "v1",
  "data_dir": ".rig",
  "issue_prefix": "DEMO",
  "revisions": [{"id": "v1", "root": "designs/v1"}],
  "groups": [{"label": "首次使用", "states": ["welcome"]}],
  "links": []
}
```

对应 `designs/v1/coverage.json`：

```json
{
  "states": ["welcome"],
  "labels": {"welcome": "欢迎页"},
  "devices": [{"id": "phone", "name": "手机 · 示例尺寸", "w": 402, "h": 874}],
  "image_template": "screens/{device}/{state}.png"
}
```

为每个页面与尺寸组合提供 PNG。`w/h` 为设计布局尺寸；高分辨率导出可配置 `physicalW/physicalH`，与实际图片一致。新增页面时同步 `states`、`labels`、分组和各尺寸图片，再运行 `check`。

相对路径以配置文件或版本目录为基准，也支持显式绝对路径。`groups` 为 `{label, states}` 数组；未分组页面进入「设计页面」。`links` 为 `{label, url}` 数组，可接说明、交互演示等项目资源。`mounts` 支持显式授权的只读目录，不应挂载包含凭据或无关私人文件的目录。

完整样例见 [starter/rig.json](tailorbird_rig/starter/rig.json) 和 [coverage.json](tailorbird_rig/starter/designs/v1/coverage.json)。

## 问题处理与发布

```sh
tailorbird-rig feedback workspaces/demo/rig.json --format markdown

# 在独立目录生成 v2，保留 v1 的原图和批注，再发布。
tailorbird-rig publish workspaces/demo/rig.json \
  --revision v2 --root workspaces/demo/designs/v2

# 按实际验证结果回写；尚未解决的问题保持待处理。
tailorbird-rig resolve workspaces/demo/rig.json 12 \
  --resolution '已调整标题与按钮间距' \
  --evidence 'designs/v2/screens/phone/welcome.png'
```

版本 ID 和目录不复用，不原地覆盖已开始评审的设计图。发布先核验配置、全部图片和声明的动画，再原子切换当前版本，旧稿与旧批注保留。

`resolve` 将处理结果绑定到当前稿件内容，因此应先发布本轮新稿，再回写问题；它只会产生黄色待复查提示，不会替用户确认。绿色确认只由用户在网页点击。

默认每 3 秒检测新版本，在原标签页刷新并保留页面/尺寸选择。主动选择的历史版本保持固定。设计已修改与用户已验收分别记录。

## 特效库与能力组件库

评审工具栏可打开项目特效与完整业务组件的交互演示。为项目配置 `mounts.library` 和该目录下的 `catalog.json`，用固定 ID 和名称登记演示、源码和参考证据。详细格式见 [功能契约](docs/feature-contract.md)。

## 公共元素集与设计一致性

网页顶部「公共元素集」提供按设计版本查看的组件目录、tokens、状态预览、搜索、定义引用和 JSON 下载。通用示例包含返回、主确认、次要按钮、输入框、勾选、内容卡片、分段切换、状态提示及确认操作组。默认/不可用/加载/聚焦/错误/已勾选通过命名变体表达，不在各页面临时画另一套控件。

项目的每个设计版本在 `design-system.json` 维护自己的规范；框架只提供组件渲染器。注册的定义支持颜色、圆角、控件高度、字号、间距、边框及组件/变体覆盖。`stack` 可通过子组件 ID 组合业务公共组件。新界面先复用现有 ID；发现明显需要复用的模式，先登记新组件，再在页面引用。

在 `coverage.json` 声明规范和页面使用的组件：

```json
"design_system": "design-system.json",
"require_component_usage": true,
"component_usage": {
  "welcome": ["back-button", "primary-action:default"]
}
```

`check` 和 `publish` 校验重复 ID、无效 tokens、循环组合、未注册的组件/变体。启用 `require_component_usage` 时，每个页面都必须声明引用。查看规范使用 `tailorbird-rig components workspaces/demo/rig.json`。旧项目没有规范文件时展示通用示例并明确提示，不将示例冒充产品已确认的样式。

HTML 设计页面可使用同一渲染器，保证元素集和设计页的控件来自相同定义：

```html
<link rel="stylesheet" href="/assets/component-kit.css">
<div id="actions"></div>
<script src="/assets/component-kit.js"></script>
<script>
fetch('/api/components').then(r => r.json()).then(({system}) => {
  document.querySelector('#actions').append(
    RigComponents.render(system, 'back-button'),
    RigComponents.render(system, 'primary-action', {variant: 'default', label: '保存'})
  );
});
</script>
```

业务文案可以替换；样式和状态差异应登记为组件或命名变体。历史页面应使用 `?revision=版本ID` 读取匹配的元素集。实际产品的 ArkUI/SwiftUI 等实现也应引用同一规范，但本工程不自动生成这些原生控件。

新版本复制规范并递增元素集版本，保留旧定义。元素集改变会使旧的界面确认失效。声明引用不能自动证明 PNG 中每个像素都符合规范，仍需要渲染来源和视觉检查；框架不会声称能从截图自动识别全部组件。

## Lottie 动画工作台

顶部进入「Lottie 动画工作台」，内置本地 lottie-web **5.12.2**：

- 导入/编辑 JSON、结构检查和动画起点生成。
- SVG / Canvas 实播、播放/暂停/重播、逐帧时间轴、速度及显式循环。
- 下载 JSON 与配套 Python 生成器，读取项目版本声明的动画。

```sh
tailorbird-rig lottie create workspaces/demo/animations/feedback \
  --motion draw --color '#1478ff' --duration 1.8
tailorbird-rig lottie inspect workspaces/demo/animations/feedback/animation.json
python workspaces/demo/animations/feedback/generator.py
```

起点支持 `bounce`、`pulse`、`draw`。复杂动画由项目生成器组合标准图层、关键帧及固定拓扑路径，可复用 `tailorbird_rig/lottie_core.py`，无需为单个产品修改播放器。

生成目录包含 `animation.json`、`generator.py`、`parameters.json`、`inspection.json`。将动画放进版本目录，并在该版 `coverage.json` 增加字段：

```json
"animations": [
  {"id": "feedback", "label": "完成反馈", "path": "animations/feedback/animation.json"}
]
```

结构检查不代替视觉或目标原生播放器验证。工作台不执行表达式、不加载远程资源。播放器参数见 [官方 loadAnimation 文档](https://github.com/airbnb/lottie-web/wiki/loadAnimation-options)。

## 导入旧记录

```sh
tailorbird-rig import-review \
  --store /path/to/legacy-review-store \
  --workspace /path/to/design-workspace \
  --output workspaces/imported
```

兼容 `issues.json + annotations.json + images/`，复制反馈并保留编号、状态、源图哈希、附件和历史，只读引用设计版本。导入后两份存储独立，不双向同步，应统一使用新入口。原数据的 `current_revision` 需能相对 `--workspace` 找到版本目录。

## 框架维护边界

| 层 | 内容 | 普通设计任务 |
| --- | --- | --- |
| 项目层 | 配置、设计图、项目生成器、动画、批注 | 可以更新 |
| 框架层 | `tailorbird_rig/`、固定交互、存储协议、契约、测试 | 需明确提出框架维护 |

启动和资源读取通过 `framework.lock.json` 检测未登记修改。明确维护框架时，修改代码、完成测试，再登记原因：

```sh
tailorbird-rig framework verify
tailorbird-rig framework seal --maintenance --reason '维护内容与验证结果'
```

这是维护约定和完整性检测，不是操作系统权限隔离；目录所有者仍能有意修改基线。普通设计任务不得重封基线绕过检查。固定能力见 [功能契约](docs/feature-contract.md)。

`workspaces/`、`.rig/`、本机环境、构建产物及测试截图默认被 Git 忽略。公开提交前仍需核对暂存文件。框架仓库不负责备份私有设计数据。

## 开发与验证

```sh
python -m unittest discover -s tests -v

# 浏览器测试的开发依赖
npm install --no-save --package-lock=false playwright
npx playwright install chromium
node tests/browser.cjs
```

测试使用临时项目和随机端口，不写真实反馈。支持 `PLAYWRIGHT_MODULE`、`CHROME_EXECUTABLE`、`PYTHON` 指定已有运行时。重建合成图片用 `python tests/generate_starter.py`，之后按维护流程更新基线。

代码入口：`config.py` 配置与路径边界；`store.py` 反馈事务与历史；`server.py` 本地服务；`workflow.py` 交接与发布；`web/` 固定交互；`starter/` 合成示例。[验证范围](docs/validation.md)。

## 许可证

框架采用 [MIT License](LICENSE)。lottie-web 保留其 [MIT 许可证](tailorbird_rig/web/vendor/lottie-LICENSE.md)。使用者的设计、素材和批注不会因为接入框架而改变权属或授权。


## Stable design versions during exploration

同一功能反复调整、用户尚未明确定稿时，设计版本号保持不变。内部修订 ID 仅用于来源追溯、批注和历史隔离，网页标题使用稳定的 `design_version`。页面检查确认不等于产品定稿。

```sh
tailorbird-rig iterate PROJECT --root NEW_DRAFT_DIRECTORY
tailorbird-rig finalize PROJECT --confirmation '用户明确的定稿说明'
tailorbird-rig publish PROJECT --revision NEW_VERSION --root NEW_VERSION_DIRECTORY --new-version
```

`iterate` 使用独立新稿目录且保持设计号；`finalize` 不递增编号。项目设置 `version_policy: "draft-until-final"` 后，未定稿时禁止用 publish 开新版；定稿后才能显式开启下一版。旧项目保留 publish 兼容行为。修订间仍按实际内容继承确认与开发进度，变更项待复查/重测；不覆盖旧稿来伪造历史。`feedback` 交接会带上以上规则。
