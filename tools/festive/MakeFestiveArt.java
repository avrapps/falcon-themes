/*
 * Draws the festive theme art (own work, no third-party images): header strips and pattern tiles
 * for `diwali` and `christmas`. Output is PNG; tools/festive/make_festive.sh turns it into WebP.
 *
 *   java tools/festive/MakeFestiveArt.java <out-dir>
 *
 * Layout rules for header strips (1200 x 240, transparent): the app crops the strip to the Home
 * header band anchored at the bottom, so art lives in the lower half, between 30% and 80% of the
 * width (the top-left carries the title, the top-right the toolbar icons, the bottom-right the
 * Lottie). Pattern tiles are 256 x 256 and seamless (motifs that cross an edge are drawn again on
 * the other side).
 */

import javax.imageio.ImageIO;
import java.awt.*;
import java.awt.geom.*;
import java.awt.image.BufferedImage;
import java.io.File;
import java.util.Random;

public class MakeFestiveArt {
    public static void main(String[] args) throws Exception {
        File out = new File(args.length > 0 ? args[0] : "build/festive");
        out.mkdirs();
        write(diwaliHeader(), new File(out, "diwali-header.png"));
        write(rangoliTile(new Color(0xB45309), new Color(0x7A1F3D)), new File(out, "diwali-pattern.png"));
        write(rangoliTile(new Color(0xFCD34D), new Color(0xF59E0B)), new File(out, "diwali-pattern-dark.png"));
        write(christmasHeader(), new File(out, "christmas-header.png"));
        write(snowTile(new Color(0x4F6F8C)), new File(out, "christmas-pattern.png"));
        write(snowTile(new Color(0xD6E4F0)), new File(out, "christmas-pattern-dark.png"));
    }

    static void write(BufferedImage img, File f) throws Exception {
        ImageIO.write(img, "png", f);
        System.out.println("wrote " + f);
    }

    static Graphics2D g(BufferedImage img) {
        Graphics2D g = img.createGraphics();
        g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        g.setRenderingHint(RenderingHints.KEY_RENDERING, RenderingHints.VALUE_RENDER_QUALITY);
        g.setRenderingHint(RenderingHints.KEY_STROKE_CONTROL, RenderingHints.VALUE_STROKE_PURE);
        return g;
    }

    // ── Diwali ────────────────────────────────────────────────────────────────

    static BufferedImage diwaliHeader() {
        BufferedImage img = new BufferedImage(1200, 240, BufferedImage.TYPE_INT_ARGB);
        Graphics2D g = g(img);
        // Marigold strands between the lamps, then five diyas.
        int[] xs = {400, 500, 600, 700, 800};
        for (int i = 0; i < xs.length - 1; i++) marigoldStrand(g, xs[i] + 30, xs[i + 1] - 30, 214);
        for (int i = 0; i < xs.length; i++) diya(g, xs[i], 222, i == 2 ? 1.15 : 1.0);
        g.dispose();
        return img;
    }

    /** A clay lamp: bowl, rim, flame and glow. (cx, base) is the bottom centre of the bowl. */
    static void diya(Graphics2D g, double cx, double base, double s) {
        double w = 64 * s, h = 26 * s;
        // Glow
        float r = (float) (46 * s);
        Point2D c = new Point2D.Double(cx, base - h - 22 * s);
        g.setPaint(new RadialGradientPaint(c, r, new float[]{0f, 1f},
                new Color[]{new Color(255, 196, 64, 120), new Color(255, 196, 64, 0)}));
        g.fill(new Ellipse2D.Double(c.getX() - r, c.getY() - r, 2 * r, 2 * r));
        // Bowl
        Path2D bowl = new Path2D.Double();
        bowl.moveTo(cx - w / 2, base - h);
        bowl.curveTo(cx - w / 2, base + 2 * s, cx + w / 2, base + 2 * s, cx + w / 2, base - h);
        bowl.curveTo(cx + w / 4, base - h + 6 * s, cx - w / 4, base - h + 6 * s, cx - w / 2, base - h);
        bowl.closePath();
        g.setPaint(new GradientPaint((float) cx, (float) (base - h), new Color(0x9A2A4D), (float) cx, (float) base, new Color(0x5C1430)));
        g.fill(bowl);
        // Rim and dots
        g.setColor(new Color(0xD97706));
        g.setStroke(new BasicStroke((float) (3 * s), BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND));
        g.draw(new Arc2D.Double(cx - w / 2, base - h - 5 * s, w, 12 * s, 180, 180, Arc2D.OPEN));
        for (int i = -2; i <= 2; i++) {
            double d = 3.2 * s;
            g.fill(new Ellipse2D.Double(cx + i * 10 * s - d / 2, base - h / 2 - d / 2 + Math.abs(i) * -1.5 * s, d, d));
        }
        // Flame
        double fx = cx + w / 2 - 10 * s, fy = base - h - 2 * s;
        Path2D flame = new Path2D.Double();
        flame.moveTo(fx, fy);
        flame.curveTo(fx - 9 * s, fy - 6 * s, fx - 5 * s, fy - 20 * s, fx + 2 * s, fy - 30 * s);
        flame.curveTo(fx + 8 * s, fy - 18 * s, fx + 9 * s, fy - 6 * s, fx, fy);
        flame.closePath();
        g.setPaint(new GradientPaint((float) fx, (float) fy, new Color(0xEA580C), (float) fx, (float) (fy - 30 * s), new Color(0xFDE68A)));
        g.fill(flame);
    }

