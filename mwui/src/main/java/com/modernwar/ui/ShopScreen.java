package com.modernwar.ui;

import com.google.gson.JsonObject;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.TagParser;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.util.FormattedCharSequence;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.TooltipFlag;
import net.minecraft.world.scores.Objective;
import net.minecraft.world.scores.Scoreboard;
import net.minecraft.world.scores.Team;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 基地商店界面。
 *
 * 布局：左侧分类导航｜中间商品网格｜右侧滚动条
 *
 * 交互全部走 {@code /trigger mw_menu set N}，与数据包聊天栏版完全一致：
 * <pre>
 *   左键商品  购买       1000 + 序号
 *   右键商品  拆卖 1 个   2000 + 序号
 *   回收背包  38
 * </pre>
 * 按 J / E / Esc 关闭。
 */
public class ShopScreen extends Screen {

    private ShopLayout lay = ShopLayout.fallback();

    // ── 颜色 ──
    private static final int C_TITLE = 0xFFFFD700;
    private static final int C_TEXT = 0xFFFFFFFF;
    private static final int C_DIM = 0xFF9A9A9A;
    private static final int C_RED = 0xFFFF5555;
    private static final int C_GOLD = 0xFFFFD700;
    /** 面板底色：约 69% 不透明，能透出后面的世界。 */
    private static final int C_BG = 0xB0101010;
    /** 外框稍微实一点，保证边界看得清。 */
    private static final int C_BORDER = 0xD86E6E6E;
    /** 全屏压暗：只到 38%。 */
    private static final int C_SCRIM = 0x60000000;
    private static final int C_SIDE_BG = 0x3CFFFFFF;
    private static final int C_CELL = 0x34FFFFFF;
    private static final int C_CELL_HOVER = 0x55FFD700;
    private static final int C_TRACK = 0x40FFFFFF;
    private static final int C_THUMB = 0xC0D0D0D0;
    private static final int C_THUMB_ON = 0xFFFFFFFF;
    /** 可拆卖（单件 >= 1 点）。 */
    private static final int C_SELL_OK = 0xFF77C777;
    /** 单件不足 1 点。 */
    private static final int C_SELL_BATCH = 0xFFB08A3A;
    /** 不可回收。 */
    private static final int C_SELL_NO = 0xFF777777;

    private int page;
    private int scroll;
    private boolean dragging;
    private int dragOffset;

    public ShopScreen() {
        this(1);
    }

    public ShopScreen(int page) {
        super(Component.literal("基地商店"));
        this.page = Math.max(1, page);
    }


    /**
     * 左侧分类栏最多画 15 行 —— 与 {@code ShopLayout.sideColHeight} 同一口径。
     *
     * <p>旧版三处口径不一致（一处 min(15)、两处没有上限），
     * 一旦商品页超过 15 页，按钮列表会比背景多出一截、冲出边框。
     */
    private static int pageCap() {
        return Math.min(15, Math.max(1, ShopData.pageCount()));
    }

    @Override
    protected void init() {
        ShopData.ensureLoaded();
        lay = ShopLayout.compute(this.width, this.height, ShopData.pageCount());

        int count = pageCap();
        if (!ShopData.isLoaded()) {
            count = 1;
        }
        if (this.page > count) {
            this.page = count;
        }

        // 左侧分类
        int y = lay.sideTop();
        for (int i = 1; i <= count; i++) {
            final int p = i;
            ShopData.Page pg = ShopData.page(i);
            String name = pg == null ? ("第 " + i + " 页") : shortName(pg.name);
            Button b = Button.builder(Component.literal(name), x -> switchPage(p))
                    .bounds(lay.left() + lay.pad + 1, y, lay.sideW - 2, lay.sideH)
                    .build();
            b.active = (p != this.page);
            this.addRenderableWidget(b);
            y += lay.sideH + ShopLayout.SIDE_GAP;
        }

        // 底栏
        int by = lay.top() + lay.totalH() - lay.pad - lay.footerH + 3;
        int bx = lay.left() + lay.pad;
        this.addRenderableWidget(Button.builder(Component.literal("回收背包"), x -> sellAllAct())
                .bounds(bx, by, 70, 18).build());
        this.addRenderableWidget(Button.builder(Component.literal("◀"), x -> switchPage(this.page - 1))
                .bounds(bx + 74, by, 24, 18).build());
        this.addRenderableWidget(Button.builder(Component.literal("▶"), x -> switchPage(this.page + 1))
                .bounds(bx + 102, by, 24, 18).build());
        this.addRenderableWidget(Button.builder(Component.literal("关闭"), x -> this.onClose())
                .bounds(lay.left() + lay.totalW() - lay.pad - 56, by, 56, 18).build());
    }

