# 现代战争战局 · modernwar-battle

给 **卓越前线（Superb Warfare）** 做的 PVP 玩法系统：两支队伍各守一块水晶、抢五座据点、用点数买装备和载具。

两个部分，**强耦合**，所以放在一个仓库：

| 目录 | 是什么 |
|---|---|
| `mcbuild/` | **数据包生成器**（Python）。`build_mod.py` 是唯一事实源，运行时生成整棵 `data/` 树、商品表、以及内嵌进模组的资源。 |
| `mwui/` | **Forge 附属模组**（Java 17 / 1.20.1）。真正的 GUI 面板、商店、侧边栏、`/mw` 服务端命令。构建时把 `mcbuild/` 生成的数据树打进 jar，玩家只需要装这一个 mod。 |

> **本项目不修改卓越前线本体。** 属于运行时附属：只通过 Forge 事件与公开 API 交互，不用 mixin、不用 Access Transformer、不替换它的任何类，也不分发它的 jar。

---

## 快速开始（只想玩）

1. 装好整合包（Forge 1.20.1 + 卓越前线 0.8.9+）
2. 从 Releases 下载 `卓越前线战局GUI-modernwarui-x.y.z.jar` 放进 `mods/`
3. 进游戏按 **J** 打开战局面板

---

## 从源码构建

### 前置

- **JDK 17**（Minecraft 1.20.1 要求；JDK 21 也行，但 ForgeGradle 6 在 21 上有坑，建议 17）
- **Python 3.8+**（生成器只用标准库）
- **卓越前线的 jar** 放到 `mwui/libs-superbwarfare.jar`（编译期只用来引用类型，**不会**被打包进产物）

### 一条命令

```bash
mcbuild/build_all.bat     # Windows
./mcbuild/build_all.sh    # bash
```

依次做四件事：生成数据包 → 结构校验 → 语义检查（能否被 1.20.1 解析）→ Gradle 构建模组。

产物：`mwui/build/libs/modernwarui-<version>.jar`，直接扔进 `mods/`。

也可以单独跑：

```bash
python mcbuild/build_mod.py     # 生成 + 同步进 mwui/src/main/resources
python mcbuild/verify_mod.py    # 文件数 / JSON / 函数引用 / 指令白名单 / 物品 id
python mcbuild/verify_sem.py    # 粒子名、forceload 参数、data modify 路径等解析级错误
```

`build_mod.py` 每次都会 `rmtree` 重建 `mcbuild/mw/` 与 `mwui/src/main/resources/data/`，**不要手改这两个目录**，改生成器。

### 改版本号

只改仓库根目录的 `versions.properties`：

```properties
datapack=0.9.9.50
mod=0.3.10
```

生成器、校验脚本、`build.gradle`、`pack.mcmeta` 都从这里读。

### 卓越前线 jar 的路径

默认读 `mwui/libs-superbwarfare.jar`。要指到别处，改 `mwui/gradle.properties`：

```properties
sbw_jar=/绝对/路径/superbwarfare-0.8.9.2-all.jar
```

生成器同理，支持环境变量：

```bash
export SBW_JAR=/绝对/路径/superbwarfare.jar   # 用于抽取枪械数值做商品表
export MWUI_RES=/绝对/路径/mwui/src/main/resources
```

找不到本体 jar 时生成器不会崩，只是商品表里没有枪械数值（GUI 悬停时不显示伤害/射速）。

---

## 玩法

| 模块 | 内容 |
|---|---|
| 队伍 | 红 / 蓝，队内免伤 |
| 水晶 | 每股一块钻石块，开局 600 秒无敌（挖了立刻补）；被挖掉 = 输 |
| 据点 | 5 座塔：1 中心、2/3 门口、4/5 两翼；单方独占 45 秒占领，占领后 120 秒锁定 |
| 点数 | 团队共享。据点每秒产出（中心 4 / 门口 2 / 两翼 1，**按在线人数翻倍**）+ 基地低保 + 击杀 60 |
| 悬赏 | 连杀越高人头越值钱（连杀数 × 40），被杀时对面团队直接收走 |
| 商店 | 15 页 225 件：弹药、炮弹、导弹、投掷物、枪械、载具（38 台）、护甲、工作台、建材 |
| 死亡 | 复活锁定 3 秒（抗性 V），补发格洛克 + 弹药 + 铁甲；死了不会掉装备 |
| 投票 | 中止 / 重开都要过半同意 + 房主同意，45 秒表决，全屏提示 + 每秒倒计时 |
| 世界 | 禁生物生成、禁火焰蔓延、禁生物破坏 |

详细文档见 [`mcbuild/卓越前线_游戏指南.md`](mcbuild/卓越前线_游戏指南.md)（玩家向）与 [`mwui/README.md`](mwui/README.md)（功能与技术向）。

---

## 架构

```
mcbuild/build_mod.py ──生成──> mcbuild/mw/root/data/…       （数据包，可单独发）
                     └─同步──> mwui/src/main/resources/data/…（内嵌进模组）
                     └─导出──> shop.json（15 页 225 件）
                                  └─同步──> mwui/assets/modernwarui/shop.json
```

**GUI 只发 `/trigger mw_menu set N` 与 `/mw …`**，所有玩法状态机都在数据包侧 —— 这是「纯附属」的关键：换掉那个 jar，服务器逻辑还在；不装模组，用聊天菜单也能完整玩。

已确认的原版/Forge 事实（踩过的坑，写在代码注释里）：

- 客户端 `ResourceManager` 只认 `assets/<ns>/`，不认 `data/<ns>/`
- `scoreboard objectives setdisplay` **不能删** —— 只有被 display 的 objective 才会同步分数到客户端
- `clear <item> 0` 只数不删，但遍历的是 41 格（主背包 36 + 护甲 4 + 副手 1），所以回收搬到了 Java 侧直接操作 `Inventory.items`
- `/function` 需权限等级 2，单人关掉作弊后玩家是 0 级

---

## 许可

本仓库的代码以 **MIT** 发布，见 [LICENSE](LICENSE)。

**关于卓越前线：** 它的 `mods.toml` 声明 `GNU General Public License v3.0`（作者 Atsuishio、Roki27、Light_Quanta 等）。本项目与它是**运行时依赖**关系：编译期用 `compileOnly` 引用几个类型，运行期由玩家 mods 目录提供，**仓库与发布产物中都不包含它的任何代码或资源文件**。若你要二次分发，请遵守它自己的协议。
