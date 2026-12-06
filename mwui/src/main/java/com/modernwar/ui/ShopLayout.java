package com.modernwar.ui;

/**
 * 商店界面的几何计算（纯数学，不碰渲染、不碰 Minecraft 类）。
 *
 * <p>抽出来的原因：{@code ShopScreen} 里一半代码在处理「窗口多宽、格子多大、
 * 这一页能放几行」这类和绘制无关的算术，而且要在 GUI 缩放 4（逻辑分辨率只有
 * 480×270）时不溢出。把它独立出来后，{@code ShopScreen} 只剩「画什么、点什么」。
 *
 * <p>{@link #compute(int, int, int)} 每次窗口尺寸变化时调用一次，返回一个不可变快照；
 * 所有 getter 都是 O(1) 字段读取。
 */
final class ShopLayout {

    /** 左栏与商品网格之间额外留的间距。 */
    static final int SIDE_GAP = 1;
    /** 格子横向间距。 */
    static final int CGAP_X = 5;
    /** 格子纵向间距。 */
    static final int CGAP_Y = 3;
    /** 滚动条宽度。 */
    static final int SBAR_W = 8;

    /** 分类栏与网格之间的空隙。 */
    private static final int SIDE_TO_GRID = 8;
    /** 网格与滚动条之间的空隙。 */
    private static final int GRID_TO_SBAR = 6;
    /** 面板整体宽度上限（再宽物品名字就开始飘）。 */
    private static final int MAX_TOTAL_W = 1180;

    final int width;
    final int height;

    final int pad;
    final int sideW;
    final int sideH;
    final int cols;
    final int rows;
    final int cellW;
    final int cellH;
    final int headerH;
    final int footerH;

    private ShopLayout(int width, int height, int pad, int sideW, int sideH,
                       int cols, int rows, int cellW, int cellH, int headerH, int footerH) {
        this.width = width;
        this.height = height;
        this.pad = pad;
        this.sideW = sideW;
        this.sideH = sideH;
        this.cols = cols;
        this.rows = rows;
        this.cellW = cellW;
        this.cellH = cellH;
        this.headerH = headerH;
        this.footerH = footerH;
    }

    /** 兜底布局：窗口尺寸未知时（构造期）用，免得 getter 空指针。 */
    static ShopLayout fallback() {
        return new ShopLayout(480, 270, 12, 92, 15, 3, 5, 150, 26, 24, 24);
    }

    /**
     * 按窗口尺寸铺开：窗口越大，格子越宽、列数越多，而不是永远缩在中间一小块。
     * 同时保证 GUI 缩放 4（逻辑分辨率 480x270）也完整显示。
     */
    static ShopLayout compute(int width, int height, int pageCount) {
        int pad = 14;
        int sideW = 96;
        int sideH = 15;
        int cellW = 150;
        int cellH = 28;
        int headerH = 26;
        int footerH = 26;
        int cols = 3;
        int rows = 5;

        int sideColFull = sideColHeight(pageCount, sideH);
        int wantH = pad * 2 + headerH + sideColFull + footerH;
        int availH = height - 6;

        int guard = 0;
        while (wantH > availH && guard++ < 120) {
            if (sideH > 11) {
                sideH--;
            } else if (cellH > 22) {
                cellH--;
            } else if (headerH > 20) {
                headerH--;
            } else if (footerH > 20) {
                footerH--;
            } else if (pad > 6) {
                pad--;
            } else {
                break;
            }
            sideColFull = sideColHeight(pageCount, sideH);
            wantH = pad * 2 + headerH + sideColFull + footerH;
        }

        int contentH = Math.min(sideColFull, height - 6 - pad * 2 - headerH - footerH);
        rows = rowsFor(contentH, cellH);

        int availW = Math.min(width - 8, MAX_TOTAL_W);
        int gridAreaMax = availW - pad * 2 - sideW - SIDE_TO_GRID - GRID_TO_SBAR - SBAR_W;

        int wantCols = width >= 1500 ? 5 : (width >= 1100 ? 4 : 3);
        cols = wantCols;
        while (cols > 3 && (gridAreaMax - (cols - 1) * CGAP_X) / cols < 132) {
            cols--;
        }
        cellW = Math.max(110, Math.min(240, (gridAreaMax - (cols - 1) * CGAP_X) / cols));

        // 仍然超宽就继续收缩（先缩分类栏，再缩格子）
        while (sideW > 70 && totalW(pad, sideW, gridW(cols, cellW), 0) > availW) {
            sideW -= 4;
        }
        while (cellW > 100 && totalW(pad, sideW, gridW(cols, cellW), 0) > availW) {
            cellW -= 4;
        }
        if (rows * cellH > contentH) {
            rows = rowsFor(contentH, cellH);
        }

        return new ShopLayout(width, height, pad, sideW, sideH, cols, rows,
                cellW, cellH, headerH, footerH);
    }

    private static int sideColHeight(int pageCount, int sideH) {
        return Math.min(15, Math.max(1, pageCount)) * (sideH + SIDE_GAP);
    }

    private static int gridW(int cols, int cellW) {
        return cols * cellW + (cols - 1) * CGAP_X;
    }

    private static int totalW(int pad, int sideW, int gridW, int ignored) {
        return pad * 2 + sideW + SIDE_TO_GRID + gridW + GRID_TO_SBAR + SBAR_W;
    }

    /** 内容区能塞下几行（至少 3 行，最多 9 行）。 */
    static int rowsFor(int contentH, int cellH) {
        int r = (contentH + CGAP_Y) / (cellH + CGAP_Y);
        return Math.max(3, Math.min(9, r));
    }

    int perView() {
        return cols * rows;
    }

    int gridW() {
        return gridW(cols, cellW);
    }

    int gridH() {
        return rows * cellH + (rows - 1) * CGAP_Y;
    }

    /** 内容区高度由左侧分类栏决定（最多 15 类），商品网格随后填满它。 */
    int contentH() {
        int bySide = sideColHeight(ShopData.pageCount(), sideH);
        int cap = height - 6 - pad * 2 - headerH - footerH;
        if (cap > 0) {
            bySide = Math.min(bySide, cap);
        }
        return Math.max(bySide, 4 * (cellH + CGAP_Y));
    }

    int totalW() {
        return totalW(pad, sideW, gridW(), 0);
    }

    int totalH() {
        return pad * 2 + headerH + contentH() + footerH;
    }

    int left() {
        return Math.max(2, (width - totalW()) / 2);
    }

    int top() {
        return Math.max(2, (height - totalH()) / 2);
    }

    int sideTop() {
        return top() + pad + headerH + 2;
    }

    int gridLeft() {
        return left() + pad + sideW + SIDE_TO_GRID;
    }

    int gridTop() {
        return top() + pad + headerH;
    }

    int trackX() {
        return gridLeft() + gridW() + GRID_TO_SBAR;
    }
}
