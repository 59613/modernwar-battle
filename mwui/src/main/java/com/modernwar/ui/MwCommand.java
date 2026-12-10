package com.modernwar.ui;

import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.context.CommandContext;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.ItemStack;
import net.minecraftforge.event.RegisterCommandsEvent;
import net.minecraftforge.eventbus.api.SubscribeEvent;
import net.minecraftforge.fml.common.Mod;

/**
 * 服务端权威命令 {@code /mw ...}。
 *
 * <p>以前这些事只能靠聊天栏 trigger 让<b>数据包</b>去做，做不到的边界很清楚：
 * <ul>
 *   <li>数据包只能调 {@code clear}，它按 NBT 槽位遍历 41 格（主背包 36 + 护甲 4 + 副手 1），
 *       没法「只清主背包」——所以以前要写 5 个递归小函数才勉强绕开；</li>
 *   <li>数据包没法判断权限，管理员只能靠 {@code mw.admin} 标签；</li>
 *   <li>数据包没法直接读玩家背包内容做计算。</li>
 * </ul>
 * 这里直接在服务端操作 {@link net.minecraft.world.entity.player.Inventory#items}，
 * 只动主背包那 36 格，护甲/副手一格都不碰。
 */
@Mod.EventBusSubscriber(modid = Modernwarui.MODID)
public final class MwCommand {

    private MwCommand() {
    }

    @SubscribeEvent
    public static void onRegister(RegisterCommandsEvent event) {
        CommandDispatcher<CommandSourceStack> d = event.getDispatcher();

        d.register(Commands.literal("mw")
                // 只允许玩家执行：控制台/命令方块没有背包也没有队伍，
                // 放进来只会让 payTeam 拿不到队伍而走默认红方。
                .requires(s -> s.getEntity() instanceof ServerPlayer)
                // /mw sell <idx>  —— 回收一件（按商品序号，只动主背包）
                .then(Commands.literal("sell")
                        .then(Commands.argument("idx", IntegerArgumentType.integer(1))
                                .executes(MwCommand::sellOne)))
                // /mw sellall —— 回收主背包里所有可回收商品
                .executes(MwCommand::help)
                .then(Commands.literal("help")
                        .executes(MwCommand::help))
                .then(Commands.literal("sellall")
                        .executes(MwCommand::sellAll))
                // /mw admin —— 拿管理权限（服务端判定，不需要 OP 标签）
                .then(Commands.literal("admin")
                        .executes(MwCommand::admin))
                // /mw whoami —— 调试：看自己是不是管理员
                .then(Commands.literal("whoami")
                        .executes(MwCommand::whoami))
                // /mw buy <idx> —— 预留：走数据包购买逻辑
                .then(Commands.literal("buy")
                        .then(Commands.argument("idx", IntegerArgumentType.integer(1))
                                .executes(MwCommand::buy)))
        );
    }

    // ------------------------------------------------------------------ 权限

    /**
     * 管理员判定。两条任一成立即可：
     *   1) OP 权限等级 ≥ 2（专用服务器 ops.json、单人房主开作弊）；
     *   2) 玩家身上的 {@code mw.admin} 标签（由 {@code /mw admin} 或数据包 {@code menu/admin/tag} 打上）。
     */
    public static boolean isAdmin(ServerPlayer p) {
        if (p.hasPermissions(2)) {
            return true;
        }
        if (p.getTags().contains("mw.admin")) {
            return true;
        }
        return false;
    }

    private static int help(CommandContext<CommandSourceStack> ctx) {
        var src = ctx.getSource();
        src.sendSuccess(() -> Component.literal("§6/mw §7可用子命令："), false);
        src.sendSuccess(() -> Component.literal("  §e/mw sellall §7— 回收主背包里所有可回收商品"), false);
        src.sendSuccess(() -> Component.literal("  §e/mw sell <序号> §7— 只回收该商品 1 个"), false);
        src.sendSuccess(() -> Component.literal("  §e/mw buy <序号> §7— 按序号购买"), false);
        src.sendSuccess(() -> Component.literal("  §e/mw admin §7— 拿管理权限（仅房主/OP）"), false);
        src.sendSuccess(() -> Component.literal("  §e/mw whoami §7— 查看自己的权限判定"), false);
        src.sendSuccess(() -> Component.literal(
                "§7回收只动主背包 36 格，§f身上穿的和副手都不碰§7。"), false);
        return 1;
    }

