# PackModelStudio

把 Minecraft Java 版资源包模型渲染成**单文件离线 HTML 图鉴**，自动区分 **3D 模型 / 3D 方块 / 2D 贴图**。

Windows 单文件 `PackModelStudio.exe`：免 Python、免依赖、不联网，双击即用。

![icon](assets/app.png)

## 功能

- **一键生成**：放入 `.zip` / `.jar` / 文件夹（可多个）→ 生成 HTML。
- **自动区分**：3D 立体渲染、3D 方块合成、2D 平面贴图，互不混用。
- **动态模型**：带 `.png.mcmeta` 帧动画的贴图输出 8 帧循环 WebP；3D 旋转视图同步播放贴图动画。
- **语义分类**：物品 / 方块 / 实体 / 场景 / 特效 / 界面 / 其他，可与类型、资源包、搜索叠加筛选。
- **单文件图鉴**：图片与数据全部 base64 内嵌；带搜索、筛选、排序、详情弹窗、快捷键。
- **360° 旋转**：详情弹窗内 3D 模型可拖动旋转、滚轮缩放、双击复位；动态模型边旋转边播放动画，可暂停/继续（WebGL）。
- **日期命名**：每次新建 `<名称>_模型图鉴_YYYY-MM-DD_HHMM.html`，重名自动加 `_2`…
- **原版贴图兜底**：扫描本机 `.minecraft/versions` 的原版 jar（可选）。

## 使用（EXE）

1. 双击 `PackModelStudio.exe`（独立窗口，仅访问本机 `127.0.0.1`）。
2. 放入资源包：拖进窗口或拖到 EXE 图标，或点「选择资源包文件 / 文件夹」。
3. 点「生成图鉴 HTML」。
4. 完成后点「打开图鉴」。默认输出到 EXE 所在目录，可点「更改」换目录。

更多见 [`使用说明.txt`](使用说明.txt)。

### 输出命名

| 情况 | 文件名示例 |
|---|---|
| 单个资源包 `123.zip` | `123_模型图鉴_2026-12-30_0014.html` |
| 多个资源包 | `PackGallery_模型图鉴_2026-12-30_0015.html` |
| 同一分钟再次生成 | `123_模型图鉴_2026-12-30_0014_2.html` |

## 识别规则

沿模型 `parent` 继承链解析：

| 判定 | 依据 | 展示 |
|---|---|---|
| 3D 模型 | 有 `elements` 几何体 | 立体渲染，沿用模型 `display.gui` 视角 |
| 3D 方块 | 无 `elements`，父链为 `block/*`（`cube_all` / `orientable` / `cross` 等） | 自动拼立方体或交叉面，自动 UV |
| 2D 贴图 | 其余 `layer0..N` 贴图物品 | layer 透明叠加的平面贴图 |
| 动态 | 贴图带 `.png.mcmeta` 帧序列或垂直帧条 | 8 帧循环 WebP |
| 跳过 | 仅被其它模型 `parent` 引用、未被 `items/*.json` 引用的纯模板 | 不展示 |

另外：ModelEngine 风格「一个模型 = 同名文件夹下多个部件 JSON」按主贴图覆盖率 ≥ 50% 合并（界面可关）；`items/*.json` 的 `range_dispatch(custom_model_data)`、`condition`、`use_duration` 等分发会解析回物品 / CMD 来源。

## 语义分类

按路径、来源物品、贴图名、模型名关键词综合判断，规则见 [`pms/taxonomy.py`](pms/taxonomy.py)：

| 分类 | 典型内容 |
|---|---|
| 物品 `item` | 武器 / 工具 / 护甲 / 食物 / 滑翔翼 / 道具 / 图标 |
| 方块 `block` | 方块模型与方块物品 |
| 实体 `entity` | NPC / 怪物 / 宠物 / 坐骑 / 巨龙 |
| 场景 `scene` | 摆件 / 补给箱 / 舱体 / 载具 / 展示台 |
| 特效 `fx` | 击杀特效 / 胜利动作 / 粒子 / 表情动画 |
| 界面 `ui` | GUI 图标 / HUD / 字体 / 菜单 |
| 其他 `other` | 兜底 |

## 环境要求

