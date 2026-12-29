# PackModelStudio

把 Minecraft Java 版资源包里的**全部模型**解析出来，自动区分 **3D 模型 / 3D 方块 / 2D 贴图**，渲染成一份**单文件、离线可看**的 HTML 图鉴。

Windows 桌面小工具，最终形态是一个绿色单文件 `PackModelStudio.exe` —— 不装 Python，不装依赖，不联网，双击即用。

![icon](assets/app.png)

## 特性

- **一键生成**：把资源包（`.zip` / `.jar` / 文件夹，可多个）拖进窗口 → 点「一键生成图鉴 HTML」。
- **自动区分 3D 与 2D**：3D 模型渲染成立体图，2D 物品只还原平面贴图，互不混用。
- **自动识别方块**：`block/*` 父级的模型合成完整立方体 / 交叉面（草方块、木桶、告示牌等）。
- **动态模型**：贴图带 `.png.mcmeta` 帧动画的，输出 8 帧循环 WebP（悬停卡片即播放）。
- **语义分类**：物品 / 方块 / 实体 / 场景 / 特效 / 界面 / 其他，可与类型、资源包、搜索叠加筛选。
- **单文件图鉴**：缩略图、动画、数据全部 base64 内嵌，一个 HTML 就能直接发给别人；带搜索、筛选、排序、详情弹窗、键盘快捷键。
- **日期命名不覆盖**：每次生成新建 `<名称>_模型图鉴_YYYY-MM-DD_HHMM.html`，同名自动加 `_2`…
- **自动寻找原版贴图**：扫描本机 `.minecraft/versions` 里的原版客户端 jar 作贴图兜底；找不到也能运行。

## 使用（EXE 版）

1. 双击 `PackModelStudio.exe`（会打开一个独立的应用窗口，只访问本机 `127.0.0.1`）。
2. 放入资源包，任选其一：
   - 直接把 `.zip` / `.jar` 拖进窗口（可多个），或拖到 EXE 图标上；
   - 点「选择资源包文件」；点「选择资源包文件夹」。
3. 点「一键生成图鉴 HTML」，等待进度条走完。
4. 完成后点「打开图鉴」。文件默认生成在 **EXE 所在目录**（可点「更改目录」改到别处）。

更多细节见 [`使用说明.txt`](使用说明.txt)。

### 输出命名

| 情况 | 文件名示例 |
|---|---|
| 单个资源包 `123.zip` | `123_模型图鉴_2026-12-30_0014.html` |
| 多个资源包 | `PackGallery_模型图鉴_2026-12-30_0015.html` |
| 同一分钟再次生成 | `123_模型图鉴_2026-12-30_0014_2.html` |

## 自动识别规则

| 判定 | 依据（沿模型 `parent` 继承链解析） | 图鉴里的展示 |
|---|---|---|
| 3D 模型 | 模型 JSON 里有 `elements` 几何体 | 立体渲染，使用模型自带 `display.gui` 视角 |
| 3D 方块 | 无 `elements`，父链为 `block/*`（`cube_all` / `cube_bottom_top` / `orientable` / `cross` 等） | 自动拼立方体或交叉面，自动 UV |
| 2D 贴图 | 其余用 `layer0..N` 贴图叠加的物品 | 只做 layer 透明叠加的平面贴图 |
| 动态 | 贴图带 `.png.mcmeta` 的 `animation` 帧序列或垂直帧条 | 8 帧循环 WebP |
| 跳过 | 只被其它模型 `parent` 引用、但未被任何 `items/*.json` 引用的纯模板 | 不展示 |

另外：ModelEngine 风格「一个模型 = 一个顶文件夹下多个部件 JSON」会按主贴图覆盖率 ≥ 50% 合并成一个模型（界面可关闭）；`items/*.json` 的 `range_dispatch(custom_model_data)`、`condition`、`use_duration` 等分发会被解析回物品/CMD 来源。

## 语义分类

按路径、来源物品、贴图名和模型名关键词综合判断，规则在 [`pms/taxonomy.py`](pms/taxonomy.py)：

| 分类 | 典型内容 |
|---|---|
| 物品 `item` | 武器 / 工具 / 护甲穿戴 / 食物 / 滑翔翼 / 道具 / 图标 |
| 方块 `block` | 方块模型与方块物品 |
| 实体 `entity` | NPC / 怪物 / 宠物 / 坐骑 / 巨龙 |
| 场景 `scene` | 装饰摆件 / 补给箱 / 舱体 / 载具 / 展示台 |
| 特效 `fx` | 击杀特效 / 胜利动作 / 粒子动画 / 表情动画 |
| 界面 `ui` | GUI 图标 / HUD / 字体 / 菜单 |
| 其他 `other` | 兜底 |

## 环境要求