    /** 分类名太长会撑破侧栏，截到 6 个字。 */
    private static String shortName(String n) {
        return n.length() <= 6 ? n : n.substring(0, 6);
    }

    private void switchPage(int p) {
        int count = Math.max(1, ShopData.pageCount());
        int np = Math.max(1, Math.min(count, p));
        if (np != this.page) {
            this.page = np;
            this.scroll = 0;
            this.rebuildWidgets();
        }
    }

    private ShopData.Page currentPage() {
        ShopData.Page p = ShopData.page(this.page);
        if (p != null) {
            return p;
        }
        List<ShopData.Page> all = ShopData.pages();
        return all.isEmpty() ? null : all.get(0);
    }

    private int maxScroll(ShopData.Page p) {
        return p == null ? 0 : Math.max(0, p.items.size() - lay.perView());
    }

    // ── 渲染 ──

    @Override
    public void render(GuiGraphics g, int mouseX, int mouseY, float partialTick) {
        // 半透明面板：轻压暗，让后面的世界透出来
        g.fill(0, 0, this.width, this.height, C_SCRIM);

        int L = lay.left();
        int T = lay.top();
        int W = lay.totalW();
        int H = lay.totalH();

        g.fill(L, T, L + W, T + H, C_BG);
        g.hLine(L, L + W, T, C_BORDER);
        g.hLine(L, L + W, T + H, C_BORDER);
        g.vLine(L, T, T + H, C_BORDER);
        g.vLine(L + W, T, T + H, C_BORDER);

        ShopData.Page p = currentPage();

        // 标题 + 队伍点数
        String title = "基地商店" + (p == null ? "" : "  ·  " + p.name);
        g.drawString(this.font, Component.literal(title), L + lay.pad, T + lay.pad - 2, C_TITLE);
        String st = teamAndPoints();
        g.drawString(this.font, Component.literal(st),
                L + W - lay.pad - this.font.width(st), T + lay.pad - 2, C_DIM);
        g.hLine(L + 8, L + W - 8, T + lay.pad + 11, 0x40FFFFFF);

        if (p == null) {
            g.drawCenteredString(this.font,
                    Component.literal("没有读到商品表（assets/modernwarui/shop.json 缺失）"),
                    this.width / 2, T + H / 2 - 12, C_RED);
            g.drawCenteredString(this.font,
                    Component.literal("重新跑一次 mcbuild/build_mod.py，再 build 模组"),
                    this.width / 2, T + H / 2 + 6, C_DIM);
            super.render(g, mouseX, mouseY, partialTick);
            return;
        }

        // 左侧导航底
        int sTop = lay.sideTop();
        int sH = pageCap() * (lay.sideH + ShopLayout.SIDE_GAP);
        g.fill(L + lay.pad - 1, sTop - 3, L + lay.pad + lay.sideW + 1, sTop + sH, C_SIDE_BG);

        // 商品网格
        int gl = lay.gridLeft();
        int gt = lay.gridTop();
        int shown = 0;
        for (int i = this.scroll; i < p.items.size() && shown < lay.perView(); i++, shown++) {
            int col = shown % lay.cols;
            int row = shown / lay.cols;
            drawCell(g, p.items.get(i), gl + col * (lay.cellW + ShopLayout.CGAP_X),
                    gt + row * (lay.cellH + ShopLayout.CGAP_Y), mouseX, mouseY);
        }

        drawScrollbar(g, p, mouseX, mouseY);

        // 页码
        String pg = this.page + " / " + Math.max(1, ShopData.pageCount())
                + "   共 " + p.items.size() + " 件";
        g.drawString(this.font, Component.literal(pg), L + lay.pad + 134,
                lay.top() + H - lay.pad - lay.footerH + 8, C_DIM);

        super.render(g, mouseX, mouseY, partialTick);

        // 悬停提示
        Component tip = sidebarTip(mouseX, mouseY);
        if (tip == null) {
            ShopData.Item it = itemAt(mouseX, mouseY);
            if (it != null) {
                tip = itemTip(it, p);
            }
        }
        if (tip != null) {
            List<FormattedCharSequence> lines = new ArrayList<>();
            for (String s : tip.getString().split("\n")) {
                lines.add(Component.literal(s).getVisualOrderText());
            }
            g.renderTooltip(this.font, lines, mouseX, mouseY);
        }
    }

