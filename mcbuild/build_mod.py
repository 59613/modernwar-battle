# -*- coding: utf-8 -*-
"""
现代战争：战局系统 v2.0 —— 资源包式模组生成器
Forge 1.20.1 / modLoader="lowcodefml"（无 Java，纯 data）

产出：D:\\CodeProjects\\mcbuild\\现代战争战局_modernwar-1.0.0.jar
"""
import io, os, json, shutil, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, 'mw', 'root')
NS   = 'modernwar'
OUT  = os.path.join(HERE, '现代战争战局_modernwar-0.9.9.46.jar')

PROTECT = 120     # 占领后保护期（秒），期内任何一方都夺不走
CAPTURE = 45      # 单方持续控制多少秒判定占领
POINTS  = 5       # 十字形布局：正中央 1 个 + 四个方向各 1 个
PN1     = POINTS + 1
JITTER  = 8       # 每个据点在理论点附近的随机偏移上限（格），防止对面算出位置
CRYSTAL_PROTECT = 600   # 开局水晶无敌期（秒）：期内水晶挖了会立刻补回，也不判负
ARM_DIV = 4             # 臂长 = 两座水晶距离 / ARM_DIV
ARM_MAX = 300           # 臂长上限（格）：两基地相距上千格时，不把据点甩到看不见
RING_RANGE = 96         # 据点光柱/光环只在这个半径内有人时才发粒子

if os.path.isdir(ROOT):
    shutil.rmtree(ROOT)
os.makedirs(ROOT, exist_ok=True)


def w(rel, text):
    p = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def wj(rel, obj):
    w(rel, json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def fn(name, *lines):
    w('data/%s/functions/%s.mcfunction' % (NS, name),
      '\n'.join(l for l in lines if l is not None) + '\n')


# =====================================================================
# 0. 元数据
# =====================================================================
_desc = (
    "为「卓越前线」整合包设计的战局层：基地水晶、红蓝之间自动生成的可争夺据点、占领保护期、\n"
    "起床战争式资源产出、开局流程（生存模式/清空背包/发放初始物资/传送基地），以及若干零配方物品的补全合成。\n"
    "纯数据驱动，不含任何自定义模型与界面；放进 mods 目录即可生效。"
)
_mods_toml = (
    'modLoader="lowcodefml"\n'
    'loaderVersion="[47,)"\n'
    'license="All Rights Reserved"\n'
    'issueTrackerURL="https://example.invalid/modernwar"\n'
    '\n'
    '[[mods]]\n'
    'modId="modernwar"\n'
    'version="0.9.9.46"\n'
    'displayName="现代战争：战局系统"\n'
    "description='''\n" + _desc + "\n'''\n"
)
w('META-INF/mods.toml', _mods_toml)

w('pack.mcmeta', json.dumps({"pack": {"pack_format": 15,
                                      "description": "现代战争战局系统 modernwar 0.9.9.46"}},
                            ensure_ascii=False, indent=2) + '\n')

wj('data/minecraft/tags/functions/load.json', {"replace": False, "values": ["%s:load" % NS]})
wj('data/minecraft/tags/functions/tick.json', {"replace": False, "values": ["%s:tick" % NS]})

# =====================================================================
# 1. 初始化
# =====================================================================
_init = [
    '# ---- 现代战争：战局系统 2.0 初始化 ----',
    'scoreboard objectives add mw_state dummy',
    'scoreboard objectives add mw_tick dummy',
    'scoreboard objectives add mw_tmp dummy',
    'scoreboard objectives add mw_own dummy',
    'scoreboard objectives add mw_prog dummy',
    'scoreboard objectives add mw_id dummy',
    'scoreboard objectives add mw_cd dummy',
    'scoreboard objectives add mw_loot dummy',
    'scoreboard objectives add mw_lock dummy',
    '# 每个据点的目标坐标（#p1..#pN 各存一份），用于区块卸载后重建计算用 marker',
    'scoreboard objectives add mw_px dummy',
    'scoreboard objectives add mw_py dummy',
    'scoreboard objectives add mw_pz dummy',
    'scoreboard objectives add mw_rx dummy',
    'scoreboard objectives add mw_ry dummy',
    'scoreboard objectives add mw_rz dummy',
    'scoreboard objectives add mw_bx dummy',
    'scoreboard objectives add mw_by dummy',
    'scoreboard objectives add mw_bz dummy',
    'scoreboard objectives add mw_status dummy {"text":"战线"}',
    '# 菜单按钮用 trigger 计分板：玩家不需要 OP 也能点按钮',
    'scoreboard objectives add mw_menu trigger',
    # 死亡监视：死亡次数（统计口径）+ 上次快照 + 复活锁定倒计时
    'scoreboard objectives add mw_dead dummy',
    'scoreboard objectives add mw_dc minecraft.custom:minecraft.deaths',
    'scoreboard objectives add mw_dc_prev dummy',
   'scoreboard objectives add mw_kill minecraft.custom:minecraft.player_kills',
   'scoreboard objectives add mw_kill_prev dummy',
   'scoreboard objectives add mw_streak dummy',
   'scoreboard objectives add mw_shop dummy',
   '# 投票：0 未投 / 1 同意 / 2 反对（每发起一次投票全员归零）',
   'scoreboard objectives add mw_vote dummy',
   '# 团队点数（红 #pt_r / 蓝 #pt_b）：据点按档位每秒增长，商店消费',
    '# 侧边栏由模组自绘（WarHud），但这一条必须保留：',
    '# 原版只有在 objective 被 setdisplay 之后才会把它的分数同步到客户端，',
    '# 不 display 的话客户端读不到 mw_status 的任何值，自绘侧边栏会是空的。',
    '# 客户端那边用 RenderGuiOverlayEvent.Pre 把原版侧边栏整条取消绘制。',
    'scoreboard objectives setdisplay sidebar mw_status',
    'bossbar remove mw:front',
    'bossbar add mw:front {"text":"战线推进（红方占比）"}',
    'bossbar set mw:front color blue',
    'bossbar set mw:front max 100',
    'bossbar set mw:front players @a',
    '# 默认世界规则：彻底关闭一切生物生成（自然刷怪/巡逻队/流浪商人/幻翼/监守者），死亡掉落、立即重生',
    '# 生物管控是“常驻世界属性”，不随战局开始/中止变化',
    'gamerule doMobSpawning false',
    'gamerule doPatrolSpawning false',
    'gamerule doTraderSpawning false',
    'gamerule doInsomnia false',
    'gamerule doWardenSpawning false',
    'gamerule keepInventory false',
    'gamerule doImmediateRespawn true',
    'gamerule doMobLoot false',
    'gamerule mobGriefing false',
    'gamerule sendCommandFeedback false',
    'gamerule logAdminCommands false',
    '# 全局状态：0=布景中 1=进行 2=结束',
    'scoreboard players set #t mw_tick 0',
    '# #chain 1=开启"必须先占前一号"的战线闸门；0=自由争夺（默认）',
    'scoreboard players set #chain mw_state 0',
    'scoreboard players set #pid mw_state 0',
    'scoreboard players set #pn mw_state %d' % POINTS,
    'scoreboard players set #protect mw_state %d' % PROTECT,
    'scoreboard players set #capture mw_state %d' % CAPTURE,
    'scoreboard players set #c100 mw_tmp 100',
    'scoreboard players set #c2 mw_state 2',
    '# 悬赏：击杀一个带 N 连杀的人，对方团队拿 N × #bounty 点',
    'scoreboard players set #bounty mw_state 40',
    'scoreboard players set #c4 mw_state %d' % ARM_DIV,
    'scoreboard players set #cn1 mw_state -1',
    'scoreboard players set #bi mw_state 0',
    'scoreboard players set #retry mw_state 0',
    # 基地告警冷却（秒）：红近/红紧/蓝近/蓝紧
    'scoreboard players set #ar mw_state 0',
    'scoreboard players set #ar2 mw_state 0',
    'scoreboard players set #br mw_state 0',
    'scoreboard players set #br2 mw_state 0',
    '# 水晶坐标哨兵值 -999999 表示尚未设置',
    'scoreboard players set 红方据点 mw_status 0',
    'scoreboard players set 水晶无敌 mw_status 0',
    'scoreboard players set 蓝方据点 mw_status 0',
    'scoreboard players set 红方悬赏 mw_status 0',
    'scoreboard players set 蓝方悬赏 mw_status 0',
   'scoreboard players set #pt_r mw_state 0',
   'scoreboard players set #pt_b mw_state 0',
   'scoreboard players set 红方点数 mw_status 0',
   'scoreboard players set 蓝方点数 mw_status 0',
   'scoreboard players set 红方人数 mw_status 0',
   'scoreboard players set 蓝方人数 mw_status 0',
    'team add red',
    'team add blue',
    'team modify red color red',
    'team modify red displayName {"text":"红方","color":"red"}',
    'team modify red friendlyFire false',
    'team modify red seeFriendlyInvisibles true',
    'team modify blue color blue',
    'team modify blue displayName {"text":"蓝方","color":"blue"}',
    'team modify blue friendlyFire false',
    'team modify blue seeFriendlyInvisibles true',
    'tellraw @a [{"text":"[现代战争] ","color":"gold"},{"text":"战局系统 2.0 已加载。按 ","color":"gray"},{"text":"J","color":"gold","bold":true},{"text":" 键（默认）打开战局面板。","color":"gray"}]',
]
_init_obj = [l for l in _init if l.startswith('scoreboard objectives add') or 'setdisplay' in l]
_init_rest = [l for l in _init if l not in _init_obj]
# 老存档升级：这 3 个 objective 必须每次 load 都确保存在（重复 add 只报日志不中断）
_init_rest = _init_rest + [
    # 直接复用 state/init 的整份 objective 列表，物理上不可能再不同步
    *_init_obj,
   'execute unless score #pt_r mw_state matches -2000000000.. run scoreboard players set #pt_r mw_state 0',
   'execute unless score #pt_b mw_state matches -2000000000.. run scoreboard players set #pt_b mw_state 0',
   'execute unless score 红方点数 mw_status matches -2000000000.. run scoreboard players set 红方点数 mw_status 0',
   'execute unless score 蓝方点数 mw_status matches -2000000000.. run scoreboard players set 蓝方点数 mw_status 0',
   'execute unless score #pn_r mw_state matches -2000000000.. run scoreboard players set #pn_r mw_state 0',
   'execute unless score #pn_b mw_state matches -2000000000.. run scoreboard players set #pn_b mw_state 0',
   'execute unless score 红方人数 mw_status matches -2000000000.. run scoreboard players set 红方人数 mw_status 0',
   'execute unless score 蓝方人数 mw_status matches -2000000000.. run scoreboard players set 蓝方人数 mw_status 0',
   'execute unless score 红方悬赏 mw_status matches -2000000000.. run scoreboard players set 红方悬赏 mw_status 0',
   'execute unless score 蓝方悬赏 mw_status matches -2000000000.. run scoreboard players set 蓝方悬赏 mw_status 0',
]

# 只在“存档里还没有战局状态”时创建计分板与默认值。
# 这样 /reload 或重进世界不会把正在进行的战局打回原点（v2.x 的老毛病）。
fn('state/init',
   '# 只在首次生成时执行：计分板与存档默认值',
   *_init_obj,
   'data merge storage modernwar:state {game:0,chain:0,pid:0,pn:%d,crprot:0,rx:-999999,ry:0,rz:0,bx:-999999,by:0,bz:0,ptr:0,ptb:0}' % POINTS,
   )

# 把所有需要跨重启保留的值写进存档（command storage 会随世界一起保存）
fn('state/save',
   'execute store result storage modernwar:state game int 1 run scoreboard players get #game mw_state',
   'execute store result storage modernwar:state chain int 1 run scoreboard players get #chain mw_state',
   'execute store result storage modernwar:state pid int 1 run scoreboard players get #pid mw_state',
   'execute store result storage modernwar:state pn int 1 run scoreboard players get #pn mw_state',
   'execute store result storage modernwar:state crprot int 1 run scoreboard players get #crprot mw_state',
   'execute store result storage modernwar:state elapsed int 1 run scoreboard players get 本局时长 mw_status',
   'execute store result storage modernwar:state rx int 1 run scoreboard players get #x mw_rx',
   'execute store result storage modernwar:state ry int 1 run scoreboard players get #y mw_ry',
   'execute store result storage modernwar:state rz int 1 run scoreboard players get #z mw_rz',
   'execute store result storage modernwar:state bx int 1 run scoreboard players get #x mw_bx',
   'execute store result storage modernwar:state by int 1 run scoreboard players get #y mw_by',
   'execute store result storage modernwar:state bz int 1 run scoreboard players get #z mw_bz',
   'execute store result storage modernwar:state ptr int 1 run scoreboard players get #pt_r mw_state',
   'execute store result storage modernwar:state ptb int 1 run scoreboard players get #pt_b mw_state',
   )

fn('load',
   '# 存档里没有状态才初始化（这行就是“重启不冻结”的关键）',
   'execute unless data storage modernwar:state game run function %s:state/init' % NS,
   '# 单兵战术终端需要 MapConfig.enable_tactical_map 才能用；这里每次加载都保证它是开的',
   'superbwarfare config enableTacticalMap true',
   *_init_rest,
   '# 运行期常量',
   'scoreboard players set #ncap mw_state -%d' % CAPTURE,
   'scoreboard players set #solostage mw_state 0',
   '# 弹药池清零请求：1 = 下一次 tick 清空（玩家点按钮时权限不足，改由 tick 用服务端权限执行）',
   'scoreboard players set #ammo mw_state 0',
   '# 投票状态：0 = 没有进行中的投票（1 = 中止战局 / 2 = 重开一局）',
   'scoreboard players set #vt mw_state 0',
   'scoreboard players set #vt_t mw_state 0',
   '# 从存档恢复战局状态：重启/重进世界后，进行中的一局不会被清零',
   'execute store result score #game mw_state run data get storage modernwar:state game',
   'execute store result score #chain mw_state run data get storage modernwar:state chain',
   'execute store result score #pid mw_state run data get storage modernwar:state pid',
   'execute store result score #pn mw_state run data get storage modernwar:state pn',
   'execute store result score #crprot mw_state run data get storage modernwar:state crprot',
   'execute store result score 本局时长 mw_status run data get storage modernwar:state elapsed',
   'execute store result score #x mw_rx run data get storage modernwar:state rx',
   'execute store result score #y mw_ry run data get storage modernwar:state ry',
   'execute store result score #z mw_rz run data get storage modernwar:state rz',
   'execute store result score #x mw_bx run data get storage modernwar:state bx',
   'execute store result score #y mw_by run data get storage modernwar:state by',
   'execute store result score #z mw_bz run data get storage modernwar:state bz',
   'execute store result score #pt_r mw_state run data get storage modernwar:state ptr',
   'execute store result score #pt_b mw_state run data get storage modernwar:state ptb',
   '# 两个哨兵值都还是 -999999 时，把“已设坐标”的判断也一并复原（重进世界不会要求重设）',
   '# 自愈：旧版 bug 会把水晶坐标写成 0,0,0，这里发现就立刻从 marker 重读',
   'execute if score #x mw_rx matches 0 if score #z mw_rz matches 0 if entity @e[tag=mw.crystal,tag=mw.red] run function %s:crystal/resync' % NS,
   'execute if score #x mw_bx matches 0 if score #z mw_bz matches 0 if entity @e[tag=mw.crystal,tag=mw.blue] run function %s:crystal/resync' % NS,
   )

# =====================================================================
# 2. 主循环
# =====================================================================
fn('tick',
   '# 布点建造：每 tick 推进一次，区块没加载就自动重试（不再用固定延时）',
   'execute if score #bi mw_state matches 1..%d run function %s:setup/build' % (POINTS, NS),
   'execute if score #game mw_state matches 1 run scoreboard players add #t mw_tick 1',
   'execute if score #game mw_state matches 1 if score #t mw_tick matches 20.. run function %s:game/second' % NS,
   '# 单人一键布景：等另一座基地的区块加载完再生成水晶',
   'execute if score #solostage mw_state matches 1 run function %s:crystal/solo_build' % NS,
   '# 水晶无敌期内：每 tick 把被挖走/炸掉的水晶方块补回去（等效不可破坏）',
   'scoreboard players add #q5 mw_tick 1',
   'execute if score #q5 mw_tick matches 5.. run scoreboard players set #q5 mw_tick 0',
   'execute if score #q5 mw_tick matches 0 if score #crprot mw_state matches 1.. as @e[tag=mw.crystal] at @s run function %s:crystal/guard' % NS,
   '# 弹药池清零：sbw ammo set 要求权限等级 2，玩家点按钮时命令源是玩家本人会 Permission denied；',
   '# 所以这里只置一个请求位，由 tick（服务端权限 4）真正执行，执行完复位',
   'execute if score #ammo mw_state matches 1 run sbw ammo set @a handgun 0',
   'execute if score #ammo mw_state matches 1 run sbw ammo set @a rifle 0',
   'execute if score #ammo mw_state matches 1 run sbw ammo set @a shotgun 0',
   'execute if score #ammo mw_state matches 1 run sbw ammo set @a sniper 0',
   'execute if score #ammo mw_state matches 1 run sbw ammo set @a heavy 0',
   'execute if score #ammo mw_state matches 1 run scoreboard players set #ammo mw_state 0',
   '# 菜单：玩家点了按钮（trigger 会写入 mw_menu），这里统一分发',
   'execute as @a[scores={mw_menu=1..}] run function %s:menu/handle' % NS,
   '# 每 tick 保证 trigger 是解锁的（死亡/重登会重置它），否则点按钮会没反应',
   'scoreboard players enable @a mw_menu',
   # 死亡监视：每 5 tick 检测一次（0.25 秒，肉眼看不出延迟；逐 tick 检测对房主开销太大）
   'execute if score #q5 mw_tick matches 0 if score #game mw_state matches 1 as @a run function %s:death/detect' % NS,
   # 生物管控：每 tick 清一次场，自然刷怪/刷怪笼/结构预置/繁殖出来的东西活不过一个 tick
   'scoreboard players add #q20 mw_tick 1',
   'execute if score #q20 mw_tick matches 20.. run scoreboard players set #q20 mw_tick 0',
   '# 不再先 if entity 再 kill（同一个 80 项标签选择器评估两次）；没命中时 kill 本身就是空操作',
   'execute if score #q20 mw_tick matches 0 in minecraft:overworld run function %s:mob/purge' % NS,
   '# 布点任务（#bi 1..5 / #solostage 1）在跑时必须留着探测村民，'
   '# 其余时间它们是纯粹的垃圾，每秒清一次',
   'execute if score #q20 mw_tick matches 0 if score #bi mw_state matches 0 unless score #solostage mw_state matches 1 run function %s:mob/purge/probe' % NS,
   '# 战局已经结束/中止，但还有人卡在复活锁定里（读秒在 game/second，它只在 #game==1 时跑）：这里兜底解锁并补发',
   'execute if score #q20 mw_tick matches 0 unless score #game mw_state matches 1 as @a[tag=mw.resp] run function %s:death/unlock' % NS,
   '# 有投票在进行时，每秒结算一次（只在 #vt 1.. 时进函数，平时一条选择器开销）',
   'execute if score #vt mw_state matches 1.. if score #q20 mw_tick matches 0 run function %s:vote/tick' % NS,
   '# 房主兜底 / 首次进服欢迎：不需要每 tick 扫一遍全员，挂到每秒一次的节拍上',
   'execute if score #q20 mw_tick matches 0 unless entity @a[tag=mw.host] as @a[limit=1] run tag @s add mw.host',
   'execute if score #q20 mw_tick matches 0 as @a[tag=!mw.seen] run function %s:menu/welcome' % NS,
   )

fn('game/second',
'# 低保：战局进行中，双方每秒各 +1 点，避免被完全压死',
'# 统计双方在线人数（供据点产出与低保按人数放大）',
'scoreboard players set #pn_r mw_state 0',
'execute as @a[team=red] run scoreboard players add #pn_r mw_state 1',
'scoreboard players set #pn_b mw_state 0',
'execute as @a[team=blue] run scoreboard players add #pn_b mw_state 1',
'execute if score #game mw_state matches 1 run scoreboard players operation #pt_r mw_state += #pn_r mw_state',
'execute if score #game mw_state matches 1 run scoreboard players operation #pt_b mw_state += #pn_b mw_state',
'# 本局已经打了多少秒（现实时间），侧边栏直接显示',
'execute if score #game mw_state matches 1 run scoreboard players add 本局时长 mw_status 1',
   '# 水晶无敌期读秒：归零那一秒播报一次',
   'execute if score #crprot mw_state matches 1 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"水晶无敌期结束，现在可以进攻敌方水晶了。","color":"yellow"}]',
   'execute if score #crprot mw_state matches 1.. run scoreboard players remove #crprot mw_state 1',
   'scoreboard players add #s10 mw_tick 1',
   'execute if score #s10 mw_tick matches 10.. run scoreboard players set #s10 mw_tick 0',
   'execute if score #s10 mw_tick matches 0 if score #crprot mw_state matches 1.. run function %s:state/save' % NS,
   'scoreboard players set #t mw_tick 0',
   # 可视圈 / 进度条每 2 秒刷一次就够（粒子与 actionbar 都自带淡出），不必每秒
   'scoreboard players add #qr mw_tick 1',
   'execute if score #qr mw_tick matches 2.. run scoreboard players set #qr mw_tick 0',
   'execute as @e[tag=mw.point] at @s run function %s:point/tick' % NS,
   'execute as @e[tag=mw.crystal] at @s run function %s:crystal/check' % NS,
   '# 复活读秒：每秒一次（检测已在 tick 里逐 tick 做掉）',
   'execute if score #game mw_state matches 1 as @a run function %s:death/tick' % NS,
   'execute if score #game mw_state matches 1 as @a run function %s:kill/watch' % NS,
   '# 每秒校正一次出生点：重开一局后首次死亡会落在旧位置，这里强制拉回基地',
   'execute as @a[team=red] at @e[tag=mw.spawn,tag=mw.red,limit=1] run spawnpoint @s ~ ~ ~',
   'execute as @a[team=blue] at @e[tag=mw.spawn,tag=mw.blue,limit=1] run spawnpoint @s ~ ~ ~',
   # 基地告警：敌方接近/突入基地
   'function %s:base/alert' % NS,
   'function %s:game/hud' % NS,
   'bossbar set mw:front players @a',
   )

fn('game/hud',
   'scoreboard players set #sys mw_tmp 0',
   'execute as @e[tag=mw.point,scores={mw_own=1}] run scoreboard players add #sys mw_tmp 1',
   'execute store result score 红方据点 mw_status run scoreboard players get #sys mw_tmp',
   '# 侧边栏显示双方团队点数（每秒刷新）',
   'execute store result score 红方点数 mw_status run scoreboard players get #pt_r mw_state',
   'execute store result score 蓝方点数 mw_status run scoreboard players get #pt_b mw_state',
   'execute store result score 红方人数 mw_status run scoreboard players get #pn_r mw_state',
   'execute store result score 蓝方人数 mw_status run scoreboard players get #pn_b mw_state',
   'scoreboard players set #sys mw_tmp 0',
   'execute as @e[tag=mw.point,scores={mw_own=2}] run scoreboard players add #sys mw_tmp 1',
   'execute store result score 蓝方据点 mw_status run scoreboard players get #sys mw_tmp',
   '# bossbar：红方已占百分比',
   'scoreboard players set #sys mw_tmp 0',
   'execute if score #pn mw_state matches 1.. run scoreboard players operation #sys mw_tmp = 红方据点 mw_status',
   'execute if score #pn mw_state matches 1.. run scoreboard players operation #sys mw_tmp *= #c100 mw_tmp',
   'execute if score #pn mw_state matches 1.. run scoreboard players operation #sys mw_tmp /= #pn mw_state',
   'execute store result bossbar mw:front value run scoreboard players get #sys mw_tmp',
   '# 侧边栏显示水晶无敌剩余秒数（0 = 可以打了）',
   'execute store result score 水晶无敌 mw_status run scoreboard players get #crprot mw_state',
   '# ---- 悬赏榜：各自队里连杀最高的人值多少点 ----',
   'scoreboard players set #bsr mw_tmp 0',
   'scoreboard players set #bsb mw_tmp 0',
   'execute as @a[team=red] if score @s mw_streak > #bsr mw_tmp run scoreboard players operation #bsr mw_tmp = @s mw_streak',
   'execute as @a[team=blue] if score @s mw_streak > #bsb mw_tmp run scoreboard players operation #bsb mw_tmp = @s mw_streak',
   'scoreboard players operation #bsr mw_tmp *= #bounty mw_state',
   'scoreboard players operation #bsb mw_tmp *= #bounty mw_state',
   'execute store result score 红方悬赏 mw_status run scoreboard players get #bsr mw_tmp',
   'execute store result score 蓝方悬赏 mw_status run scoreboard players get #bsb mw_tmp',
   )

# =====================================================================
# 3. 基地水晶 + 出生点
# =====================================================================
def _crystal(team, color, label, objx, objy, objz, sel='@s'):
    # sel = 锚点选择器。玩家自己设点时是 @s；单人一键布景时传一个临时 marker，
    # 这样可以在不移动玩家的情况下，把另一座水晶摆到几百格之外。
    A = 'execute at %s run ' % sel
    return [
        'kill @e[tag=mw.crystal,tag=mw.%s]' % team,
        'kill @e[tag=mw.spawn,tag=mw.%s]' % team,
        '# 水晶标记放在锚点下方那一格',
        A + 'summon minecraft:marker ~ ~-1 ~ {Tags:["mw.crystal","mw.%s","mw.new"],PersistenceRequired:1b}' % team,
        'execute as @e[tag=mw.new,tag=mw.crystal] run scoreboard players set @s mw_loot 0',
        '# 出生点标记放在玩家所站的空气格',
        A + 'summon minecraft:marker ~ ~ ~ {Tags:["mw.spawn","mw.%s"],PersistenceRequired:1b}' % team,
        '# 基地区块常驻加载：据点坐标的锚点在这里，锚点丢了下游就全废',
        A + 'forceload add ~-16 ~-16 ~16 ~16',
        '# 水晶核心 = 锚点下方那一格，一整块钻石块（只保留核心，不带任何额外结构）',
        A + 'setblock ~ ~-1 ~ minecraft:diamond_block',
        '# 坐标取水晶 marker 自己的位置（它在 ~ ~-1 ~），不取玩家坐标，否则塔基会高 1 格',
        '# 【注意】这里必须用持久的 mw.crystal + mw.<team> 定位，不能用临时的 mw.new：',
        '#   以前 mw.new 在读坐标之前就被摘掉了，选择器匹配不到实体，坐标因此恒为 0。',
        'execute as @e[tag=mw.crystal,tag=mw.%s,limit=1] run execute store result score #x %s run data get entity @s Pos[0]' % (team, objx),
        'execute as @e[tag=mw.crystal,tag=mw.%s,limit=1] run execute store result score #y %s run data get entity @s Pos[1]' % (team, objy),
        'execute as @e[tag=mw.crystal,tag=mw.%s,limit=1] run execute store result score #z %s run data get entity @s Pos[2]' % (team, objz),
        'execute as @e[tag=mw.new,tag=mw.crystal] run tag @s remove mw.new',
        '# 立刻写进存档，重进世界不用重设',
        'function %s:state/save' % NS,
        'tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"%s基地水晶与出生点已就位。","color":"%s"}]' % (label, color),
    ]


fn('crystal/resync',
   '# 从现存的水晶 marker 重新读取坐标，覆盖记分板与存档',
   '# 用于修复 v3.0.0/3.0.1 已经写坏的 0,0,0；找不到 marker 就不做任何事',
   'execute as @e[tag=mw.crystal,tag=mw.red,limit=1] run execute store result score #x mw_rx run data get entity @s Pos[0]',
   'execute as @e[tag=mw.crystal,tag=mw.red,limit=1] run execute store result score #y mw_ry run data get entity @s Pos[1]',
   'execute as @e[tag=mw.crystal,tag=mw.red,limit=1] run execute store result score #z mw_rz run data get entity @s Pos[2]',
   'execute as @e[tag=mw.crystal,tag=mw.blue,limit=1] run execute store result score #x mw_bx run data get entity @s Pos[0]',
   'execute as @e[tag=mw.crystal,tag=mw.blue,limit=1] run execute store result score #y mw_by run data get entity @s Pos[1]',
   'execute as @e[tag=mw.crystal,tag=mw.blue,limit=1] run execute store result score #z mw_bz run data get entity @s Pos[2]',
   'function %s:state/save' % NS,
   )

fn('crystal/claim',
   '# 双方各设各的水晶：只看你自己属于哪一队，不能替对面设',
   '# 战局开始后（#game=1/2）不再允许改，避免打着打着挪水晶',
   'execute if entity @s[team=!red,team=!blue] run tellraw @s [{"text":"[战局] ","color":"gold"},{"text":"先选边（红或蓝），再设置水晶。","color":"red"}]',
   'execute if score #game mw_state matches 1.. run tellraw @s [{"text":"[战局] ","color":"gold"},{"text":"战局已开始，水晶位置已锁定，不能再改。","color":"red"}]',
   'execute if score #game mw_state matches 3 run tellraw @s [{"text":"[战局] ","color":"gold"},{"text":"本局已中止，要重新布景请先点【重开一局】。","color":"red"}]',
   'execute if score #game mw_state matches 0 if entity @s[team=red] run function %s:crystal/set_red' % NS,
   'execute if score #game mw_state matches 0 if entity @s[team=blue] run function %s:crystal/set_blue' % NS,
   )

fn('crystal/solo',
   '# 单人/调试用一键布景：脚下放红方水晶，+300 格外放蓝方水晶，然后自动布点',
   'execute if score #game mw_state matches 1.. run tellraw @s [{"text":"[战局] ","color":"gold"},{"text":"战局进行中不能重设水晶，请先中止。","color":"red"}]',
   'execute if score #game mw_state matches 3 run tellraw @s [{"text":"[战局] ","color":"gold"},{"text":"本局已中止，要重新布景请先点【重开一局】。","color":"red"}]',
   'execute if score #game mw_state matches 1.. run scoreboard players set #solostage mw_state 0',
   'execute if score #game mw_state matches 1.. run kill @e[tag=mw.base]',
   'execute if score #game mw_state matches 0 run kill @e[tag=mw.anchor1]',
   'execute if score #game mw_state matches 0 run kill @e[tag=mw.anchor2]',
   'execute if score #game mw_state matches 0 run kill @e[tag=mw.base]',
   'execute if score #game mw_state matches 0 run kill @e[tag=mw.crystal]',
   'execute if score #game mw_state matches 0 run kill @e[tag=mw.spawn]',
   '# 先把两处区块强制加载（脚下与 +300 格）；forceload 下一 tick 才真正生效',
   'execute if score #game mw_state matches 0 at @s run forceload add ~-16 ~-16 ~16 ~16',
   'execute if score #game mw_state matches 0 at @s run forceload add ~284 ~-16 ~316 ~16',
   '# 在脚下留一个基准锚点，后面 tick 靠它定位（tick 里没有 @s 可用）',
   'execute if score #game mw_state matches 0 at @s run summon minecraft:marker ~ ~ ~ {Tags:["mw.base"],PersistenceRequired:1b}',
   'execute if score #game mw_state matches 0 run scoreboard players set #solostage mw_state 1',
   'execute if score #game mw_state matches 0 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"正在加载另一座基地所在区块，稍等一两秒…","color":"yellow"}]',
   )

fn('crystal/solo_build',
   '# 等区块真正加载出来再召锚点；召不出来就下一 tick 再试（幂等）',
   '# 红方锚点：就放在玩家脚底（这个位置一定在地面上）',
   'execute unless entity @e[tag=mw.anchor1] at @e[tag=mw.base,limit=1] run summon minecraft:marker ~ ~ ~ {Tags:["mw.anchor1"],PersistenceRequired:1b}',
   '# 蓝方锚点：+300 格外的地形高度未知，先召村民贴地再取位置（spreadplayers 对 marker 不可靠）',
   '# 每秒只试一次，且每次先清掉上一次遗留的探测村民。',
   '# 原来每 tick 都召一只：目标区块还没加载时 @e 选不中它们，kill 全部落空，',
   '# 一秒能堆 20 只，等玩家走到蓝方基地把区块加载出来，就变成一堆不动的村民。',
   'execute unless entity @e[tag=mw.anchor2] if score #q20 mw_tick matches 0 run kill @e[type=minecraft:villager,tag=mw.solo_npc]',
   'execute unless entity @e[tag=mw.anchor2] if score #q20 mw_tick matches 0 at @e[tag=mw.base,limit=1] run summon minecraft:villager ~300 ~ ~ {Tags:["mw.solo_npc"],NoAI:1b,Silent:1b,Invulnerable:1b,PersistenceRequired:1b}',
   'execute unless entity @e[tag=mw.anchor2] if score #q20 mw_tick matches 0 at @e[tag=mw.base,limit=1] positioned ~300 ~ ~ run spreadplayers ~ ~ 1.0 8.0 false @e[tag=mw.solo_npc]',
   'execute unless entity @e[tag=mw.anchor2] if score #q20 mw_tick matches 0 at @e[tag=mw.solo_npc,limit=1] run summon minecraft:marker ~ ~ ~ {Tags:["mw.anchor2"],PersistenceRequired:1b}',
   'execute unless entity @e[tag=mw.anchor2] if score #q20 mw_tick matches 0 run kill @e[tag=mw.solo_npc]',
   'execute if entity @e[tag=mw.anchor1] if entity @e[tag=mw.anchor2] run function %s:crystal/solo_do' % NS,
   )

fn('crystal/solo_do',
   *_crystal('red', 'red', '红方', 'mw_rx', 'mw_ry', 'mw_rz', sel='@e[tag=mw.anchor1,limit=1]'),
   *_crystal('blue', 'blue', '蓝方', 'mw_bx', 'mw_by', 'mw_bz', sel='@e[tag=mw.anchor2,limit=1]'),
   '# 收尾：清掉临时锚点，结束单人布景阶段，然后直接布点',
   'kill @e[tag=mw.anchor1]',
   'kill @e[tag=mw.anchor2]',
   'kill @e[tag=mw.base]',
   'scoreboard players set #solostage mw_state 0',
   'function %s:setup' % NS,
   )

fn('crystal/set_red', *_crystal('red', 'red', '红方', 'mw_rx', 'mw_ry', 'mw_rz'))
fn('crystal/set_blue', *_crystal('blue', 'blue', '蓝方', 'mw_bx', 'mw_by', 'mw_bz'))

fn('crystal/check',
   '# @s = 水晶标记，与水晶方块同格',
   '# 无敌期内：缺了就补回去，且不判负；无敌期结束后才真正判定失败',
   'execute if score #crprot mw_state matches 1.. run execute at @s run kill @e[type=minecraft:item,nbt={Item:{id:"minecraft:diamond_block"}},distance=..12]',
   'execute if score #crprot mw_state matches 1.. unless block ~ ~ ~ minecraft:diamond_block run setblock ~ ~ ~ minecraft:diamond_block',
   'execute if score #crprot mw_state matches ..0 unless block ~ ~ ~ minecraft:diamond_block run function %s:crystal/lost' % NS,
   '# 无敌期内的护罩提示',
   '# 粒子只在 64 格内有人时才发（远处的水晶护罩没人看，白花客户端开销）',
   'execute if entity @a[distance=..64] if score #crprot mw_state matches 1.. run particle minecraft:dust 1.0 1.0 0.55 1.6 ~ ~0.6 ~ 1.7 2.6 1.7 0.02 8 normal',
   'execute if entity @a[distance=..64] if block ~ ~ ~ minecraft:diamond_block run particle minecraft:end_rod ~ ~0.6 ~ 0.18 0.5 0.18 0.01 2 normal',
   'execute if entity @a[distance=..64] if block ~ ~ ~ minecraft:diamond_block run particle minecraft:enchant ~ ~1.6 ~ 0.45 0.8 0.45 0.15 2 normal',
   )


fn('crystal/guard',
   '# @s = 水晶标记。无敌期内：先清掉被挖出来的钻石块掉落，再补回方块（防刷）',
   'execute at @s run kill @e[type=minecraft:item,nbt={Item:{id:"minecraft:diamond_block"}},distance=..12]',
   'execute unless block ~ ~ ~ minecraft:diamond_block run setblock ~ ~ ~ minecraft:diamond_block',
   )

fn('crystal/lost',
   'execute if entity @s[tag=mw.red] run function %s:win/blue' % NS,
   'execute if entity @s[tag=mw.blue] run function %s:win/red' % NS,
   )

# =====================================================================
# 4. 自动布点：两座水晶连线中点为圆心，摆成十字（中心 1 + 四向各 1）
# =====================================================================
# TOWER：据点纪念碑（参照“雪山之巅的光明信标塔”：三级台基 + 四柱敞亭 + 悬挑檐口 + 高塔身 + 叠层塔冠 + 尖顶）
TOWER = [
    '# --- base: 9x9 calcite platform with a glowing well in the middle ---',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-4 ~-1 ~-4 ~4 ~-1 ~4 minecraft:calcite',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-3 ~0 ~-3 ~3 ~0 ~3 minecraft:polished_diorite hollow',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~ ~-1 ~ minecraft:light_blue_stained_glass',
    '# 据点产出箱：摆在亭子正中的地面上，产出直接进箱，不再满地掉物品',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~ ~0 ~ minecraft:chest',
    '# --- pavilion: four tall slim pillars, open on all four sides ---',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-3 ~1 ~-3 ~-3 ~9 ~-3 minecraft:polished_diorite',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-3 ~1 ~3 ~-3 ~9 ~3 minecraft:polished_diorite',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~3 ~1 ~-3 ~3 ~9 ~-3 minecraft:polished_diorite',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~3 ~1 ~3 ~3 ~9 ~3 minecraft:polished_diorite',
    '# --- eave: frame + one ring of overhang, stairs tucked under the corners ---',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-3 ~10 ~-3 ~3 ~10 ~3 minecraft:polished_diorite hollow',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-4 ~11 ~-4 ~4 ~11 ~4 minecraft:polished_diorite hollow',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~-4 ~10 ~-4 minecraft:polished_diorite_stairs',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~-4 ~10 ~4 minecraft:polished_diorite_stairs',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~4 ~10 ~-4 minecraft:polished_diorite_stairs',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~4 ~10 ~4 minecraft:polished_diorite_stairs',
    '# --- shaft: 3x3 hollow, very tall and slim ---',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-1 ~12 ~-1 ~1 ~28 ~1 minecraft:polished_diorite hollow',
    '# --- waist rings ---',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-2 ~16 ~-2 ~2 ~16 ~2 minecraft:polished_diorite hollow',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-2 ~22 ~-2 ~2 ~22 ~2 minecraft:polished_diorite hollow',
    '# --- light blue stained glass windows on all four faces ---',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~1 ~14 ~0 minecraft:light_blue_stained_glass',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~-1 ~14 ~0 minecraft:light_blue_stained_glass',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~0 ~14 ~1 minecraft:light_blue_stained_glass',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~0 ~14 ~-1 minecraft:light_blue_stained_glass',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~1 ~19 ~0 minecraft:light_blue_stained_glass',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~-1 ~19 ~0 minecraft:light_blue_stained_glass',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~0 ~19 ~1 minecraft:light_blue_stained_glass',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~0 ~19 ~-1 minecraft:light_blue_stained_glass',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~1 ~25 ~0 minecraft:light_blue_stained_glass',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~-1 ~25 ~0 minecraft:light_blue_stained_glass',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~0 ~25 ~1 minecraft:light_blue_stained_glass',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~0 ~25 ~-1 minecraft:light_blue_stained_glass',
    '# --- hanging diorite wall spikes, uneven lengths ---',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~2 ~18 ~2 ~2 ~23 ~2 minecraft:diorite_wall',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-2 ~17 ~2 ~-2 ~22 ~2 minecraft:diorite_wall',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~2 ~19 ~-2 ~2 ~24 ~-2 minecraft:diorite_wall',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-2 ~18 ~-2 ~-2 ~23 ~-2 minecraft:diorite_wall',
    '# --- crown: irregular offset cubes flaring out below the summit ---',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-1 ~29 ~-1 ~1 ~29 ~1 minecraft:polished_diorite',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-2 ~30 ~-2 ~2 ~30 ~2 minecraft:calcite',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-1 ~31 ~-1 ~1 ~31 ~1 minecraft:polished_diorite',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~2 ~30 ~2 minecraft:calcite',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~-3 ~31 ~-1 minecraft:polished_diorite',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~0 ~32 ~3 minecraft:calcite',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~3 ~32 ~0 minecraft:polished_diorite',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~-2 ~32 ~2 minecraft:calcite',
    '# --- summit: 3x3 iron pedestal + beacon, beam goes straight up ---',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-1 ~33 ~-1 ~1 ~33 ~1 minecraft:iron_block',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~ ~34 ~ minecraft:beacon',
    '# 信标正上方那层染色玻璃决定光柱颜色：中立=白，占领后换成红/蓝',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~ ~35 ~ minecraft:white_stained_glass',
    '# --- slender diorite wall spikes rising beside the beam ---',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~2 ~34 ~2 ~2 ~38 ~2 minecraft:diorite_wall',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-2 ~34 ~2 ~-2 ~39 ~2 minecraft:diorite_wall',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~2 ~34 ~-2 ~2 ~37 ~-2 minecraft:diorite_wall',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run fill ~-2 ~34 ~-2 ~-2 ~38 ~-2 minecraft:diorite_wall',
    '# --- topmost thin spire tip ---',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~1 ~39 ~1 minecraft:diorite_wall',
    'execute as @e[tag=mw.new,tag=mw.point] at @s run setblock ~-1 ~40 ~-1 minecraft:diorite_wall',
]
CROSS = [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)]
# 产出档位只由几何位置决定，与建造顺序无关：
#   中心 = 3 档；红蓝连线上的两个 = 1 档（各靠近一方基地）；左右两翼 = 2 档。
# 这样沿红蓝轴对称镜像后，两队的据点在数量、位置、产出上完全一致。
TIER = {1: 2, 2: 1, 3: 1, 4: 0, 5: 0}

