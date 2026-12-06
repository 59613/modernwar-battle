package com.modernwar.ui;

import com.google.gson.JsonObject;

/**
 * 枪械数值 → 可读文本。
 *
 * <p>数据来自数据包构建时从卓越前线 {@code sbw/guns/<id>.json} 抽出的原始字段
 * （{@code shop.json} 里每件商品的 {@code stats}），键名与那边保持一致。
 *
 * <p><b>为什么不改成运行时读 {@code GunData}：</b>那些 json 是<b>服务端数据包</b>
 * 里的数据。单人/局域网时客户端与服务器同进程，能拿到；但专用服务器上客户端
 * 读不到，{@code GunData.get(stack, GunProp.X)} 会退化成默认值 —— 而这是个纯客户端
 * GUI。构建期静态抄一份，在任何环境下取值都一致。
 *
 * <p>本类无状态、不依赖 Minecraft 类，可以单独测。
 */
final class GunStats {

    private GunStats() {
    }

    /**
     * 把一条 {@code stats} 拼成多行（每行以 {@code \n} 开头，便于直接接在已有文本后）。
     */
    static void append(StringBuilder sb, JsonObject s) {
        if (s == null) {
            return;
        }
        String type = optStr(s, "GunType");
        if (!type.isEmpty()) {
            sb.append('\n').append("§7类型 §f").append(typeName(type));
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

    /** 卓越前线的 GunType 是英文枚举名，这里给玩家看中文。 */
    static String typeName(String raw) {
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

    static String optStr(JsonObject o, String k) {
        try {
            return o.has(k) ? o.get(k).getAsString() : "";
        } catch (Exception e) {
            return "";
        }
    }

    static double optDbl(JsonObject o, String k, double def) {
        try {
            return o.has(k) ? o.get(k).getAsDouble() : def;
        } catch (Exception e) {
            return def;
        }
    }

    /** 去掉多余的小数位：12.0 → 12，45.7 → 45.7。 */
    static String trim(double v) {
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
}
