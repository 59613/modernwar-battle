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

    // ── 尺寸（在 layout() 里按窗口大小自适应，故不用 final） ──
    private int pad = 12;
    private int sideW = 92;
    private int sideH = 15;
    private static final int SIDE_GAP = 1;
    private int cols = 3;
    private int rows = 5;
    private int cellW = 150;
    private int cellH = 26;
    private static final int CGAP_X = 5;
    private static final int CGAP_Y = 3;
    private static final int SBAR_W = 8;
    private int headerH = 24;
    private int footerH = 24;

    private int perView() {
        return this.cols * this.rows;
    }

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

    // ── 几何 ──

    private int gridW() {
        return this.cols * this.cellW + (this.cols - 1) * CGAP_X;
    }

    private int gridH() {
        return this.rows * this.cellH + (this.rows - 1) * CGAP_Y;
    }

    /** 内容区高度由左侧分类栏决定（最多 15 类），商品网格随后填满它。 */
    private int contentH() {
        int bySide = Math.min(15, Math.max(1, ShopData.pageCount())) * (this.sideH + SIDE_GAP);
        int cap = this.height - 6 - this.pad * 2 - this.headerH - this.footerH;
        if (cap > 0) {
            bySide = Math.min(bySide, cap);
        }
        return Math.max(bySide, 4 * (this.cellH + CGAP_Y));
    }

    private int totalW() {
        return this.pad * 2 + this.sideW + 8 + gridW() + 6 + SBAR_W;
    }

    private int totalH() {
        return this.pad * 2 + this.headerH + contentH() + this.footerH;
    }

    private int left() {
        return Math.max(2, (this.width - totalW()) / 2);
    }

    private int top() {
        return Math.max(2, (this.height - totalH()) / 2);
    }

    private int sideTop() {
        return top() + this.pad + this.headerH + 2;
    }

    private int gridLeft() {
        return left() + this.pad + this.sideW + 8;
    }

    private int gridTop() {
        return top() + this.pad + this.headerH;
    }

    private int trackX() {
        return gridLeft() + gridW() + 6;
    }

    // ── 初始化 ──

    /**
     * 按窗口尺寸铺开：窗口越大，格子越宽、列数越多，而不是永远缩在中间一小块。
     * 同时保证 GUI 缩放 4（逻辑分辨率 480x270）也完整显示。
     */
    private void layout() {
        this.pad = 14;
        this.sideW = 96;
        this.sideH = 15;
        this.cellW = 150;
        this.cellH = 28;
        this.headerH = 26;
        this.footerH = 26;

        // 1) 面板高度：先按分类栏（最多 15 行）算，再受窗口高度约束
        int sideColFull = Math.min(15, Math.max(1, ShopData.pageCount())) * (this.sideH + SIDE_GAP);
        int wantH = this.pad * 2 + this.headerH + sideColFull + this.footerH;
        int availH = this.height - 6;

        int guard = 0;
        while (wantH > availH && guard++ < 120) {
            if (this.sideH > 11) {
                this.sideH--;
            } else if (this.cellH > 22) {
                this.cellH--;
            } else if (this.headerH > 20) {
                this.headerH--;
            } else if (this.footerH > 20) {
                this.footerH--;
            } else if (this.pad > 6) {
                this.pad--;
            } else {
                break;
            }
            sideColFull = Math.min(15, Math.max(1, ShopData.pageCount())) * (this.sideH + SIDE_GAP);
            wantH = this.pad * 2 + this.headerH + sideColFull + this.footerH;
        }

        // 2) 内容区高度 = 分类栏高度（商品网格随后填满它）
        int contentH = Math.min(sideColFull, this.height - 6 - this.pad * 2 - this.headerH - this.footerH);
        this.rows = this.rowsFor(contentH);

        // 3) 宽度：尽量铺满窗口（上限 1180，太宽了名字会飘）
        int availW = Math.min(this.width - 8, 1180);
        int gridAreaMax = availW - this.pad * 2 - this.sideW - 8 - 6 - SBAR_W;

        // 列数随宽度增长：>=1500 逻辑宽放 5 列，>=1100 放 4 列，否则 3 列
        int wantCols = this.width >= 1500 ? 5 : (this.width >= 1100 ? 4 : 3);
        int cols = wantCols;
        // 每列至少 132 宽，否则降列
        while (cols > 3 && (gridAreaMax - (cols - 1) * CGAP_X) / cols < 132) {
            cols--;
        }
        this.cols = cols;
        this.cellW = Math.max(110, Math.min(240, (gridAreaMax - (cols - 1) * CGAP_X) / cols));

        // 4) 分类栏太宽就缩（避免挤掉商品区）
        while (this.sideW > 70 && totalW() > availW) {
            this.sideW -= 4;
        }
        while (this.cellW > 100 && totalW() > availW) {
            this.cellW -= 4;
        }
        if (this.rows * this.cellH > contentH) {
            this.rows = this.rowsFor(contentH);
        }
    }

    /** 内容区能塞下几行（至少 3 行，最多 9 行）。 */
    private int rowsFor(int contentH) {
        int r = (contentH + CGAP_Y) / (this.cellH + CGAP_Y);
        return Math.max(3, Math.min(9, r));
    }

    @Override
    protected void init() {
        ShopData.ensureLoaded();
        layout();

        int count = Math.max(1, ShopData.pageCount());
        if (!ShopData.isLoaded()) {
            count = 1;
        }
        if (this.page > count) {
            this.page = count;
        }

        // 左侧分类
        int y = sideTop();
        for (int i = 1; i <= count; i++) {
            final int p = i;
            ShopData.Page pg = ShopData.page(i);
            String name = pg == null ? ("第 " + i + " 页") : shortName(pg.name);
            Button b = Button.builder(Component.literal(name), x -> switchPage(p))
                    .bounds(left() + this.pad + 1, y, this.sideW - 2, this.sideH)
                    .build();
            b.active = (p != this.page);
            this.addRenderableWidget(b);
            y += this.sideH + SIDE_GAP;
        }

        // 底栏
        int by = top() + totalH() - this.pad - this.footerH + 3;
        int bx = left() + this.pad;
        this.addRenderableWidget(Button.builder(Component.literal("回收背包"), x -> sellAllAct())
                .bounds(bx, by, 70, 18).build());
        this.addRenderableWidget(Button.builder(Component.literal("◀"), x -> switchPage(this.page - 1))
                .bounds(bx + 74, by, 24, 18).build());
        this.addRenderableWidget(Button.builder(Component.literal("▶"), x -> switchPage(this.page + 1))
                .bounds(bx + 102, by, 24, 18).build());
        this.addRenderableWidget(Button.builder(Component.literal("关闭"), x -> this.onClose())
                .bounds(left() + totalW() - this.pad - 56, by, 56, 18).build());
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
        return p == null ? 0 : Math.max(0, p.items.size() - perView());
    }

    // ── 渲染 ──

    @Override
    public void render(GuiGraphics g, int mouseX, int mouseY, float partialTick) {
        // 半透明面板：轻压暗，让后面的世界透出来
        g.fill(0, 0, this.width, this.height, C_SCRIM);

        int L = left();
        int T = top();
        int W = totalW();
        int H = totalH();

        g.fill(L, T, L + W, T + H, C_BG);
        g.hLine(L, L + W, T, C_BORDER);
        g.hLine(L, L + W, T + H, C_BORDER);
        g.vLine(L, T, T + H, C_BORDER);
        g.vLine(L + W, T, T + H, C_BORDER);

        ShopData.Page p = currentPage();

        // 标题 + 队伍点数
        String title = "基地商店" + (p == null ? "" : "  ·  " + p.name);
        g.drawString(this.font, Component.literal(title), L + this.pad, T + this.pad - 2, C_TITLE);
        String st = teamAndPoints();
        g.drawString(this.font, Component.literal(st),
                L + W - this.pad - this.font.width(st), T + this.pad - 2, C_DIM);
        g.hLine(L + 8, L + W - 8, T + this.pad + 11, 0x40FFFFFF);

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
        int sTop = sideTop();
        int sH = Math.min(15, ShopData.pageCount()) * (this.sideH + SIDE_GAP);
        g.fill(L + this.pad - 1, sTop - 3, L + this.pad + this.sideW + 1, sTop + sH, C_SIDE_BG);

        // 商品网格
        int gl = gridLeft();
        int gt = gridTop();
        int shown = 0;
        for (int i = this.scroll; i < p.items.size() && shown < perView(); i++, shown++) {
            int col = shown % this.cols;
            int row = shown / this.cols;
            drawCell(g, p.items.get(i), gl + col * (this.cellW + CGAP_X),
                    gt + row * (this.cellH + CGAP_Y), mouseX, mouseY);
        }

        drawScrollbar(g, p, mouseX, mouseY);

        // 页码
        String pg = this.page + " / " + Math.max(1, ShopData.pageCount())
                + "   共 " + p.items.size() + " 件";
        g.drawString(this.font, Component.literal(pg), L + this.pad + 134,
                top() + H - this.pad - this.footerH + 8, C_DIM);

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
        boolean hover = mx >= x && mx < x + this.cellW && my >= y && my < y + this.cellH;
        g.fill(x, y, x + this.cellW, y + this.cellH, hover ? C_CELL_HOVER : C_CELL);

        if (it.isVehicle()) {
            if (hasSquareIcon(it.id)) {
                g.blit(VEH_SQUARE.get(it.id), x + 4, y + 5, 16, 16, 0.0F, 0.0F, 128, 128, 128, 128);
            } else if (VEH_WIDE.containsKey(it.id)) {
                // 256x64 的横版侧视图按 40x10 画（等比，与背包里的 IItemDecorator 一致）
                g.blit(VEH_WIDE.get(it.id), x + 3, y + 8, 40, 10, 0.0F, 0.0F, 256, 64, 256, 64);
            } else {
                g.renderItem(new ItemStack(Items.MINECART), x + 4, y + 5);
            }
        } else {
            ItemStack icon = iconFor(it);
            if (!icon.isEmpty()) {
                g.renderItem(icon, x + 4, y + 5);
            }
        }

        int textX = x + 24;
        int textW = this.cellW - 24 - 40;
        String label = fit(it.label, textW);
        g.drawString(this.font, Component.literal(label), textX, y + 3, C_TEXT);

        String price = it.price + "点";
        g.drawString(this.font, Component.literal(price),
                x + this.cellW - this.font.width(price) - 4, y + 3, C_GOLD);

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
        int tx = trackX();
        int ty = gridTop();
        int th = gridH();
        g.fill(tx, ty, tx + SBAR_W, ty + th, C_TRACK);
        if (max <= 0) {
            return;
        }
        int thumbH = thumbH(p);
        int thumbY = ty + (th - thumbH) * this.scroll / max;
        boolean on = (mx >= tx && mx < tx + SBAR_W && my >= thumbY && my < thumbY + thumbH)
                || this.dragging;
        g.fill(tx, thumbY, tx + SBAR_W, thumbY + thumbH, on ? C_THUMB_ON : C_THUMB);
    }

    private int thumbH(ShopData.Page p) {
        int th = gridH();
        if (p == null) {
            return th;
        }
        return Math.max(16, th * perView() / Math.max(1, p.items.size()));
    }

    private Component sidebarTip(int mx, int my) {
        int L = left() + this.pad;
        int t = sideTop();
        int count = ShopData.pageCount();
        for (int i = 1; i <= count; i++) {
            int y = t + (i - 1) * (this.sideH + SIDE_GAP);
            if (mx >= L && mx < L + this.sideW && my >= y && my < y + this.sideH) {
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
        ItemStack stack = iconFor(it);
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
                appendGunStats(sb, it.stats);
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
    private static void appendGunStats(StringBuilder sb, JsonObject s) {
        String type = optStr(s, "GunType");
        if (!type.isEmpty()) {
            sb.append('\n').append("§7类型 §f").append(gunTypeName(type));
        }

        double dmg = optDbl(s, "Damage", -1);
        double hs = optDbl(s, "Headshot", -1);
        if (dmg >= 0) {
            sb.append('\n').append("§7伤害 §f").append(trim(dmg));
            if (hs > 0) {
                sb.append(" §7(爆头 ×").append(trim(hs)).append(")");
            }
        }

        double vel = optDbl(s, "Velocity", -1);
        if (vel >= 0) {
            sb.append('\n').append("§7弹速 §f").append(trim(vel));
        }

        int rpm = (int) optDbl(s, "RPM", -1);
        if (rpm > 0) {
            sb.append('\n').append("§7射速 §f").append(rpm).append(" 发/分");
        } else if (s.has("BoltActionTime")) {
            sb.append('\n').append("§7射速 §f栓动（拉栓 ")
                    .append(trim(optDbl(s, "BoltActionTime", 0))).append(" tick）");
        }

        int mag = (int) optDbl(s, "Magazine", -1);
        if (mag > 0) {
            sb.append('\n').append("§7弹匣 §f").append(mag).append(" 发");
        }

        double spread = optDbl(s, "Spread", -1);
        if (spread > 0) {
            sb.append('\n').append("§7散布 §f").append(trim(spread));
        }

        double bypass = optDbl(s, "BypassesArmor", -1);
        if (bypass > 0) {
            sb.append('\n').append("§7穿甲 §f").append((int) Math.round(bypass * 100)).append("%");
        }

        double weight = optDbl(s, "Weight", -1);
        if (weight > 0) {
            sb.append('\n').append("§7重量 §f").append(trim(weight));
        }

        double nrt = optDbl(s, "NormalReloadTime", -1);
        double ert = optDbl(s, "EmptyReloadTime", -1);
        if (nrt > 0 || ert > 0) {
            sb.append('\n').append("§7换弹 §f");
            if (nrt > 0) {
                sb.append(trim(nrt / 20.0)).append(" 秒");
            }
            if (ert > 0) {
                sb.append(" §7/ 空仓 ").append(trim(ert / 20.0)).append(" 秒");
            }
        }

        double ed = optDbl(s, "ExplosionDamage", -1);
        double er = optDbl(s, "ExplosionRadius", -1);
        if (ed > 0) {
            sb.append('\n').append("§7爆炸 §f").append(trim(ed));
            if (er > 0) {
                sb.append(" §7半径 ").append(trim(er));
            }
        }

        double zoom = optDbl(s, "DefaultZoom", -1);
        double minZ = optDbl(s, "MinZoom", -1);
        double maxZ = optDbl(s, "MaxZoom", -1);
        if (zoom > 0 || maxZ > 0) {
            sb.append('\n').append("§7倍镜 §f");
            if (maxZ > 0 && minZ > 0 && maxZ > minZ) {
                sb.append(trim(minZ)).append("× ~ ").append(trim(maxZ)).append('×');
            } else if (zoom > 0) {
                sb.append(trim(zoom)).append('×');
            }
        }

        int amount = (int) optDbl(s, "ProjectileAmount", -1);
        if (amount > 1) {
            sb.append('\n').append("§7弹丸数 §f").append(amount);
        }
    }

    private static String gunTypeName(String raw) {
        switch (raw) {
            case "Rifle": return "步枪";
            case "Shotgun": return "霰弹枪";
            case "Sniper": return "狙击枪";
            case "MachineGun": return "机枪";
            case "Handgun": return "手枪";
            case "SMG": return "冲锋枪";
            case "DirectLauncher": return "直射发射器";
            case "CurvedLauncher": return "曲射发射器";
            case "Special": return "特殊";
            default: return raw;
        }
    }

    private static String optStr(JsonObject o, String k) {
        try {
            return o.has(k) ? o.get(k).getAsString() : "";
        } catch (Exception e) {
            return "";
        }
    }

    private static double optDbl(JsonObject o, String k, double def) {
        try {
            return o.has(k) ? o.get(k).getAsDouble() : def;
        } catch (Exception e) {
            return def;
        }
    }

    /** 去掉多余的小数位：12.0 -> 12，45.7 -> 45.7。 */
    private static String trim(double v) {
        if (Math.abs(v - Math.rint(v)) < 1e-6) {
            return String.valueOf((long) Math.rint(v));
        }
        String s2 = String.format("%.2f", v);
        while (s2.endsWith("0")) {
            s2 = s2.substring(0, s2.length() - 1);
        }
        if (s2.endsWith(".")) {
            s2 = s2.substring(0, s2.length() - 1);
        }
        return s2;
    }

    private ShopData.Item itemAt(double mx, double my) {
        ShopData.Page p = currentPage();
        if (p == null) {
            return null;
        }
        int gl = gridLeft();
        int gt = gridTop();
        for (int shown = 0; shown < perView(); shown++) {
            int idx = this.scroll + shown;
            if (idx >= p.items.size()) {
                break;
            }
            int col = shown % this.cols;
            int row = shown / this.cols;
            int x = gl + col * (this.cellW + CGAP_X);
            int y = gt + row * (this.cellH + CGAP_Y);
            if (mx >= x && mx < x + this.cellW && my >= y && my < y + this.cellH) {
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
        int th = gridH();
        int thumbH = thumbH(p);
        int thumbY = gridTop() + (th - thumbH) * this.scroll / maxScroll(p);
        return mx >= trackX() && mx < trackX() + SBAR_W && my >= thumbY && my < thumbY + thumbH;
    }

    @Override
    public boolean mouseClicked(double mx, double my, int button) {
        ShopData.Page p = currentPage();

        if (p != null && maxScroll(p) > 0
                && mx >= trackX() && mx < trackX() + SBAR_W
                && my >= gridTop() && my < gridTop() + gridH()) {
            if (inThumb(mx, my)) {
                this.dragging = true;
                int th = gridH();
                int thumbH = thumbH(p);
                int thumbY = gridTop() + (th - thumbH) * this.scroll / maxScroll(p);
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
        int th = gridH();
        int thumbH = thumbH(p);
        double ratio = (my - gridTop() - thumbH / 2.0) / Math.max(1, th - thumbH);
        this.scroll = clamp((int) Math.round(ratio * max), 0, max);
    }

    @Override
    public boolean mouseDragged(double mx, double my, int button, double dx, double dy) {
        ShopData.Page p = currentPage();
        if (this.dragging && p != null) {
            int max = maxScroll(p);
            int th = gridH();
            int thumbH = thumbH(p);
            double ratio = (my - this.dragOffset - gridTop()) / Math.max(1, th - thumbH);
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
        int next = clamp((int) Math.round(this.scroll - delta * this.cols), 0, maxScroll(p));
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
        PanelChatFilter.arm(trigger);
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

    // ── 图标 ──

    /**
     * 载具没有对应物品，只能用它自己的侧视图。
     *
     * 两种图，尺寸不同，画法也不同：
     * <pre>
     *   textures/vehicle_icon/&lt;id&gt;_icon.png          256x64  横版侧视（39 台有）
     *   textures/vehicle_icon/container/&lt;id&gt;.png      128x128 方形（type_63 只有这个）
     * </pre>
     * j_16 的 JSON 里 VehicleIcon 直接写的就是 a_10a 的图；drone / mortar
     * 的 JSON 根本没写 VehicleIcon，只能退回矿车。
     */
    private static final Map<String, ResourceLocation> VEH_WIDE = new HashMap<>();
    private static final Map<String, ResourceLocation> VEH_SQUARE = new HashMap<>();

    static {
        String[] wide = {
                "a_10a", "ac_130h", "ah_6", "air_sheep", "annihilator", "bl_132", "bmp_2",
                "bradley", "fh_77bw", "happiest_ghast", "hpj_11", "ju_87", "kirov",
                "kv_16", "laser_tower", "lav_150", "lav_25", "lav_ad", "m_1a_2", "mi_28",
                "mk_42", "mle_1934", "plz_05", "prism_tank", "sodayo_pick_up",
                "sodayo_pick_up_hmg", "sodayo_pick_up_rocket", "sodayo_pick_up_tow",
                "speedboat", "t_90a", "tiny_speedboat", "tom_6", "tow", "truck",
                "vehicle_assembling_table", "waveforce_tower", "wheel_chair", "yx_100", "ztz_99a"
        };
        for (String id : wide) {
            VEH_WIDE.put(id, new ResourceLocation("superbwarfare",
                    "textures/vehicle_icon/" + id + "_icon.png"));
        }
        // j_16 在自己的 JSON 里就指到 a_10a 的图
        VEH_WIDE.put("j_16", new ResourceLocation("superbwarfare",
                "textures/vehicle_icon/a_10a_icon.png"));
        // type_63 只有 container 下的方形图
        VEH_SQUARE.put("type_63", new ResourceLocation("superbwarfare",
                "textures/vehicle_icon/container/type_63.png"));
    }

    private static boolean hasSquareIcon(String id) {
        return VEH_SQUARE.containsKey(id);
    }

    /**
     * 商品 id（可能带 SNBT）→ 物品图标。
     *
     * shop.json 里有的 id 省略了命名空间（如 handgun_ammo），数据包按 superbwarfare
     * 处理；直接交给 tryParse 会被当成 minecraft:handgun_ammo 而找不到。
     */
    private static ItemStack iconFor(ShopData.Item it) {
        try {
            String raw = it.id;
            String idPart = raw;
            String nbtPart = null;
            int brace = raw.indexOf('{');
            if (brace > 0) {
                idPart = raw.substring(0, brace);
                nbtPart = raw.substring(brace);
            }
            if (idPart.indexOf(':') < 0) {
                idPart = "superbwarfare:" + idPart;
            }
            ResourceLocation rl = ResourceLocation.tryParse(idPart);
            if (rl == null) {
                return ItemStack.EMPTY;
            }
            Item item = BuiltInRegistries.ITEM.get(rl);
            if (item == null || item == Items.AIR) {
                return ItemStack.EMPTY;
            }
            ItemStack stack = new ItemStack(item, Math.max(1, Math.min(64, it.count)));
            if (nbtPart != null) {
                CompoundTag tag = TagParser.parseTag(nbtPart);
                stack.setTag(tag);
            }
            return stack;
        } catch (Exception e) {
            return ItemStack.EMPTY;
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