for i in range(1, POINTS + 1):
    u, v = CROSS[i - 1]
    _g = ['# 第 %d 号据点（十字布局 u=%d v=%d）' % (i, u, v),
          '# 臂向量：axis = (bx-rx)/4, perp = (-(bz-rz)/4, (bx-rx)/4)',
          'scoreboard players operation #ax mw_tmp = #x mw_bx',
          'scoreboard players operation #ax mw_tmp -= #x mw_rx',
          'scoreboard players operation #ax mw_tmp /= #c4 mw_state',
          'scoreboard players operation #az mw_tmp = #z mw_bz',
          'scoreboard players operation #az mw_tmp -= #z mw_rz',
          'scoreboard players operation #az mw_tmp /= #c4 mw_state',
          '# 臂长上限：两基地相距上千格时不把据点甩到看不见（对称截断，两队公平）',
          'execute if score #ax mw_tmp matches %d.. run scoreboard players set #ax mw_tmp %d' % (ARM_MAX, ARM_MAX),
          'execute if score #ax mw_tmp matches ..-%d run scoreboard players set #ax mw_tmp -%d' % (ARM_MAX, ARM_MAX),
          'execute if score #az mw_tmp matches %d.. run scoreboard players set #az mw_tmp %d' % (ARM_MAX, ARM_MAX),
          'execute if score #az mw_tmp matches ..-%d run scoreboard players set #az mw_tmp -%d' % (ARM_MAX, ARM_MAX),
          'scoreboard players operation #px mw_tmp = #az mw_tmp',
          'scoreboard players operation #px mw_tmp *= #cn1 mw_state',
          'scoreboard players operation #pz mw_tmp = #ax mw_tmp',
          '# 起点取两座水晶的中点',
          'scoreboard players operation #tx mw_tmp = #x mw_bx',
          'scoreboard players operation #tx mw_tmp -= #x mw_rx',
          'scoreboard players operation #tx mw_tmp /= #c2 mw_state',
          'scoreboard players operation #tx mw_tmp += #x mw_rx',
          'scoreboard players operation #tz mw_tmp = #z mw_bz',
          'scoreboard players operation #tz mw_tmp -= #z mw_rz',
          'scoreboard players operation #tz mw_tmp /= #c2 mw_state',
          'scoreboard players operation #tz mw_tmp += #z mw_rz',
          'scoreboard players operation #ty mw_tmp = #y mw_by',
          'scoreboard players operation #ty mw_tmp -= #y mw_ry',
          'scoreboard players operation #ty mw_tmp /= #c2 mw_state',
          'scoreboard players operation #ty mw_tmp += #y mw_ry']
    if u:
        op = '+=' if u > 0 else '-='
        _g.append('scoreboard players operation #tx mw_tmp %s #ax mw_tmp' % op)
        _g.append('scoreboard players operation #tz mw_tmp %s #az mw_tmp' % op)
    if v:
        op = '+=' if v > 0 else '-='
        _g.append('scoreboard players operation #tx mw_tmp %s #px mw_tmp' % op)
        _g.append('scoreboard players operation #tz mw_tmp %s #pz mw_tmp' % op)
    _g += [
        '# 把算好的坐标存进记分板，区块卸载后可以据此重建计算用 marker',
        'scoreboard players operation #p%d mw_px = #tx mw_tmp' % i,
        'scoreboard players operation #p%d mw_py = #ty mw_tmp' % i,
        'scoreboard players operation #p%d mw_pz = #tz mw_tmp' % i,
        '# 计算用 marker 只召在红方水晶处（那里一定已加载）。',
        '# 绝不能直接把它 Pos 到目标：目标区块没加载时 @e 选不中它，后续 forceload 永远执行不到。',
        '# 真正的位移交给 point/step_i 一步步走过去。',
        'execute as @e[tag=mw.crystal,tag=mw.red,limit=1] at @s run summon minecraft:marker ~ ~ ~ {Tags:["mw.calc","mw.c%d"],PersistenceRequired:1b}' % i,
    ]
    fn('point/gen_%d' % i, *_g)

    # ---- 单点建造：所有铺塔指令都在这里，只有区块确认加载后才调用 ----
    _b = [
        '# 召一只无 AI 的探测村民，两次 spreadplayers 保证它落到地面上而不是半空',
        'kill @e[type=minecraft:villager,tag=mw.land%d]' % i,
        'execute at @e[tag=mw.c%d,limit=1] run summon minecraft:villager ~ ~ ~ {Tags:["mw.land","mw.land%d"],NoAI:1b,Silent:1b,Invulnerable:1b,PersistenceRequired:1b}' % (i, i),
        'execute at @e[tag=mw.land%d,limit=1] run spreadplayers ~ ~ 2.0 %d.0 false @e[tag=mw.land%d]' % (i, JITTER, i),
        'execute at @e[tag=mw.land%d,limit=1] run spreadplayers ~ ~ 0.0 1.0 false @e[tag=mw.land%d]' % (i, i),
        'execute at @e[tag=mw.land%d,limit=1] run summon minecraft:marker ~ ~ ~ {Tags:["mw.point","mw.new"],PersistenceRequired:1b}' % i,
        'kill @e[tag=mw.land%d]' % i,
    ] + TOWER + [
        '# 编号固定为 i，与十字方位一一对应（不依赖建造顺序）',
        'scoreboard players set #pid mw_state %d' % i,
        'function %s:point/finalize' % NS,
        '# 产出档位按几何位置覆盖（finalize 默认写的是 mw_id，会造成左右不对称）',
        'execute as @e[tag=mw.point,scores={mw_id=%d}] run scoreboard players set @s mw_loot %d' % (i, TIER[i]),
        'kill @e[tag=mw.c%d]' % i,
    ]
    fn('point/build_%d' % i, *_b)

    # ---- 重建计算用 marker：计算点所在区块卸载后 marker 会找不到，必须能重建 ----
    _r = [
        '# 先清掉可能存在的旧 marker，避免重复堆积',
        'kill @e[tag=mw.c%d]' % i,
        '# 在红方水晶处（区块已被 forceload 常驻）召一个新的，再把存好的坐标写回去',
        'execute as @e[tag=mw.crystal,tag=mw.red,limit=1] at @s run summon minecraft:marker ~ ~ ~ {Tags:["mw.calc","mw.c%d"],PersistenceRequired:1b}' % i,
        '# 重建后同样从水晶处出发，由 step_i 走过去（不能直接跳到未加载的区块，否则又变回死锁）',
        '# 顺手清掉步进中间量，避免用到上一轮残值',
        'scoreboard players set #dx mw_tmp 0',
        'scoreboard players set #dy mw_tmp 0',
        'scoreboard players set #dz mw_tmp 0',
    ]
    fn('point/resummon_%d' % i, *_r)

    # ---- 单点尝试：探测区块是否真的加载了，加载了才建 ----
    _t = [
        '# 计算用 marker 丢了就立刻重建（否则整条链会静默死锁）',
        'execute unless entity @e[tag=mw.c%d,limit=1] run function %s:point/resummon_%d' % (i, NS, i),
        '# 保住脚下 ±16 格（幂等，每 tick 调没副作用）',
        'execute at @e[tag=mw.c%d,limit=1] run forceload add ~-16 ~-16 ~16 ~16' % i,
        '# 朝目标走一步；走到目标时它自己会调 point/build_i',
        'function %s:point/step_%d' % (NS, i),
    ]
    # ---- 单点步进：朝目标移动 ≤16 格，三轴差值全归零才建塔 ----
    fn('point/step_%d' % i,
       '# marker 不存在就先不管（等 resummon 重建好）',
       'execute if entity @e[tag=mw.c%d,limit=1] run function %s:point/stepgo_%d' % (i, NS, i),
       )

    _sg = [
        '# 读 marker 当前坐标（塔基不需要小数精度，取整即可）',
        'execute store result score #cx mw_tmp run data get entity @e[tag=mw.c%d,limit=1] Pos[0]' % i,
        'execute store result score #cy mw_tmp run data get entity @e[tag=mw.c%d,limit=1] Pos[1]' % i,
        'execute store result score #cz mw_tmp run data get entity @e[tag=mw.c%d,limit=1] Pos[2]' % i,
        '# 各轴差值 = 目标 - 当前',
        'scoreboard players operation #dx mw_tmp = #p%d mw_px' % i,
        'scoreboard players operation #dx mw_tmp -= #cx mw_tmp',
        'scoreboard players operation #dy mw_tmp = #p%d mw_py' % i,
        'scoreboard players operation #dy mw_tmp -= #cy mw_tmp',
        'scoreboard players operation #dz mw_tmp = #p%d mw_pz' % i,
        'scoreboard players operation #dz mw_tmp -= #cz mw_tmp',
        '# 夹到 ±16：步长必须 ≤ forceload 半径（16），否则下一步会跨进未加载区块、marker 再次丢失',
        'execute if score #dx mw_tmp matches 16.. run scoreboard players set #dx mw_tmp 16',
        'execute if score #dx mw_tmp matches ..-16 run scoreboard players set #dx mw_tmp -16',
        'execute if score #dy mw_tmp matches 16.. run scoreboard players set #dy mw_tmp 16',
        'execute if score #dy mw_tmp matches ..-16 run scoreboard players set #dy mw_tmp -16',
        'execute if score #dz mw_tmp matches 16.. run scoreboard players set #dz mw_tmp 16',
        'execute if score #dz mw_tmp matches ..-16 run scoreboard players set #dz mw_tmp -16',
        '# 新坐标 = 当前 + 步长（差值已归零时即原地不动）',
        'scoreboard players operation #cx mw_tmp += #dx mw_tmp',
        'scoreboard players operation #cy mw_tmp += #dy mw_tmp',
        'scoreboard players operation #cz mw_tmp += #dz mw_tmp',
        '# 用 storage 中转，一条 data modify 原子写入 Pos（分三次写会把实体甩丢）',
        'data modify storage %s:pos pos set value [0.0d,0.0d,0.0d]' % NS,
        'execute store result storage %s:pos pos[0] double 1 run scoreboard players get #cx mw_tmp' % NS,
        'execute store result storage %s:pos pos[1] double 1 run scoreboard players get #cy mw_tmp' % NS,
        'execute store result storage %s:pos pos[2] double 1 run scoreboard players get #cz mw_tmp' % NS,
        'data modify entity @e[tag=mw.c%d,limit=1] Pos set from storage %s:pos pos' % (i, NS),
        '# 移动后立刻保活新位置周围（幂等）',
        'execute at @e[tag=mw.c%d,limit=1] run forceload add ~-16 ~-16 ~16 ~16' % i,
        '# 三轴差值都归零 = 已到达目标，就地建塔',
        'execute if score #dx mw_tmp matches 0 if score #dy mw_tmp matches 0 if score #dz mw_tmp matches 0 run function %s:point/build_%d' % (NS, i),
    ]
    fn('point/stepgo_%d' % i, *_sg)

    fn('point/try_%d' % i, *_t)