| 项 | 说明 |
|---|---|
| 系统 | Windows 10 / 11 64 位 |
| 应用窗口 | 系统 Edge（无则 Chrome / Chromium，再退回默认浏览器） |
| 原版 jar | 可选；扫描 `%APPDATA%\.minecraft\versions`、`~\.minecraft\versions`、`~\Desktop\.minecraft\versions` 等，取前 3 个 |
| 运行时 | EXE 内置 Python / numpy / Pillow，无需安装或联网 |

## 从源码运行

Python 3.10+（开发环境 Windows + Python 3.13）。

```bash
pip install -r requirements.txt
python main.py                      # 或 python main.py "C:\path\to\pack.zip"
```

### 命令行生成

```bash
python -m pms.generate "C:\out" "C:\packs\1.zip" "C:\packs\2.zip"   # 按日期命名
python -m pms.generate "C:\out\gallery.html" "C:\packs\pack.zip"    # 指定文件
```

### 打包 EXE

```bash
pip install pyinstaller
python build.py        # 产物：dist/PackModelStudio.exe（约 28 MB）
```

`build.py` 已含所需 `--hidden-import`（Pillow WebP）与排除项（tkinter / matplotlib 等），图标取 `assets/app.ico`。

## 工作原理

```
资源包(zip/文件夹)
   │ sources.py    中央目录裸解析（兼容本地头文件名为空的 zip）+ pack.mcmeta
   ▼
贴图库 + 模型注册表
   │ textures.py   贴图索引、动画帧、原版 jar 兜底
   │ gather.py     items 分发、parent 继承、3D/方块/2D 判定、合并 ModelEngine 部件
   │ taxonomy.py   语义分类
   ▼
plan 列表（每模型一条）
   │ geometry.py   模型 JSON → 四边形（元素/面旋转、自动 UV、光照法线）
   │ raster.py     numpy 软件光栅（z-buffer + 2× 超采样）；2D 走 layer 叠加
   │ mesh.py       3D 网格压缩为二进制，供图鉴详情页 WebGL 旋转查看
   │ render_worker.py 多进程 worker（失败回退单进程）
   ▼
缩略图 WebP（160px）+ 动画 WebP（148px）
   │ generate.py   base64 内嵌 gallery_template.html → 单个 HTML
   ▼
xxx_模型图鉴_YYYY-MM-DD_HHMM.html
```

界面：`gui_server.py` 在 `127.0.0.1` 随机端口起 HTTP 服务（页面 `ui.html`），Edge `--app` 打开独立窗口；文件 / 目录对话框用 `ctypes` 调 Win32（`winapi.py`），不依赖 tkinter。

## 目录结构

```
PackModelStudio/
├─ main.py                 入口（GUI / PyInstaller 共用）
├─ build.py                PyInstaller 打包脚本
├─ requirements.txt
├─ LICENSE                 GPL-3.0
├─ 使用说明.txt             用户说明
├─ assets/                 app.ico / app.png
└─ pms/                    核心代码
   ├─ sources.py           资源包读取
   ├─ textures.py          贴图索引与动画帧
   ├─ geometry.py          模型 → 几何四边形
   ├─ raster.py            软件光栅与 2D 合成
   ├─ mesh.py              WebGL 旋转查看用的网格/贴图压缩
   ├─ gather.py            模型收集、分类、合并
   ├─ taxonomy.py          语义分类规则
   ├─ render_worker.py     多进程渲染 worker
   ├─ generate.py          主流程：解析 → 渲染 → 内嵌 HTML
   ├─ gallery_template.html 图鉴模板
   ├─ gui_server.py        本地 HTTP 界面与任务调度
   ├─ ui.html              软件界面
   └─ winapi.py            Win32 对话框 / 窗口辅助
```

## 已知限制

- 离线预览渲染，非游戏内渲染：固定方向光 + 简化透明排序，观感与游戏略有差异。
- 仅支持 Java 版资源包格式；基岩版不适用。
- 模型引用原版贴图且本机无原版 jar 时，可能缺贴图。
- 详情页 3D 旋转依赖 WebGL；不支持时自动退回静态图。
- 不启动游戏或服务端；EXE 未签名，首次运行可能被 SmartScreen 提示。

## 赞助

如果这个项目对你有帮助，欢迎通过 [爱发电](https://ifdian.net/a/Magic_Chris) 支持作者：https://ifdian.net/a/Magic_Chris

## 许可

Copyright (C) 2026 Magic-Chris7。GNU GPL v3，见 [LICENSE](LICENSE)。
