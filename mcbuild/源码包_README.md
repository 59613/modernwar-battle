# 现代战争战局（modernwar）源码包

版本 **0.9.9.21alpha**　·　Minecraft 1.20.1 / Forge 47.4.16

这是一个纯数据包模组（`modLoader = lowcodefml`），没有一行 Java。
所有 `.mcfunction` / `.json` 都由一个 Python 脚本生成。

---

## 目录结构

```
build_mod.py          ★ 唯一的源码。整个模组由它生成
verify_mod.py           构建后校验（8 段检查）
verify_sem.py           语义校验器（被 verify_mod.py 调用）
shop_prices.json        商店价格表，可直接改，不用动代码
重建.bat                双击 = 改价格后重新打包
使用说明_现代战争战局_2.0.md   完整变更日志（给改模组的人看）
卓越前线_游戏指南.md          玩家手册
```

`build_mod.py` 每次运行都会 **`shutil.rmtree()` 删掉 `mw/root` 再重建**，
所以：

> **不要直接改 `mw/root/` 里的文件，下次构建会被覆盖。要改就改 `build_mod.py`。**

---

## 怎么改

### 只改价格 / 回收比例

编辑 `shop_prices.json`：

```json
{
  "sell_ratio": 0.7,
  "prices": {
    "ak_47": 750,
    "步枪弹药 x32": 45
  }
}
```

- `sell_ratio`：回收价 = 售价 × 这个比例（0~1）。
- `prices`：键可以是**物品 id**，也可以是**商店里显示的中文名**，值是整数。

改完双击 `重建.bat`。

### 改规则数值

打开 `build_mod.py`，开头有一组常量：

| 常量 | 当前值 | 含义 |
|---|---|---|
| `PROTECT` | 120 | 占领后保护秒数 |
| `CAPTURE` | 45 | 占领所需秒数 |
| `CRYSTAL_PROTECT` | 600 | 水晶开局无敌秒数 |
| `POINTS` | 5 | 据点数量 |
| `JITTER` | 8 | 据点落点随机半径 |
| `ARM_DIV` / `ARM_MAX` | 4 / 300 | 据点离基地最远格数 |
| `SELL_NUM` / `SELL_DEN` | 7 / 10 | 回收比例（被 shop_prices.json 覆盖） |

改完双击 `重建.bat`。

### 改商店商品

在 `build_mod.py` 里找 `SHOP = [`，每行格式：

```python
(页号, '显示名', 价格, 'i' 或 'v', '物品id', 数量)
```

- `'i'` = 物品，用 `give` 发放。
- `'v'` = 载具实体，用 `summon` 生成。
- `物品id` 不带 `superbwarfare:` 前缀时自动补；原版物品要写 `minecraft:xxx`。

页号和 `SHOP_PAGES` 必须对得上；加页要同步改 `SHOP_PAGES`，
`PAGES` / `CLOSE_TRIG` 会自动跟着算。

---

## 构建环境

只需要 **Python 3**（无第三方库，只有标准库 `io/os/json/shutil/zipfile/re`）。

```bash
python build_mod.py     # 生成 mw/root 并打包成 jar
python verify_mod.py    # 8 段校验，全绿才算能发
```

输出：`现代战争战局_modernwar-<版本>.jar`

**升版本要同步改三处**（都在 `build_mod.py` 里）：

1. 开头的 `OUT = os.path.join(HERE, '现代战争战局_modernwar-x.y.z.jar')`
2. `version="x.y.z"`（mods.toml）
3. `pack.mcmeta` 的 `description`

外加 `verify_mod.py` 的 jar 路径常量（文件前几行），否则校验会去读旧 jar。

---

## 校验都查什么

| 段 | 内容 |
|---|---|
| 1 | jar 里文件数、有没有空文件 |
| 2 | 所有 JSON 能不能解析 |
| 3 | mcfunction 的括号/引号是否平衡 |
| 4 | `function xxx:yyy` 的引用是否都有定义（MISSING） |
| 5 | 命令头白名单（防拼错命令名） |
| 6 | mods.toml 能否解析 |
| 7 | `superbwarfare:` 物品 id 是否存在 |
| 8 | 语义检查：`%` 残留、`function 0:`、非法粒子、`forceload` 6 参数、`data modify` 缺 path、单人环境不存在的命令（`op`/`deop`/`ban`/`whitelist`） |

第 8 段是踩坑踩出来的——这些都是会导致**整个 mcfunction 加载失败**的致命错误，
而原版只会在日志里刷一行 ERROR，游戏里表现为"面板点了没反应"。

---

## 几条 Minecraft 1.20.1 的坑（改代码前务必看）

1. **`deop` / `op` / `ban` / `whitelist` 只在专用服务器注册**。
   单人 / 局域网里写进 mcfunction 会让**整个函数**加载失败。
2. **`forceload add` 只接受 4 个数字**（两角的 X Z），6 个数字会解析失败。
3. **`data modify storage <target> <path> set value ...`** 必须带 path；
   整表覆盖用 `data merge storage <target> {...}`。
4. **`data modify/merge entity <玩家>` 一律抛异常**（原版禁止改玩家 NBT）。
5. **`@e` 只扫描已加载的区块**。所以 marker 想走到远方必须一步一步挪，
   每步 ≤16 格（= forceload 半径），否则选择器再也选不中它，死锁。
6. **`clear @s <item> 0` 只数不删**，返回值 = 件数。回收系统就靠这个。
7. **1.20.1 合法粒子只有 29 个**（`amethyst_sparkle` 是非法的）。
8. 玩家 NBT 里**没有 `SelectedItem`**（只有 `SelectedItemSlot`），
   所以读不到"手上那一格"，回收只能按物品类型。
9. `item replace entity @s enderchest.0 ...` —— **槽位名不带 `slot.` 前缀**。

---

## 已知遗留

- 管理员标签 `mw.admin` 打上后不会自动消失，当过管理员的人需要手动
  `/tag <玩家> remove mw.admin`。
- 战局面板靠 NBT 标记 `Panel:1b` 识别。旧版本发的面板没有这个标记，
  进服后会被判定为"没有面板"再补一块，旧的可以手动扔掉。
- OP 权限无法用命令恢复，`round/reset` 之后需要手动 `/op 名字`。