# 给新生成的据点打编号/初始值
new_point_lines = [
    'execute as @e[tag=mw.new,tag=mw.point] run scoreboard players operation @s mw_id = #pid mw_state',
    'execute as @e[tag=mw.new,tag=mw.point] run scoreboard players set @s mw_own 0',
    'execute as @e[tag=mw.new,tag=mw.point] run scoreboard players set @s mw_prog 0',
    'execute as @e[tag=mw.new,tag=mw.point] run scoreboard players set @s mw_lock 0',
    'execute as @e[tag=mw.new,tag=mw.point] run scoreboard players operation @s mw_loot = @s mw_id',
    'execute as @e[tag=mw.new,tag=mw.point] run tag @s remove mw.new',
    '# 据点总数变化时同步 #pn（bossbar 分母），并写进存档',
    'scoreboard players operation #pn mw_state = #pid mw_state',
    'function %s:state/save' % NS,
]
fn('point/finalize', *new_point_lines)

# 一键自动布点（入口）
_setup = [
    '# 自动在两个水晶之间布置 %d 个据点' % POINTS,
    '# 战局进行中不许重布点（会把塔盖到正在打的战场上）',
    'execute if score #game mw_state matches 1..2 run tellraw @s [{"text":"[战局] ","color":"gold"},{"text":"战局进行中不能重新布点，请先中止战局。","color":"red"}]',
    'execute if score #game mw_state matches 1..2 run scoreboard players set #bi mw_state 0',
   'execute if score #game mw_state matches 3 run tellraw @s [{"text":"[战局] ","color":"gold"},{"text":"本局已中止，不能重新布点。点【重开一局】后再布景。","color":"red"}]',
    '# 旧版 bug 会把坐标写成 0,0,0，先尝试从 marker 自愈一次',
    'execute if score #x mw_rx matches 0 if score #z mw_rz matches 0 if entity @e[tag=mw.crystal,tag=mw.red] run function %s:crystal/resync' % NS,
    'execute if score #x mw_bx matches 0 if score #z mw_bz matches 0 if entity @e[tag=mw.crystal,tag=mw.blue] run function %s:crystal/resync' % NS,
    'execute if score #x mw_rx matches -999999 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"红方水晶还没设：红方的人站到自家基地，点【设置我方水晶】。","color":"red"}]',
    'execute if score #x mw_bx matches -999999 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"蓝方水晶还没设：蓝方的人站到自家基地，点【设置我方水晶】。","color":"red"}]',
    'execute if score #x mw_rx matches 0 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"红方水晶坐标异常（0,0,0）：已尝试自动修复，若仍异常请重新设置红方水晶。","color":"yellow"}]',
    'execute if score #x mw_bx matches 0 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"蓝方水晶坐标异常（0,0,0）：已尝试自动修复，若仍异常请重新设置蓝方水晶。","color":"yellow"}]',
    '# 两个坐标都有效（既不是 -999999 也不是 0,0,0）才布点',
    'execute if score #game mw_state matches 0 unless score #x mw_rx matches -999999 unless score #x mw_bx matches -999999 unless score #x mw_rx matches 0 unless score #x mw_bx matches 0 run function %s:setup/go' % NS,
]
fn('setup', *_setup)

_go = [
    '# 清掉旧据点：先解除强制加载，再抹掉塔体，最后删实体',
    'execute as @e[tag=mw.point] at @s run forceload remove ~-16 ~-16 ~16 ~16',
    'execute as @e[tag=mw.point] at @s run fill ~-6 ~-4 ~-6 ~6 ~44 ~6 minecraft:air',
    'kill @e[tag=mw.point]',
    'kill @e[tag=mw.calc]',
    'kill @e[tag=mw.land]',
    'kill @e[tag=mw.probe]',
    '# 清掉旧的坐标存档，避免重布点时用到上一批的水晶坐标',
    '# 三个轴都要清，只清 mw_px 会让旧 py/pz 残留',
    'scoreboard players reset #p1 mw_px', 'scoreboard players reset #p1 mw_py', 'scoreboard players reset #p1 mw_pz',
    'scoreboard players reset #p2 mw_px', 'scoreboard players reset #p2 mw_py', 'scoreboard players reset #p2 mw_pz',
    'scoreboard players reset #p3 mw_px', 'scoreboard players reset #p3 mw_py', 'scoreboard players reset #p3 mw_pz',
    'scoreboard players reset #p4 mw_px', 'scoreboard players reset #p4 mw_py', 'scoreboard players reset #p4 mw_pz',
    'scoreboard players reset #p5 mw_px', 'scoreboard players reset #p5 mw_py', 'scoreboard players reset #p5 mw_pz',
    'scoreboard players set #pid mw_state 0',
    'scoreboard players set #bi mw_state 0',
    'scoreboard players set #retry mw_state 0',
    '# 蓝方水晶必须已设置，否则直接告知并中止',
    'execute if score #x mw_bx matches -999999 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"请先用 crystal/set_blue 设置蓝方水晶。","color":"red"}]',
    '# 距离警告：按 X/Z 两轴分别判断（原来只看 X 轴，沿着 Z 轴布基地时不报警）',
    'execute unless score #x mw_bx matches -999999 run scoreboard players operation #dx mw_tmp = #x mw_bx',
    'execute unless score #x mw_bx matches -999999 run scoreboard players operation #dx mw_tmp -= #x mw_rx',
    'execute unless score #x mw_bx matches -999999 run scoreboard players operation #dz mw_tmp = #z mw_bz',
    'execute unless score #x mw_bx matches -999999 run scoreboard players operation #dz mw_tmp -= #z mw_rz',
    'execute unless score #x mw_bx matches -999999 if score #dx mw_tmp matches -100..100 if score #dz mw_tmp matches -100..100 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"警告：两座水晶太近了（X/Z 都不到 100 格），据点会挤在一起，建议拉开 300 格以上。","color":"yellow"}]',
]
for i in range(1, POINTS + 1):
    _go.append('execute unless score #x mw_bx matches -999999 run function %s:point/gen_%d' % (NS, i))
_go += [
    '# 布点进入建造阶段：把 #bi 置 1，由 tick 每 tick 推进一次',
    'execute unless score #x mw_bx matches -999999 run scoreboard players set #bi mw_state 1',
    'execute unless score #x mw_bx matches -999999 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"开始布置 %d 个据点，正在加载目标区块…","color":"yellow"}]' % POINTS,
]
fn('setup/go', *_go)

# 建造阶段：由 tick 每 tick 调一次。
# 已建好的点按 mw_id 识别并跳过；当前点先探测区块，加载了就一次性建完，没加载就下一 tick 再试。
_build = ['# 已经建好的点直接跳过（按 mw_id 判定，重复点按钮也不会盖出第二座塔）']
for i in range(1, POINTS + 1):
    _build.append('execute if score #bi mw_state matches %d if entity @e[tag=mw.point,scores={mw_id=%d}] run scoreboard players set #bi mw_state %d'
                  % (i, i, i + 1))
_build.append('execute if score #bi mw_state matches 1..%d run scoreboard players add #retry mw_state 1' % POINTS)
for i in range(1, POINTS + 1):
    _build.append('execute if score #bi mw_state matches %d run function %s:point/try_%d' % (i, NS, i))
# 注意：try_N 能在同一 tick 内把塔建完，但这里不再补一组推进判定 ——
# 下一 tick 开头那组「已建好就跳过」会自然把它推进，只多花 1 tick。
# 曾经这里有一组逐字相同的 5 条判定，纯冗余；而且如果反过来删掉开头那组，
# 重复点【生成据点】会把已建好的塔重盖一次（try_N 里 unless entity 判不到已销毁的 marker）。
_build += [
    '# 每 5 秒报一次「还在等区块」，避免看起来像死机',
    'execute if score #bi mw_state matches 1..%d if score #retry mw_state matches 100.. run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"目标区块尚未加载，仍在重试…（若一直停在这里，多半是有模组限制了区块加载）","color":"yellow"}]' % POINTS,
    'execute if score #bi mw_state matches 1..%d if score #retry mw_state matches 100.. run scoreboard players set #retry mw_state 0' % POINTS,
    'execute if score #bi mw_state matches %d run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"已自动布置 %d 个据点。","color":"green"}]' % (POINTS + 1, POINTS),
    'execute if score #bi mw_state matches %d run scoreboard players set #bi mw_state 0' % (POINTS + 1),
    'execute if score #bi mw_state matches %d run scoreboard players set #retry mw_state 0' % (POINTS + 1),
]
fn('setup/build', *_build)

# 诊断：把关键计分板打印到聊天栏，方便定位"没反应"卡在哪一步
fn('debug',
   'tellraw @s [{"text":"[战局·诊断]","color":"gold","bold":true}]',
   'tellraw @s [{"text":"红水晶坐标：","color":"yellow"},{"score":{"name":"#x","objective":"mw_rx"},"color":"red"},{"text":" , ","color":"gray"},{"score":{"name":"#y","objective":"mw_ry"},"color":"red"},{"text":" , ","color":"gray"},{"score":{"name":"#z","objective":"mw_rz"},"color":"red"}]',
   'tellraw @s [{"text":"蓝水晶坐标：","color":"yellow"},{"score":{"name":"#x","objective":"mw_bx"},"color":"blue"},{"text":" , ","color":"gray"},{"score":{"name":"#y","objective":"mw_by"},"color":"blue"},{"text":" , ","color":"gray"},{"score":{"name":"#z","objective":"mw_bz"},"color":"blue"},{"text":"（-999999 表示还没设）","color":"dark_gray"}]',
   'tellraw @s [{"text":"建造进度 #bi：","color":"yellow"},{"score":{"name":"#bi","objective":"mw_state"},"color":"aqua"},{"text":"　重试计数 #retry：","color":"yellow"},{"score":{"name":"#retry","objective":"mw_state"},"color":"aqua"},{"text":"　水晶无敌：","color":"yellow"},{"score":{"name":"#crprot","objective":"mw_state"},"color":"gold"}]',
   'tellraw @s [{"text":"已存在的据点编号：","color":"yellow"},{"selector":"@e[tag=mw.point]","color":"green"}]',
   'tellraw @s [{"text":"计算用 marker 数：","color":"yellow"},{"selector":"@e[tag=mw.calc]","color":"green"}]',
   '# 五个点位目标（X,Z）：能一眼区分「坐标算错」和「走不过去」',
   'tellraw @s [{"text":"点位目标：","color":"yellow"},{"text":"1=","color":"gray"},{"score":{"name":"#p1","objective":"mw_px"}},{"text":",","color":"gray"},{"score":{"name":"#p1","objective":"mw_pz"}},{"text":"   2=","color":"gray"},{"score":{"name":"#p2","objective":"mw_px"}},{"text":",","color":"gray"},{"score":{"name":"#p2","objective":"mw_pz"}},{"text":"   3=","color":"gray"},{"score":{"name":"#p3","objective":"mw_px"}},{"text":",","color":"gray"},{"score":{"name":"#p3","objective":"mw_pz"}}]',
   'tellraw @s [{"text":"　　　　　4=","color":"yellow"},{"score":{"name":"#p4","objective":"mw_px"}},{"text":",","color":"gray"},{"score":{"name":"#p4","objective":"mw_pz"}},{"text":"   5=","color":"gray"},{"score":{"name":"#p5","objective":"mw_px"}},{"text":",","color":"gray"},{"score":{"name":"#p5","objective":"mw_pz"}}]',
   'tellraw @s [{"text":"若点位目标与红水晶坐标相同，说明臂长为 0（两水晶太近或坐标异常）。","color":"dark_gray"}]',
   'tellraw @s [{"text":"若目标正常但 #retry 一直涨、塔迟迟不出现，把这张诊断发我。","color":"dark_gray"}]',
   )

# 手动补点（保留）
fn('point/add',
   '# 站在任意位置执行：手动新增一个据点',
   'scoreboard players add #pid mw_state 1',
   'execute at @s run summon minecraft:marker ~ ~ ~ {Tags:["mw.point","mw.new"],PersistenceRequired:1b}',
   '# 手动点也要 forceload，否则区块卸载后不再产资源',
   'execute as @e[tag=mw.new,tag=mw.point] at @s run forceload add ~-16 ~-16 ~16 ~16',
   *TOWER,
   'function %s:point/finalize' % NS,
   '# 手动补点原来会拿到 mw_loot=6 → 命中 5.. → 变成比中心还富的 T5，这里压回 3 档',
   'execute as @e[tag=mw.point,scores={mw_id=%d..}] run scoreboard players set @s mw_loot 3' % (POINTS + 1),
   'tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"已手动新增一处据点（产出按 3 档）。","color":"gray"}]',
   )

fn('clear_points',
   '# 同时抹掉塔体与 forceload，避免留下"空据点地基"和永久加载区块',
   'execute as @e[tag=mw.point] at @s run forceload remove ~-16 ~-16 ~16 ~16',
   'execute as @e[tag=mw.point] at @s run fill ~-6 ~-4 ~-6 ~6 ~44 ~6 minecraft:air',
   'kill @e[tag=mw.point]',
   'scoreboard players set #pid mw_state 0',
   'scoreboard players set #pn mw_state 0',
   'function %s:state/save' % NS,
   'tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"所有据点已删除。","color":"gray"}]',
   )

# =====================================================================
# 5. 据点逻辑
# =====================================================================
fn('point/tick',
   '# @s = 据点实体（不可见的 marker）。本函数每秒被 game/second 调用一次，所以 mw_lock 的减法就是"秒"',
   '# 保护期倒计时（占领后 PROTECT 秒内不可被夺）',
   'execute if score @s mw_lock matches 1.. run scoreboard players remove @s mw_lock 1',
   '# 已占领：产出资源（保护期内也产出）',
   'execute if score @s mw_own matches 1.. run function %s:point/yield' % NS,
   '# 保护期内：什么都不能改归属',
   'execute if score #qr mw_tick matches 0 if score @s mw_lock matches 1.. if entity @a[distance=..%d] run function %s:point/ring' % (RING_RANGE, NS),
   '# 保护期外：进入争夺判定',
   'execute if score @s mw_lock matches ..0 run function %s:point/active' % NS,
   )

fn('point/active',
   'scoreboard players set #r mw_tmp 0',
   'scoreboard players set #b mw_tmp 0',
   'execute as @a[team=red,distance=..14] run scoreboard players add #r mw_tmp 1',
   'execute as @a[team=blue,distance=..14] run scoreboard players add #b mw_tmp 1',
   'scoreboard players set #gate_r mw_tmp 1',
   'scoreboard players set #gate_b mw_tmp 1',
   '# 战线闸门：按“离自己家有多远”判，不再用“必须有前一号”——老版按编号会让红方要去抢蓝方门口。',
   '# 编号方位：1=中心 2=蓝方门口 3=红方门口 4/5=两翼',
   'execute if score #chain mw_state matches 1 run scoreboard players set #gate_r mw_tmp 0',
   'execute if score #chain mw_state matches 1 run scoreboard players set #gate_b mw_tmp 0',
   'execute if score #chain mw_state matches 1 if score @s mw_id matches 3 run scoreboard players set #gate_r mw_tmp 1',
   'execute if score #chain mw_state matches 1 if score @s mw_id matches 1 if entity @e[tag=mw.point,scores={mw_id=3,mw_own=1}] run scoreboard players set #gate_r mw_tmp 1',
   'execute if score #chain mw_state matches 1 if score @s mw_id matches 2 if entity @e[tag=mw.point,scores={mw_id=1,mw_own=1}] run scoreboard players set #gate_r mw_tmp 1',
   'execute if score #chain mw_state matches 1 if score @s mw_id matches 4..5 if entity @e[tag=mw.point,scores={mw_id=1,mw_own=1}] run scoreboard players set #gate_r mw_tmp 1',
   'execute if score #chain mw_state matches 1 if score @s mw_id matches 2 run scoreboard players set #gate_b mw_tmp 1',
   'execute if score #chain mw_state matches 1 if score @s mw_id matches 1 if entity @e[tag=mw.point,scores={mw_id=2,mw_own=2}] run scoreboard players set #gate_b mw_tmp 1',
   'execute if score #chain mw_state matches 1 if score @s mw_id matches 3 if entity @e[tag=mw.point,scores={mw_id=1,mw_own=2}] run scoreboard players set #gate_b mw_tmp 1',
   'execute if score #chain mw_state matches 1 if score @s mw_id matches 4..5 if entity @e[tag=mw.point,scores={mw_id=1,mw_own=2}] run scoreboard players set #gate_b mw_tmp 1',
   '# 中立点：单方独占 → 朝该方推进',
   'execute if score @s mw_own matches 0 if score #r mw_tmp matches 1.. if score #b mw_tmp matches 0 if score #gate_r mw_tmp matches 1 run scoreboard players add @s mw_prog 1',
   'execute if score @s mw_own matches 0 if score #b mw_tmp matches 1.. if score #r mw_tmp matches 0 if score #gate_b mw_tmp matches 1 run scoreboard players remove @s mw_prog 1',
   '# 敌方据点：只有对方独占才能反推',
   'execute if score @s mw_own matches 2 if score #r mw_tmp matches 1.. if score #b mw_tmp matches 0 if score #gate_r mw_tmp matches 1 run scoreboard players add @s mw_prog 1',
   'execute if score @s mw_own matches 1 if score #b mw_tmp matches 1.. if score #r mw_tmp matches 0 if score #gate_b mw_tmp matches 1 run scoreboard players remove @s mw_prog 1',
   '# 归属方独占 → 进度归零，维持现状',
   'execute if score @s mw_own matches 1 if score #r mw_tmp matches 1.. if score #b mw_tmp matches 0 run scoreboard players set @s mw_prog 0',
   'execute if score @s mw_own matches 2 if score #b mw_tmp matches 1.. if score #r mw_tmp matches 0 run scoreboard players set @s mw_prog 0',
   '# 无人 → 回落',
   'execute if score #r mw_tmp matches 0 if score #b mw_tmp matches 0 run function %s:point/decay' % NS,
   '# 阈值判定',
   '# 阈值改成读 #capture / #ncap，不再把 45 硬编码在这里（老版本改配置是无效的）',
   'execute if score @s mw_prog >= #capture mw_state run function %s:point/capture_red' % NS,
   'execute if score @s mw_prog <= #ncap mw_state run function %s:point/capture_blue' % NS,
   'execute if score #qr mw_tick matches 0 if entity @a[distance=..16] run function %s:point/bar' % NS,
   'execute if score #qr mw_tick matches 0 if entity @a[distance=..%d] run function %s:point/ring' % (RING_RANGE, NS),
   )

fn('point/decay',
   'execute if score @s mw_prog matches 1.. run scoreboard players remove @s mw_prog 1',
   'execute if score @s mw_prog matches ..-1 run scoreboard players add @s mw_prog 1',
   )

# 占领（已经是本方则不重复播报）
fn('point/capture_red',
   'execute if score @s mw_own matches 1 run scoreboard players set @s mw_prog 0',
   'execute unless score @s mw_own matches 1 run function %s:point/cap_red_do' % NS,
   )

fn('point/cap_red_do',
   'scoreboard players set @s mw_own 1',
   'scoreboard players set @s mw_prog 0',
   'scoreboard players operation @s mw_lock = #protect mw_state',
   '# 名字同步归属，便于战术地图/远处辨认',
   'data merge entity @s {CustomName:\'{"text":"据点（红方）","color":"red"}\'}',
   '# 地面平台与灯柱换成红方色',
   'execute at @s run fill ~-4 ~-1 ~-4 ~4 ~-1 ~4 minecraft:red_concrete',
   'execute at @s run fill ~-4 ~11 ~-4 ~4 ~11 ~4 minecraft:red_concrete hollow',
   '# 信标光柱变红（染色玻璃在信标正上方一格）',
   'execute at @s run setblock ~ ~35 ~ minecraft:red_stained_glass',
   'execute at @s run playsound minecraft:block.beacon.activate master @a ~ ~ ~ 0.7 1',
   'execute at @s run particle minecraft:totem_of_undying ~ ~1 ~ 0.6 0.6 0.6 0.15 40 normal',
   'tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"红方占领了一处据点，","color":"red"},{"text":"%d 秒内不可被夺走。","color":"gray"}]' % PROTECT,
   )