    private void drawCell(GuiGraphics g, ShopData.Item it, int x, int y, int mx, int my) {
        boolean hover = mx >= x && mx < x + lay.cellW && my >= y && my < y + lay.cellH;
        g.fill(x, y, x + lay.cellW, y + lay.cellH, hover ? C_CELL_HOVER : C_CELL);

        if (it.isVehicle()) {
            if (ShopIcons.hasSquare(it.id)) {
                g.blit(ShopIcons.SQUARE.get(it.id), x + 4, y + 5, 16, 16, 0.0F, 0.0F, 128, 128, 128, 128);
            } else if (ShopIcons.WIDE.containsKey(it.id)) {
                // 256x64 的横版侧视图按 40x10 画（等比，与背包里的 IItemDecorator 一致）
                g.blit(ShopIcons.WIDE.get(it.id), x + 3, y + 8, 40, 10, 0.0F, 0.0F, 256, 64, 256, 64);
            } else {
                g.renderItem(new ItemStack(Items.MINECART), x + 4, y + 5);
            }
        } else {
            ItemStack icon = ShopIcons.iconFor(it);
            if (!icon.isEmpty()) {
                g.renderItem(icon, x + 4, y + 5);
            }
        }

        int textX = x + 24;
        int textW = lay.cellW - 24 - 40;
        String label = fit(it.label, textW);
        g.drawString(this.font, Component.literal(label), textX, y + 3, C_TEXT);

        String price = it.price + "点";
        g.drawString(this.font, Component.literal(price),
                x + lay.cellW - this.font.width(price) - 4, y + 3, C_GOLD);

        String sub;
        int subColor;
        int value = sellValue(it);
        if (!it.sellable) {
            sub = "不可回收";
            subColor = C_SELL_NO;
        } else if (value >= 1) {
            sub = "拆卖 " + value + "点";
            subColor = C_SELL_OK;
        } else {
            sub = "需整批回收";
            subColor = C_SELL_BATCH;
        }
        g.drawString(this.font, Component.literal(sub), textX, y + 14, subColor);
    }

    /** 把文本裁到指定像素宽以内。 */
    private String fit(String s, int maxW) {
        if (this.font.width(s) <= maxW) {
            return s;
        }
        String cut = s;
        while (cut.length() > 1 && this.font.width(cut + "…") > maxW) {
            cut = cut.substring(0, cut.length() - 1);
        }
        return cut + "…";
    }