    private static int admin(CommandContext<CommandSourceStack> ctx) {
        ServerPlayer p = ctx.getSource().getPlayer();
        if (p == null) {
            return 0;
        }
        // 只给「房主」或 OP。数据包在 menu/welcome 里会给第一个进服的人打 mw.host，
        // 关掉存档作弊之后这就是唯一能区分房主与来客的标记。
        if (!p.hasPermissions(2) && !p.getTags().contains("mw.host")) {
            p.sendSystemMessage(Component.literal(
                    "§c只有房主能拿管理权限。（房主 = 第一个进服的人）"));
            return 0;
        }
        p.addTag("mw.admin");
        p.sendSystemMessage(Component.literal("§a已获得本局管理员权限。"));
        return 1;
    }

    private static int whoami(CommandContext<CommandSourceStack> ctx) {
        ServerPlayer p = ctx.getSource().getPlayer();
        if (p == null) {
            return 0;
        }
        p.sendSystemMessage(Component.literal(
                "§7OP等级=" + permissionLevel(p)
                        + "  标签mw.admin=" + p.getTags().contains("mw.admin")
                        + "  → 管理员=" + isAdmin(p)));
        return 1;
    }

    private static int permissionLevel(ServerPlayer p) {
        for (int lv = 4; lv >= 0; lv--) {
            if (p.hasPermissions(lv)) {
                return lv;
            }
        }
        return 0;
    }

    // ------------------------------------------------------------------ 回收

    /** 购买：转成数据包原来的 trigger，逻辑一行都不用重写。 */
    private static int buy(CommandContext<CommandSourceStack> ctx) {
        ServerPlayer p = ctx.getSource().getPlayer();
        if (p == null) {
            return 0;
        }
        int idx = IntegerArgumentType.getInteger(ctx, "idx");
        int trig = ShopData.buyBase() + idx;
        p.getServer().getCommands().performPrefixedCommand(
                p.createCommandSourceStack(), "trigger mw_menu set " + trig);
        return 1;
    }

    /** 回收一件指定序号。 */
    private static int sellOne(CommandContext<CommandSourceStack> ctx) {
        ServerPlayer p = ctx.getSource().getPlayer();
        if (p == null) {
            return 0;
        }
        int idx = IntegerArgumentType.getInteger(ctx, "idx");
        ShopData.Item it = findItem(idx);
        if (it == null) {
            p.sendSystemMessage(Component.literal("§c没有这个商品序号。"));
            return 0;
        }
        if (!it.sellable) {
            p.sendSystemMessage(Component.literal("§c「" + it.label + "」不能回收。"));
            return 0;
        }
        // 先验队伍再动物品：没选边的人卖东西只会白扣，一个点都进不了自己账上
        if (teamKey(p) == null) {
            p.sendSystemMessage(Component.literal(
                    "§c你还没选边（红方/蓝方），回收不给点数。先点面板上的【加入红方/加入蓝方】。"));
            return 0;
        }
        int gained = sellStack(p, it, true);
        if (gained <= 0) {
            p.sendSystemMessage(Component.literal(
                    "§7背包里没有「" + it.label + "」，或这件东西单件不足 1 点。"));
            return 0;
        }
        payTeam(p, gained);
        p.sendSystemMessage(Component.literal(
                "§a[回收] " + it.label + " → §e+" + gained + " 点"));
        return gained;
    }

    /** 回收主背包里全部可回收商品。 */
    private static int sellAll(CommandContext<CommandSourceStack> ctx) {
        ServerPlayer p = ctx.getSource().getPlayer();
        if (p == null) {
            return 0;
        }
        // 队伍校验必须在循环之前：sellAll 是边遍历边清背包的，
        // 等收完再发现没选边就晚了，东西已经没了。
        if (teamKey(p) == null) {
            p.sendSystemMessage(Component.literal(
                    "§c你还没选边（红方/蓝方），回收不给点数。先点面板上的【加入红方/加入蓝方】。"));
            return 0;
        }
        int total = 0;
        int kinds = 0;
        for (ShopData.Page page : allPages()) {
            for (ShopData.Item it : page.items) {
                if (!it.sellable || it.isVehicle()) {
                    continue;
                }
                int g = sellStack(p, it, false);
                if (g > 0) {
                    total += g;
                    kinds++;
                }
            }
        }
        if (total <= 0) {
            p.sendSystemMessage(Component.literal("§7背包里没有可回收的东西。"));
            return 0;
        }
        payTeam(p, total);
        p.sendSystemMessage(Component.literal(
                "§a[回收] " + kinds + " 种物品 → §e+" + total + " 点"));
        return total;
    }