fn('point/capture_blue',
   'execute if score @s mw_own matches 2 run scoreboard players set @s mw_prog 0',
   'execute unless score @s mw_own matches 2 run function %s:point/cap_blue_do' % NS,
   )

fn('point/cap_blue_do',
   'scoreboard players set @s mw_own 2',
   'scoreboard players set @s mw_prog 0',
   'scoreboard players operation @s mw_lock = #protect mw_state',
   'data merge entity @s {CustomName:\'{"text":"据点（蓝方）","color":"blue"}\'}',
   '# 地面平台与灯柱换成蓝方色',
   'execute at @s run fill ~-4 ~-1 ~-4 ~4 ~-1 ~4 minecraft:blue_concrete',
   'execute at @s run fill ~-4 ~11 ~-4 ~4 ~11 ~4 minecraft:blue_concrete hollow',
   'execute at @s run setblock ~ ~35 ~ minecraft:blue_stained_glass',
   'execute at @s run playsound minecraft:block.beacon.activate master @a ~ ~ ~ 0.7 1',
   'execute at @s run particle minecraft:totem_of_undying ~ ~1 ~ 0.6 0.6 0.6 0.15 40 normal',
   'tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"蓝方占领了一处据点，","color":"blue"},{"text":"%d 秒内不可被夺走。","color":"gray"}]' % PROTECT,
   )

# 可视圈：半径 14 八个方向
_ring = []
for cond, col in (('mw_own matches 1', '1.0 0.15 0.15 1.0'),
                  ('mw_own matches 2', '0.2 0.5 1.0 1.0'),
                  ('mw_own matches 0', '1.0 1.0 1.0 1.0')):
    for dx, dz in ((14, 0), (0, 14), (-14, 0), (0, -14)):
        _ring.append("execute if score @s %s run particle minecraft:dust %s ~%d ~1 ~%d 0 0 0 0 1 normal" % (cond, col, dx, dz))
# 保护期提示：锁定期多一圈金色粒子
for dx, dz in ((7, 7), (-7, 7), (7, -7), (-7, -7)):
    _ring.append("execute if score @s mw_lock matches 1.. run particle minecraft:dust 1.0 0.85 0.2 1.0 ~%d ~1 ~%d 0 0 0 0 1 normal" % (dx, dz))
# 光柱：让据点从远处可见（30 个粒子沿 y 轴散布 12 格）
_ring += [
    '# 光柱（远处可见）：按归属上色',
    'execute if score @s mw_own matches 1 run particle minecraft:dust 1.0 0.15 0.15 1.3 ~ ~1 ~ 0 38 0 0.02 10 normal',
    'execute if score @s mw_own matches 2 run particle minecraft:dust 0.2 0.5 1.0 1.3 ~ ~1 ~ 0 38 0 0.02 10 normal',
    'execute if score @s mw_own matches 0 run particle minecraft:dust 1.0 1.0 1.0 0.8 ~ ~1 ~ 0 38 0 0.02 10 normal',
    '# 锁定中：金色光柱覆盖',
    'execute if score @s mw_lock matches 1.. run particle minecraft:dust 1.0 0.85 0.2 1.6 ~ ~1 ~ 0 40 0 0.02 8 normal',
    '# 保护期剩余读秒（上方悬浮提示，用末影粒子强度变化示意）',
    'execute if score @s mw_lock matches 1.. run particle minecraft:end_rod ~ ~40 ~ 0.4 0.4 0.4 0.02 2 normal',
]
fn('point/ring', *_ring)

# 争夺进度条：只有站在据点 16 格内、且该点正在被争夺时才会看到。
# 进度 mw_prog：正数=红方在推，负数=蓝方在推，绝对值 0..CAPTURE。
_capbar = ['# 争夺进度条：actionbar 显示给 16 格内的玩家',
           '# 先算 |mw_prog|：正数是红方推进，负数是蓝方推进，读数统一显示绝对值',
           'scoreboard players operation #pabs mw_tmp = @s mw_prog',
           'execute if score @s mw_prog matches ..-1 run scoreboard players set #pabs mw_tmp 0',
           'execute if score @s mw_prog matches ..-1 run scoreboard players operation #pabs mw_tmp -= @s mw_prog']