    private void drawScrollbar(GuiGraphics g, ShopData.Page p, int mx, int my) {
        int max = maxScroll(p);
        int tx = lay.trackX();
        int ty = lay.gridTop();
        int th = lay.gridH();
        g.fill(tx, ty, tx + ShopLayout.SBAR_W, ty + th, C_TRACK);
        if (max <= 0) {
            return;
        }
        int thumbH = thumbH(p);
        int thumbY = ty + (th - thumbH) * this.scroll / max;
        boolean on = (mx >= tx && mx < tx + ShopLayout.SBAR_W && my >= thumbY && my < thumbY + thumbH)
                || this.dragging;
        g.fill(tx, thumbY, tx + ShopLayout.SBAR_W, thumbY + thumbH, on ? C_THUMB_ON : C_THUMB);
    }

    private int thumbH(ShopData.Page p) {
        int th = lay.gridH();
        if (p == null) {
            return th;
        }
        return Math.max(16, th * lay.perView() / Math.max(1, p.items.size()));
    }

    private Component sidebarTip(int mx, int my) {
        int L = lay.left() + lay.pad;
        int t = lay.sideTop();
        int count = pageCap();
        for (int i = 1; i <= count; i++) {
            int y = t + (i - 1) * (lay.sideH + ShopLayout.SIDE_GAP);
            if (mx >= L && mx < L + lay.sideW && my >= y && my < y + lay.sideH) {
                ShopData.Page p = ShopData.page(i);
                if (p == null) {
                    return null;
                }
                return Component.literal("第 " + i + " 类 · " + p.name
                        + "\n共 " + p.items.size() + " 件商品\n左键购买 · 右键拆卖");
            }
        }
        return null;
    }

    /** 商品悬浮说明：普通物品照常给原版 tooltip；枪械默认只给价格，按住 Shift 才展开数值。 */
    private Component itemTip(ShopData.Item it, ShopData.Page p) {
        StringBuilder sb = new StringBuilder();
        sb.append(it.label).append('\n');

        if (it.isVehicle()) {
            sb.append("载具 · ").append(p == null ? "" : p.name).append('\n');
            sb.append("价格 ").append(it.price).append(" 点（召唤 1 台）\n");
            sb.append("左键购买 · 不可回收\n");
            sb.append("买下后直接出现在你脚下，需要空旷场地");
            return Component.literal(sb.toString());
        }

        // 原版 tooltip 行（跳过第一行物品名，格子上已经写了）。
        List<String> real = new ArrayList<>();
        ItemStack stack = ShopIcons.iconFor(it);
        Minecraft mc = Minecraft.getInstance();
        if (!stack.isEmpty()) {
            List<Component> lines = stack.getTooltipLines(mc.player,
                    mc.options.advancedItemTooltips ? TooltipFlag.ADVANCED : TooltipFlag.NORMAL);
            for (int i = 1; i < lines.size(); i++) {
                real.add(lines.get(i).getString());
            }
        }

        if (it.stats == null) {
            // 非枪械（医疗包、护甲、建材……）：原版说明原样保留，一个都不许少。
            for (String s : real) {
                sb.append(s).append('\n');
            }
        }

        sb.append("价格 ").append(it.price).append(" 点（一次买 ")
                .append(it.count).append(" 个）\n");
        if (!it.sellable) {
            sb.append("不可回收");
        } else {
            int v = sellValue(it);
            if (v >= 1) {
                sb.append("左键购买 · 右键拆卖 1 个（").append(v).append(" 点）");
            } else {
                sb.append("左键购买 · 单件不足 1 点，请用【回收背包】整批卖");
            }
        }

        if (it.stats != null) {
            if (Screen.hasShiftDown()) {
                sb.append('\n').append("——");
                for (String s : real) {
                    sb.append('\n').append(s);
                }
                sb.append('\n').append("——");
                GunStats.append(sb, it.stats);
            } else {
                sb.append('\n').append("§8按住 Shift 查看详细数值");
            }
        }
        return Component.literal(sb.toString());
    }