    /**
     * 从<b>主背包</b>里拿走这件物品，返回应得的点数（0 = 一件都没找到）。
     *
     * <p>这是整个模组最关键的二十行：{@code Inventory.items} 只有 36 格，
     * 护甲与副手分别是 {@code armor} / {@code offhand} 两个独立列表，
     * 这里压根不碰它们 —— 于是「只回收背包里的、不动身上的」从根上成立，
     * 也就不再需要数据包那 5 个递归 {@code _take_*} 小函数。
     *
     * @param onlyOne true = 只收 1 件（右键单收）；false = 全收（批量回收）
     */
    private static int sellStack(ServerPlayer p, ShopData.Item it, boolean onlyOne) {
        var inv = p.getInventory();
        // 先数、先算钱，确认真的值钱才动手扣 —— 旧写法是「先扣物品再 max(1, v)」，
        // 于是单件理论价不足 1 点的东西（弹药、圆石、木板）也能拿到 1 点，
        // 挖一块圆石换 1 点等于零成本刷点，还是正常回收价的 2.3 倍。
        int found = 0;
        for (int i = 0; i < inv.items.size(); i++) {
            ItemStack s = inv.items.get(i);
            if (s.isEmpty() || !matches(s, it)) {
                continue;
            }
            if (onlyOne) {
                found = 1;
                break;
            }
            found += s.getCount();
        }
        if (found <= 0) {
            return 0;
        }
        // 与客户端 ShopScreen.sellValue 逐字一致，否则 GUI 显示「能卖」而服务端扣不下来
        long v = (long) it.price * found * ShopData.sellRatioNum()
                / ((long) ShopData.sellRatioDen() * Math.max(1, it.count));
        if (v <= 0) {
            // 一件都换不到 1 点：不扣物品，也不给点
            return 0;
        }
        int taken = 0;
        for (int i = 0; i < inv.items.size() && taken < found; i++) {
            ItemStack s = inv.items.get(i);
            if (s.isEmpty() || !matches(s, it)) {
                continue;
            }
            int c = s.getCount();
            if (onlyOne) {
                // 右键是「卖掉 1 个」，不是「把这一堆全卖光」。
                s.shrink(1);
                if (s.isEmpty()) {
                    inv.items.set(i, ItemStack.EMPTY);
                }
                taken = 1;
                break;
            }
            taken += c;
            inv.items.set(i, ItemStack.EMPTY);
        }
        if (taken <= 0) {
            return 0;
        }
        inv.setChanged();
        p.inventoryMenu.broadcastChanges();
        return (int) v;
    }

    /** 判断背包里这一格是不是这件商品（id 相同即可，忽略 NBT 里的耐久/能量）。 */
    private static boolean matches(ItemStack stack, ShopData.Item it) {
        var item = itemOf(it);
        if (item == null || !stack.is(item)) {
            return false;
        }
        // 已受损/已耗能的物品不许按全新价回收：否则「打到快坏 -> 卖掉 -> 重买新的」
        // 等于用折旧价换全新装备，是白嫖耐久的门路。
        if (stack.isDamaged()) {
            return false;
        }
        // 同一件物品可能有多个 NBT 变体（普通 C4 / 遥控 C4）。带 NBT 的商品只认
        // 自己的标签；不带 NBT 的商品要排除掉那些「其实是别的变体」的堆。
        if (hasTagSpec(it)) {
            return matchesTagSpec(stack, it);
        }
        for (String other : nbtVariantBases().getOrDefault(itemKey(it), java.util.List.of())) {
            if (stack.getTag() != null && stack.getTag().getBoolean(other)) {
                return false;
            }
        }
        return true;
    }

    /** 商品 id 去掉命名空间后的物品名。 */
    private static String itemKey(ShopData.Item it) {
        String raw = it.id.split("\\{")[0];
        int c = raw.indexOf(':');
        return c < 0 ? raw : raw.substring(c + 1);
    }

    private static boolean hasTagSpec(ShopData.Item it) {
        return it.id.indexOf('{') >= 0;
    }

