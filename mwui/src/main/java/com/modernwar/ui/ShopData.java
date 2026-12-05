package com.modernwar.ui;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.packs.resources.Resource;
import net.minecraft.server.packs.resources.ResourceManager;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.TagParser;

import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

/**
 * 商品表读取器。
 *
 * <b>为什么不走 ResourceManager：</b>
 * 客户端 {@code ReloadableResourceManager} 用的是 {@code PackType.CLIENT_RESOURCES}，
 * 它只认 {@code assets/}；而服务端逻辑资源的 {@code data/} 在客户端这边读不到。
 * 所以商品表固定放在 {@code assets/modernwarui/shop.json}，
 * 并且优先用 {@link Class#getResourceAsStream} 直接从 jar 里读 —— 这条路径
 * 不受资源包类型、也不受 reload 时序影响，是唯一稳的读法。
 */
public final class ShopData {

    /** 商品表在 jar 内的位置（相对 classpath 根）。 */
    private static final String CLASSPATH_MAIN = "/assets/modernwarui/shop.json";
    /** 兼容旧布局：曾经放在 data/ 下。 */
    private static final String CLASSPATH_LEGACY = "/data/modernwar/shop.json";

    private static final ResourceLocation LOCATION =
            new ResourceLocation("modernwarui", "shop.json");

    private static boolean loaded = false;
    private static final List<Page> PAGES = new ArrayList<>();

    private static int sellRatioNum = 700;
    private static int sellRatioDen = 1000;
    private static int buyBase = 1000;
    private static int sellOneBase = 2000;
    private static int sellTrig = 38;
    private static int pointsTrig = 39;
    private static int firstPageTrig = 40;

    private ShopData() {
    }

    // ------------------------------------------------------------------ 数据类

    public static final class Item {
        public final int idx;
        public final String label;
        public final int price;
        public final String kind;
        public final String id;
        public final int count;
        public final boolean sellable;
        /** 枪械数值表；非枪械为 null。 */
        public final JsonObject stats;

        Item(int idx, String label, int price, String kind, String id, int count,
             boolean sellable, JsonObject stats) {
            this.idx = idx;
            this.label = label;
            this.price = price;
            this.kind = kind;
            this.id = id;
            this.count = count;
            this.sellable = sellable;
            this.stats = stats;
        }

        /** 购买触发号 = buyBase + idx。 */
        public int buyTrigger() {
            return buyBase + idx;
        }

        /** 单件回收触发号 = sellOneBase + idx。 */
        public int sellTrigger() {
            return sellOneBase + idx;
        }

        public boolean isVehicle() {
            return "v".equals(kind);
        }
    }

    public static final class Page {
        public final int n;
        public final String name;
        public final List<Item> items;

        Page(int n, String name, List<Item> items) {
            this.n = n;
            this.name = name;
            this.items = items;
        }
    }

    // ------------------------------------------------------------------ 读取

    public static int pageCount() {
        return PAGES.size();
    }

    /**
     * 按页号取页。{@code n} 是 <b>1 基</b>页号（等于 {@link Page#n}），不是列表下标 ——
     * 商店左栏、{@code /mw} 命令、悬浮提示全部按 1 基传参。
     *
     * <p>0.2.0 及以前这里收的是列表下标，而调用方传的是 1 基页号，
     * 结果第 15 个分类越界返回 null，左栏显示成兜底文案「第 15 页」，
     * 并且每个分类的页名整体错位一页。
     */
    public static Page page(int n) {
        if (PAGES.isEmpty()) {
            return null;
        }
        if (n >= 1 && n <= PAGES.size()) {
            Page p = PAGES.get(n - 1);
            if (p != null && p.n == n) {
                return p;
            }
        }
        for (Page p : PAGES) {
            if (p != null && p.n == n) {
                return p;
            }
        }
        return null;
    }

    /** 全部页（只读视图）。 */
    public static List<Page> pages() {
        return java.util.Collections.unmodifiableList(PAGES);
    }

    public static int sellRatioNum() {
        return sellRatioNum;
    }

    public static int sellRatioDen() {
        return sellRatioDen;
    }

    public static int buyBase() {
        return buyBase;
    }

    public static int sellOneBase() {
        return sellOneBase;
    }

    public static int sellTrig() {
        return sellTrig;
    }

    public static int pointsTrig() {
        return pointsTrig;
    }

    public static int firstPageTrig() {
        return firstPageTrig;
    }

    /** 第 n 页（1 起）的打开触发号。 */
    public static int pageTrigger(int n) {
        return firstPageTrig + n - 1;
    }

    public static boolean isLoaded() {
        return loaded && !PAGES.isEmpty();
    }