    /**
     * 把枪械数值拼成可读的几行。数据来自数据包构建时从卓越前线
     * {@code sbw/guns/<id>.json} 抽出的原始字段，键名与那边保持一致。
     */
    private ShopData.Item itemAt(double mx, double my) {
        ShopData.Page p = currentPage();
        if (p == null) {
            return null;
        }
        int gl = lay.gridLeft();
        int gt = lay.gridTop();
        for (int shown = 0; shown < lay.perView(); shown++) {
            int idx = this.scroll + shown;
            if (idx >= p.items.size()) {
                break;
            }
            int col = shown % lay.cols;
            int row = shown / lay.cols;
            int x = gl + col * (lay.cellW + ShopLayout.CGAP_X);
            int y = gt + row * (lay.cellH + ShopLayout.CGAP_Y);
            if (mx >= x && mx < x + lay.cellW && my >= y && my < y + lay.cellH) {
                return p.items.get(idx);
            }
        }
        return null;
    }

    private boolean inThumb(double mx, double my) {
        ShopData.Page p = currentPage();
        if (p == null || maxScroll(p) <= 0) {
            return false;
        }
        int th = lay.gridH();
        int thumbH = thumbH(p);
        int thumbY = lay.gridTop() + (th - thumbH) * this.scroll / maxScroll(p);
        return mx >= lay.trackX() && mx < lay.trackX() + ShopLayout.SBAR_W && my >= thumbY && my < thumbY + thumbH;
    }

    @Override
    public boolean mouseClicked(double mx, double my, int button) {
        ShopData.Page p = currentPage();

        if (p != null && maxScroll(p) > 0
                && mx >= lay.trackX() && mx < lay.trackX() + ShopLayout.SBAR_W
                && my >= lay.gridTop() && my < lay.gridTop() + lay.gridH()) {
            if (inThumb(mx, my)) {
                this.dragging = true;
                int th = lay.gridH();
                int thumbH = thumbH(p);
                int thumbY = lay.gridTop() + (th - thumbH) * this.scroll / maxScroll(p);
                this.dragOffset = (int) my - thumbY;
            } else {
                jumpTo(my);
            }
            return true;
        }

        if ((button == 0 || button == 1) && p != null) {
            ShopData.Item it = itemAt(mx, my);
            if (it != null) {
                if (button == 0) {
                    act(ShopData.buyBase() + it.idx);
                } else if (!it.sellable) {
                    Minecraft mc = Minecraft.getInstance();
                    if (mc.player != null) {
                        mc.player.displayClientMessage(
                                Component.literal("「" + it.label + "」不能回收"), true);
                    }
                } else if (sellValue(it) >= 1) {
                    sellAct(it.idx);
                } else {
                    Minecraft mc = Minecraft.getInstance();
                    if (mc.player != null) {
                        mc.player.displayClientMessage(
                                Component.literal("这件东西单件不足 1 点，用【回收背包】整批卖"), true);
                    }
                }
                return true;
            }
        }
        return super.mouseClicked(mx, my, button);
    }

    private void jumpTo(double my) {
        ShopData.Page p = currentPage();
        if (p == null) {
            return;
        }
        int max = maxScroll(p);
        int th = lay.gridH();
        int thumbH = thumbH(p);
        double ratio = (my - lay.gridTop() - thumbH / 2.0) / Math.max(1, th - thumbH);
        this.scroll = clamp((int) Math.round(ratio * max), 0, max);
    }

    @Override
    public boolean mouseDragged(double mx, double my, int button, double dx, double dy) {
        ShopData.Page p = currentPage();
        if (this.dragging && p != null) {
            int max = maxScroll(p);
            int th = lay.gridH();
            int thumbH = thumbH(p);
            double ratio = (my - this.dragOffset - lay.gridTop()) / Math.max(1, th - thumbH);
            this.scroll = clamp((int) Math.round(ratio * max), 0, max);
            return true;
        }
        return super.mouseDragged(mx, my, button, dx, dy);
    }