    /** {@code superbwarfare:c4_bomb{Control:1b}} → 要求堆上有 {@code Control:1b}。 */
    private static boolean matchesTagSpec(ItemStack stack, ShopData.Item it) {
        int b = it.id.indexOf('{');
        if (b < 0) {
            return true;
        }
        String body = it.id.substring(b + 1);
        if (body.endsWith("}")) {
            body = body.substring(0, body.length() - 1);
        }
        try {
            var spec = net.minecraft.nbt.TagParser.parseTag("{" + body + "}");
            var tag = stack.getTag();
            if (tag == null) {
                return false;
            }
            for (String k : spec.getAllKeys()) {
                if (!java.util.Objects.equals(tag.get(k), spec.get(k))) {
                    return false;
                }
            }
            return true;
        } catch (Exception e) {
            // 解析不出来就一律判「不是这件商品」。旧版这里 return true，
            // 等于把任何解析失败的堆都当成目标商品放行；回收是给钱的一方，
            // 拿不准的时候必须往「不给钱」那边倒，不能往「给钱」那边倒。
            return false;
        }
    }

    /** 物品名 → 它有哪些 NBT 变体标签（由 shop.json 里带 {@code {}} 的商品自动收集）。 */
    private static java.util.Map<String, java.util.List<String>> nbtVariantBases() {
        var map = NBT_VARIANTS;
        if (map != null) {
            return map;
        }
        map = new java.util.HashMap<>();
        for (ShopData.Page page : allPages()) {
            for (ShopData.Item it : page.items) {
                int b = it.id.indexOf('{');
                if (b < 0) {
                    continue;
                }
                String body = it.id.substring(b + 1);
                int c = body.indexOf(':');
                if (c <= 0) {
                    continue;
                }
                map.computeIfAbsent(itemKey(it), k -> new java.util.ArrayList<>())
                        .add(body.substring(0, c));
            }
        }
        NBT_VARIANTS = map;
        return map;
    }

    private static java.util.Map<String, java.util.List<String>> NBT_VARIANTS;

    private static net.minecraft.world.item.Item itemOf(ShopData.Item it) {
        String raw = it.id.split("\\{")[0];
        if (!raw.contains(":")) {
            raw = "superbwarfare:" + raw;
        }
        ResourceLocation rl = ResourceLocation.tryParse(raw);
        return rl == null ? null : BuiltInRegistries.ITEM.get(rl);
    }

    /**
     * 按队伍入账：红队 → #pt_r，蓝队 → #pt_b（对应存储键 ptr/ptb）。
     *
     * @return false = 这个人没选边（或选了红蓝之外的白队/观战），一个点都不能给
     */
    private static boolean payTeam(ServerPlayer p, int amount) {
        var sb = p.getServer().overworld().getScoreboard();
        var obj = sb.getObjective("mw_state");
        if (obj == null) {
            return false;
        }
        String key = teamKey(p);
        if (key == null) {
            return false;
        }
        sb.getOrCreatePlayerScore(key, obj).add(amount);
        // 必须用服务端命令源：/function 需要权限等级 2，玩家关掉存档作弊后是 0 级，
        // 用玩家的 source 执行会直接报「未知或不完整的命令」。
        p.getServer().getCommands().performPrefixedCommand(
                p.getServer().createCommandSourceStack().withSuppressedOutput(),
                "function modernwar:state/save");
        return true;
    }

    /**
     * 玩家所属队伍对应的点数计分板键；null = 没选边。
     *
     * <p>旧写法默认落到 {@code #pt_r}，于是没选边的人回收物品时
     * 「东西被扣光、点数进红方」，是白送对面的漏洞。
     */
    private static String teamKey(ServerPlayer p) {
        var team = p.getTeam();
        if (team == null) {
            return null;
        }
        if ("red".equals(team.getName())) {
            return "#pt_r";
        }
        if ("blue".equals(team.getName())) {
            return "#pt_b";
        }
        return null;
    }

    private static java.util.List<ShopData.Page> allPages() {
        ShopData.ensureLoaded();
        java.util.List<ShopData.Page> out = new java.util.ArrayList<>();
        for (int i = 1; i <= ShopData.pageCount(); i++) {
            ShopData.Page pg = ShopData.page(i);
            if (pg != null) {
                out.add(pg);
            }
        }
        return out;
    }

    private static ShopData.Item findItem(int idx) {
        for (ShopData.Page pg : allPages()) {
            for (ShopData.Item it : pg.items) {
                if (it.idx == idx) {
                    return it;
                }
            }
        }
        return null;
    }
}