def _seg_ranges():
    groups = {}
    for p in range(1, CAPTURE + 1):
        d = max(1, p * 10 // CAPTURE)
        groups.setdefault(d, []).append(p)
    return [(d, min(v), max(v)) for d, v in sorted(groups.items())]


for _d, _lo, _hi in _seg_ranges():
    _full = '\u2588' * _d
    _rest = '\u2591' * (10 - _d)
    for _sign, _color, _label in ((1, 'red', '\u7ea2\u65b9\u5360\u9886\u4e2d'),
                                  (-1, 'blue', '\u84dd\u65b9\u5360\u9886\u4e2d')):
        if _sign == 1:
            _cond = 'mw_prog matches %d' % _lo if _lo == _hi else 'mw_prog matches %d..%d' % (_lo, _hi)
        else:
            _cond = 'mw_prog matches -%d' % _lo if _lo == _hi else 'mw_prog matches -%d..-%d' % (_hi, _lo)
        # 数字读数：把 progress 的绝对值放进 #pabs mw_tmp 再引用，蓝方不会显示成负数
        _json = ('[{"text":"%s","color":"%s"},{"text":"%s","color":"dark_gray"},'
                 '{"text":"  %s ","color":"%s"},{"score":{"name":"#pabs","objective":"mw_tmp"}},'
                 '{"text":" / "},{"score":{"name":"#capture","objective":"mw_state"}}]'
                 % (_full, _color, _rest, _label, _color))
        _capbar.append("execute if score @s %s at @s run title @a[distance=..16] actionbar %s"
                       % (_cond, _json))
_capbar += [
    '# 进度为 0 不显示；actionbar 自带淡出（约 5 秒），不需要手动清屏',
    '# 保护期内不显示进度条：这段时间谁也夺不走',
]
fn('point/bar', *_capbar)

# =====================================================================
# 6. 资源产出
# =====================================================================
def _loot(entries):
    # 每件物品一个 pool（rolls=1），这样 loot insert 会把全部物品一次塞进箱子。
    pools = []
    for iid, cnt in entries:
        pools.append({'rolls': 1, 'entries': [{
            'type': 'minecraft:item',
            'name': iid,
            'functions': [{'function': 'minecraft:set_count', 'count': cnt}],
        }]})
    return {'type': 'minecraft:generic', 'pools': pools}





# =====================================================================
# 7. 开局 / 结束
# =====================================================================

fn('start',
   '# 任何人点【开始战局】都走这里，靠下面这几道守卫把关，不需要 OP',
   '# 0) 单人（只有 1 人在线）自动归入红方，否则「没选边」会把自己卡住',
   'scoreboard players set #pc mw_tmp 0',
   'execute as @a run scoreboard players add #pc mw_tmp 1',
   'execute if score #pc mw_tmp matches 1 as @a[team=!red,team=!blue] run function %s:join/red' % NS,
   '# 1) 有人没选边就不开始：否则背包被清空、物资发了、人却传不走（老版本就是这样）',
   'execute if entity @a[team=!red,team=!blue] run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"还有玩家没有选边。请先点【加入红方 / 加入蓝方】，再点开始。","color":"red"}]',
   '# 2) 两座水晶都必须设好：否则据点会布到 (0,0,0) 或挤在一起',
   'execute if score #x mw_rx matches -999999 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"红方水晶还没设。红方的人站到自家基地，点【设置我方水晶】。","color":"red"}]',
   'execute if score #x mw_bx matches -999999 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"蓝方水晶还没设。蓝方的人站到自家基地，点【设置我方水晶】。","color":"red"}]',
   '# 3) 据点还没生成就先拦下（塔是异步逐 tick 建的，开局前必须建完）',
   'execute unless entity @e[tag=mw.point] unless score #x mw_rx matches -999999 unless score #x mw_bx matches -999999 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"据点还没生成。请先点【生成据点】，等塔全部出现后再开始。","color":"red"}]',
   'execute if score #bi mw_state matches 1.. run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"据点还在建造中，等塔全部出现再点【开始战局】。","color":"red"}]',
      '# 4) 状态守卫：#game 1=进行中 2=已结束 3=已中止',
   '#    进行中不许重开（否则打到一半有人点一下就全清了）',
   'execute if score #game mw_state matches 1 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"战局进行中。想换一局请先点【中止战局】发起投票。","color":"red"}]',
   '#    已结束/已中止 → 不算「继续战局」：据点先全部回到中立，比分与背包由 start/go 重置，等于同一张图重开一局',
   'execute if score #game mw_state matches 2..3 unless entity @a[team=!red,team=!blue] unless score #x mw_rx matches -999999 unless score #x mw_bx matches -999999 if entity @e[tag=mw.point] unless score #bi mw_state matches 1.. run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"上一局已结束，正在用同一张地图开新一局（据点回到中立、比分清零）…","color":"yellow"}]',
   'execute if score #game mw_state matches 2..3 unless entity @a[team=!red,team=!blue] unless score #x mw_rx matches -999999 unless score #x mw_bx matches -999999 if entity @e[tag=mw.point] unless score #bi mw_state matches 1.. run function %s:reset' % NS,
   'execute unless entity @a[team=!red,team=!blue] unless score #x mw_rx matches -999999 unless score #x mw_bx matches -999999 if entity @e[tag=mw.point] unless score #bi mw_state matches 1.. unless score #game mw_state matches 1 run function %s:start/go' % NS,
   )

fn('start/go',
   '# 1) 世界规则',
   'gamerule doMobSpawning false',
   'gamerule doPatrolSpawning false',
   'gamerule doTraderSpawning false',
   'gamerule doInsomnia false',
   'gamerule doWardenSpawning false',
   'gamerule keepInventory false',
   'gamerule doImmediateRespawn true',
   'gamerule doFireTick false',
   'gamerule sendCommandFeedback false',
   'gamerule logAdminCommands false',
   'gamerule doMobLoot false',
   'gamerule mobGriefing false',
   'difficulty normal',
   '# 2) 全员切生存、清状态与背包',
   'gamemode survival @a',
   'clear @a',
   '# 背包清了但子弹池（sbw 的玩家弹药储备）不在背包里，单独请求清零',
   'scoreboard players set #ammo mw_state 1',
   # 开局清空死亡锁定，并把「上次死亡数」同步到当前值（否则上一局的死亡会误触发）
   'scoreboard players set @a mw_dead 0',
   'tag @a remove mw.resp',
   'scoreboard players set @a mw_kill_prev 0',
   'execute as @a store result score @s mw_kill_prev run scoreboard players get @s mw_kill',
   'scoreboard players set @a mw_streak 0',
   'scoreboard players set @a mw_dc_prev 0',
   'execute as @a store result score @s mw_dc_prev run scoreboard players get @s mw_dc',
   'effect clear @a',
   'xp set @a 0 points',
   'xp set @a 0 levels',
   '# 3) 发放初始物资',
   'execute as @a run give @s minecraft:iron_sword 1',
   'execute as @a run give @s minecraft:iron_pickaxe 1',
   'execute as @a run give @s minecraft:iron_axe 1',
   '# 开局就给一把手枪+弹药：老版本只有铁剑，第一把枪要等十来分钟',
   'execute as @a run give @s superbwarfare:glock_17 1',
   'execute as @a run give @s superbwarfare:handgun_ammo 32',
   'execute as @a run give @s minecraft:bread 16',
   'execute as @a run give @s minecraft:iron_ingot 8',
   'execute as @a run give @s minecraft:iron_shovel 1',
   'execute as @a run give @s superbwarfare:medical_kit 1',
   'execute as @a run give @s superbwarfare:m18_smoke_grenade 2',
   # 基础设施：图纸研究台 / 改造台 / 充电站 / 载具组装台 / 沙袋 / 气生物发电机
   'execute as @a run give @s superbwarfare:reforging_table 1',
   'execute as @a run give @s superbwarfare:charging_station 1',
   'execute as @a run give @s superbwarfare:sandbag 16',
   '# 4) 传送到各自水晶旁',
   'execute as @a[team=red] run tp @s @e[tag=mw.spawn,tag=mw.red,limit=1]',
   'execute as @a[team=blue] run tp @s @e[tag=mw.spawn,tag=mw.blue,limit=1]',
   # 出生点必须取基地 marker 的坐标，不能写「spawnpoint @s」
   # （不带坐标时取的是命令源位置，实测 tp 之后仍会被世界出生点覆盖）
   'execute at @e[tag=mw.spawn,tag=mw.red,limit=1] run spawnpoint @a[team=red] ~ ~ ~',
   'execute at @e[tag=mw.spawn,tag=mw.blue,limit=1] run spawnpoint @a[team=blue] ~ ~ ~',
   '# 5) 清掉管理员标签：它只决定「面板重绘成管理页还是玩家页」，不该在对局期间带来任何特权',
   '#    这里不能写 deop —— op/deop/ban/whitelist 只在专用服务器注册，写进函数会让整个函数加载失败',
   '#    单人（#pc=1）也必须清：否则 menu/after 永远走管理页，玩家页的【基地商店】【我的点数】看不见',
   'tag @a remove mw.admin',
   '# 6) 状态机',
   'scoreboard players set #game mw_state 1',
   'scoreboard players set #t mw_tick 0',
   'scoreboard players set #crprot mw_state %d' % CRYSTAL_PROTECT,
   'scoreboard players set 本局时长 mw_status 0',
   'scoreboard players set #pt_r mw_state 0',
   'scoreboard players set #pt_b mw_state 0',
   'scoreboard players set @a mw_shop 0',
   'function %s:state/save' % NS,
   'execute as @e[tag=mw.point] run scoreboard players set @s mw_prog 0',
   'function %s:game/hud' % NS,
   'tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"战局开始！占点、守点、摧毁敌方水晶。","color":"green"}]',
   'title @a title {"text":"战局开始","color":"gold"}',
   'title @a subtitle {"text":"占领据点 → 获取资源 → 摧毁敌方水晶","color":"gray"}',
   'tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"水晶开局 %d 秒无敌。要中止或重开：点面板上的对应按钮发起投票，过半同意且房主同意才会执行。","color":"gray"},{"text":"[ 玩法说明 ]","color":"yellow","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 11"},"hoverEvent":{"action":"show_text","value":"里面有【管理面板】入口"}}]' % CRYSTAL_PROTECT,
   )

fn('stop',
   '# 只有进行中才有效：用 #stok 做一次性快照，后续每条都带同一个守卫，',
   '# 战局外点【中止战局】只会看到一行提示，绝不会改世界规则（旧版就是漏了守卫）',
   'scoreboard players set #stok mw_state 0',
   'execute unless score #game mw_state matches 1..2 run tellraw @s [{"text":"[战局] ","color":"gold"},{"text":"当前没有进行中的战局。","color":"gray"}]',
   'execute if score #game mw_state matches 1..2 run scoreboard players set #stok mw_state 1',
   'execute if score #stok mw_state matches 1 run scoreboard players set #game mw_state 3',
   'execute if score #stok mw_state matches 1 run scoreboard players set #crprot mw_state 0',
   '# 中止时把正在进行的投票一并作废',
   'execute if score #stok mw_state matches 1 run scoreboard players set #vt mw_state 0',
   'execute if score #stok mw_state matches 1 run scoreboard players set @a mw_vote 0',
   'execute if score #stok mw_state matches 1 run tag @a remove mw.vote_owner',
   '# 中止时把复活锁定一并解开，否则被锁住的人会一直傻站',
   'execute if score #stok mw_state matches 1 run scoreboard players set @a mw_dead 0',
   'execute if score #stok mw_state matches 1 run tag @a remove mw.resp',
   '# 停下建造/布景状态机：不然中止后塔还会继续盖完，单人布景也会继续跑',
   'execute if score #stok mw_state matches 1 run scoreboard players set #bi mw_state 0',
   'execute if score #stok mw_state matches 1 run scoreboard players set #retry mw_state 0',
   'execute if score #stok mw_state matches 1 run scoreboard players set #solostage mw_state 0',
   '# 清掉连杀与告警冷却，下一局从干净状态开始',
   'execute if score #stok mw_state matches 1 run scoreboard players set @a mw_streak 0',
   'execute if score #stok mw_state matches 1 run scoreboard players set @a mw_shop 0',
   'execute if score #stok mw_state matches 1 run scoreboard players set #ar mw_state 0',
   'execute if score #stok mw_state matches 1 run scoreboard players set #ar2 mw_state 0',
   'execute if score #stok mw_state matches 1 run scoreboard players set #br mw_state 0',
   'execute if score #stok mw_state matches 1 run scoreboard players set #br2 mw_state 0',
   '# 解除据点区块的常驻加载（据点本身保留，用【重置据点】或【清空据点】删）',
   'execute if score #stok mw_state matches 1 as @e[tag=mw.point] at @s run forceload remove ~-16 ~-16 ~16 ~16',
   '# 开局改过的世界规则还原；生物生成管控是常驻世界属性，这里不打开',
   'execute if score #stok mw_state matches 1 run gamerule doMobSpawning false',
   'execute if score #stok mw_state matches 1 run gamerule doPatrolSpawning false',
   'execute if score #stok mw_state matches 1 run gamerule doTraderSpawning false',
   'execute if score #stok mw_state matches 1 run gamerule doInsomnia false',
   'execute if score #stok mw_state matches 1 run gamerule doWardenSpawning false',
   'execute if score #stok mw_state matches 1 run gamerule keepInventory false',
   'execute if score #stok mw_state matches 1 run gamerule doImmediateRespawn false',
   'execute if score #stok mw_state matches 1 run gamerule doFireTick true',
   'execute if score #stok mw_state matches 1 run gamerule doMobLoot false',
   'execute if score #stok mw_state matches 1 run gamerule mobGriefing true',
   'execute if score #stok mw_state matches 1 run difficulty normal',
   'execute if score #stok mw_state matches 1 run function %s:state/save' % NS,
   'execute if score #stok mw_state matches 1 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"战局已中止，世界规则已恢复（生物自然生成保持关闭）。","color":"gray"}]',
   'scoreboard players set #stok mw_state 0',
   )

fn('reset',
   'execute as @e[tag=mw.point] run scoreboard players set @s mw_own 0',
   'execute as @e[tag=mw.point] run scoreboard players set @s mw_prog 0',
   'execute as @e[tag=mw.point] run scoreboard players set @s mw_lock 0',
   '# 视觉也要跟着回到中立白',
   'execute as @e[tag=mw.point] at @s run data merge entity @s {CustomName:\'{"text":"据点（中立）","color":"white"}\'}',
   'execute as @e[tag=mw.point] at @s run fill ~-4 ~-1 ~-4 ~4 ~-1 ~4 minecraft:calcite',
   'execute as @e[tag=mw.point] at @s run fill ~-4 ~11 ~-4 ~4 ~11 ~4 minecraft:polished_diorite hollow',
   'execute as @e[tag=mw.point] at @s run setblock ~ ~35 ~ minecraft:white_stained_glass',
   'function %s:game/hud' % NS,
   'tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"据点归属已全部重置为中立。","color":"gray"}]',
   )

fn('round/reset',
   '# 打完一局想再开一把：把据点、水晶、计分与冷却全部清回「还没开局」的状态',
   '# 进行中不让点：避免打到一半有人把战场清空',
   'execute if score #game mw_state matches 1 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"战局进行中，请先发起投票中止，再重开一局。","color":"red"}]',
   'execute if score #game mw_state matches 1 run scoreboard players set #rstok mw_state 0',
   'execute unless score #game mw_state matches 1 run scoreboard players set #rstok mw_state 1',
   '# 0) 状态机退回「未开局」：胜利后 #game=2，不回 0 的话下一次【生成据点】会被拦',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #game mw_state 0',
   '# 1) 世界规则回到非战局状态（生物那五条是常驻属性，这里不动）',
   'execute if score #rstok mw_state matches 1 run gamerule doFireTick true',
   'execute if score #rstok mw_state matches 1 run gamerule mobGriefing true',
   'execute if score #rstok mw_state matches 1 run gamerule keepInventory false',
   'execute if score #rstok mw_state matches 1 run gamerule doImmediateRespawn false',
   'execute if score #rstok mw_state matches 1 run difficulty normal',
   '# 2) 清据点（连带解除强制加载、抹掉塔体、删实体）',
   'execute if score #rstok mw_state matches 1 run function %s:clear_points' % NS,
   '# 3) 清水晶与出生点：先把钻石块挖掉，再删 marker',
   'execute if score #rstok mw_state matches 1 run execute as @e[tag=mw.crystal] at @s run forceload remove ~-16 ~-16 ~16 ~16',
   'execute if score #rstok mw_state matches 1 run execute as @e[tag=mw.crystal] at @s run setblock ~ ~ ~ minecraft:air',
   'execute if score #rstok mw_state matches 1 run kill @e[tag=mw.crystal]',
   'execute if score #rstok mw_state matches 1 run kill @e[tag=mw.spawn]',
   '# 4) 水晶坐标作废：下次必须重新设，否则会用上一局的位置偷偷开局',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #x mw_rx -999999',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #y mw_ry 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #z mw_rz 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #x mw_bx -999999',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #y mw_by 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #z mw_bz 0',
   '# 5) 运行期计数与冷却清零',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #pid mw_state 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #pn mw_state 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #bi mw_state 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #retry mw_state 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #crprot mw_state 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #vt mw_state 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set @a mw_vote 0',
   'execute if score #rstok mw_state matches 1 run tag @a remove mw.vote_owner',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #pt_r mw_state 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #pt_b mw_state 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set @a mw_shop 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #solostage mw_state 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #ar mw_state 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #ar2 mw_state 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #br mw_state 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #br2 mw_state 0',
   '# 6) 玩家侧：解除复活锁定、状态清空、把面板补回来',
   'execute if score #rstok mw_state matches 1 run scoreboard players set @a mw_dead 0',
   'execute if score #rstok mw_state matches 1 run tag @a remove mw.resp',
   'execute if score #rstok mw_state matches 1 run effect clear @a',
   '# 6a) PLAYER STATE WIPE: inventory / enderchest / xp / effects / hp / advancement / recipe / team / deaths',
   'execute if score #rstok mw_state matches 1 run clear @a',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.0 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.1 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.2 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.3 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.4 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.5 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.6 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.7 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.8 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.9 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.10 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.11 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.12 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.13 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.14 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.15 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.16 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.17 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.18 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.19 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.20 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.21 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.22 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.23 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.24 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.25 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run item replace entity @a enderchest.26 with minecraft:air',
   'execute if score #rstok mw_state matches 1 run xp set @a 0 points',
   'execute if score #rstok mw_state matches 1 run xp set @a 0 levels',
   'execute if score #rstok mw_state matches 1 run effect give @a minecraft:instant_health 1 10 true',
   'execute if score #rstok mw_state matches 1 run effect give @a minecraft:saturation 20 20 true',
   'execute if score #rstok mw_state matches 1 run advancement revoke @a everything',
   'execute if score #rstok mw_state matches 1 run recipe take @a *',
   'execute if score #rstok mw_state matches 1 run team leave @a',
   'execute if score #rstok mw_state matches 1 run scoreboard players reset @a mw_dc',
   'execute if score #rstok mw_state matches 1 run scoreboard players set @a mw_kill_prev 0',
   'execute if score #rstok mw_state matches 1 run execute as @a store result score @s mw_kill_prev run scoreboard players get @s mw_kill',
   'execute if score #rstok mw_state matches 1 run scoreboard players set @a mw_streak 0',
   'execute if score #rstok mw_state matches 1 run scoreboard players set @a mw_dc_prev 0',
   'execute if score #rstok mw_state matches 1 run execute as @a store result score @s mw_dc_prev run scoreboard players get @s mw_dc',
   '# 6b) back to creative lobby mode (start/go puts everyone into survival again)',
   'execute if score #rstok mw_state matches 1 run scoreboard players set #ammo mw_state 1',
   'execute if score #rstok mw_state matches 1 run gamemode creative @a',
   '# 6c) OP cannot be restored by command: op/deop only exist on dedicated servers',
   'execute if score #rstok mw_state matches 1 run tellraw @a [{"text":"[","color":"gold"},{"text":"\u6218\u5c40","color":"gold"},{"text":"] ","color":"gold"},{"text":"\u63d0\u793a\uff1aOP \u6743\u9650\u65e0\u6cd5\u7528\u547d\u4ee4\u6062\u590d\uff0c\u8bf7\u5728\u804a\u5929\u6846\u624b\u52a8\u6572 /op <\u540d\u5b57>\u3002","color":"yellow"}]',
   '# 7) 存档与界面刷新',
   'execute if score #rstok mw_state matches 1 run function %s:game/hud' % NS,
   'execute if score #rstok mw_state matches 1 run function %s:state/save' % NS,
   'execute if score #rstok mw_state matches 1 run scoreboard players set #rstok mw_state 0',
   '# 只对点按钮的人播报，不刷全服屏',
   '# 广播放最后：重置本身不吵，但要让所有人知道可以重开',
   'execute if score #game mw_state matches 0 run tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"战场已重置：据点、水晶、计分全部清空。重新点【设置我方水晶】→【生成据点】→【开始战局】即可开下一把。","color":"green"}]',
   )

# =====================================================================
# 8.6 投票：中止战局 / 重开一局
#     任何人可以发起，但必须同时满足「过半同意」+「房主同意」才执行。
#     房主 = 本存档里第一个进服的人（打 mw.host 标签，不依赖 OP，
#     因为关掉存档作弊后所有人权限都是 0，读不到 OP 身份）。
#     票型：mw_vote 0=未投 1=同意 2=反对
#     状态：#vt 0=无 1=中止 2=重开；#vt_t 剩余秒；#vt_host 0未表态 1同意 2反对
# =====================================================================

fn('vote/ask_stop',
   '# 发起「中止战局」投票：只有战局进行中才允许',
   'scoreboard players set #vgo mw_state 0',
   'execute unless score #game mw_state matches 1..2 run tellraw @s [{"text":"[投票] ","color":"gold"},{"text":"当前没有进行中的战局。","color":"gray"}]',
   'execute if score #vt mw_state matches 1.. run tellraw @s [{"text":"[投票] ","color":"gold"},{"text":"已经有一个投票正在进行，等它结束或让发起人取消。","color":"gray"}]',
   'execute if score #game mw_state matches 1..2 if score #vt mw_state matches ..0 run scoreboard players set #vt mw_state 1',
   'execute if score #game mw_state matches 1..2 if score #vt mw_state matches 1 run scoreboard players set #vgo mw_state 1',
   'execute if score #vgo mw_state matches 1 run function %s:vote/begin' % NS,
   )

fn('vote/ask_reset',
   '# 发起「重开一局」投票：局外才能发起（局中请先投中止）',
   'scoreboard players set #vgo mw_state 0',
   'execute if score #game mw_state matches 1 run tellraw @s [{"text":"[投票] ","color":"gold"},{"text":"\\u6218\\u5c40\\u8fdb\\u884c\\u4e2d\\uff0c\\u8bf7\\u5148\\u6295\\u7968\\u4e2d\\u6b62\\u3002","color":"red"}]',
   'execute if score #vt mw_state matches 1.. run tellraw @s [{"text":"[投票] ","color":"gold"},{"text":"已经有一个投票正在进行，等它结束或让发起人取消。","color":"gray"}]',
   'execute unless score #game mw_state matches 1 if score #vt mw_state matches ..0 run scoreboard players set #vt mw_state 2',
   'execute unless score #game mw_state matches 1 if score #vt mw_state matches 2 run scoreboard players set #vgo mw_state 1',
   'execute if score #vgo mw_state matches 1 run function %s:vote/begin' % NS,
   )

fn('vote/begin',
   '# 清票 + 立 45 秒倒计时 + 记住发起人（只有他能取消）',
   'scoreboard players set @a mw_vote 0',
   'tag @a remove mw.vote_owner',
   'tag @s add mw.vote_owner',
   'scoreboard players set #vt_t mw_state 45',
   'scoreboard players set #vt_y mw_state 0',
   'scoreboard players set #vt_n mw_state 0',
   'scoreboard players set #vt_host mw_state 0',
   'execute if entity @s[tag=mw.host] run tellraw @a [{"text":"[投票] ","color":"gold"},{"text":"房主发起了投票，你这一票同时算作房主同意。","color":"gray"}]',
   'execute unless entity @s[tag=mw.host] run tellraw @a [{"text":"[投票] ","color":"gold"},{"text":"有人发起了投票，需要过半同意且房主同意。","color":"gray"}]',
   '# 标题：区分两种投票',
   'execute if score #vt mw_state matches 1 run tellraw @a [{"text":"  【中止本局】","color":"red","bold":true},{"text":" 45 秒内表决，点下面的按钮投票","color":"gray"}]',
   'execute if score #vt mw_state matches 2 run tellraw @a [{"text":"  【重开一局】","color":"aqua","bold":true},{"text":" 45 秒内表决，会清空据点、水晶、背包与计分","color":"gray"}]',
   '# 全屏标题：两种投票各一套，副标题说明规则',
   'title @a times 10 70 20',
   'execute if score #vt mw_state matches 1 run title @a title {"text":"投票：中止本局","color":"red","bold":true}',
   'execute if score #vt mw_state matches 2 run title @a title {"text":"投票：重开一局","color":"aqua","bold":true}',
   'title @a subtitle {"text":"45 秒内，过半同意 + 房主同意","color":"gray"}',
   'tellraw @a [{"text":"  ","color":"gray"},{"text":"[ 同意 ]","color":"green","bold":true,"clickEvent":{"action":"run_command","value":"/trigger mw_menu set 27"},"hoverEvent":{"action":"show_text","value":"投同意票"}},{"text":"   ","color":"gray"},{"text":"[ 反对 ]","color":"red","bold":true,"clickEvent":{"action":"run_command","value":"/trigger mw_menu set 28"},"hoverEvent":{"action":"show_text","value":"投反对票"}},{"text":"   ","color":"gray"},{"text":"[ 发起人取消 ]","color":"dark_gray","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 29"},"hoverEvent":{"action":"show_text","value":"只有发起人能取消这次投票"}}]',
   )

fn('vote/yes',
   'execute unless score #vt mw_state matches 1.. run tellraw @s [{"text":"[投票] ","color":"gold"},{"text":"当前没有进行中的投票。","color":"gray"}]',
   'execute if score #vt mw_state matches 1.. run scoreboard players set @s mw_vote 1',
   'execute if score #vt mw_state matches 1.. if entity @s[tag=mw.host] run scoreboard players set #vt_host mw_state 1',
   'execute if score #vt mw_state matches 1.. run tellraw @s [{"text":"[投票] ","color":"gray"},{"text":"你投了同意。","color":"green"}]',
   )

fn('vote/no',
   'execute unless score #vt mw_state matches 1.. run tellraw @s [{"text":"[投票] ","color":"gold"},{"text":"当前没有进行中的投票。","color":"gray"}]',
   'execute if score #vt mw_state matches 1.. run scoreboard players set @s mw_vote 2',
   'execute if score #vt mw_state matches 1.. if entity @s[tag=mw.host] run scoreboard players set #vt_host mw_state 2',
   'execute if score #vt mw_state matches 1.. run tellraw @s [{"text":"[投票] ","color":"gray"},{"text":"你投了反对。","color":"red"}]',
   )

fn('vote/cancel',
   'execute unless entity @s[tag=mw.vote_owner] run tellraw @s [{"text":"[投票] ","color":"gold"},{"text":"只有发起人能取消这次投票。","color":"gray"}]',
   'execute if entity @s[tag=mw.vote_owner] if score #vt mw_state matches 1.. run scoreboard players set #vt mw_state 0',
   'execute if entity @s[tag=mw.vote_owner] if score #vt mw_state matches 0 run tellraw @a [{"text":"[投票] ","color":"gold"},{"text":"投票已被发起人取消。","color":"gray"}]',
   'execute if score #vt mw_state matches 0 run scoreboard players set @a mw_vote 0',
   'execute if score #vt mw_state matches 0 run tag @a remove mw.vote_owner',
   )

fn('vote/fail',
   '# 未通过：一律回到「没有投票」并清票',
   'execute if score #vt_host mw_state matches 2 run tellraw @a [{"text":"[投票] ","color":"gold"},{"text":"房主投了反对，投票立刻作废。","color":"red"}]',
   'execute if score #vt_host mw_state matches 1 if score #vt_t mw_state matches ..0 run tellraw @a [{"text":"[投票] ","color":"gold"},{"text":"投票超时，未达到「过半同意」。","color":"red"}]',
   'execute if score #vt_host mw_state matches 0 if score #vt_t mw_state matches ..0 run tellraw @a [{"text":"[投票] ","color":"gold"},{"text":"投票超时，房主没有表态或票数不够。","color":"red"}]',
   'execute if score #vt_no mw_state matches 1.. if score #vt_no mw_state = #pc mw_tmp run tellraw @a [{"text":"[投票] ","color":"gold"},{"text":"全员反对，投票作废。","color":"red"}]',
   'title @a times 5 35 15',
   'title @a title {"text":"投票未通过","color":"red","bold":true}',
   'title @a subtitle {"text":"战局保持不变","color":"gray"}',
   'scoreboard players set #vt mw_state 0',
   'scoreboard players set @a mw_vote 0',
   'tag @a remove mw.vote_owner',
   )

fn('vote/pass',
   '# 通过：先报结果，再调原动作（#vt 还是原值，所以里面能分辨是哪种投票）',
   'execute if score #vt mw_state matches 1 run tellraw @a [{"text":"[投票] ","color":"gold"},{"text":"通过：中止本局。","color":"green","bold":true}]',
   'execute if score #vt mw_state matches 2 run tellraw @a [{"text":"[投票] ","color":"gold"},{"text":"通过：重开一局。","color":"green","bold":true}]',
   'title @a times 5 40 15',
   'title @a title {"text":"投票通过","color":"green","bold":true}',
   'execute if score #vt mw_state matches 1 run title @a subtitle {"text":"正在中止本局","color":"gray"}',
   'execute if score #vt mw_state matches 2 run title @a subtitle {"text":"正在重开一局","color":"gray"}',
   'execute if score #vt mw_state matches 1 run function %s:vote/do_stop' % NS,
   'execute if score #vt mw_state matches 2 run function %s:vote/do_reset' % NS,
   )

fn('vote/do_stop',
   'scoreboard players set #vt mw_state 0',
   'scoreboard players set @a mw_vote 0',
   'tag @a remove mw.vote_owner',
   'execute as @a[limit=1] run function %s:stop' % NS,
   )

fn('vote/do_reset',
   'scoreboard players set #vt mw_state 0',
   'scoreboard players set @a mw_vote 0',
   'tag @a remove mw.vote_owner',
   'execute as @a[limit=1] run function %s:round/reset' % NS,
   )

fn('vote/tick',
   '# 每秒调用一次（由 tick 在 #vt 1.. 时驱动），负责计票与结算',
   '# 1) 统计在线人数与同意票',
   'scoreboard players set #pc mw_tmp 0',
   'execute as @a run scoreboard players add #pc mw_tmp 1',
   'scoreboard players set #vt_y mw_state 0',
   'execute as @a[scores={mw_vote=1}] run scoreboard players add #vt_y mw_state 1',
   'scoreboard players set #vt_no mw_state 0',
   'execute as @a[scores={mw_vote=2}] run scoreboard players add #vt_no mw_state 1',
   '# 2) 过半判定：#vt_p = 同意票 * 2，#vt_ok = (#vt_p > 在线人数)',
   'scoreboard players operation #vt_p mw_state = #vt_y mw_state',
   'scoreboard players operation #vt_p mw_state *= #c2 mw_state',
   'scoreboard players operation #vt_ok mw_state = #vt_p mw_state',
   'scoreboard players operation #vt_ok mw_state -= #pc mw_tmp',
   '# 房主不在线时没人能表态：视为房主同意，否则投票永远不可能通过',
   'execute if score #vt_host mw_state matches 0 unless entity @a[tag=mw.host] run scoreboard players set #vt_host mw_state 1',
   'execute if score #vt_host mw_state matches 1 if score #vt_ok mw_state matches 1.. run function %s:vote/pass' % NS,
   '# 3) 否决条件：房主反对 / 全员反对（#vt 已被通过分支清零，这里必须再判一次）',
   'execute if score #vt mw_state matches 1.. if score #vt_host mw_state matches 2 run function %s:vote/fail' % NS,
   'execute if score #vt mw_state matches 1.. if score #vt_no mw_state matches 1.. if score #vt_no mw_state = #pc mw_tmp run function %s:vote/fail' % NS,
   '# 4) 倒计时与每秒刷新的 actionbar（放在最后，超时才结算）',
   'execute if score #vt mw_state matches 1.. if score #vt_host mw_state matches 0 run title @a actionbar [{"text":"[投票] 剩余 ","color":"gold"},{"score":{"name":"#vt_t","objective":"mw_state"},"color":"yellow"},{"text":" 秒 · 同意 ","color":"gray"},{"score":{"name":"#vt_y","objective":"mw_state"},"color":"green"},{"text":" / ","color":"gray"},{"score":{"name":"#pc","objective":"mw_tmp"},"color":"white"},{"text":" · 房主 ","color":"gray"},{"text":"未表态","color":"gray"}]',
   'execute if score #vt mw_state matches 1.. if score #vt_host mw_state matches 1 run title @a actionbar [{"text":"[投票] 剩余 ","color":"gold"},{"score":{"name":"#vt_t","objective":"mw_state"},"color":"yellow"},{"text":" 秒 · 同意 ","color":"gray"},{"score":{"name":"#vt_y","objective":"mw_state"},"color":"green"},{"text":" / ","color":"gray"},{"score":{"name":"#pc","objective":"mw_tmp"},"color":"white"},{"text":" · 房主 ","color":"gray"},{"text":"同意","color":"green"}]',
   'execute if score #vt mw_state matches 1.. if score #vt_host mw_state matches 2 run title @a actionbar [{"text":"[投票] 剩余 ","color":"gold"},{"score":{"name":"#vt_t","objective":"mw_state"},"color":"yellow"},{"text":" 秒 · 同意 ","color":"gray"},{"score":{"name":"#vt_y","objective":"mw_state"},"color":"green"},{"text":" / ","color":"gray"},{"score":{"name":"#pc","objective":"mw_tmp"},"color":"white"},{"text":" · 房主 ","color":"gray"},{"text":"反对","color":"red"}]',
   'execute if score #vt mw_state matches 1.. run scoreboard players remove #vt_t mw_state 1',
   'execute if score #vt mw_state matches 1.. if score #vt_t mw_state matches ..0 run function %s:vote/fail' % NS,
   )

fn('chain/on',
   'scoreboard players set #chain mw_state 1',
   'tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"战线闸门：开启（必须先占领前一号据点）。","color":"yellow"}]',
   )

fn('chain/off',
   'scoreboard players set #chain mw_state 0',
   'tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"战线闸门：关闭（任意据点可自由争夺）。","color":"yellow"}]',
   )

fn('join/red',
   'team leave @s',
   'team join red @s',
   'tellraw @s [{"text":"[战局] ","color":"gold"},{"text":"你已加入 ","color":"gray"},{"text":"红方","color":"red"}]',
   )

fn('join/blue',
   'team leave @s',
   'team join blue @s',
   'tellraw @s [{"text":"[战局] ","color":"gold"},{"text":"你已加入 ","color":"gray"},{"text":"蓝方","color":"blue"}]',
   )

# =====================================================================
# 7.5 死亡监视 / 复活锁定 / 基地告警
# =====================================================================
# @s = 玩家。统计口径的「死亡次数」比上次快照多，就判定刚死过。

fn('death/lock',
   '# 刚死：立刻送回本方基地，并上 3 秒锁定',
   'scoreboard players set @s mw_dead 3',
   'tag @s add mw.resp',
   '# 悬赏：阵亡时身上还挂着连杀，对方团队按 N × #bounty 拿点',
   'execute if score @s mw_streak matches 1.. run function %s:kill/bounty' % NS,
   'scoreboard players set @s mw_streak 0',
   '# 不依赖原版 respawn 是否生效，直接 tp 到本方的出生点 marker',
   'execute if entity @s[team=red] at @e[tag=mw.spawn,tag=mw.red,limit=1] run tp @s ~ ~ ~',
   'execute if entity @s[team=blue] at @e[tag=mw.spawn,tag=mw.blue,limit=1] run tp @s ~ ~ ~',
   '# 顺手把出生点重设一次，保证下次在家里醒',
   'execute if entity @s[team=red] at @e[tag=mw.spawn,tag=mw.red,limit=1] run spawnpoint @s ~ ~ ~',
   'execute if entity @s[team=blue] at @e[tag=mw.spawn,tag=mw.blue,limit=1] run spawnpoint @s ~ ~ ~',
   'title @s title {"text":"你已阵亡","color":"red"}',
   'title @s subtitle {"text":"3 秒后在本方基地复活","color":"gray"}',
   'tellraw @s [{"text":"[战局] ","color":"gold"},{"text":"你阵亡了，3 秒后在本方基地复活。","color":"gray"}]',
   'playsound minecraft:block.note_block.bass master @s ~ ~ ~ 1 0.6',
   )

fn('death/unlock',
   'tag @s remove mw.resp',
   '# 复活完成后再补发：死亡瞬间给物品会落在旧实体上，随实体一起被丢弃',
   'give @s superbwarfare:glock_17 1',
   'give @s superbwarfare:handgun_ammo 16',
   'give @s minecraft:iron_helmet 1',
   'give @s minecraft:iron_chestplate 1',
   'effect clear @s minecraft:slowness',
   'title @s actionbar {"text":"","color":"gray"}',
   'tellraw @s [{"text":"[战局] ","color":"gold"},{"text":"复活完成，可以行动了。","color":"green"}]',
   )

fn('death/detect',
   '# 每 5 tick 跑一次（@s = 玩家）：死亡数一旦比上次快照多，立刻锁定并送回基地',
   '# 判「未初始化」只能看分数存不存在，不能看它等不等于 0：',
   '#   start/go 会把 prev 显式写成 0，这时 prev=0 而 dc 变成 1 恰恰就是「第一次死亡」，',
   '#   旧写法把它当成「历史死亡还没同步」吃掉了，所以第一次死一定不复活、不补发。',
   'scoreboard players set #new mw_tmp 0',
   'execute unless score @s mw_dc_prev matches -2000000000.. run scoreboard players set #new mw_tmp 1',
   'execute if score #new mw_tmp matches 1 run scoreboard players set @s mw_dc_prev 0',
   'execute if score #new mw_tmp matches 1 if score @s mw_dc matches 1.. run scoreboard players operation @s mw_dc_prev = @s mw_dc',
   'scoreboard players set #dc mw_tmp 0',
   'execute store result score #dc mw_tmp run scoreboard players get @s mw_dc',
   'execute if score #new mw_tmp matches 0 if score #dc mw_tmp > @s mw_dc_prev run function %s:death/lock' % NS,
   'scoreboard players operation @s mw_dc_prev = @s mw_dc',
   )

fn('death/tick',
   '# 每秒跑一次：防护效果、读秒提示、到点解锁并补发物资',
   'execute if score @s mw_dead matches 1.. run effect give @s minecraft:resistance 1 4 true',
   'execute if score @s mw_dead matches 1.. run effect give @s minecraft:slowness 1 10 true',
   'execute if score @s mw_dead matches 3 run title @s actionbar [{"text":"复活中 ","color":"gray"},{"text":"3","color":"yellow","bold":true},{"text":" 秒","color":"gray"}]',
   'execute if score @s mw_dead matches 2 run title @s actionbar [{"text":"复活中 ","color":"gray"},{"text":"2","color":"yellow","bold":true},{"text":" 秒","color":"gray"}]',
   'execute if score @s mw_dead matches 1 run title @s actionbar [{"text":"复活中 ","color":"gray"},{"text":"1","color":"yellow","bold":true},{"text":" 秒","color":"gray"}]',
   'execute if score @s mw_dead matches 1.. run scoreboard players remove @s mw_dead 1',
   'execute if entity @s[tag=mw.resp] if score @s mw_dead matches ..0 run function %s:death/unlock' % NS,
   )

# 基地告警（每秒一次，带冷却）
# =====================================================================
# 7.6 连杀奖励（只统计玩家击杀，死亡清零）
# =====================================================================
wj('data/modernwar/loot_tables/kill/t3.json', {
    'type': 'minecraft:generic',
    'pools': [
        {'rolls': 1, 'entries': [{'type': 'minecraft:item', 'name': 'superbwarfare:rifle_ammo',
                                  'functions': [{'function': 'minecraft:set_count', 'count': 32}]}]},
        {'rolls': 1, 'entries': [{'type': 'minecraft:item', 'name': 'superbwarfare:hand_grenade',
                                  'functions': [{'function': 'minecraft:set_count', 'count': 2}]}]},
    ]})
wj('data/modernwar/loot_tables/kill/t10.json', {
    'type': 'minecraft:generic',
    'pools': [
        {'rolls': 1, 'entries': [{'type': 'minecraft:item', 'name': 'superbwarfare:heavy_ammo',
                                  'functions': [{'function': 'minecraft:set_count', 'count': 24}]}]},
        {'rolls': 1, 'entries': [{'type': 'minecraft:item', 'name': 'superbwarfare:armor_plate',
                                  'functions': [{'function': 'minecraft:set_count', 'count': 4}]}]},
        {'rolls': 1, 'entries': [{'type': 'minecraft:item', 'name': 'minecraft:netherite_ingot',
                                  'functions': [{'function': 'minecraft:set_count', 'count': 1}]}]},
        {'rolls': 1, 'entries': [{'type': 'minecraft:item', 'name': 'superbwarfare:ancient_cpu',
                                  'functions': [{'function': 'minecraft:set_count', 'count': 1}]}]},
    ]})
wj('data/modernwar/loot_tables/kill/t15.json', {
    'type': 'minecraft:generic',
    'pools': [
        {'rolls': 1, 'entries': [{'type': 'minecraft:item', 'name': 'superbwarfare:rpg_rocket_standard',
                                  'functions': [{'function': 'minecraft:set_count', 'count': 8}]}]},
        {'rolls': 1, 'entries': [{'type': 'minecraft:item', 'name': 'minecraft:netherite_ingot',
                                  'functions': [{'function': 'minecraft:set_count', 'count': 2}]}]},
        {'rolls': 1, 'entries': [{'type': 'minecraft:item', 'name': 'superbwarfare:ancient_cpu',
                                  'functions': [{'function': 'minecraft:set_count', 'count': 2}]}]},
    ]})

fn('kill/watch',
   '# @s = 玩家。原版 player_kills 统计比上次快照多，就判定刚拿到一个人头',
   'scoreboard players set #k mw_tmp 0',
   'execute store result score #k mw_tmp run scoreboard players get @s mw_kill',
   'scoreboard players operation #k mw_tmp -= @s mw_kill_prev',
   'execute if score #k mw_tmp matches 1.. run scoreboard players operation @s mw_streak += #k mw_tmp',
   'execute if score #k mw_tmp matches 1.. run function %s:kill/onkill' % NS,
   'scoreboard players operation @s mw_kill_prev = @s mw_kill',
   '# 连杀 2 以上在 actionbar 显示进度 + 自己被悬赏多少',
   'execute if score #k mw_tmp matches 1.. if score @s mw_streak matches 2.. run function %s:kill/bar' % NS,
   )

fn('kill/bar',
   '# @s = 刚拿到人头的人。显示连杀数，以及「杀掉我能拿多少」',
   'scoreboard players operation #bo mw_state = @s mw_streak',
   'scoreboard players operation #bo mw_state *= #bounty mw_state',
   'title @s actionbar [{"text":"\\u8fde\\u6740 ","color":"gray"},{"score":{"name":"@s","objective":"mw_streak"},"color":"gold","bold":true},{"text":"  \\u00b7  \\u60ac\\u8d4f ","color":"gray"},{"score":{"name":"#bo","objective":"mw_state"},"color":"aqua"},{"text":" \\u70b9","color":"gray"}]',
   )

fn('kill/onkill',
   '# 每次拿到人头都给团队点数：#k = 这一次拿到几个（多杀会一次加多份）',
   'scoreboard players set #kv mw_state 60',
   'scoreboard players operation #kv mw_state *= #k mw_tmp',
   'execute if entity @s[team=red] run scoreboard players operation #pt_r mw_state += #kv mw_state',
   'execute if entity @s[team=blue] run scoreboard players operation #pt_b mw_state += #kv mw_state',
   'execute if score @s mw_streak matches 3 run function %s:kill/s3' % NS,
   'execute if score @s mw_streak matches 5 run function %s:kill/s5' % NS,
   'execute if score @s mw_streak matches 7 run function %s:kill/s7' % NS,
   'execute if score @s mw_streak matches 10 run function %s:kill/s10' % NS,
   'execute if score @s mw_streak matches 15 run function %s:kill/s15' % NS,
   )

fn('kill/bounty',
   '# @s = 刚阵亡的人；#bo = 他身上的连杀 × 单价，由对面团队收走',
   'scoreboard players operation #bo mw_state = @s mw_streak',
   'scoreboard players operation #bo mw_state *= #bounty mw_state',
   'execute if entity @s[team=red] run scoreboard players operation #pt_b mw_state += #bo mw_state',
   'execute if entity @s[team=blue] run scoreboard players operation #pt_r mw_state += #bo mw_state',
   'execute if entity @s[team=red] run tellraw @a [{"text":"[\\u60ac\\u8d4f] ","color":"gold","bold":true},{"selector":"@s"},{"text":"  \\u7684 ","color":"gray"},{"score":{"name":"@s","objective":"mw_streak"},"color":"yellow"},{"text":" \\u8fde\\u6740\\u88ab\\u7ec8\\u7ed3\\uff0c\\u84dd\\u65b9 +","color":"gray"},{"score":{"name":"#bo","objective":"mw_state"},"color":"aqua"},{"text":" \\u70b9","color":"gray"}]',
   'execute if entity @s[team=blue] run tellraw @a [{"text":"[\\u60ac\\u8d4f] ","color":"gold","bold":true},{"selector":"@s"},{"text":"  \\u7684 ","color":"gray"},{"score":{"name":"@s","objective":"mw_streak"},"color":"yellow"},{"text":" \\u8fde\\u6740\\u88ab\\u7ec8\\u7ed3\\uff0c\\u7ea2\\u65b9 +","color":"gray"},{"score":{"name":"#bo","objective":"mw_state"},"color":"aqua"},{"text":" \\u70b9","color":"gray"}]',
   'execute as @a at @s run playsound minecraft:block.beacon.deactivate master @s ~ ~ ~ 1 0.7',
   )

fn('kill/s3',
   '# 3 连杀：只给团队点数',
   'execute if entity @s[team=red] run scoreboard players add #pt_r mw_state 60',
   'execute if entity @s[team=blue] run scoreboard players add #pt_b mw_state 60',
   'tellraw @s [{"text":"[连杀] ","color":"gold"},{"text":"3 连杀 · 团队 +60 点","color":"green"}]',
   'playsound minecraft:block.note_block.pling master @s ~ ~ ~ 1 1.8',
   )

fn('kill/s5',
   'execute if entity @s[team=red] run scoreboard players add #pt_r mw_state 150',
   'execute if entity @s[team=blue] run scoreboard players add #pt_b mw_state 150',
   'tellraw @s [{"text":"[连杀] ","color":"gold"},{"text":"5 连杀 · 团队 +150 点","color":"green"}]',
   'execute if entity @s[team=red] run tellraw @a[team=red] [{"text":"[连杀] ","color":"gold"},{"selector":"@s"},{"text":" 打出 5 连杀，点数 +150","color":"green"}]',
   'execute if entity @s[team=blue] run tellraw @a[team=blue] [{"text":"[连杀] ","color":"gold"},{"selector":"@s"},{"text":" 打出 5 连杀，点数 +150","color":"green"}]',
   'playsound minecraft:block.note_block.bell master @s ~ ~ ~ 1 1.2',
   )

fn('kill/s7',
   'execute if entity @s[team=red] run scoreboard players add #pt_r mw_state 300',
   'execute if entity @s[team=blue] run scoreboard players add #pt_b mw_state 300',
   'tellraw @s [{"text":"[连杀] ","color":"gold"},{"text":"7 连杀 · 团队 +300 点","color":"green"}]',
   'execute if entity @s[team=red] run tellraw @a[team=red] [{"text":"[连杀] ","color":"gold"},{"selector":"@s"},{"text":" 打出 7 连杀！","color":"yellow","bold":true}]',
   'execute if entity @s[team=blue] run tellraw @a[team=blue] [{"text":"[连杀] ","color":"gold"},{"selector":"@s"},{"text":" 打出 7 连杀！","color":"yellow","bold":true}]',
   'playsound minecraft:block.beacon.activate master @s ~ ~ ~ 1 1.2',
   )

fn('kill/s10',
   'execute if entity @s[team=red] run scoreboard players add #pt_r mw_state 600',
   'execute if entity @s[team=blue] run scoreboard players add #pt_b mw_state 600',
   'tellraw @a [{"text":"[连杀] ","color":"gold","bold":true},{"selector":"@s"},{"text":" 达成 10 连杀！团队 +600 点","color":"yellow"}]',
   'title @a title {"text":"10 连杀","color":"gold","bold":true}',
   'title @a subtitle {"text":"有人杀疯了","color":"gray"}',
   'execute as @a at @s run playsound minecraft:block.beacon.activate master @s ~ ~ ~ 1 0.8',
   )

fn('kill/s15',
   'execute if entity @s[team=red] run scoreboard players add #pt_r mw_state 1200',
   'execute if entity @s[team=blue] run scoreboard players add #pt_b mw_state 1200',
   'tellraw @a [{"text":"[连杀] ","color":"red","bold":true},{"selector":"@s"},{"text":" 达成 15 连杀！团队 +1200 点","color":"gold"}]',
   'title @a title {"text":"15 连杀","color":"red","bold":true}',
   'execute as @a at @s run playsound minecraft:entity.wither.spawn master @s ~ ~ ~ 0.6 1.2',
   )


fn('base/alert',
   'execute if score #ar mw_state matches 1.. run scoreboard players remove #ar mw_state 1',
   'execute if score #ar2 mw_state matches 1.. run scoreboard players remove #ar2 mw_state 1',
   'execute if score #br mw_state matches 1.. run scoreboard players remove #br mw_state 1',
   'execute if score #br2 mw_state matches 1.. run scoreboard players remove #br2 mw_state 1',
   'execute at @e[tag=mw.crystal,tag=mw.red,limit=1] if entity @a[team=blue,distance=..16] if score #ar2 mw_state matches ..0 run function %s:base/red_hit' % NS,
   'execute at @e[tag=mw.crystal,tag=mw.red,limit=1] if entity @a[team=blue,distance=17..64] if score #ar2 mw_state matches ..0 if score #ar mw_state matches ..0 run function %s:base/red_near' % NS,
   'execute at @e[tag=mw.crystal,tag=mw.blue,limit=1] if entity @a[team=red,distance=..16] if score #br2 mw_state matches ..0 run function %s:base/blue_hit' % NS,
   'execute at @e[tag=mw.crystal,tag=mw.blue,limit=1] if entity @a[team=red,distance=17..64] if score #br2 mw_state matches ..0 if score #br mw_state matches ..0 run function %s:base/blue_near' % NS,
   '# 己方基地被敌方压到 64 格内：全员速度 I（2 秒，每秒刷新，脱离就失效）',
   'execute at @e[tag=mw.crystal,tag=mw.red,limit=1] if entity @a[team=blue,distance=..64] as @a[team=red] run effect give @s minecraft:speed 2 0 true',
   'execute at @e[tag=mw.crystal,tag=mw.blue,limit=1] if entity @a[team=red,distance=..64] as @a[team=blue] run effect give @s minecraft:speed 2 0 true',
   '# 敌人压到 16 格内：再加抗性提升 I',
   'execute at @e[tag=mw.crystal,tag=mw.red,limit=1] if entity @a[team=blue,distance=..16] as @a[team=red] run effect give @s minecraft:resistance 2 0 true',
   'execute at @e[tag=mw.crystal,tag=mw.blue,limit=1] if entity @a[team=red,distance=..16] as @a[team=blue] run effect give @s minecraft:resistance 2 0 true',
   )

fn('base/red_hit',
   'scoreboard players set #ar2 mw_state 6',
   'tellraw @a[team=red] [{"text":"[基地] ","color":"gold"},{"text":"紧急：敌人已突入红方基地核心（16 格内）！","color":"red","bold":true}]',
   'playsound minecraft:block.note_block.bell master @a[team=red] ~ ~ ~ 1 0.7',
   )

fn('base/red_near',
   'scoreboard players set #ar mw_state 10',
   'tellraw @a[team=red] [{"text":"[基地] ","color":"gold"},{"text":"警告：敌方进入红方基地 64 格范围。","color":"yellow"}]',
   'playsound minecraft:block.note_block.bell master @a[team=red] ~ ~ ~ 0.7 1.2',
   )

fn('base/blue_hit',
   'scoreboard players set #br2 mw_state 6',
   'tellraw @a[team=blue] [{"text":"[基地] ","color":"gold"},{"text":"紧急：敌人已突入蓝方基地核心（16 格内）！","color":"red","bold":true}]',
   'playsound minecraft:block.note_block.bell master @a[team=blue] ~ ~ ~ 1 0.7',
   )

fn('base/blue_near',
   'scoreboard players set #br mw_state 10',
   'tellraw @a[team=blue] [{"text":"[基地] ","color":"gold"},{"text":"警告：敌方进入蓝方基地 64 格范围。","color":"yellow"}]',
   'playsound minecraft:block.note_block.bell master @a[team=blue] ~ ~ ~ 0.7 1.2',
   )


# =====================================================================
# 生物管控：自然状态下不生成任何生物与怪物
#   - 5 条世界规则关掉自然刷怪 / 巡逻队 / 流浪商人 / 幻翼 / 监守者
#   - 每 tick 用实体类型标签清一次场，兜住刷怪笼、结构预置、繁殖等漏网途径
#   - mw.keep 是保留标记（调试用），mw.land / mw.solo_npc 是布点时临时召唤的
#     探测村民，必须豁免，否则塔会建不出来
# =====================================================================
wj('data/modernwar/tags/entity_types/mob.json', {
    'replace': False,
    'values': ['minecraft:allay', 'minecraft:axolotl', 'minecraft:bat', 'minecraft:bee', 'minecraft:blaze', 'minecraft:camel', 'minecraft:cat', 'minecraft:cave_spider', 'minecraft:chicken', 'minecraft:cod', 'minecraft:cow', 'minecraft:creeper', 'minecraft:dolphin', 'minecraft:donkey', 'minecraft:drowned', 'minecraft:elder_guardian', 'minecraft:ender_dragon', 'minecraft:enderman', 'minecraft:endermite', 'minecraft:evoker', 'minecraft:fox', 'minecraft:frog', 'minecraft:ghast', 'minecraft:giant', 'minecraft:glow_squid', 'minecraft:goat', 'minecraft:guardian', 'minecraft:hoglin', 'minecraft:horse', 'minecraft:husk', 'minecraft:illusioner', 'minecraft:iron_golem', 'minecraft:llama', 'minecraft:magma_cube', 'minecraft:mooshroom', 'minecraft:mule', 'minecraft:ocelot', 'minecraft:panda', 'minecraft:parrot', 'minecraft:phantom', 'minecraft:pig', 'minecraft:piglin', 'minecraft:piglin_brute', 'minecraft:pillager', 'minecraft:polar_bear', 'minecraft:pufferfish', 'minecraft:rabbit', 'minecraft:ravager', 'minecraft:salmon', 'minecraft:sheep', 'minecraft:shulker', 'minecraft:silverfish', 'minecraft:skeleton', 'minecraft:skeleton_horse', 'minecraft:slime', 'minecraft:sniffer', 'minecraft:snow_golem', 'minecraft:spider', 'minecraft:squid', 'minecraft:stray', 'minecraft:strider', 'minecraft:tadpole', 'minecraft:trader_llama', 'minecraft:tropical_fish', 'minecraft:turtle', 'minecraft:vex', 'minecraft:villager', 'minecraft:vindicator', 'minecraft:wandering_trader', 'minecraft:warden', 'minecraft:witch', 'minecraft:wither', 'minecraft:wither_skeleton', 'minecraft:wolf', 'minecraft:zoglin', 'minecraft:zombie', 'minecraft:zombie_horse', 'minecraft:zombie_villager', 'minecraft:zombified_piglin', 'superbwarfare:senpai'],
})

fn('mob/purge',
   'kill @e[type=#modernwar:mob,tag=!mw.keep,tag=!mw.land,tag=!mw.solo_npc]',
   )

fn('mob/purge/probe',
   '# 探测村民（mw.land / mw.solo_npc）为了建塔必须豁免常规清理，',
   '# 但如果召唤时目标区块还没加载，@e 选不中它，后面那条 kill 就会落空，',
   '# 村民于是带着豁免标签永远留在世界里（表现为基地旁一堆不动的村民）。',
   '# 这里在「没有任何布点任务在跑」的时候补一刀，把漏网的清干净。',
   'kill @e[type=minecraft:villager,tag=mw.land]',
   'kill @e[type=minecraft:villager,tag=mw.solo_npc]',
   )

fn('win/red',
   'execute if score #game mw_state matches 1 run function %s:win/red_go' % NS,
   )

fn('win/red_go',
   'scoreboard players set #game mw_state 2',
   'function %s:state/save' % NS,
   'gamerule keepInventory false',
   'tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"蓝方基地水晶被摧毁 —— ","color":"gray"},{"text":"红方胜利！","color":"red","bold":true}]',
   'title @a title {"text":"红方胜利","color":"red","bold":true}',
   )

fn('win/blue',
   'execute if score #game mw_state matches 1 run function %s:win/blue_go' % NS,
   )

fn('win/blue_go',
   'scoreboard players set #game mw_state 2',
   'function %s:state/save' % NS,
   'gamerule keepInventory false',
   'tellraw @a [{"text":"[战局] ","color":"gold"},{"text":"红方基地水晶被摧毁 —— ","color":"gray"},{"text":"蓝方胜利！","color":"blue","bold":true}]',
   'title @a title {"text":"蓝方胜利","color":"blue","bold":true}',
   )

# =====================================================================
# 8. 帮助
# =====================================================================
# 6.5 据点产出 -> 团队点数 / 基地商店（0.9.9.11alpha 全量覆盖版）
# =====================================================================
fn('point/yield',
   '# 据点每秒给归属方加团队点数：档位越高越值钱（0 档 1 点/秒 ... 5 档 12 点/秒）',
   'scoreboard players set #pp mw_tmp 0',
   'execute if score @s mw_loot matches 0 run scoreboard players set #pp mw_tmp 1',
   'execute if score @s mw_loot matches 1 run scoreboard players set #pp mw_tmp 2',
   'execute if score @s mw_loot matches 2 run scoreboard players set #pp mw_tmp 4',
   'execute if score @s mw_loot matches 3 run scoreboard players set #pp mw_tmp 3',
   'execute if score @s mw_loot matches 4 run scoreboard players set #pp mw_tmp 6',
   'execute if score @s mw_loot matches 5.. run scoreboard players set #pp mw_tmp 12',
   '# 按本方在线人数成倍放大：#pr/#pb = 基础值 x 本方人数',
   'scoreboard players set #pr mw_tmp 0',
   'scoreboard players set #pb mw_tmp 0',
   'execute if score @s mw_own matches 1 run scoreboard players operation #pr mw_tmp = #pp mw_tmp',
   'execute if score @s mw_own matches 1 run scoreboard players operation #pr mw_tmp *= #pn_r mw_state',
   'execute if score @s mw_own matches 2 run scoreboard players operation #pb mw_tmp = #pp mw_tmp',
   'execute if score @s mw_own matches 2 run scoreboard players operation #pb mw_tmp *= #pn_b mw_state',
   'execute if score @s mw_own matches 1 run scoreboard players operation #pt_r mw_state += #pr mw_tmp',
   'execute if score @s mw_own matches 2 run scoreboard players operation #pt_b mw_state += #pb mw_tmp',
   )

fn('shop/pay',
   '# 通用结算：判队伍与点数，够就扣，成功置 #ok=1',
   'scoreboard players set #ok mw_state 0',
   'execute if entity @s[team=red] if score #pt_r mw_state >= #price mw_state run scoreboard players set #ok mw_state 1',
   'execute if entity @s[team=blue] if score #pt_b mw_state >= #price mw_state run scoreboard players set #ok mw_state 1',
   'execute if score #ok mw_state matches 1 if entity @s[team=red] run scoreboard players operation #pt_r mw_state -= #price mw_state',
   'execute if score #ok mw_state matches 1 if entity @s[team=blue] run scoreboard players operation #pt_b mw_state -= #price mw_state',
   'execute if score #ok mw_state matches 1 run playsound minecraft:block.note_block.pling master @s ~ ~ ~ 1 1.4',
   'execute if score #ok mw_state matches 0 run playsound minecraft:block.note_block.bass master @s ~ ~ ~ 1 0.8',
   )

# (页, 显示名, 价格, 类型 i=物品 v=载具, 物品短 id, 数量)
SHOP = [
    (1, '手枪弹药 x32', 30, 'i', 'handgun_ammo', 32),
    (1, '步枪弹药 x32', 45, 'i', 'rifle_ammo', 32),
    (1, '箭矢 x32', 30, 'i', 'minecraft:arrow', 32),
    (1, '霰弹 x16', 40, 'i', 'shotgun_ammo', 16),
    (1, '狙击弹 x16', 60, 'i', 'sniper_ammo', 16),
    (1, '重型弹药 x8', 75, 'i', 'heavy_ammo', 8),
    (1, '盒装手枪弹药', 110, 'i', 'handgun_ammo_box', 1),
    (1, '盒装步枪弹药', 150, 'i', 'rifle_ammo_box', 1),
    (1, '盒装霰弹', 130, 'i', 'shotgun_ammo_box', 1),
    (1, '盒装狙击弹', 200, 'i', 'sniper_ammo_box', 1),
    (2, '小口径穿甲弹 x8', 50, 'i', 'small_shell_ap', 8),
    (2, '小口径高爆弹 x8', 60, 'i', 'small_shell_he', 8),
    (2, '小口径葡萄弹 x8', 45, 'i', 'small_shell_gs', 8),
    (2, '小口径对空弹 x8', 60, 'i', 'small_shell_aa', 8),
    (2, '中口径穿甲弹 x8', 110, 'i', 'medium_shell_ap', 8),
    (2, '中口径高爆弹 x8', 130, 'i', 'medium_shell_he', 8),
    (2, '中口径葡萄弹 x8', 95, 'i', 'medium_shell_gs', 8),
    (2, '中口径对空弹 x8', 130, 'i', 'medium_shell_aa', 8),
    (2, '大口径穿甲弹 x4', 240, 'i', 'large_shell_ap', 4),
    (2, '大口径高爆弹 x4', 280, 'i', 'large_shell_he', 4),
    (2, '大口径葡萄弹 x4', 200, 'i', 'large_shell_gs', 4),
    (2, '大口径白磷弹 x4', 320, 'i', 'large_shell_wp', 4),
    (2, '大口径集束弹 x4', 300, 'i', 'large_shell_cm', 4),
    (2, 'RPG 破甲火箭 x4', 100, 'i', 'rpg_rocket_standard', 4),
    (2, 'RPG 温压火箭 x4', 140, 'i', 'rpg_rocket_tbg', 4),
    (2, '小口径火箭弹 x8', 80, 'i', 'small_rocket', 8),
    (2, '中口径穿甲火箭 x4', 160, 'i', 'medium_rocket_ap', 4),
    (2, '中口径高爆火箭 x4', 180, 'i', 'medium_rocket_he', 4),
    (2, '中口径集束火箭 x4', 140, 'i', 'medium_rocket_cm', 4),
    (3, '中型对地导弹 x2', 400, 'i', 'medium_anti_ground_missile', 2),
    (3, '大型对地导弹 x2', 800, 'i', 'large_anti_ground_missile', 2),
    (3, '超大型对地导弹 x1', 800, 'i', 'extra_large_anti_ground_missile', 1),
    (3, '中型对空导弹 x4', 300, 'i', 'medium_anti_air_missile', 4),
    (3, '大型对空导弹 x4', 600, 'i', 'large_anti_air_missile', 4),
    (3, '标枪导弹 x2', 400, 'i', 'javelin_missile', 2),
    (3, '小型航空炸弹 x4', 250, 'i', 'small_aerial_bomb', 4),
    (3, '中型航空炸弹 x2', 500, 'i', 'medium_aerial_bomb', 2),
    (3, '大型航空炸弹 x1', 500, 'i', 'large_aerial_bomb', 1),
    (3, '飞行器干扰弹 x16', 100, 'i', 'flying_flare_ammo', 16),
    (3, '载具烟幕弹 x16', 200, 'i', 'vehicle_smoke_ammo', 16),
    (3, '迫击炮弹 x8', 120, 'i', 'mortar_shell', 8),
    (3, '迫击炮烟雾弹 x8', 100, 'i', 'mortar_shell_smoke', 8),
    (3, '迫击炮白磷弹 x8', 160, 'i', 'mortar_shell_wp', 8),
    (3, '药水炮弹 x4', 200, 'i', 'potion_mortar_shell', 4),
    (3, '40mm 枪榴弹 x8', 90, 'i', 'grenade_40mm', 8),
    (4, 'M67 手榴弹 x4', 60, 'i', 'hand_grenade', 4),
    (4, 'RGO 手榴弹 x4', 70, 'i', 'rgo_grenade', 4),
    (4, 'M18 烟雾弹 x4', 50, 'i', 'm18_smoke_grenade', 4),
    (4, 'C4 炸药 x1', 150, 'i', 'c4_bomb', 1),
    (4, 'C4 炸药 x1（遥控起爆）', 200, 'n', 'superbwarfare:c4_bomb{Control:1b}', 1),
    (4, '阔剑地雷 x2', 100, 'i', 'claymore_mine', 2),
    (4, 'BLU-43 蝴蝶雷 x4', 90, 'i', 'blu_43_mine', 4),
    (4, 'TM-62 反坦克雷 x1', 180, 'i', 'tm_62', 1),
    (4, 'PTKM-1R 反坦克雷 x1', 200, 'i', 'ptkm_1r', 1),
    (4, '突刺爆雷 x2', 120, 'i', 'lunge_mine', 2),
    (4, '医疗包 x2', 80, 'i', 'medical_kit', 2),
    (4, '防弹插板 x4', 100, 'i', 'armor_plate', 4),
    (4, '沙袋 x16', 40, 'i', 'sandbag', 16),
    (4, '铁丝网 x8', 50, 'i', 'barbed_wire', 8),
    (4, '龙牙 x8', 60, 'i', 'dragon_teeth', 8),
    (4, '防坦克障碍 x4', 80, 'i', 'edd', 4),
    (5, '格洛克17', 200, 'i', 'glock_17', 1),
    (5, 'M1911', 220, 'i', 'm_1911', 1),
    (5, 'MP-443', 220, 'i', 'mp_443', 1),
    (5, '格洛克18', 260, 'i', 'glock_18', 1),
    (5, '泰瑟枪', 300, 'i', 'taser', 1),
    (5, '马林1894', 320, 'i', 'marlin', 1),
    (5, '猎枪', 340, 'i', 'hunting_rifle', 1),
    (5, 'MP5', 420, 'i', 'mp_5', 1),
    (5, '短剑冲锋枪', 480, 'i', 'vector', 1),
    (5, 'KAR-98K', 400, 'i', 'k_98', 1),
    (5, '莫辛纳甘', 380, 'i', 'mosin_nagant', 1),
    (5, 'SKS', 500, 'i', 'sks', 1),
    (5, 'M870', 620, 'i', 'm_870', 1),
    (5, 'AA-12', 900, 'i', 'aa_12', 1),
    (5, '名铳·安倍彻', 500, 'i', 'homemade_shotgun', 1),
    (5, 'M79 榴弹发射器', 700, 'i', 'm_79', 1),
    (6, 'AK-47', 750, 'i', 'ak_47', 1),
    (6, 'M4A1', 800, 'i', 'm_4', 1),
    (6, 'AK-12', 850, 'i', 'ak_12', 1),
    (6, 'Hk-416', 900, 'i', 'hk_416', 1),
    (6, '95-1式', 820, 'i', 'qbz_95', 1),
    (6, 'QBZ-191', 950, 'i', 'qbz_191', 1),
    (6, 'MK-14EBR', 1000, 'i', 'mk_14', 1),
    (6, 'RPK', 1100, 'i', 'rpk', 1),
    (6, 'M2HB', 1200, 'i', 'm_2_hb', 1),
    (6, 'M60', 1300, 'i', 'm_60', 1),
    (6, 'M134 加特林', 2600, 'i', 'minigun', 1),
    (6, 'SVD', 1200, 'i', 'svd', 1),
    (6, 'M98B', 1400, 'i', 'm_98b', 1),
    (6, 'AWM', 1600, 'i', 'awm', 1),
    (6, '哨兵狙击', 1800, 'i', 'sentinel', 1),
    (6, 'NTW-20', 2400, 'i', 'ntw_20', 1),
    (6, '阴险', 2000, 'i', 'insidious', 1),
    (6, '专注轻机枪', 2200, 'i', 'devotion', 1),
    (6, 'BOCEK 复合弓', 400, 'i', 'bocek', 1),
    (6, 'RPG-7', 1000, 'i', 'rpg', 1),
    (6, 'IGLA-9K38', 1600, 'i', 'igla_9k38', 1),
    (6, '标枪发射器', 3000, 'i', 'javelin', 1),
    (6, 'QL-1031 轻岚', 3000, 'i', 'ql_1031', 1),
    (6, '夕雾花', 3200, 'i', 'trachelium', 1),
    (6, '二次灾变', 3400, 'i', 'secondary_cataclysm', 1),
    (7, '轮椅', 100, 'v', 'wheel_chair', 1),
    (7, '皮卡车', 500, 'v', 'sodayo_pick_up', 1),
    (7, '皮卡(重机枪)', 900, 'v', 'sodayo_pick_up_hmg', 1),
    (7, '皮卡(火箭炮)', 1200, 'v', 'sodayo_pick_up_rocket', 1),
    (7, '皮卡(陶氏)', 1500, 'v', 'sodayo_pick_up_tow', 1),
    (7, '泥头车', 600, 'v', 'truck', 1),
    (7, '快艇', 700, 'v', 'speedboat', 1),
    (7, '迷你快艇', 400, 'v', 'tiny_speedboat', 1),
    (7, '陶式反坦克车', 1400, 'v', 'tow', 1),
    (7, '波能塔', 2600, 'v', 'waveforce_tower', 1),
    (7, '激光防御塔', 3000, 'v', 'laser_tower', 1),
    (7, '歼灭者能量炮', 3200, 'v', 'annihilator', 1),
    (8, 'LAV-150', 2000, 'v', 'lav_150', 1),
    (8, 'LAV-25', 2200, 'v', 'lav_25', 1),
    (8, 'LAV-AD 防空车', 2400, 'v', 'lav_ad', 1),
    (8, 'BMP-2', 2400, 'v', 'bmp_2', 1),
    (8, 'M2 布拉德利', 2600, 'v', 'bradley', 1),
    (8, 'T-90A', 5200, 'v', 't_90a', 1),
    (8, 'M1A2', 5600, 'v', 'm_1a_2', 1),
    (8, 'ZTZ-99A', 5600, 'v', 'ztz_99a', 1),
    (8, 'YX-100', 4800, 'v', 'yx_100', 1),
    (8, 'PLZ-05', 4200, 'v', 'plz_05', 1),
    (8, 'FH-77BW', 3800, 'v', 'fh_77bw', 1),
    (8, '光棱坦克', 4200, 'v', 'prism_tank', 1),
    (8, '63式火箭炮', 2600, 'v', 'type_63', 1),
    (8, 'BL-132', 3400, 'v', 'bl_132', 1),
    (8, 'Mk42', 3000, 'v', 'mk_42', 1),
    (8, 'Mle1934', 3000, 'v', 'mle_1934', 1),
    (8, 'H/PJ-11', 3600, 'v', 'hpj_11', 1),
    (9, 'A-10 雷电II', 8000, 'v', 'a_10a', 1),
    (9, 'AC-130H 空中炮艇', 7000, 'v', 'ac_130h', 1),
    (9, 'AH-6 小鸟', 3600, 'v', 'ah_6', 1),
    (9, 'Mi-28', 4200, 'v', 'mi_28', 1),
    (9, 'Ju-87 斯图卡', 5200, 'v', 'ju_87', 1),
    (9, '基洛夫空艇', 6000, 'v', 'kirov', 1),
    (9, 'KV-16 幽灵', 6500, 'v', 'kv_16', 1),
    (9, '汤姆 F6F', 2400, 'v', 'tom_6', 1),
    (9, '飞羊羊', 300, 'v', 'air_sheep', 1),
    (10, '俄罗斯6B43胸甲', 400, 'i', 'ru_chest_6b43', 1),
    (10, '俄罗斯6B47头盔', 250, 'i', 'ru_helmet_6b47', 1),
    (10, '美制IOTV胸甲', 400, 'i', 'us_chest_iotv', 1),
    (10, '美制PASGT头盔', 250, 'i', 'us_helmet_pasgt', 1),
    (10, '德国M35头盔', 150, 'i', 'ge_helmet_m_35', 1),
    (10, '热成像护目镜', 600, 'i', 'thermal_imaging_goggles', 1),
    (10, '降落伞', 200, 'i', 'parachute', 1),
    (10, '敌我识别装置', 250, 'i', 'iff', 1),
    (10, '弹药盒', 150, 'i', 'ammo_box', 1),
    (10, '维修工具', 300, 'i', 'repair_tool', 1),
    (10, '军刀', 150, 'i', 'knife', 1),
    (10, '工兵铲', 200, 'i', 'military_shovel', 1),
    (10, '撬棍', 200, 'i', 'crowbar', 1),
    (11, '迫击炮部署器', 900, 'i', 'mortar_deployer', 1),
    (11, '标靶', 100, 'i', 'target_deployer', 1),
    (11, '射击诸元', 250, 'i', 'firing_parameters', 1),
    (11, '火力指示器', 200, 'i', 'artillery_indicator', 1),
    (11, '排爆器', 150, 'i', 'defuser', 1),
    (11, '起爆器', 150, 'i', 'detonator', 1),
    (11, '车钥匙', 200, 'i', 'vehicle_key', 1),
    (11, '载具重置套件', 300, 'i', 'vehicle_reset_kit', 1),
    (11, '无人机', 900, 'i', 'drone', 1),
    (11, '遥控器', 400, 'i', 'monitor', 1),
    (11, '牵引杆', 200, 'i', 'tow_bar', 1),
    (11, '拖绳', 200, 'i', 'towline', 1),
    (12, '穿甲弹', 300, 'i', 'ap_bullet', 1),
    (12, '海王弹', 250, 'i', 'aqua_bullet', 1),
    (12, '刀片弹', 280, 'i', 'blade_bullet', 1),
    (12, '丘比特之箭', 200, 'i', 'cupid_arrow', 1),
    (12, '爆炸子弹', 350, 'i', 'he_bullet', 1),
    (12, '燃烧弹', 320, 'i', 'incendiary_bullet', 1),
    (12, '空尖弹', 260, 'i', 'jhp_bullet', 1),
    (12, '延长导线', 150, 'i', 'longer_wire', 1),
    (12, '微型导弹', 380, 'i', 'micro_missile', 1),
    (12, '磷火弹', 400, 'i', 'phosphorus_flame_bullet', 1),
    (12, '淬毒弹', 220, 'i', 'poisonous_bullet', 1),
    (12, '镇暴弹', 300, 'i', 'riot_bullet', 1),
    (12, '银弹', 200, 'i', 'silver_bullet', 1),
    (13, '脑洞大开', 700, 'i', 'brain_storm', 1),
    (13, '亡命之徒', 600, 'i', 'desperado', 1),
    (13, '先礼后兵', 500, 'i', 'fair_means', 1),
    (13, '萤火虫', 550, 'i', 'firefly', 1),
    (13, '直击要害', 450, 'i', 'gutshot_straight', 1),
    (13, '死亡寻觅者', 600, 'i', 'head_seeker', 1),
    (13, '高强度弹药储备', 500, 'i', 'high_impact_reserves', 1),
    (13, '杀戮弹匣', 650, 'i', 'kill_clip', 1),
    (13, '击杀记录', 550, 'i', 'killing_tally', 1),
    (13, '宏伟之嚎', 700, 'i', 'magnificent_howl', 1),
    (13, '怪物猎人', 400, 'i', 'monster_hunter', 1),
    (13, '雪上加霜', 500, 'i', 'one_two_punch', 1),
    (13, '勿移视', 450, 'i', 'target_lock', 1),
    (13, '电压过载', 600, 'i', 'volt_overload', 1),
    (13, '斩首武器', 800, 'i', 'vorpal_weapon', 1),
    (13, '背包连弹夹', 500, 'i', 'backpack_linked_magazine', 1),
    (13, '光照无影', 400, 'i', 'cast_no_shadows', 1),
    (13, '急切刀锋', 450, 'i', 'eager_edge', 1),
    (13, '役医师', 400, 'i', 'field_doctor', 1),
    (13, '事不过四', 500, 'i', 'fourth_times_charm', 1),
    (13, '治疗弹匣', 450, 'i', 'heal_clip', 1),
    (13, '强效冷却器', 400, 'i', 'powerful_cooler', 1),
    (13, '再生', 450, 'i', 'regeneration', 1),
    (13, '维持生计', 400, 'i', 'subsistence', 1),
    (13, '涡轮增压器', 500, 'i', 'turbo_charger', 1),
    (14, '载具装配台', 800, 'i', 'vehicle_assembling_table', 1),
    (14, '枪械重塑台', 600, 'i', 'reforging_table', 1),
    (14, '充电站', 700, 'i', 'charging_station', 1),
    (14, '卓越物品接口', 900, 'i', 'superb_item_interface', 1),
    (14, 'FuMO25 火控雷达', 1200, 'i', 'fumo_25', 1),
    (14, '弹射台', 600, 'i', 'jump_pad', 1),
    (14, '单兵战术终端', 1000, 'i', 'tactical_terminal', 1),
    (15, '煤 ×16', 40, 'i', 'minecraft:coal', 16),
    (15, '面包 ×16', 40, 'i', 'minecraft:bread', 16),
    (15, '熟牛肉 ×8', 60, 'i', 'minecraft:cooked_beef', 8),
    (15, '原木 ×16', 50, 'i', 'minecraft:oak_log', 16),
    (15, '铁锭 ×16', 60, 'i', 'minecraft:iron_ingot', 16),
    (15, '金锭 ×8', 90, 'i', 'minecraft:gold_ingot', 8),
    (15, '钻石 ×4', 300, 'i', 'minecraft:diamond', 4),
    (15, '下界合金锭 ×1', 1100, 'i', 'minecraft:netherite_ingot', 1),
    (15, '圆石 ×64', 40, 'i', 'minecraft:cobblestone', 64),
    (15, '橡木木板 ×64', 60, 'i', 'minecraft:oak_planks', 64),
    (15, '黑曜石 ×8', 150, 'i', 'minecraft:obsidian', 8),
    (15, '金苹果 ×4', 200, 'i', 'minecraft:golden_apple', 4),
    (15, '末影珍珠 ×4', 150, 'i', 'minecraft:ender_pearl', 4),
    (15, '大型电池组（满电）', 600, 'n', 'superbwarfare:large_battery_pack{Energy:20000000}', 1),
    (15, '铁块 ×8', 270, 'i', 'minecraft:iron_block', 8),
]

SELL_TRIG = 38          # 回收背包按钮的触发号（39 是查点数）
SELL_NUM = 7            # 回收价 = 售价 x SELL_NUM / SELL_DEN（7/10 = 七折）
SELL_DEN = 10
SELL_ONE_BASE = 2000    # 指定物品回收：2000 + 商品序号

# ---- 外部价格表（可选覆盖）：改 shop_prices.json 后重新运行 build_mod.py 即可生效 ----
PRICE_FILE = os.path.join(HERE, 'shop_prices.json')

if os.path.isfile(PRICE_FILE):
    try:
        _cfg = json.loads(io.open(PRICE_FILE, encoding='utf-8').read())
    except Exception as _e:
        print('WARN: shop_prices.json parse failed, use defaults: %s' % _e)
        _cfg = {}
    if not isinstance(_cfg, dict):
        print('WARN: shop_prices.json must be an object, use defaults')
        _cfg = {}
    if 'sell_ratio' in _cfg:
        try:
            _r = float(_cfg['sell_ratio'])
            if 0.0 <= _r <= 1.0:
                SELL_NUM, SELL_DEN = int(round(_r * 1000)), 1000
        except Exception:
            print('WARN: sell_ratio is not a number in 0..1, keep %d/%d' % (SELL_NUM, SELL_DEN))
    _pr = _cfg.get('prices') or {}
    if isinstance(_pr, dict):
        _byid = dict((e[4], k) for k, e in enumerate(SHOP))
        _byname = dict((e[1], k) for k, e in enumerate(SHOP))
        _n_hit = 0
        for _key, _val in list(_pr.items()):
            _ix = _byid.get(_key)
            if _ix is None:
                _ix = _byname.get(_key)
            if _ix is None:
                print('WARN: %r not in shop, ignored' % (_key,))
                continue
            try:
                _np = max(0, int(_val))
            except Exception:
                print('WARN: price of %r is not an int, ignored' % (_key,))
                continue
            _pg, _lb, _op, _kd, _pl, _cn = SHOP[_ix]
            SHOP[_ix] = (_pg, _lb, _np, _kd, _pl, _cn)
            _n_hit += 1
        print('prices: applied %d overrides from shop_prices.json' % _n_hit)
else:
    _seed = {
        '_readme': 'edit the numbers below to change shop prices, then run build_mod.py again. Key can be item id or the shop label. sell_ratio is the buyback ratio, 0.7 = 70%.',
        'sell_ratio': 0.7,
        'prices': dict((e[4], e[2]) for e in SHOP),
    }
    io.open(PRICE_FILE, 'w', encoding='utf-8', newline='\n').write(
        json.dumps(_seed, ensure_ascii=False, indent=2) + '\n')
    print('seed: wrote shop_prices.json with %d prices' % len(_seed['prices']))

SHOP_PAGES = {
    1: '弹药', 2: '炮弹与火箭', 3: '导弹与航弹', 4: '投掷物与地雷',
    5: '轻武器', 6: '重武器', 7: '载具 · 轻型', 8: '载具 · 装甲',
    9: '载具 · 空中', 10: '装备', 11: '工具与杂项', 12: '弹药类强化',
    13: '伤害与功能强化', 14: '工作台', 15: '物资与建材',
}
PAGES = len(SHOP_PAGES)
FIRST_PAGE_TRIG = 40
CLOSE_TRIG = FIRST_PAGE_TRIG + PAGES
POINTS_TRIG = 39
BUY_BASE = 1000

NO_SELL = {'glock_17'}   # 不参与回收：初始/复活白送，能回收就是刷钱口子

IDX = dict((i, e) for i, e in enumerate(SHOP, start=1))

# ---- shop/buy ----
_bl = ['# #item = 触发号 - 1000（由 shop/route 换算好），这里查价、扣费、发货',
       'scoreboard players set #price mw_state 0']
for _i, (_pg, _lb, _pr, _kd, _pl, _cn) in IDX.items():
    _bl.append('execute if score #item mw_state matches %d run scoreboard players set #price mw_state %d' % (_i, _pr))
_bl.append('function %s:shop/pay' % NS)
for _i, (_pg, _lb, _pr, _kd, _pl, _cn) in IDX.items():
    _fid = _pl if ':' in _pl else 'superbwarfare:' + _pl
    if _kd in ('i', 'n'):
        _bl.append('execute if score #ok mw_state matches 1 if score #item mw_state matches %d run give @s %s %d' % (_i, _fid, _cn))
    else:
        _bl.append('execute if score #ok mw_state matches 1 if score #item mw_state matches %d at @s run summon %s ~ ~1 ~' % (_i, _fid))
_bl.append('execute if score #ok mw_state matches 1 run tellraw @s [{"text":"[\\u5546\\u5e97] ","color":"gold"},{"text":"\\u5df2\\u5151\\u6362\\uff0c\\u8bf7\\u67e5\\u770b\\u80cc\\u5305\\uff08\\u8f7d\\u5177\\u5728\\u4f60\\u811a\\u4e0b\\uff09","color":"green"}]')
_bl.append('execute if score #ok mw_state matches 0 run tellraw @s [{"text":"[\\u5546\\u5e97] ","color":"gold"},{"text":"\\u70b9\\u6570\\u4e0d\\u591f\\uff0c\\u6216\\u4f60\\u8fd8\\u6ca1\\u9009\\u8fb9","color":"red"}]')
fn('shop/buy', *_bl)

fn('shop/route',
   'scoreboard players operation #item mw_state = @s mw_menu',
   'scoreboard players remove #item mw_state %d' % BUY_BASE,
   'function %s:shop/buy' % NS,
   )

fn('shop/points',
   'tellraw @s [{"text":"[\\u5546\\u5e97] ","color":"gold"},{"text":"\\u7ea2\\u65b9\\u70b9\\u6570 ","color":"red"},{"score":{"name":"#pt_r","objective":"mw_state"},"color":"red"},{"text":"   \\u84dd\\u65b9\\u70b9\\u6570 ","color":"blue"},{"score":{"name":"#pt_b","objective":"mw_state"},"color":"blue"}]',
   'playsound minecraft:block.note_block.pling master @s ~ ~ ~ 1 1.6',
   )



def _nav(_page):
    L1, L2 = [], []
    for _p in range(1, PAGES + 1):
        _c = 'gold' if _p == _page else 'gray'
        _pgname = SHOP_PAGES[_p]
        _cell = '{"text":" [%d] ","color":"%s","clickEvent":{"action":"run_command","value":"/trigger mw_menu set %d"},"hoverEvent":{"action":"show_text","value":"%s"}}' % (
            _p, _c, FIRST_PAGE_TRIG + _p - 1, _pgname)
        (L1 if _p <= 7 else L2).append(_cell)
    L2.append('{"text":"  [ \\u8fd4\\u56de ]","color":"white","clickEvent":{"action":"run_command","value":"/trigger mw_menu set %d"}}' % CLOSE_TRIG)
    return L1, L2


def _page(_n):
    out = ['scoreboard players set @s mw_shop %d' % _n,
           'tellraw @s [{"text":""}]',
           'tellraw @s [{"text":"     \\u57fa\\u5730\\u5546\\u5e97 \\u00b7 %s","color":"gold","bold":true}]' % SHOP_PAGES[_n],
           'tellraw @s [{"text":"  \\u56e2\\u961f\\u70b9\\u6570\\uff1a\\u7ea2 ","color":"gray"},{"score":{"name":"#pt_r","objective":"mw_state"},"color":"red"},{"text":"    \\u84dd ","color":"gray"},{"score":{"name":"#pt_b","objective":"mw_state"},"color":"blue"}]',
           'tellraw @s [{"text":"  \\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500","color":"dark_gray"}]']
    for _i, (pg, lb, pr, kd, pl, cn) in IDX.items():
        if pg != _n:
            continue
        _rb = 'tellraw @s [{"text":"   [ %s ]","color":"aqua","clickEvent":{"action":"run_command","value":"/trigger mw_menu set %d"},"hoverEvent":{"action":"show_text","value":"\u82b1\u8d39 %d \u70b9"}},{"text":"  %d \u70b9","color":"yellow"}' % (lb, BUY_BASE + _i, pr, pr)
        _rb += ']'
        out.append(_rb)
    L1, L2 = _nav(_n)
    out.append('tellraw @s [{"text":"  \\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500\\u2500","color":"dark_gray"}]')
    out.append('tellraw @s [{"text":"  "},%s]' % ','.join(L1))
    out.append('tellraw @s [{"text":"  "},%s]' % ','.join(L2))
    out.append('tellraw @s [{"text":"  "}]')
    out.append('tellraw @s [{"text":"  \\u70b9\\u6570\\u6765\\u81ea\\u636e\\u70b9\\uff1a\\u5360\\u4f4f\\u8d8a\\u9760\\u8fd1\\u4e2d\\u5fc3\\u7684\\u636e\\u70b9\\uff0c\\u6bcf\\u79d2\\u7ed9\\u7684\\u70b9\\u6570\\u8d8a\\u591a","color":"dark_gray"}]')
    return out


for _n in range(1, PAGES + 1):
    fn('shop/p%d' % _n, *_page(_n))

_dl = []
for _n in range(1, PAGES + 1):
    _dl.append('execute if score @s mw_shop matches %d run function %s:shop/p%d' % (_n, NS, _n))
fn('shop/draw', *_dl)

_ol = ['# 40..54 = 打开第 1..15 页（55 = 返回）', 'scoreboard players set @s mw_shop 0']
for _n in range(1, PAGES + 1):
    _ol.append('execute if score @s mw_menu matches %d run scoreboard players set @s mw_shop %d' % (FIRST_PAGE_TRIG + _n - 1, _n))
_ol.append('function %s:shop/draw' % NS)
fn('shop/open', *_ol)


fn('help',
   'tellraw @s [{"text":"\u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2557","color":"dark_gray"}]',
   'tellraw @s [{"text":"       \u73b0\u4ee3\u6218\u4e89\uff1a\u6218\u5c40\u7cfb\u7edf","color":"gold","bold":true}]',
   'tellraw @s [{"text":"\u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d","color":"dark_gray"}]',
   'tellraw @s [{"text":"\u3010\u600e\u4e48\u73a9\u3011","color":"yellow"}]',
   'tellraw @s [{"text":"  1. \u5148\u9009\u8fb9\uff08\u7ea2/\u84dd\uff09\uff0c\u53cc\u65b9\u5404\u81ea\u4ece\u57fa\u5730\u51fa\u53d1","color":"gray"}]',
   'tellraw @s [{"text":"  2. \u8d70\u5230\u4e2d\u95f4\u7684\u636e\u70b9\uff0c\u5728\u5708\u91cc\u5f85\u7740\u5c31\u884c\uff0c\u4e0d\u7528\u6309\u952e","color":"gray"}]',
   'tellraw @s [{"text":"  3. \u5360\u4e0b\u636e\u70b9\u4f1a\u6301\u7eed\u7ed9\u56e2\u961f\u70b9\u6570\uff08\u8d8a\u9760\u8fd1\u4e2d\u5fc3\u6bcf\u79d2\u7ed9\u5f97\u8d8a\u591a\uff09\uff0c\u56de\u57fa\u5730\u7528\u70b9\u6570\u5151\u6362\u88c5\u5907","color":"gray"}]',
   'tellraw @s [{"text":"  \u4eba\u6570\u52a0\u6210\uff1a\u636e\u70b9\u4ea7\u51fa\u4e0e\u57fa\u5730\u4f4e\u4fdd\u90fd\u6309\u672c\u65b9\u5728\u7ebf\u4eba\u6570\u6210\u500d\u653e\u5927\uff081 \u4eba = 1 \u500d\uff0c2 \u4eba = 2 \u500d\uff09","color":"gray"}]',
   'tellraw @s [{"text":"  4. 拆掉敌方水晶（钻石块）就赢；开局 ","color":"gray"},{"text":"%d 秒内水晶无敌","color":"yellow"},{"text":"，挖了会立刻补回","color":"gray"}]' % CRYSTAL_PROTECT,
   'tellraw @s [{"text":"\u3010\u89c4\u5219\u3011","color":"yellow"}]',
   'tellraw @s [{"text":"  \u5355\u65b9\u72ec\u5360 %d \u79d2 = \u5360\u9886\uff1b\u5360\u9886\u540e %d \u79d2\u5185\u8c01\u4e5f\u593a\u4e0d\u8d70" ,"color":"gray"}]' % (CAPTURE, PROTECT),
   'tellraw @s [{"text":"  \u6b7b\u4ea1\u4f1a\u6389\u843d\u7269\u54c1\uff1b\u4e16\u754c\u91cc\u4e0d\u4f1a\u751f\u6210\u4efb\u4f55\u751f\u7269\uff08\u6751\u6c11\u3001\u52a8\u7269\u3001\u602a\u7269\u4e00\u5f8b\u6e05\u6389\uff09","color":"gray"}]',
   'tellraw @s [{"text":"  紫水晶碎片只能用点数买（商店第 15 页），据点不再产出","color":"gray"}]',
   'tellraw @s [{"text":"  要中止/重开：点【中止战局】或【重开一局】发起投票，","color":"gray"}]',
   'tellraw @s [{"text":"  过半同意且房主同意才会执行（45 秒内表决）","color":"gray"}]',
   'tellraw @s [{"text":"  \\u8fde\\u6740\\u5956\\u52b1\\uff1a3/5/7/10/15 \\u8fde\\u6740\\u989d\\u5916\\u7ed9\\u56e2\\u961f\\u70b9\\u6570\\uff08+60/+150/+300/+600/+1200\\uff09\\uff0c\\u6b7b\\u4ea1\\u5f52\\u96f6","color":"dark_aqua"}]',
   'tellraw @s [{"text":"  \u60ac\u8d4f\uff1a\u8fde\u6740\u8d8a\u9ad8\u7684\u4eba\u5934\u8d8a\u503c\u94b1\uff0c\u6bcf\u5c42\u8fde\u6740 40 \u70b9\uff08\u6740\u4e00\u4e2a 5 \u8fde\u6740\u7684\u654c\u4eba\uff0c\u5bf9\u9762\u56e2\u961f\u76f4\u63a5 +200 \u70b9\uff09","color":"light_purple"}],',
   'tellraw @s [{"text":"  \\u636e\\u70b9\\u4e0d\\u518d\\u6389\\u5b9e\\u7269\\uff0c\\u6539\\u4e3a\\u6bcf\\u79d2\\u7ed9\\u56e2\\u961f\\u70b9\\u6570\\uff1b\\u56de\\u57fa\\u5730\\u70b9 ","color":"gray"},{"text":"[ \\u57fa\\u5730\\u5546\\u5e97 ]","color":"gold","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 40"},"hoverEvent":{"action":"show_text","value":"15 \\u9875\\uff1a\\u5b50\\u5f39\\u3001\\u8f7d\\u5177\\u3001\\u5de5\\u4f5c\\u53f0\\u3001\\u7269\\u8d44\\u4e0e\\u5efa\\u6750"}},{"text":" \\u5151\\u6362","color":"gray"}]',
   'tellraw @s [{"text":"\u3010\u83dc\u5355\u3011","color":"yellow"},{"text":"  \u6309 J \u952e\u968f\u65f6\u6253\u5f00\u6218\u5c40\u9762\u677f\uff08\u53ef\u5728\u6309\u952e\u8bbe\u7f6e\u91cc\u6539\uff09","color":"gray"}]',
   'tellraw @s [{"text":"   [ \u6253\u5f00\u83dc\u5355 ]","color":"green","bold":true,"clickEvent":{"action":"run_command","value":"/trigger mw_menu set 13"},"hoverEvent":{"action":"show_text","value":"\u70b9\u6211\u6253\u5f00\u64cd\u4f5c\u9762\u677f"}}]',
   'tellraw @s [{"text":"\u3010\u7ba1\u7406\u5458\u3011","color":"yellow"},{"text":"  \u5e03\u666f\u4e0e\u5f00\u5c40\u90fd\u5df2\u6539\u6210\u70b9\u6309\u94ae\uff0c\u4e0d\u7528\u8bb0\u6307\u4ee4","color":"gray"}]',
   'tellraw @s [{"text":"   [ \u7ba1\u7406\u9762\u677f ]","color":"gold","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 16"},"hoverEvent":{"action":"show_text","value":"\u5e03\u666f/\u5f00\u5c40/\u91cd\u7f6e\uff08\u9700\u7ba1\u7406\u5458\u6743\u9650\uff09"}}]',
   )

# =====================================================================
# 9. 补配方
# =====================================================================
RECIPES = {
    'tactical_terminal': {
        "type": "minecraft:crafting_shaped",
        "pattern": ["ABA", "CDC", "AEA"],
        "key": {
            "A": {"item": "superbwarfare:steel_ingot"},
            "B": {"item": "minecraft:glass_pane"},
            "C": {"item": "minecraft:redstone"},
            "D": {"item": "superbwarfare:cell"},
            "E": {"item": "superbwarfare:copper_plate"},
        },
        "result": {"item": "superbwarfare:tactical_terminal", "count": 1},
    },
    'container': {
        "type": "minecraft:crafting_shaped",
        "pattern": ["AAA", "ABA", "AAA"],
        "key": {
            "A": {"item": "minecraft:iron_ingot"},
            "B": {"item": "minecraft:chest"},
        },
        "result": {"item": "superbwarfare:container", "count": 1},
    },
    'vehicle_deployer': {
        "type": "minecraft:crafting_shaped",
        "pattern": ["ABA", "CDC", "AEA"],
        "key": {
            "A": {"item": "superbwarfare:steel_block"},
            "B": {"item": "minecraft:observer"},
            "C": {"item": "superbwarfare:copper_plate"},
            "D": {"item": "superbwarfare:container"},
            "E": {"item": "superbwarfare:cell"},
        },
        "result": {"item": "superbwarfare:vehicle_deployer", "count": 1},
    },
    'steel_ingot_from_generator': {
        "type": "minecraft:crafting_shapeless",
        "ingredients": [
            {"item": "minecraft:iron_ingot"},
            {"item": "superbwarfare:coal_powder"},
        ],
        "result": {"item": "superbwarfare:steel_ingot", "count": 1},
    },
}

for rid, body in RECIPES.items():
    wj('data/%s/recipes/%s.json' % (NS, rid), body)
    # 配方书解锁
    result_item = body['result']['item']
    wj('data/%s/advancements/recipes/misc/%s.json' % (NS, rid), {
        "parent": "minecraft:recipes/root",
        "criteria": {
            "has_item": {
                "trigger": "minecraft:inventory_changed",
                "conditions": {"items": [{"items": [result_item]}]},
            }
        },
        "requirements": [["has_item"]],
        "rewards": {"recipes": ["%s:%s" % (NS, rid)]},
    })

# =====================================================================
# =====================================================================
# 9.5 图形化菜单（可点击的聊天栏按钮，玩家不用记任何指令）
#     · 玩家版：选边 / 看说明 / 再开菜单      ← 所有人都能用
#     · 管理版：布景 / 开局 / 重置 / 闸门     ← 只有管理员能打开
#     实现要点：/trigger 是唯一对非 OP 开放的写操作，
#     所以按钮全部走 trigger，普通玩家无法自己调用 /function。
# =====================================================================

_HEAD = [
    'tellraw @s [{"text":""}]',
    'tellraw @s [{"text":"     现代战争：战局系统","color":"gold","bold":true}]',
    'tellraw @s [{"text":"  ─────────────────────","color":"dark_gray"}]',
]

# 选边按钮（两种菜单共用）
_JOIN = [
    'tellraw @s [{"text":"【选边】","color":"yellow"},{"text":"  点击即可加入，可随时改","color":"gray"}]',
    'tellraw @s [{"text":"   [ 加入红方 ]","color":"red","bold":true,"clickEvent":{"action":"run_command","value":"/trigger mw_menu set 1"},"hoverEvent":{"action":"show_text","value":"点击加入红方"}},{"text":"        "},{"text":"[ 加入蓝方 ]","color":"blue","bold":true,"clickEvent":{"action":"run_command","value":"/trigger mw_menu set 2"},"hoverEvent":{"action":"show_text","value":"点击加入蓝方"}}]',
]

# 玩家版菜单
fn('menu/open',
   *_HEAD,
   *_JOIN,
   'tellraw @s [{"text":"   [ 一键布景（单人/测试） ]","color":"gold","bold":true,"clickEvent":{"action":"run_command","value":"/trigger mw_menu set 25"},"hoverEvent":{"action":"show_text","value":"脚下放红方水晶、+300 格外放蓝方水晶，然后自动布 5 座据点"}}]',
   'tellraw @s [{"text":"【开局】","color":"yellow"},{"text":"  双方各自设，不用告诉对方位置","color":"gray"}]',
   'tellraw @s [{"text":"   [ 设置我方水晶 ]","color":"light_purple","bold":true,"clickEvent":{"action":"run_command","value":"/trigger mw_menu set 21"},"hoverEvent":{"action":"show_text","value":"站在自家基地地面上点一下；只会设你所在那一队的水晶"}}]',
   'tellraw @s [{"text":"   [ 生成据点 ]","color":"light_purple","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 24"},"hoverEvent":{"action":"show_text","value":"两座水晶都设好后点这个，自动在中间摆 5 座据点塔"}}]',
   'tellraw @s [{"text":"   [ 开始战局 ]","color":"green","bold":true,"clickEvent":{"action":"run_command","value":"/trigger mw_menu set 22"},"hoverEvent":{"action":"show_text","value":"清背包/发装备/传送/关 OP，正式开始"}},{"text":"   "},{"text":"[ 中止战局 ]","color":"gray","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 23"},"hoverEvent":{"action":"show_text","value":"发起投票，需过半 + 房主同意"}}]',
   'tellraw @s [{"text":"   [ 重开一局 ]","color":"aqua","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 26"},"hoverEvent":{"action":"show_text","value":"发起投票：过半 + 房主同意后清空据点/水晶/计分"}}]',
   'tellraw @s [{"text":"   [ 基地商店 ]","color":"gold","bold":true,"clickEvent":{"action":"run_command","value":"/trigger mw_menu set 40"},"hoverEvent":{"action":"show_text","value":"用团队点数换弹药、枪械、载具"}},{"text":"   "},{"text":"[ 我的点数 ]","color":"yellow","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 39"},"hoverEvent":{"action":"show_text","value":"查看红蓝双方点数"}}]',
   'tellraw @s [{"text":"【说明】","color":"yellow"}]',
   'tellraw @s [{"text":"   [ 玩法说明 ]","color":"white","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 11"},"hoverEvent":{"action":"show_text","value":"查看规则与流程"}},{"text":"   "},{"text":"[ 关闭面板 ]","color":"aqua","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 55"},"hoverEvent":{"action":"show_text","value":"关掉这块聊天面板"}}]',
   'tellraw @s [{"text":"  ─────────────────────","color":"dark_gray"}]',
   )

# 管理版菜单：进门前先打 mw.admin 标签（只有能执行 /function 的人才能进）
fn('menu/admin/tag',
   'tag @s add mw.admin',
   )

fn('menu/admin',
   'function %s:menu/admin/tag' % NS,
   'scoreboard players enable @s mw_menu',
   *_HEAD,
   *_JOIN,
   'tellraw @s [{"text":"【战局】","color":"yellow"},{"text":"  点一下就跑，不用记指令","color":"gray"}]',
   'tellraw @s [{"text":"   [ 开始战局 ]","color":"green","bold":true,"clickEvent":{"action":"run_command","value":"/trigger mw_menu set 3"},"hoverEvent":{"action":"show_text","value":"切生存/清背包/发物资/传送/关OP"}},{"text":"   "},{"text":"[ 中止战局 ]","color":"gray","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 4"},"hoverEvent":{"action":"show_text","value":"发起投票：过半同意 + 房主同意才中止"}},{"text":"   "},{"text":"[ 重置据点 ]","color":"aqua","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 5"},"hoverEvent":{"action":"show_text","value":"所有据点归零为中立"}}]',
   'tellraw @s [{"text":"【布景】","color":"yellow"},{"text":"  先站到位置上，再点对应按钮","color":"gray"}]',
   'tellraw @s [{"text":"   [ 设红方水晶 ]","color":"red","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 7"},"hoverEvent":{"action":"show_text","value":"在你脚下生成红方水晶与出生点"}},{"text":"   "},{"text":"[ 设蓝方水晶 ]","color":"blue","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 8"},"hoverEvent":{"action":"show_text","value":"在你脚下生成蓝方水晶与出生点"}}]',
   'tellraw @s [{"text":"   [ 自动布点 ]","color":"light_purple","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 6"},"hoverEvent":{"action":"show_text","value":"在两座水晶之间自动生成据点"}},{"text":"   "},{"text":"[ 手动补点 ]","color":"light_purple","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 12"},"hoverEvent":{"action":"show_text","value":"在你脚下额外补一个据点"}},{"text":"   "},{"text":"[ 清空据点 ]","color":"dark_red","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 10"},"hoverEvent":{"action":"show_text","value":"删除所有据点及其平台"}}]',
   'tellraw @s [{"text":"【规则】","color":"yellow"}]',
   'tellraw @s [{"text":"   [ 战线闸门 开/关 ]","color":"gold","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 9"},"hoverEvent":{"action":"show_text","value":"开启后必须按编号顺序推进"}},{"text":"   "},{"text":"[ 玩法说明 ]","color":"white","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 11"},"hoverEvent":{"action":"show_text","value":"查看规则与流程"}}]',
   'tellraw @s [{"text":"【诊断】","color":"yellow"},{"text":"  布点卡住或没反应时点这个","color":"gray"}]',
   'tellraw @s [{"text":"   [ 布点诊断 ]","color":"light_purple","clickEvent":{"action":"run_command","value":"/trigger mw_menu set 15"},"hoverEvent":{"action":"show_text","value":"把水晶坐标与建造进度打到聊天栏"}}]',
   'tellraw @s [{"text":"  ─────────────────────","color":"dark_gray"}]',
   'tellraw @s [{"text":"  （本页是进阶工具：重置据点 / 补点 / 清空 / 闸门 / 诊断。","color":"dark_gray"}]',
   'tellraw @s [{"text":"    正常开局用玩家页就够：设水晶 → 生成据点 → 开始战局）","color":"dark_gray"}]',
   )

# 首次进服：打标签 + 解锁 trigger + 弹玩家菜单
fn('menu/welcome',
   'tag @s add mw.seen',
   'execute unless entity @a[tag=mw.host] run tag @s add mw.host',
   'scoreboard players enable @s mw_menu',
   '# 初始化面板计数器：直接同步到当前统计值，避免上号就误弹',
   # 同步死亡快照，避免上号就被判定「刚死」
   'scoreboard players set @s mw_dc_prev 0',
   'execute store result score @s mw_dc_prev run scoreboard players get @s mw_dc',
   'tellraw @s [{"text":"[战局] ","color":"gold"},{"text":"欢迎！按 ","color":"gray"},{"text":"J","color":"gold","bold":true},{"text":" 键（默认）打开战局面板，可在按键设置里改。","color":"gray"}]',
   'function %s:menu/open' % NS,
   )

# 分发：把按钮编号翻译成真正的动作
fn('menu/handle',
   '# 玩家动作（任何人可点）',
   'execute if score @s mw_menu matches 1 run function %s:join/red' % NS,
   'execute if score @s mw_menu matches 2 run function %s:join/blue' % NS,
   'execute if score @s mw_menu matches 11 run function %s:help' % NS,
   '# 16 = GUI 切到管理页签：只补一个 mw.admin 标签，不渲染。',
   'execute if score @s mw_menu matches 16 run function %s:menu/admin/tag' % NS,
   '# 13 = “打开菜单”，本身不做事，靠函数末尾的 menu/after 重绘（这里显式标注，避免以为漏了分支）',
   '# --- 开局四按钮：所有人都能点，权限靠各自的身份/状态在函数内部把关 ---',
   'execute if score @s mw_menu matches 21 run function %s:crystal/claim' % NS,
   'execute if score @s mw_menu matches 22 run function %s:start' % NS,
   '# 23 / 26 改成发起投票，不再直接执行；管理页的 4 同样走投票',
   'execute if score @s mw_menu matches 23 run function %s:vote/ask_stop' % NS,
   'execute if score @s mw_menu matches 24 run function %s:setup' % NS,
   'execute if score @s mw_menu matches 25 run function %s:crystal/solo' % NS,
   'execute if score @s mw_menu matches 26 run function %s:vote/ask_reset' % NS,
   '# --- 其余布置类动作仍限管理页（需要 OP 才能打开管理页）---',
   'execute if entity @s[tag=mw.admin] if score @s mw_menu matches 3 run function %s:start' % NS,
   'execute if entity @s[tag=mw.admin] if score @s mw_menu matches 4 run function %s:vote/ask_stop' % NS,
   'execute if entity @s[tag=mw.admin] if score @s mw_menu matches 5 run function %s:reset' % NS,
   'execute if entity @s[tag=mw.admin] if score @s mw_menu matches 6 run function %s:setup' % NS,
   'execute if entity @s[tag=mw.admin] if score @s mw_menu matches 7 run function %s:crystal/set_red' % NS,
   'execute if entity @s[tag=mw.admin] if score @s mw_menu matches 8 run function %s:crystal/set_blue' % NS,
   'execute if entity @s[tag=mw.admin] if score @s mw_menu matches 9 run function %s:chain/toggle' % NS,
   'execute if entity @s[tag=mw.admin] if score @s mw_menu matches 10 run function %s:clear_points' % NS,
   'execute if entity @s[tag=mw.admin] if score @s mw_menu matches 12 run function %s:point/add' % NS,
   'execute if entity @s[tag=mw.admin] if score @s mw_menu matches 15 run function %s:debug' % NS,
   '# 复位 trigger 并重新解锁（trigger 用一次就会自动上锁）',
   '# --- 基地商店：39=查点数，40..54=打开第 1..15 页，55=返回，1000+=购买 ---',
   '# 回收（38 / 2000+）已搬到模组的 /mw sell 与 /mw sellall，数据包不再参与',
   'execute if score @s mw_menu matches 39 run function %s:shop/points' % NS,
   'execute if score @s mw_menu matches %d..%d run function %s:shop/open' % (FIRST_PAGE_TRIG, FIRST_PAGE_TRIG + PAGES - 1, NS),
   'execute if score @s mw_menu matches %d run scoreboard players set @s mw_shop 0' % CLOSE_TRIG,
   'execute if score @s mw_menu matches %d..%d run function %s:shop/route' % (BUY_BASE, SELL_ONE_BASE - 1, NS),
   '# 27/28/29 = 投票按钮：只投票，不重绘菜单（否则每人点一下都刷一屏）',
   'execute if score @s mw_menu matches 27 run function %s:vote/yes' % NS,
   'execute if score @s mw_menu matches 28 run function %s:vote/no' % NS,
   'execute if score @s mw_menu matches 29 run function %s:vote/cancel' % NS,
   '# 16 自己已经把管理页画了一遍，别再让 menu/after 画第二遍（会双份刷屏）',
   'execute unless score @s mw_menu matches 16 unless score @s mw_menu matches 27..29 run function %s:menu/after' % NS,
   'scoreboard players set @s mw_menu 0',
   'scoreboard players enable @s mw_menu',
   )

# 点完之后重绘：管理员看管理页，普通玩家看玩家页
fn('menu/after',
   '# menu/handle 的调用点保持不动（也方便以后有人想恢复聊天栏版）。',
   )

# 战线闸门：一个按钮来回切换
fn('chain/toggle',
   'execute if score #chain mw_state matches 0 run function %s:chain/on' % NS,
   'execute if score #chain mw_state matches 1 run function %s:chain/off' % NS,
   )

# ---- 导出结构化商店表：mwui 模组的 GUI 直接读这份，不再从 tellraw 里反推 ----
_shop_dump = {
    'sell_ratio_num': SELL_NUM,
    'sell_ratio_den': SELL_DEN,
    'buy_base': BUY_BASE,
    'sell_one_base': SELL_ONE_BASE,
    'sell_trig': SELL_TRIG,
    'points_trig': POINTS_TRIG,
    'first_page_trig': FIRST_PAGE_TRIG,
    'pages': [],
}
for _n in range(1, PAGES + 1):
    _items = []
    for _i, (_pg, _lb, _pr, _kd, _pl, _cn) in IDX.items():
        if _pg != _n:
            continue
        _items.append({
            'idx': _i,
            'label': _lb,
            'price': _pr,
            'kind': _kd,
            'id': _pl,
            'count': _cn,
            'sellable': (_kd == 'i' and _pl not in NO_SELL),
        })
    _shop_dump['pages'].append({'n': _n, 'name': SHOP_PAGES[_n], 'items': _items})
# ---- 从卓越前线 jar 抽取枪械数值，供 mwui 的 GUI 悬停显示 ----------------
def _find_sbw_jar():
    """找一个 superbwarfare 的 jar，用来抽枪械数值。

    顺序：环境变量 SBW_JAR -> mwui/libs-superbwarfare.jar
          -> 常见 .minecraft 目录里扫一遍（本机开发用）
    找不到就返回 None，后续静默跳过（别人重建时不会报错）。
    """
    import glob
    env = os.environ.get('SBW_JAR')
    if env and os.path.isfile(env):
        return env
    local = os.path.join(os.path.dirname(HERE), 'mwui', 'libs-superbwarfare.jar')
    if os.path.isfile(local):
        return local
    home = os.path.expanduser('~')
    roots = [
        os.path.join(home, '.minecraft', 'versions'),
        os.path.join(home, '.minecraft', 'mods'),
        os.path.join(home, 'AppData', 'Roaming', '.minecraft', 'versions'),
    ]
    for r_ in roots:
        if not os.path.isdir(r_):
            continue
        for h in glob.glob(os.path.join(r_, '**', '*superbwarfare*.jar'), recursive=True):
            if 'sources' not in h:
                return h
    return None


_SBW_JAR = _find_sbw_jar()
_GUN_KEYS = [
    'Damage', 'Headshot', 'Velocity', 'RPM', 'Magazine', 'Spread', 'BypassesArmor',
    'Weight', 'NormalReloadTime', 'EmptyReloadTime', 'ExplosionDamage', 'ExplosionRadius',
    'ProjectileAmount', 'AmmoCostPerShoot', 'DefaultZoom', 'MinZoom', 'MaxZoom',
    'BoltActionTime', 'GunType', 'Range', 'SeekRange', 'MaxGuidedRange', 'MeleeDamage',
]
_GUNS = {}
try:
    with zipfile.ZipFile(_SBW_JAR) as _z:
        for _nm in _z.namelist():
            if not _nm.startswith('data/superbwarfare/sbw/guns/'):
                continue
            if not _nm.endswith('.json') or 'example' in _nm:
                continue
            _gid = _nm.rsplit('/', 1)[-1][:-5]
            _d = json.loads(_z.read(_nm).decode('utf-8'))
            _st = dict((k, _d[k]) for k in _GUN_KEYS if k in _d)
            if _st:
                _GUNS[_gid] = _st
except Exception as _e:  # jar 不在（别人重建）时静默跳过
    print('gun stats skipped: %s' % _e)

for _pg in _shop_dump['pages']:
    for _it in _pg['items']:
        if _it['kind'] != 'i':
            continue
        _gid = _it['id'].split(':')[-1]
        if _gid in _GUNS:
            _it['stats'] = _GUNS[_gid]
print('gun stats: %d guns' % len(_GUNS))

io.open(os.path.join(HERE, 'shop.json'), 'w', encoding='utf-8', newline='\n').write(
    json.dumps(_shop_dump, ensure_ascii=False, indent=1) + '\n')
print('shop.json: %d pages, %d items' % (len(_shop_dump['pages']), len(SHOP)))

# =====================================================================
# 9.5 同步给 mwui 模组：数据树 + shop.json 直接进模组的 resources
#     （模组自己带数据包，玩家不用再单独装一个包）
# =====================================================================
# mwui 与本脚本同级的兄弟目录；可用环境变量 MWUI_RES 覆盖
UI_RES = os.environ.get('MWUI_RES') or os.path.join(
    os.path.dirname(HERE), 'mwui', 'src', 'main', 'resources')
if os.path.isdir(os.path.dirname(UI_RES)):
    UI_DATA = os.path.join(UI_RES, 'data')
    if os.path.isdir(UI_DATA):
        shutil.rmtree(UI_DATA)
    os.makedirs(UI_DATA, exist_ok=True)
    _sd = os.path.join(ROOT, 'data')
    for _base, _, _files in os.walk(_sd):
        _rel = os.path.relpath(_base, _sd)
        _dst = _base.replace(_sd, UI_DATA)
        os.makedirs(_dst, exist_ok=True)
        for _f in _files:
            shutil.copy2(os.path.join(_base, _f), os.path.join(_dst, _f))
    # 客户端 ResourceManager 只认 assets/，所以商品表必须放 assets 而不是 data。
    _UI_ASSETS = os.path.join(UI_RES, 'assets', 'modernwarui')
    os.makedirs(_UI_ASSETS, exist_ok=True)
    shutil.copy2(os.path.join(HERE, 'shop.json'),
                 os.path.join(_UI_ASSETS, 'shop.json'))
    print('synced to mwui: %s' % UI_DATA)

# 10. 打包
# =====================================================================
with zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED) as z:
    n = 0
    for base, _, files in os.walk(ROOT):
        for f in files:
            p = os.path.join(base, f)
            rel = os.path.relpath(p, ROOT).replace('\\', '/')
            z.write(p, rel)
            n += 1
print('built: %s' % OUT)
print('files: %d size: %d' % (n, os.path.getsize(OUT)))