    /** A gently sagging string of marigold flowers. */
    static void marigoldStrand(Graphics2D g, double x0, double x1, double y) {
        int n = 6;
        for (int i = 0; i <= n; i++) {
            double t = i / (double) n;
            double x = x0 + (x1 - x0) * t;
            double yy = y - 10 + 14 * Math.sin(Math.PI * t);
            flower(g, x, yy, 6.5, i % 2 == 0 ? new Color(0xF59E0B) : new Color(0xEA580C));
        }
    }

    static void flower(Graphics2D g, double x, double y, double r, Color c) {
        g.setColor(c);
        for (int k = 0; k < 8; k++) {
            double a = k * Math.PI / 4;
            g.fill(new Ellipse2D.Double(x + Math.cos(a) * r * 0.55 - r * 0.45, y + Math.sin(a) * r * 0.55 - r * 0.45, r * 0.9, r * 0.9));
        }
        g.setColor(c.darker());
        g.fill(new Ellipse2D.Double(x - r * 0.35, y - r * 0.35, r * 0.7, r * 0.7));
    }

    /** Rangoli motif, seamless: one flower in the middle and quarter flowers on the corners. */
    static BufferedImage rangoliTile(Color line, Color accent) {
        int s = 256;
        BufferedImage img = new BufferedImage(s, s, BufferedImage.TYPE_INT_ARGB);
        Graphics2D g = g(img);
        for (int dx = -1; dx <= 1; dx++)
            for (int dy = -1; dy <= 1; dy++) {
                rangoli(g, s / 2.0 + dx * s, s / 2.0 + dy * s, 58, line, accent);
                rangoli(g, dx * s, dy * s, 34, line, accent);
            }
        g.dispose();
        return img;
    }

    static void rangoli(Graphics2D g, double cx, double cy, double r, Color line, Color accent) {
        g.setStroke(new BasicStroke(2.4f, BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND));
        g.setColor(line);
        for (int k = 0; k < 8; k++) {
            double a = k * Math.PI / 4;
            Path2D petal = new Path2D.Double();
            double tipX = cx + Math.cos(a) * r, tipY = cy + Math.sin(a) * r;
            double nx = -Math.sin(a) * r * 0.32, ny = Math.cos(a) * r * 0.32;
            double mx = cx + Math.cos(a) * r * 0.5, my = cy + Math.sin(a) * r * 0.5;
            petal.moveTo(cx + Math.cos(a) * r * 0.18, cy + Math.sin(a) * r * 0.18);
            petal.quadTo(mx + nx, my + ny, tipX, tipY);
            petal.quadTo(mx - nx, my - ny, cx + Math.cos(a) * r * 0.18, cy + Math.sin(a) * r * 0.18);
            g.draw(petal);
            g.setColor(accent);
            double d = r * 0.09;
            double px = cx + Math.cos(a + Math.PI / 8) * r * 0.78, py = cy + Math.sin(a + Math.PI / 8) * r * 0.78;
            g.fill(new Ellipse2D.Double(px - d / 2, py - d / 2, d, d));
            g.setColor(line);
        }
        g.draw(new Ellipse2D.Double(cx - r * 0.16, cy - r * 0.16, r * 0.32, r * 0.32));
        g.setColor(accent);
        g.fill(new Ellipse2D.Double(cx - r * 0.07, cy - r * 0.07, r * 0.14, r * 0.14));
    }

    // ── Christmas ─────────────────────────────────────────────────────────────

