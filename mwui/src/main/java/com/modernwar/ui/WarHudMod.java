package com.modernwar.ui;

import net.minecraftforge.api.distmarker.Dist;
import net.minecraftforge.client.event.RegisterGuiOverlaysEvent;
import net.minecraftforge.eventbus.api.SubscribeEvent;
import net.minecraftforge.fml.common.Mod;

/**
 * 把 {@link WarHud} 挂到 GUI 上。
 *
 * <p>注册 overlay 是 MOD 总线事件，渲染拦截是 FORGE 总线事件，两条总线不能共用
 * 同一个 {@code @EventBusSubscriber}，所以拆成两个类。
 */
@Mod.EventBusSubscriber(modid = Modernwarui.MODID, value = Dist.CLIENT,
        bus = Mod.EventBusSubscriber.Bus.MOD)
public final class WarHudMod {

    private WarHudMod() {
    }

    @SubscribeEvent
    public static void register(RegisterGuiOverlaysEvent event) {
        event.registerAboveAll("modernwar_sidebar", (gui, g, partialTick, screenW, screenH) ->
                WarHud.render(g, screenW, screenH));
    }
}