| 项 | 说明 |
|---|---|
| 系统 | Windows 10 / 11 64 位 |
| 应用窗口 | 系统自带的 Edge（找不到则试 Chrome / Chromium，再退回默认浏览器） |
| 原版 jar | 可选。自动扫描 `%APPDATA%\.minecraft\versions`、`~\.minecraft\versions`、`~\Desktop\.minecraft\versions` 等目录，取前 3 个版本 jar 作原版贴图兜底 |
| 运行时依赖 | EXE 已内置 Python / numpy / Pillow，**无需安装任何东西、无需联网** |

## 从源码运行

需要 Python 3.10+（开发/测试环境为 Windows + Python 3.13）。

```bash
pip install -r requirements.txt
python main.py
```

也可以带资源包路径直接启动：`python main.py "C:\path\to\pack.zip"`。

### 命令行生成（不打开界面）

```bash
# 输出到目录（自动按日期命名）
python -m pms.generate "C:\out" "C:\packs\1.zip" "C:\packs\2.zip"

# 指定输出文件
python -m pms.generate "C:\out\gallery.html" "C:\packs\pack.zip"
```

### 打包 EXE

```bash
pip install pyinstaller
python build.py        # 产物：dist/PackModelStudio.exe（约 28 MB，单文件）
```

`build.py` 已内置需要的 `--hidden-import`（Pillow WebP 插件）与模块排除项（tkinter / matplotlib 等），图标取自 `assets/app.ico`。

## 工作原理

```
资源包(zip/文件夹)
   │  pms/sources.py      中央目录裸解析（兼容本地头文件名为空的 zip）+ pack.mcmeta
   ▼
贴图库 + 模型注册表
   │  pms/textures.py     贴图索引、动画帧信息、原版 jar 兜底
   │  pms/gather.py       解析 items 分发、parent 继承、分类 3D/方块/2D、合并 ModelEngine 部件
   │  pms/taxonomy.py     语义分类（物品/方块/实体/场景/特效/界面）
   ▼
渲染任务列表（每个模型一条 plan）
   │  pms/geometry.py     模型 JSON → 四边形（元素旋转、面旋转、缺省自动 UV、光照法线）
   │  pms/raster.py       numpy 软件光栅化（重心坐标 + z-buffer + 2× 超采样），2D 走 layer 叠加
   │  pms/render_worker.py 多进程 worker（spawn Pool，失败回退单进程）
   ▼
缩略图 WebP（160px）+ 8 帧动画 WebP（148px）
   │  pms/generate.py     base64 内嵌进 gallery_template.html 占位符 → 输出单个 HTML
   ▼
xxx_模型图鉴_YYYY-MM-DD_HHMM.html
```

界面部分：`pms/gui_server.py` 在 `127.0.0.1` 随机端口起一个极简 HTTP 服务（`pms/ui.html` 为界面），用 Edge `--app` 模式打开成独立窗口；文件/目录选择用 `ctypes` 调系统对话框（`pms/winapi.py`），因此不依赖 tkinter。

## 目录结构

```
PackModelStudio/
├─ main.py                 入口（GUI / PyInstaller 共用）
├─ build.py                PyInstaller 一键打包脚本
├─ requirements.txt
├─ LICENSE                 MIT
├─ 使用说明.txt             面向普通用户的说明
├─ assets/
│  ├─ app.ico              应用图标（多尺寸）
│  └─ app.png
└─ pms/                    核心代码包
   ├─ __init__.py          版本号
   ├─ sources.py           资源包读取（zip / 文件夹 / 裸 zip 解析）
   ├─ textures.py          贴图索引与动画帧
   ├─ geometry.py          模型 JSON → 几何四边形
   ├─ raster.py            软件光栅化与 2D 贴图合成
   ├─ gather.py            模型收集、分类、合并
   ├─ taxonomy.py          语义分类规则
   ├─ render_worker.py     多进程渲染 worker
   ├─ generate.py          主流程：解析 → 渲染 → 内嵌 HTML
   ├─ gallery_template.html 图鉴页面模板（数据由 generate.py 注入）
   ├─ gui_server.py        本地 HTTP 界面与任务调度
   ├─ ui.html              软件界面
   └─ winapi.py            Win32 对话框 / 窗口辅助
```

## 已知限制

- 这是离线预览渲染，不是游戏内渲染：固定方向光 + 简化的透明排序，与游戏里最终观感会有差异。
- 仅支持 Java 版资源包格式（`assets/<namespace>/models`、`items`、`textures`）；基岩版资源包不适用。
- 若模型引用了原版贴图且本机找不到原版 jar，该模型可能缺贴图或显示不全。
- 不启动任何游戏或服务端；渲染全部在本地进程内完成。
- EXE 未签名，首次运行可能被 SmartScreen 提示，属正常现象。

## 许可

[MIT](LICENSE)