    static BufferedImage christmasHeader() {
        BufferedImage img = new BufferedImage(1200, 240, BufferedImage.TYPE_INT_ARGB);
        Graphics2D g = g(img);
        Random rnd = new Random(25);
        // A pine garland along the bottom with baubles and holly.
        double x0 = 380, x1 = 880;
        for (double x = x0; x <= x1; x += 7) {
            double t = (x - x0) / (x1 - x0);
            double y = 190 - 10 * Math.sin(Math.PI * t);
            for (int k = 0; k < 3; k++) needle(g, x, y, rnd);
        }
        double[][] baubles = {{425, 0xC62828}, {515, 0xD4AF37}, {605, 0xC62828}, {695, 0x2E7D9A}, {775, 0xD4AF37}, {845, 0xC62828}};
        for (int i = 0; i < baubles.length; i++) {
            double x = baubles[i][0];
            double t = (x - x0) / (x1 - x0);
            double y = 190 - 10 * Math.sin(Math.PI * t);
            bauble(g, x, y - 6, i % 2 == 0 ? 15 : 12, new Color((int) baubles[i][1]));
        }
        holly(g, 560, 166);
        holly(g, 740, 166);
        g.dispose();
        return img;
    }

    static void needle(Graphics2D g, double x, double y, Random rnd) {
        double a = -Math.PI / 2 + (rnd.nextDouble() - 0.5) * 2.6;
        double len = 14 + rnd.nextDouble() * 12;
        g.setStroke(new BasicStroke(2.2f, BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND));
        g.setColor(rnd.nextDouble() < 0.3 ? new Color(0x4C9A64) : new Color(rnd.nextBoolean() ? 0x1E5631 : 0x2F7A47));
        g.draw(new Line2D.Double(x, y, x + Math.cos(a) * len, y + Math.sin(a) * len * 0.8));
    }

    static void bauble(Graphics2D g, double cx, double top, double r, Color c) {
        g.setColor(new Color(0xB08D2A));
        g.fill(new Rectangle2D.Double(cx - r * 0.3, top, r * 0.6, r * 0.35));
        double cy = top + r * 0.35 + r;
        g.setPaint(new RadialGradientPaint(new Point2D.Double(cx - r * 0.35, cy - r * 0.35), (float) (r * 1.4),
                new float[]{0f, 1f}, new Color[]{c.brighter(), c.darker()}));
        g.fill(new Ellipse2D.Double(cx - r, cy - r, 2 * r, 2 * r));
        g.setColor(new Color(255, 255, 255, 150));
        g.fill(new Ellipse2D.Double(cx - r * 0.55, cy - r * 0.6, r * 0.35, r * 0.25));
    }

    static void holly(Graphics2D g, double x, double y) {
        g.setColor(new Color(0x1E5631));
        for (int s = -1; s <= 1; s += 2) {
            Path2D leaf = new Path2D.Double();
            leaf.moveTo(x, y);
            leaf.quadTo(x + s * 14, y - 12, x + s * 28, y - 4);
            leaf.quadTo(x + s * 14, y + 6, x, y);
            g.fill(leaf);
        }
        g.setColor(new Color(0xC62828));
        for (int i = 0; i < 3; i++) g.fill(new Ellipse2D.Double(x - 9 + i * 6, y - 3 - (i == 1 ? 4 : 0), 7, 7));
    }

    /** Small six-armed snowflakes, seamless. */
    static BufferedImage snowTile(Color c) {
        int s = 256;
        BufferedImage img = new BufferedImage(s, s, BufferedImage.TYPE_INT_ARGB);
        Graphics2D g = g(img);
        double[][] flakes = {{64, 70, 20}, {190, 40, 12}, {170, 170, 18}, {40, 200, 10}, {250, 120, 9}};
        for (double[] f : flakes)
            for (int dx = -1; dx <= 1; dx++)
                for (int dy = -1; dy <= 1; dy++) snowflake(g, f[0] + dx * s, f[1] + dy * s, f[2], c);
        g.dispose();
        return img;
    }

    static void snowflake(Graphics2D g, double cx, double cy, double r, Color c) {
        g.setColor(c);
        g.setStroke(new BasicStroke((float) Math.max(1.6, r / 8), BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND));
        for (int k = 0; k < 6; k++) {
            double a = k * Math.PI / 3;
            double ex = cx + Math.cos(a) * r, ey = cy + Math.sin(a) * r;
            g.draw(new Line2D.Double(cx, cy, ex, ey));
            double bx = cx + Math.cos(a) * r * 0.6, by = cy + Math.sin(a) * r * 0.6;
            for (int sgn = -1; sgn <= 1; sgn += 2) {
                double b = a + sgn * Math.PI / 4;
                g.draw(new Line2D.Double(bx, by, bx + Math.cos(b) * r * 0.3, by + Math.sin(b) * r * 0.3));
            }
        }
    }
}
