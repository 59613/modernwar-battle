package com.modernwar.ui;

import java.util.HashMap;
import java.util.Map;

import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.TagParser;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;

/**
 * 商店商品 → 图标来源。
 *
 * <p>两类商品需要完全不同的处理：
 * <ul>
 *   <li><b>普通物品</b>：{@code BuiltInRegistries.ITEM} 查一下就有 Icon。</li>
 *   <li><b>载具</b>：商店里 {@code kind='v'} 的商品没有对应 {@code Item}（{@code truck}、
 *       {@code t_90a} 都不在 {@code ModItems} 里），只能用卓越前线自己的侧视图
 *       {@code textures/vehicle_icon/<id>_icon.png}。</li>
 * </ul>
 *
 * <p><b>载具图是怎么来的：</b>本体用 {@code ContainerItemDecorator implements
 * net.minecraftforge.client.IItemDecorator}，在物品槽里从
 * {@code VehicleEntity.getVehicleItemIcon()} 取图，再用
 * {@code RenderHelper.preciseBlit(..., 200.0f, 0,0,16,16,16,16)} 把 256×64 的侧视图
 * 缩进 16×16 格。我们复刻同一张图、按等比缩到 40×10。
 *
 * <p>两种尺寸：
 * <pre>
 *   textures/vehicle_icon/&lt;id&gt;_icon.png       256x64   横版侧视（39 台有）
 *   textures/vehicle_icon/container/&lt;id&gt;.png   128x128  方形（type_63 只有这个）
 * </pre>
 * {@code j_16} 的 JSON 里 {@code VehicleIcon} 直接写的就是 a_10a 的图；
 * {@code drone} / {@code mortar} 的 JSON 根本没写，只能退回矿车。
 */
final class ShopIcons {

    private ShopIcons() {
    }

    /** 256×64 横版侧视图。 */
    static final Map<String, ResourceLocation> WIDE = new HashMap<>();
    /** 128×128 方形图。 */
    static final Map<String, ResourceLocation> SQUARE = new HashMap<>();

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
            WIDE.put(id, new ResourceLocation("superbwarfare",
                    "textures/vehicle_icon/" + id + "_icon.png"));
        }
        // j_16 在自己的 JSON 里就指到 a_10a 的图
        WIDE.put("j_16", new ResourceLocation("superbwarfare",
                "textures/vehicle_icon/a_10a_icon.png"));
        // type_63 只有 container 下的方形图
        SQUARE.put("type_63", new ResourceLocation("superbwarfare",
                "textures/vehicle_icon/container/type_63.png"));
    }

    static boolean hasWide(String id) {
        return WIDE.containsKey(id);
    }

    static boolean hasSquare(String id) {
        return SQUARE.containsKey(id);
    }

    /**
     * 商品 id（可能带 SNBT）→ 物品栈。
     *
     * <p>shop.json 里有的 id 省略了命名空间（如 {@code handgun_ammo}），数据包按
     * {@code superbwarfare} 处理；直接交给 {@code tryParse} 会被当成
     * {@code minecraft:handgun_ammo} 而找不到。
     */
    static ItemStack iconFor(ShopData.Item it) {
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
}