    @Override
    public boolean mouseReleased(double mx, double my, int button) {
        this.dragging = false;
        return super.mouseReleased(mx, my, button);
    }

    @Override
    public boolean mouseScrolled(double mx, double my, double delta) {
        ShopData.Page p = currentPage();
        if (p == null || maxScroll(p) <= 0) {
            return super.mouseScrolled(mx, my, delta);
        }
        int next = clamp((int) Math.round(this.scroll - delta * lay.cols), 0, maxScroll(p));
        if (next != this.scroll) {
            this.scroll = next;
            return true;
        }
        return super.mouseScrolled(mx, my, delta);
    }

    private static int clamp(int v, int lo, int hi) {
        return v < lo ? lo : (v > hi ? hi : v);
    }

    /** 发触发号，界面保持打开（可以连续买）。 */
    private void act(int trigger) {
        Minecraft mc = Minecraft.getInstance();
        if (mc.player != null && mc.player.connection != null) {
            mc.player.connection.sendCommand("trigger mw_menu set " + trigger);
        }
    }

    /**
     * 回收单件：走服务端 {@code /mw sell <idx>}。
     *
     * <p>以前只能发 {@code trigger mw_menu set (2000+idx)} 让数据包用 {@code clear} 去清，
     * 而 {@code clear} 会把装备栏与副手一起算进去。服务端命令能直接只动
     * {@code Inventory.items} 那 36 格，身上穿的一件都不碰。
     */
    private void sellAct(int idx) {
        Minecraft mc = Minecraft.getInstance();
        if (mc.player != null && mc.player.connection != null) {
            mc.player.connection.sendCommand("mw sell " + idx);
        }
    }

    /** 回收整包：同样走服务端，只清主背包。 */
    private void sellAllAct() {
        Minecraft mc = Minecraft.getInstance();
        if (mc.player != null && mc.player.connection != null) {
            mc.player.connection.sendCommand("mw sellall");
        }
    }

    /**
     * 单件回收价，与数据包 shop/sellone 一致：
     * price * SELL_NUM / (SELL_DEN * 商店数量)，向下取整。
     */
    private int sellValue(ShopData.Item it) {
        int num = ShopData.sellRatioNum();
        int den = Math.max(1, ShopData.sellRatioDen());
        int cnt = Math.max(1, it.count);
        return Math.max(0, it.price * num / (den * cnt));
    }

    // ── 状态 ──

    private static String teamAndPoints() {
        Minecraft mc = Minecraft.getInstance();
        String team = "未选边";
        if (mc.player != null) {
            Team t = mc.player.getTeam();
            if (t != null) {
                if ("red".equals(t.getName())) {
                    team = "红方";
                } else if ("blue".equals(t.getName())) {
                    team = "蓝方";
                } else {
                    team = t.getName();
                }
            }
        }
        return team + "   红 " + score(mc, "红方点数") + " / 蓝 " + score(mc, "蓝方点数");
    }

    private static int score(Minecraft mc, String name) {
        if (mc.level == null) {
            return 0;
        }
        Scoreboard sb = mc.level.getScoreboard();
        Objective obj = sb.getObjective("mw_status");
        if (obj == null) {
            return 0;
        }
        return sb.getOrCreatePlayerScore(name, obj).getScore();
    }

    @Override
    public boolean keyPressed(int keyCode, int scanCode, int modifiers) {
        if (KeyBindings.OPEN_PANEL.matches(keyCode, scanCode)) {
            this.onClose();
            return true;
        }
        if (this.minecraft != null && this.minecraft.options.keyInventory.matches(keyCode, scanCode)) {
            this.onClose();
            return true;
        }
        return super.keyPressed(keyCode, scanCode, modifiers);
    }

    @Override
    public void onClose() {
        WarPanelScreen.rememberPage(this.page);
        super.onClose();
    }

    @Override
    public boolean isPauseScreen() {
        return false;
    }
}