    /**
     * 保证商品表已加载。界面 {@code init()} 里必须调，
     * 否则资源重载时序不对时会画出空商店。
     */
    public static void ensureLoaded() {
        if (isLoaded()) {
            return;
        }
        try {
            parse(null);
        } catch (Exception e) {
            loaded = false;
        }
    }

    /** 资源重载钩子（可选）；失败不影响 classpath 兜底。 */
    public static boolean parse(ResourceManager rm) {
        PAGES.clear();
        JsonObject root = readFromClasspath();
        if (root == null) {
            root = readFromResourceManager(rm);
        }
        if (root == null) {
            loaded = false;
            return false;
        }
        try {
            if (root.has("sell_ratio_num")) {
                sellRatioNum = root.get("sell_ratio_num").getAsInt();
            }
            if (root.has("sell_ratio_den")) {
                sellRatioDen = root.get("sell_ratio_den").getAsInt();
            }
            if (root.has("buy_base")) {
                buyBase = root.get("buy_base").getAsInt();
            }
            if (root.has("sell_one_base")) {
                sellOneBase = root.get("sell_one_base").getAsInt();
            }
            if (root.has("sell_trig")) {
                sellTrig = root.get("sell_trig").getAsInt();
            }
            if (root.has("points_trig")) {
                pointsTrig = root.get("points_trig").getAsInt();
            }
            if (root.has("first_page_trig")) {
                firstPageTrig = root.get("first_page_trig").getAsInt();
            }
            for (var pe : root.getAsJsonArray("pages")) {
                JsonObject po = pe.getAsJsonObject();
                List<Item> items = new ArrayList<>();
                for (var ie : po.getAsJsonArray("items")) {
                    JsonObject io = ie.getAsJsonObject();
                    JsonObject st = null;
                    if (io.has("stats") && io.get("stats").isJsonObject()) {
                        st = io.getAsJsonObject("stats");
                    }
                    items.add(new Item(
                            io.get("idx").getAsInt(),
                            io.get("label").getAsString(),
                            io.get("price").getAsInt(),
                            io.get("kind").getAsString(),
                            io.get("id").getAsString(),
                            io.get("count").getAsInt(),
                            io.has("sellable") && io.get("sellable").getAsBoolean(),
                            st));
                }
                PAGES.add(new Page(po.get("n").getAsInt(), po.get("name").getAsString(), items));
            }
        } catch (Exception e) {
            PAGES.clear();
            loaded = false;
            return false;
        }
        loaded = !PAGES.isEmpty();
        return loaded;
    }

    private static JsonObject readFromClasspath() {
        for (String path : new String[]{CLASSPATH_MAIN, CLASSPATH_LEGACY}) {
            try (InputStream in = ShopData.class.getResourceAsStream(path)) {
                if (in == null) {
                    continue;
                }
                InputStreamReader r = new InputStreamReader(in, StandardCharsets.UTF_8);
                return JsonParser.parseReader(r).getAsJsonObject();
            } catch (Exception ignored) {
                // 试下一个
            }
        }
        return null;
    }

    private static JsonObject readFromResourceManager(ResourceManager rm) {
        if (rm == null) {
            return null;
        }
        try {
            Optional<Resource> res = rm.getResource(LOCATION);
            if (res.isEmpty()) {
                return null;
            }
            try (InputStream in = res.get().open()) {
                InputStreamReader r = new InputStreamReader(in, StandardCharsets.UTF_8);
                return JsonParser.parseReader(r).getAsJsonObject();
            }
        } catch (Exception e) {
            return null;
        }
    }

    // ------------------------------------------------------------------ 图标

    /**
     * 把商品 id 解析成可用于渲染的物品栈。
     * 商品 id 可能带 SNBT（如 {@code c4_bomb{Control:1b}}）也可能省略命名空间。
     */
    public static ItemStack iconFor(Item it) {
        String raw = it.id;
        String nbtPart = null;
        int brace = raw.indexOf('{');
        if (brace >= 0) {
            nbtPart = raw.substring(brace);
            raw = raw.substring(0, brace);
        }
        if (!raw.contains(":")) {
            raw = "superbwarfare:" + raw;
        }
        ResourceLocation rl = ResourceLocation.tryParse(raw);
        ItemStack stack = ItemStack.EMPTY;
        if (rl != null) {
            var item = BuiltInRegistries.ITEM.get(rl);
            if (item != null && item != Items.AIR) {
                stack = new ItemStack(item, Math.max(1, it.count));
            }
        }
        if (stack.isEmpty()) {
            stack = new ItemStack(it.isVehicle() ? Items.MINECART : Items.BARRIER,
                    Math.max(1, it.count));
        }
        if (nbtPart != null && !nbtPart.isEmpty()) {
            try {
                var tag = TagParser.parseTag(nbtPart);
                stack.setTag(tag);
            } catch (Exception ignored) {
                // NBT 写坏了就当没有
            }
        }
        return stack;
    }
}
