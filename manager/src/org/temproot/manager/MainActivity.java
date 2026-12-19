package org.temproot.manager;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.DialogInterface;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.LocalSocket;
import android.net.LocalSocketAddress;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.InputType;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.BaseAdapter;
import android.widget.CompoundButton;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.RandomAccessFile;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.Date;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * 临时 Root 管理器 v1.0（开源发布版；内部迭代编号 v2.7）
 * UI 与 486 语音助手共用同一套亮/暗双主题设计语言；功能与 v2.6 保持兼容：
 * rootd 管理、应用白名单授权、请求弹窗、模块管理、日志与诊断导出。
 */
public class MainActivity extends Activity {

    static final String SOCK = "/data/local/tmp/rootd.sock";
    static final String SP = "mgr2";
    static final String VER_NAME = "1.0";
    static final String ESC_LOG = "esc_run.log";

    final Handler ui = new Handler(Looper.getMainLooper());
    final ExecutorService pool = Executors.newFixedThreadPool(4);
    SharedPreferences prefs;

    // ---------- state ----------
    volatile boolean online = false;
    volatile String rootVer = "rootd 5.0";
    volatile String suVer = "TMPROOT:2.0";
    volatile boolean wdAlive = false, overlayOk = false;
    final Set<Integer> allowed = Collections.synchronizedSet(new HashSet<Integer>());
    final List<AppRow> apps = new ArrayList<AppRow>();
    final List<ModuleRow> mods = new ArrayList<ModuleRow>();
    final Map<Integer, String> uid2pkg = new HashMap<Integer, String>();
    final Map<Integer, String> uid2label = new HashMap<Integer, String>();
    final Set<String> seenReq = new HashSet<String>();
    final Set<Integer> prompting = new HashSet<Integer>();
    int pollTick = 0;
    Runnable pollTask;
    final AtomicBoolean pollBusy = new AtomicBoolean(false);

    // ---------- views ----------
    FrameLayout content;
    View[] pages = new View[5];
    LinearLayout[] navItems = new LinearLayout[5];
    FrameLayout[] navPills = new FrameLayout[5];
    Icons.IconView[] navIcons = new Icons.IconView[5];
    TextView[] navLabels = new TextView[5];
    int curTab = -1;

    TextView topTitle, topSub, topPillText;
    View statusDot;

    // home
    TextView homeTitle, homeSub, homeUpd, statApps, statWd, statOv, escStatus, escHint, bEsc;
    FrameLayout heroIconWrap;
    Icons.IconView heroIcon;

    // apps
    AppsAdapter appsAdapter = new AppsAdapter();
    EditText appSearch;
    TextView appCount;
    ListView appList;
    View appSearchClear;
    TextView[] appSegs = new TextView[3];
    int appFilter = 0;

    // modules
    ModulesAdapter modsAdapter = new ModulesAdapter();
    TextView modsEmpty, modCount;

    // logs
    TextView logView;
    TextView[] logSegs = new TextView[3];
    int logSeg = 0;

    // settings
    Switch prefConfirm;
    TextView infoRootd, infoSu, infoUid, infoAppearance;

    // ---------- data classes ----------

    static class Res {
        String out = "";
        int rc = -1;
        boolean proto = false;
        boolean ok = false;
    }

    static class AppRow {
        String label, pkg;
        int uid;
        boolean system;
    }

    static class ModuleRow {
        String id = "", name = "", version = "", author = "", desc = "";
        boolean disabled;
    }

    // ---------- rootd io ----------

    static String rootdSync(String line) {
        LocalSocket s = new LocalSocket();
        try {
            try { s.setSoTimeout(10000); } catch (Exception ignored) { }
            s.connect(new LocalSocketAddress(SOCK, LocalSocketAddress.Namespace.FILESYSTEM));
            OutputStream os = s.getOutputStream();
            os.write((line + "\n").getBytes("UTF-8"));
            os.flush();
            InputStream is = s.getInputStream();
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = is.read(buf)) > 0) bo.write(buf, 0, n);
            return bo.toString("UTF-8");
        } catch (Exception e) {
            return null;
        } finally {
            try { s.close(); } catch (Exception ignored) { }
        }
    }

    static Res parse(String raw) {
        Res r = new Res();
        if (raw == null) return r;
        String s = raw;
        String done = "__DONE__";
        int idx = s.lastIndexOf("\n" + done + " ");
        if (idx < 0 && s.startsWith(done + " ")) { idx = -1; }
        if (idx >= 0) {
            String tail = s.substring(idx + 1).trim();
            try { r.rc = Integer.parseInt(tail.substring(done.length()).trim()); } catch (Exception e) { r.rc = -1; }
            r.out = s.substring(0, idx + 1);
            r.proto = true;
        } else if (s.startsWith(done + " ")) {
            try { r.rc = Integer.parseInt(s.substring(done.length()).trim()); } catch (Exception e) { r.rc = -1; }
            r.out = "";
            r.proto = true;
        } else {
            r.out = raw;
            r.proto = false;
        }
        r.ok = r.proto && r.rc == 0;
        return r;
    }

    static Res rootCmd(String cmd) { return parse(rootdSync(cmd)); }
    static Res adminCmd(String cmd) { return parse(rootdSync("ADMIN " + cmd)); }

    static boolean validRootd(Res v) {
        return v != null && v.ok && v.out != null && v.out.trim().startsWith("rootd 5.0");
    }

    interface Cb { void on(Res r); }

    void bg(final String cmd, final boolean admin, final Cb cb) {
        pool.execute(new Runnable() {
            public void run() {
                final Res r = admin ? adminCmd(cmd) : rootCmd(cmd);
                ui.post(new Runnable() {
                    public void run() {
                        if (isFinishing() || isDestroyed()) return;
                        cb.on(r);
                    }
                });
            }
        });
    }

    // ---------- ui helpers ----------

    int dp(float v) { return (int) (v * getResources().getDisplayMetrics().density + 0.5f); }

    void styleSwitch(Switch sw, boolean on) {
        sw.setThumbTintList(ColorStateList.valueOf(on ? Theme.ACCENT : Theme.SWITCH_OFF));
        sw.setTrackTintList(ColorStateList.valueOf(on ? Theme.alpha(Theme.ACCENT, 0.48f) : Theme.TRACK_OFF));
    }

    static String pkgDisplay(String pkg) {
        return pkg == null ? "" : pkg.replace(".", ".\u200B");
    }

    AlertDialog.Builder dlg() {
        return new AlertDialog.Builder(this, Theme.dialogTheme());
    }

    AlertDialog showStyled(AlertDialog.Builder b) {
        if (isFinishing() || isDestroyed()) return null;
        AlertDialog d = b.create();
        d.show();
        Theme.styleDialog(d, this);
        return d;
    }

    AlertDialog showDanger(AlertDialog.Builder b) {
        AlertDialog d = showStyled(b);
        if (d != null) {
            try {
                if (d.getButton(AlertDialog.BUTTON_POSITIVE) != null) {
                    d.getButton(AlertDialog.BUTTON_POSITIVE).setTextColor(Theme.DANGER);
                }
            } catch (Throwable ignored) { }
        }
        return d;
    }

    LinearLayout card() {
        LinearLayout c = Theme.col(this);
        c.setBackground(Theme.surface(this, 12));
        c.setPadding(dp(14), dp(12), dp(14), dp(12));
        return c;
    }

    LinearLayout groupCard() {
        LinearLayout c = Theme.col(this);
        c.setBackground(Theme.surface(this, 12));
        return c;
    }

    void addSection(LinearLayout parent, String text, int topDp) {
        TextView t = Theme.label(this, text);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.leftMargin = dp(4);
        lp.topMargin = dp(topDp);
        lp.bottomMargin = dp(8);
        parent.addView(t, lp);
    }

    View insetDivider() {
        View line = new View(this);
        line.setBackgroundColor(Theme.DIVIDER);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, dp(1)));
        lp.leftMargin = dp(46);
        line.setLayoutParams(lp);
        return line;
    }

    LinearLayout settingsRow(int icon, String title, String sub, View.OnClickListener onClick) {
        LinearLayout row = Theme.row(this);
        row.setPadding(dp(14), dp(12), dp(12), dp(12));
        View ic = Icons.view(this, icon, 19, Theme.TXT_DIM);
        row.addView(ic, new LinearLayout.LayoutParams(dp(20), dp(20)));
        LinearLayout col = Theme.col(this);
        LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        cp.leftMargin = dp(12);
        col.addView(Theme.tvBold(this, title, 14.5f, Theme.TXT));
        if (sub != null && !sub.isEmpty()) {
            TextView st = Theme.tv(this, sub, 11.5f, Theme.TXT_DIM);
            st.setMaxLines(1);
            st.setEllipsize(TextUtils.TruncateAt.END);
            LinearLayout.LayoutParams stp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            stp.topMargin = dp(3);
            col.addView(st, stp);
        }
        row.addView(col, cp);
        row.addView(Icons.view(this, Icons.CHEVRON, 15, Theme.TXT_FAINT));
        row.setClickable(true);
        row.setFocusable(true);
        row.setOnClickListener(onClick);
        Theme.pressAnim(row);
        return row;
    }

    TextView addInfoRow(LinearLayout parent, int icon, String key, String value, boolean mono, boolean first) {
        if (!first) parent.addView(insetDivider());
        LinearLayout r = Theme.row(this);
        r.setPadding(dp(14), dp(11), dp(14), dp(11));
        View ic = Icons.view(this, icon, 18, Theme.TXT_DIM);
        r.addView(ic, new LinearLayout.LayoutParams(dp(18), dp(18)));
        TextView tk = Theme.tv(this, key, 13, Theme.TXT_DIM);
        LinearLayout.LayoutParams klp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        klp.leftMargin = dp(12);
        r.addView(tk, klp);
        TextView tv = mono ? Theme.mono(this, value, 11.5f, Theme.TXT) : Theme.tv(this, value, 13, Theme.TXT);
        tv.setGravity(Gravity.END);
        tv.setSingleLine(true);
        tv.setEllipsize(TextUtils.TruncateAt.END);
        r.addView(tv);
        parent.addView(r);
        return tv;
    }

    void styleHero(int color, int iconKind) {
        if (heroIcon == null || heroIconWrap == null) return;
        heroIcon.setIcon(iconKind);
        heroIcon.setColor(color);
        heroIconWrap.setBackground(Theme.roundStroke(Theme.alpha(color, 0.12f), Theme.alpha(color, 0.28f), dp(1), dp(12)));
    }

    void styleStatusPill(int color, String text) {
        if (statusDot != null) statusDot.setBackground(Theme.circle(color));
        if (topPillText != null) {
            topPillText.setTextColor(color);
            topPillText.setText(text);
        }
    }

    // ---------- activity ----------

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        Theme.styleWindow(this);
        getWindow().getDecorView().setBackgroundColor(Theme.BG0);
        getWindow().setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        prefs = getSharedPreferences(SP, MODE_PRIVATE);

        buildRoot();
        pages[0] = buildHome();
        pages[1] = buildApps();
        pages[2] = buildModules();
        pages[3] = buildLogs();
        pages[4] = buildSettings();
        for (View p : pages) {
            p.setVisibility(View.GONE);
            content.addView(p, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        }
        switchTab(b != null ? clampTab(b.getInt("tab", 0)) : 0);
        loadApps();
        checkInterruptedEscalation();
    }

    static int clampTab(int t) { return (t < 0 || t > 4) ? 0 : t; }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        if (curTab >= 0) out.putInt("tab", curTab);
    }

    void buildRoot() {
        FrameLayout root = new FrameLayout(this);
        root.addView(new Theme.BackgroundView(this), new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        LinearLayout shell = Theme.col(this);
        shell.setBackgroundColor(Color.TRANSPARENT);
        shell.addView(buildTopBar(), new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        content = new FrameLayout(this);
        content.setBackgroundColor(Color.TRANSPARENT);
        shell.addView(content, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        shell.addView(buildBottomNav(), new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(shell, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);
    }

    LinearLayout buildTopBar() {
        LinearLayout bar = Theme.row(this);
        bar.setPadding(dp(18), dp(18), dp(16), dp(8));
        LinearLayout titleBox = Theme.col(this);
        topTitle = Theme.tvBold(this, "临时 Root 管理器", 20, Theme.TXT);
        topSub = Theme.tv(this, "Temporary Root Manager · v" + VER_NAME, 11.5f, Theme.TXT_DIM);
        topSub.setPadding(0, dp(3), 0, 0);
        titleBox.addView(topTitle);
        titleBox.addView(topSub);
        bar.addView(titleBox, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        LinearLayout pill = Theme.row(this);
        pill.setBackground(Theme.roundStroke(Theme.SURFACE, Theme.BORDER, dp(1), dp(20)));
        pill.setPadding(dp(10), dp(6), dp(10), dp(6));
        statusDot = new View(this);
        statusDot.setBackground(Theme.circle(Theme.TXT_FAINT));
        pill.addView(statusDot, new LinearLayout.LayoutParams(dp(7), dp(7)));
        topPillText = Theme.tvBold(this, "检测中", 11, Theme.TXT_FAINT);
        LinearLayout.LayoutParams ptp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ptp.leftMargin = dp(6);
        pill.addView(topPillText, ptp);
        LinearLayout.LayoutParams pillLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        pillLp.leftMargin = dp(10);
        bar.addView(pill, pillLp);
        return bar;
    }

    LinearLayout buildBottomNav() {
        LinearLayout wrap = Theme.col(this);
        View line = new View(this);
        line.setBackgroundColor(Theme.DIVIDER);
        wrap.addView(line, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, dp(1))));
        LinearLayout nav = Theme.row(this);
        nav.setBackgroundColor(Theme.SURFACE);
        nav.setPadding(dp(4), dp(6), dp(4), dp(6));
        final int[] ids = {Icons.HOME, Icons.APPS, Icons.MODULE, Icons.LOGS, Icons.SETTINGS};
        final String[] labels = {"首页", "应用", "模块", "日志", "设置"};
        for (int i = 0; i < 5; i++) {
            final int idx = i;
            LinearLayout item = Theme.col(this);
            item.setGravity(Gravity.CENTER);
            item.setPadding(0, dp(4), 0, dp(2));
            FrameLayout pill = new FrameLayout(this);
            Icons.IconView icon = new Icons.IconView(this, ids[i], Theme.TXT_FAINT);
            icon.setLayoutParams(new FrameLayout.LayoutParams(dp(21), dp(21), Gravity.CENTER));
            pill.addView(icon);
            item.addView(pill, new LinearLayout.LayoutParams(dp(40), dp(26)));
            TextView label = Theme.tvBold(this, labels[i], 10.5f, Theme.TXT_FAINT);
            label.setGravity(Gravity.CENTER);
            LinearLayout.LayoutParams llp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            llp.topMargin = dp(4);
            item.addView(label, llp);
            item.setClickable(true);
            item.setFocusable(true);
            item.setOnClickListener(new View.OnClickListener() {
                public void onClick(View v) { switchTab(idx); }
            });
            navItems[i] = item;
            navPills[i] = pill;
            navIcons[i] = icon;
            navLabels[i] = label;
            nav.addView(item, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        }
        wrap.addView(nav, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        return wrap;
    }

    void updateTopBarForTab(int idx) {
        String[] titles = {"临时 Root 管理器", "应用授权", "模块", "运行日志", "设置"};
        String[] subs = {
                "Temporary Root Manager · v" + VER_NAME,
                "管理哪些应用可以通过 su 获取 Root",
                "管理 /data/adb/modules 脚本模块",
                "授权请求 · 守护进程 · 注入记录",
                "常规 · 状态信息 · 维护"
        };
        if (idx < 0 || idx >= titles.length) return;
        if (topTitle != null) topTitle.setText(titles[idx]);
        if (topSub != null) topSub.setText(subs[idx]);
    }

    void applyNavState() {
        for (int i = 0; i < 5; i++) {
            boolean sel = i == curTab;
            if (navIcons[i] != null) navIcons[i].setColor(sel ? Theme.ACCENT : Theme.TXT_FAINT);
            if (navLabels[i] != null) navLabels[i].setTextColor(sel ? Theme.ACCENT : Theme.TXT_FAINT);
            if (navPills[i] != null) {
                navPills[i].setBackground(sel ? Theme.roundStroke(Theme.alpha(Theme.ACCENT, Theme.IS_NIGHT ? 0.16f : 0.10f), 0, 0, dp(13)) : null);
            }
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        startPoll();
        refreshHome();
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (pollTask != null) ui.removeCallbacks(pollTask);
    }

    void startPoll() {
        if (pollTask != null) ui.removeCallbacks(pollTask);
        pollTask = new Runnable() {
            public void run() {
                pollRequests();
                pollTick++;
                if (curTab == 0 && pollTick % 4 == 0) refreshHome();
                ui.postDelayed(this, 1500);
            }
        };
        ui.postDelayed(pollTask, 200);
    }

    @Override
    protected void onDestroy() {
        if (pollTask != null) ui.removeCallbacks(pollTask);
        try { pool.shutdownNow(); } catch (Exception ignored) { }
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (curTab != 0) {
            switchTab(0);
            return;
        }
        super.onBackPressed();
    }

    void pollRequests() {
        if (!pollBusy.compareAndSet(false, true)) return;
        try {
            pool.execute(new Runnable() {
                public void run() {
                    try {
                        pollRequestsWorker();
                    } finally {
                        pollBusy.set(false);
                    }
                }
            });
        } catch (Exception e) {
            pollBusy.set(false);
        }
    }

    void pollRequestsWorker() {
        Res ar = adminCmd("LIST");
        if (ar.ok) {
            Set<Integer> cur = new HashSet<Integer>();
            for (String ln : ar.out.split("\n")) {
                String t = ln.trim();
                if (t.isEmpty()) continue;
                int sp = t.indexOf(' ');
                String num = sp > 0 ? t.substring(0, sp) : t;
                try { cur.add(Integer.parseInt(num)); } catch (Exception e) { }
            }
            synchronized (allowed) {
                allowed.clear();
                allowed.addAll(cur);
            }
        }
        Res r = adminCmd("REQUESTS");
        if (!r.ok) return;
        final List<Integer> pend = new ArrayList<Integer>();
        final long nowSec = System.currentTimeMillis() / 1000L;
        synchronized (seenReq) {
            Set<String> curKeys = new HashSet<String>();
            for (String ln : r.out.split("\n")) {
                String[] p = ln.trim().split("\\s+");
                if (p.length < 2) continue;
                int uid; long ts;
                try { uid = Integer.parseInt(p[0]); ts = Long.parseLong(p[1]); } catch (Exception e) { continue; }
                String key = uid + ":" + ts;
                curKeys.add(key);
                if (seenReq.contains(key)) continue;
                seenReq.add(key);
                if (nowSec - ts <= 600 && !allowed.contains(uid) && !pend.contains(uid)) pend.add(uid);
            }
            seenReq.retainAll(curKeys);
        }
        for (int uid : pend) {
            final int u = uid;
            ui.post(new Runnable() {
                public void run() {
                    if (isFinishing() || isDestroyed()) return;
                    maybePrompt(u);
                }
            });
        }
    }

    String labelFor(int uid) {
        String pkg, label;
        synchronized (uid2pkg) { pkg = uid2pkg.get(uid); label = uid2label.get(uid); }
        if (label != null) return label;
        if (uid >= 100000) {
            int base = uid % 100000;
            String l2, p2;
            synchronized (uid2pkg) { p2 = uid2pkg.get(base); l2 = uid2label.get(base); }
            if (l2 != null) return l2 + "（用户 " + (uid / 100000) + "）";
            if (p2 != null) return p2 + "（用户 " + (uid / 100000) + "）";
        }
        return pkg != null ? pkg : ("UID " + uid);
    }

    void maybePrompt(final int uid) {
        if (!prefs.getBoolean("confirm", true)) return;
        if (allowed.contains(uid) || prompting.contains(uid) || isFinishing()) return;
        String pkg;
        synchronized (uid2pkg) { pkg = uid2pkg.get(uid); }
        if (pkg == null && uid >= 100000) { synchronized (uid2pkg) { pkg = uid2pkg.get(uid % 100000); } }
        final String title = labelFor(uid);
        final String pkgFinal = pkg;
        prompting.add(uid);

        LinearLayout body = Theme.col(this);
        body.setPadding(dp(24), dp(4), dp(24), dp(4));
        LinearLayout head = Theme.row(this);
        FrameLayout iw = new FrameLayout(this);
        iw.setBackground(Theme.roundStroke(Theme.alpha(Theme.ACCENT, 0.12f), Theme.alpha(Theme.ACCENT, 0.28f), dp(1), dp(10)));
        Icons.IconView ic = new Icons.IconView(this, Icons.SHIELD, Theme.ACCENT);
        ic.setLayoutParams(new FrameLayout.LayoutParams(dp(20), dp(20), Gravity.CENTER));
        iw.addView(ic);
        head.addView(iw, new LinearLayout.LayoutParams(dp(40), dp(40)));
        LinearLayout hc = Theme.col(this);
        LinearLayout.LayoutParams hclp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        hclp.leftMargin = dp(12);
        head.addView(hc, hclp);
        TextView nameTv = Theme.tvBold(this, title, 16, Theme.TXT);
        TextView pkgTv = Theme.mono(this, "uid " + uid + "  ·  " + pkgDisplay(pkg != null ? pkg : "未知包名"), 11, Theme.TXT_DIM);
        pkgTv.setPadding(0, dp(4), 0, 0);
        pkgTv.setMaxLines(2);
        pkgTv.setEllipsize(TextUtils.TruncateAt.END);
        hc.addView(nameTv);
        hc.addView(pkgTv);
        body.addView(head);
        body.addView(Theme.space(this, 14));
        TextView msg = Theme.tv(this, "该应用正在请求 Root 权限。允许后，它可以通过 su 执行任意命令并访问系统数据。", 13, Theme.TXT_DIM);
        msg.setLineSpacing(dp(3), 1f);
        body.addView(msg);
        body.addView(Theme.space(this, 7));
        TextView risk = Theme.tv(this, "请只授权来源可信的应用。", 12, Theme.WARN);
        body.addView(risk);

        AlertDialog.Builder b = dlg();
        b.setTitle("Root 授权请求");
        b.setView(body);
        b.setPositiveButton("允许", new DialogInterface.OnClickListener() {
            public void onClick(DialogInterface di, int w) { doGrantUid(uid, pkgFinal, title); }
        });
        b.setNegativeButton("拒绝", new DialogInterface.OnClickListener() {
            public void onClick(DialogInterface di, int w) { doDeny(uid); }
        });
        b.setOnCancelListener(new DialogInterface.OnCancelListener() {
            public void onCancel(DialogInterface di) { doDeny(uid); }
        });
        AlertDialog d = b.create();
        d.setOnDismissListener(new DialogInterface.OnDismissListener() {
            public void onDismiss(DialogInterface di) { prompting.remove(uid); }
        });
        d.show();
        Theme.styleDialog(d, this);
        nameTv.setTextColor(Theme.TXT);
        pkgTv.setTextColor(Theme.TXT_DIM);
        msg.setTextColor(Theme.TXT_DIM);
        risk.setTextColor(Theme.WARN);
    }

    void doGrantUid(final int uid, final String pkg, final String label) {
        bg("GRANT " + uid + " " + (pkg != null ? pkg : "-"), true, new Cb() {
            public void on(Res res) {
                if (res.ok) {
                    allowed.add(uid);
                    toast("已授权：" + label);
                    if (curTab == 1) rebuildAppView();
                    if (curTab == 0) refreshHome();
                } else toast("授权失败");
            }
        });
    }

    void doDeny(final int uid) {
        bg("DENY " + uid, true, new Cb() {
            public void on(Res res) { toast(res.ok ? "已拒绝 UID " + uid : "拒绝失败（rootd 未响应）"); }
        });
    }

    void hideIme() {
        try {
            if (appSearch != null) {
                appSearch.clearFocus();
                android.view.inputmethod.InputMethodManager imm =
                        (android.view.inputmethod.InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
                if (imm != null) imm.hideSoftInputFromWindow(appSearch.getWindowToken(), 0);
            }
        } catch (Throwable ignored) { }
    }

    void switchTab(int idx) {
        if (idx < 0 || idx >= 5 || pages[idx] == null) return;
        if (curTab == idx) { onTabShow(idx); return; }
        hideIme();
        curTab = idx;
        for (int i = 0; i < 5; i++) {
            pages[i].setVisibility(i == idx ? View.VISIBLE : View.GONE);
        }
        updateTopBarForTab(idx);
        applyNavState();
        View p = pages[idx];
        p.animate().cancel();
        p.setAlpha(0f);
        p.setTranslationY(dp(7));
        p.animate().alpha(1f).translationY(0f).setDuration(170).start();
        onTabShow(idx);
    }

    void onTabShow(int idx) {
        if (idx == 0) refreshHome();
        else if (idx == 1) reloadAllowed();
        else if (idx == 2) loadModules();
        else if (idx == 3) loadLogs();
        else if (idx == 4) refreshSettings();
    }

    void toast(String s) {
        try { Toast.makeText(this, s, Toast.LENGTH_SHORT).show(); } catch (Throwable ignored) { }
    }

    // ================= HOME =================

    View buildHome() {
        ScrollView sv = new ScrollView(this);
        sv.setVerticalScrollBarEnabled(false);
        sv.setOverScrollMode(View.OVER_SCROLL_NEVER);
        LinearLayout col = Theme.col(this);
        col.setPadding(dp(16), dp(12), dp(16), dp(28));
        sv.addView(col, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // 状态主卡片
        LinearLayout hero = Theme.col(this);
        hero.setBackground(Theme.roundStroke(Theme.SURFACE, Theme.BORDER, dp(1), dp(14)));
        hero.setPadding(dp(16), dp(16), dp(16), dp(14));
        LinearLayout hrow = Theme.row(this);
        heroIconWrap = new FrameLayout(this);
        heroIcon = new Icons.IconView(this, Icons.SHIELD_CHECK, Theme.TXT_FAINT);
        heroIcon.setLayoutParams(new FrameLayout.LayoutParams(dp(24), dp(24), Gravity.CENTER));
        heroIconWrap.addView(heroIcon);
        heroIconWrap.setBackground(Theme.roundStroke(Theme.alpha(Theme.TXT_FAINT, 0.12f), Theme.alpha(Theme.TXT_FAINT, 0.24f), dp(1), dp(12)));
        hrow.addView(heroIconWrap, new LinearLayout.LayoutParams(dp(46), dp(46)));
        LinearLayout htxt = Theme.col(this);
        LinearLayout.LayoutParams htp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        htp.leftMargin = dp(12);
        hrow.addView(htxt, htp);
        homeTitle = Theme.tvBold(this, "正在连接 rootd ...", 20, Theme.TXT);
        homeSub = Theme.tv(this, "正在检测 rootd 与 su 状态", 12, Theme.TXT_DIM);
        homeSub.setPadding(0, dp(4), 0, 0);
        htxt.addView(homeTitle);
        htxt.addView(homeSub);
        hero.addView(hrow);

        LinearLayout uprow = Theme.row(this);
        LinearLayout.LayoutParams uplp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        uplp.topMargin = dp(12);
        hero.addView(uprow, uplp);
        homeUpd = Theme.tv(this, "尚未刷新", 11, Theme.TXT_FAINT);
        uprow.addView(homeUpd, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        col.addView(hero);

        // 电脑端提权按钮
        bEsc = Theme.tvBold(this, "电脑端一键提权", 14, Color.WHITE);
        bEsc.setGravity(Gravity.CENTER);
        bEsc.setMinHeight(dp(48));
        bEsc.setMinimumHeight(dp(48));
        bEsc.setPadding(dp(14), 0, dp(14), 0);
        bEsc.setBackground(Theme.roundStroke(Theme.ACCENT, 0, 0, dp(10)));
        bEsc.setClickable(true);
        bEsc.setFocusable(true);
        bEsc.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { onEscClick(); }
        });
        Theme.pressAnim(bEsc);
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        blp.topMargin = dp(12);
        col.addView(bEsc, blp);

        escHint = Theme.tv(this, "需用 USB 连接电脑并运行「一键提权.bat」", 11.5f, Theme.TXT_DIM);
        escHint.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams ehlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ehlp.topMargin = dp(8);
        col.addView(escHint, ehlp);

        escStatus = Theme.tv(this, "", 12, Theme.TXT_DIM);
        escStatus.setGravity(Gravity.CENTER);
        escStatus.setVisibility(View.GONE);
        LinearLayout.LayoutParams eslp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        eslp.topMargin = dp(6);
        col.addView(escStatus, eslp);

        // 三格状态
        LinearLayout stats = Theme.row(this);
        LinearLayout s1 = miniStat(Icons.APPS, "已授权应用", "—", Theme.ACCENT);
        statApps = (TextView) s1.getTag();
        LinearLayout s2 = miniStat(Icons.CPU, "守护进程", "—", Theme.TXT_DIM);
        statWd = (TextView) s2.getTag();
        LinearLayout s3 = miniStat(Icons.SHIELD_CHECK, "系统 su", "—", Theme.TXT_DIM);
        statOv = (TextView) s3.getTag();
        stats.addView(s1, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        View gap1 = new View(this);
        stats.addView(gap1, new LinearLayout.LayoutParams(dp(9), dp(1)));
        stats.addView(s2, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        View gap2 = new View(this);
        stats.addView(gap2, new LinearLayout.LayoutParams(dp(9), dp(1)));
        stats.addView(s3, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        LinearLayout.LayoutParams stlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        stlp.topMargin = dp(10);
        col.addView(stats, stlp);

        // 快捷操作
        addSection(col, "快捷操作", 18);
        LinearLayout r1 = Theme.row(this);
        LinearLayout a1 = actionTile(Icons.TERMINAL, "重新注入 su", "修复 su 注入", new Runnable() {
            public void run() { doInject(); }
        });
        LinearLayout a2 = actionTile(Icons.POWER, "重启 rootd", "重启守护进程", new Runnable() {
            public void run() { doRestartRootd(); }
        });
        r1.addView(a1, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        View ag1 = new View(this);
        r1.addView(ag1, new LinearLayout.LayoutParams(dp(10), dp(1)));
        r1.addView(a2, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        col.addView(r1);

        LinearLayout r2 = Theme.row(this);
        LinearLayout a3 = actionTile(Icons.REFRESH, "刷新状态", "重新读取状态", new Runnable() {
            public void run() { refreshHome(); toast("已刷新状态"); }
        });
        LinearLayout a4 = actionTile(Icons.EXPORT, "导出诊断", "复制到剪贴板", new Runnable() {
            public void run() { exportDiag(); }
        });
        r2.addView(a3, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        View ag2 = new View(this);
        r2.addView(ag2, new LinearLayout.LayoutParams(dp(10), dp(1)));
        r2.addView(a4, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        LinearLayout.LayoutParams r2lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        r2lp.topMargin = dp(10);
        col.addView(r2, r2lp);

        // 说明
        addSection(col, "说明", 18);
        LinearLayout note = card();
        TextView nt = Theme.tv(this, "这是基于内核漏洞的临时 root，重启手机后 root 会丢失，请在电脑端双击「一键提权.bat」重新获取。\n\n"
                + "电脑端提权成功后，本页会自动显示「Root 已就绪」，所有应用的 su 请求由 rootd 常驻授权，与后台应用数量无关。\n\n"
                + "su 位于 /system/bin/su 并已加入 PATH，命令行兼容标准 su（-c / -v / -V / -h / -s / -Z 等）。\n\n"
                + "未授权应用调用 su 会被立即拒绝；本管理器打开时，10 分钟内的 Root 请求会自动弹窗询问，也可在「应用」页直接管理授权。\n\n"
                + "rootd 与守护进程由 watchdog 每 15 秒巡检，异常自动拉起。", 12, Theme.TXT_DIM);
        nt.setLineSpacing(dp(4), 1f);
        note.addView(nt);
        col.addView(note);

        return sv;
    }

    LinearLayout miniStat(int icon, String label, String val, int valColor) {
        LinearLayout c = Theme.col(this);
        c.setBackground(Theme.surface(this, 12));
        c.setPadding(dp(11), dp(11), dp(10), dp(11));
        LinearLayout top = Theme.row(this);
        top.addView(Icons.view(this, icon, 14, Theme.TXT_FAINT), new LinearLayout.LayoutParams(dp(14), dp(14)));
        TextView lt = Theme.tv(this, label, 10.5f, Theme.TXT_DIM);
        LinearLayout.LayoutParams ltp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ltp.leftMargin = dp(5);
        top.addView(lt, ltp);
        c.addView(top);
        TextView v = Theme.tvBold(this, val, 16, valColor);
        v.setPadding(0, dp(7), 0, 0);
        v.setSingleLine(true);
        c.addView(v);
        c.setTag(v);
        return c;
    }

    LinearLayout actionTile(int icon, String title, String sub, final Runnable act) {
        LinearLayout tile = Theme.row(this);
        tile.setBackground(Theme.surface(this, 12));
        tile.setPadding(dp(11), dp(10), dp(10), dp(10));
        FrameLayout iw = new FrameLayout(this);
        iw.setBackground(Theme.roundStroke(Theme.SURFACE2, Theme.BORDER_SOFT, dp(1), dp(9)));
        Icons.IconView ic = new Icons.IconView(this, icon, Theme.TXT_DIM);
        ic.setLayoutParams(new FrameLayout.LayoutParams(dp(18), dp(18), Gravity.CENTER));
        iw.addView(ic);
        tile.addView(iw, new LinearLayout.LayoutParams(dp(34), dp(34)));
        LinearLayout txt = Theme.col(this);
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        tlp.leftMargin = dp(9);
        tile.addView(txt, tlp);
        TextView tt = Theme.tvBold(this, title, 13, Theme.TXT);
        tt.setSingleLine(true);
        tt.setEllipsize(TextUtils.TruncateAt.END);
        txt.addView(tt);
        TextView st = Theme.tv(this, sub, 10.5f, Theme.TXT_DIM);
        st.setSingleLine(true);
        st.setEllipsize(TextUtils.TruncateAt.END);
        st.setPadding(0, dp(3), 0, 0);
        txt.addView(st);
        tile.setClickable(true);
        tile.setFocusable(true);
        tile.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { act.run(); }
        });
        Theme.pressAnim(tile);
        return tile;
    }

    void refreshHome() {
        pool.execute(new Runnable() {
            public void run() {
                final Res v = adminCmd("VERSION");
                final boolean on = validRootd(v);
                final boolean protoOnly = v != null && v.proto && !on;
                final String ver = on ? v.out.trim() : "-";
                final Res l = adminCmd("LIST");
                final boolean listOk = l.ok;
                final Set<Integer> al = new HashSet<Integer>();
                if (listOk) {
                    for (String ln : l.out.split("\n")) {
                        String[] p = ln.trim().split("\\s+");
                        if (p.length >= 1) {
                            try { al.add(Integer.parseInt(p[0])); } catch (Exception ignored) { }
                        }
                    }
                }
                final String su = on ? rootCmd("/system/bin/su -v 2>&1 | head -1").out.trim() : "-";
                final String wd = on ? rootCmd("pgrep -f '^/system/bin/sh /data/local/tmp/watchdog.sh$' | head -1").out.trim() : "";
                final String ov = on ? rootCmd("grep -c ' /system/bin ' /proc/1/mountinfo").out.trim() : "0";
                ui.post(new Runnable() {
                    public void run() {
                        if (isFinishing() || isDestroyed()) return;
                        online = on;
                        rootVer = ver;
                        if (!su.isEmpty()) suVer = su;
                        wdAlive = !wd.isEmpty();
                        overlayOk = !ov.isEmpty() && !"0".equals(ov);
                        if (listOk) {
                            synchronized (allowed) {
                                allowed.clear();
                                allowed.addAll(al);
                            }
                        }
                        int sc = on ? Theme.ACCENT2 : (protoOnly ? Theme.WARN : Theme.DANGER);
                        if (on) styleStatusPill(Theme.ACCENT2, "在线");
                        else if (protoOnly) styleStatusPill(Theme.WARN, "异常");
                        else styleStatusPill(Theme.DANGER, "离线");
                        styleHero(sc, protoOnly ? Icons.WARNING : Icons.SHIELD_CHECK);
                        homeTitle.setText(on ? "Root 已就绪" : (protoOnly ? "rootd 版本不兼容" : "未连接 rootd"));
                        homeSub.setText(on ? (rootVer + "  ·  su " + suVer)
                                : (protoOnly ? "管理器无管理员权限或 rootd 版本不匹配" : "重启后请在电脑端运行一键提权工具"));
                        homeUpd.setText("更新于 " + new SimpleDateFormat("HH:mm:ss", Locale.US).format(new Date()));
                        statApps.setText(String.valueOf(allowed.size()));
                        statApps.setTextColor(Theme.ACCENT);
                        statWd.setText(wdAlive ? "运行中" : "未运行");
                        statWd.setTextColor(wdAlive ? Theme.ACCENT2 : Theme.DANGER);
                        statOv.setText(overlayOk ? "已注入" : "未注入");
                        statOv.setTextColor(overlayOk ? Theme.ACCENT2 : Theme.DANGER);
                        if (on && escStatus != null) escStatus.setVisibility(View.GONE);
                        updateEscUi();
                        if (curTab == 4) refreshSettings();
                    }
                });
            }
        });
    }

    void doInject() {
        bg("sh /data/local/tmp/suinject.sh; tail -1 /data/local/tmp/suinject.log", false, new Cb() {
            public void on(Res r) { toast(r.ok ? "已执行 suinject：" + r.out.trim() : "执行失败"); refreshHome(); }
        });
    }

    void doRestartRootd() {
        bg("(setsid sh /data/local/tmp/restart_rootd.sh </dev/null >/dev/null 2>&1 &); echo scheduled", false, new Cb() {
            public void on(Res r) {
                toast(r.ok ? "已安排重启 rootd（约 1 秒后恢复）" : "执行失败");
                ui.postDelayed(new Runnable() { public void run() { refreshHome(); } }, 2200);
            }
        });
    }

    void exportDiag() {
        pool.execute(new Runnable() {
            public void run() {
                StringBuilder sb = new StringBuilder();
                sb.append("=== 临时Root管理器 诊断 ").append(new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(new Date())).append(" ===\n");
                sb.append("[ADMIN VERSION] ").append(adminCmd("VERSION").out.trim()).append("\n");
                sb.append("[ADMIN WHOAMI ] ").append(adminCmd("WHOAMI").out.trim()).append("\n");
                sb.append("[procs]\n").append(rootCmd("ps -A -o PID,UID,ARGS 2>/dev/null | grep -E 'rootd4|watchdog|suinject' | grep -v grep").out);
                sb.append("[su]\n").append(rootCmd("ls -l /system/bin/su /metadata/.suroot/up/su 2>&1; su -v 2>&1").out);
                sb.append("[mount]\n").append(rootCmd("grep ' /system/bin ' /proc/1/mountinfo").out);
                sb.append("[watchdog.log tail]\n").append(rootCmd("tail -5 /data/local/tmp/watchdog.log 2>&1").out);
                sb.append("[suinject.log tail]\n").append(rootCmd("tail -5 /data/local/tmp/suinject.log 2>&1").out);
                sb.append("[root_evidence]\n").append(rootCmd("cat /data/local/tmp/root_evidence.txt 2>&1").out);
                try {
                    String el = readTail(new File(getCacheDir(), ESC_LOG), 1500);
                    sb.append("[esc_run.log tail]\n").append(el.isEmpty() ? "(none)\n" : stripAnsi(el)).append("\n");
                } catch (Throwable ignored) { }
                sb.append("[esc_state] ").append(prefs.getString("escState", "-")).append("\n");
                final String txt = sb.toString();
                ui.post(new Runnable() {
                    public void run() {
                        if (isFinishing() || isDestroyed()) return;
                        try {
                            ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                            cm.setPrimaryClip(ClipData.newPlainText("temproot-diag", txt));
                            toast("诊断信息已复制到剪贴板");
                        } catch (Exception e) { toast("复制失败"); }
                        showStyled(dlg().setTitle("诊断信息")
                                .setMessage(txt.length() > 3500 ? txt.substring(0, 3500) + "\n…" : txt)
                                .setPositiveButton("关闭", null));
                    }
                });
            }
        });
    }

    void updateEscUi() {
        if (bEsc == null) return;
        if (online) {
            bEsc.setVisibility(View.GONE);
            bEsc.setText("Root 已就绪");
            bEsc.setTextColor(Theme.ACCENT2);
            bEsc.setBackground(Theme.roundStroke(Theme.alpha(Theme.ACCENT2, Theme.IS_NIGHT ? 0.10f : 0.08f),
                    Theme.alpha(Theme.ACCENT2, 0.28f), dp(1), dp(10)));
            if (escHint != null) escHint.setText("重启后 Root 会失效，请在电脑端重新执行一键提权");
        } else {
            bEsc.setVisibility(View.VISIBLE);
            bEsc.setText("电脑端一键提权");
            bEsc.setTextColor(Color.WHITE);
            bEsc.setBackground(Theme.roundStroke(Theme.ACCENT, 0, 0, dp(10)));
            if (escHint != null) escHint.setText("需用 USB 连接电脑并运行「一键提权.bat」");
        }
    }

    void onEscClick() {
        if (online) {
            toast("当前已是 root 状态，无需提权");
            return;
        }
        showStyled(dlg().setTitle("请在电脑端一键提权")
                .setMessage("为避免 App 内多阶段内核写入导致崩溃或黑屏卡死，管理器已停用 App 内一键提权。\n\n"
                        + "请用 USB 连接电脑，双击「一键提权.bat」。提权成功后回到本页刷新，会显示「Root 已就绪」。\n\n"
                        + "重启后 root 会丢失，需要重新在电脑上执行一次。")
                .setPositiveButton("知道了", null));
    }

    void checkInterruptedEscalation() {
        try {
            String st = prefs.getString("escState", "");
            if ("running".equals(st)) {
                prefs.edit().putString("escState", "interrupted").apply();
                if (escStatus != null) {
                    escStatus.setVisibility(View.VISIBLE);
                    escStatus.setTextColor(Theme.WARN);
                    escStatus.setText("上次 App 内提权未完成，请改用电脑端一键提权工具");
                }
            }
        } catch (Exception ignored) { }
    }

    static String stripAnsi(String s) {
        if (s == null) return "";
        return s.replaceAll("\u001b\\[[0-9;]*[A-Za-z]", "");
    }

    static String readTail(File f, int maxBytes) {
        try {
            if (f == null || !f.exists()) return "";
            RandomAccessFile raf = new RandomAccessFile(f, "r");
            try {
                long len = raf.length();
                long start = Math.max(0, len - maxBytes);
                raf.seek(start);
                byte[] buf = new byte[(int) (len - start)];
                raf.readFully(buf);
                String s = new String(buf, "UTF-8");
                if (start > 0) {
                    int nl = s.indexOf('\n');
                    if (nl >= 0) s = s.substring(nl + 1);
                }
                return s;
            } finally { raf.close(); }
        } catch (Throwable e) { return ""; }
    }

    // ================= APPS =================

    void loadApps() {
        pool.execute(new Runnable() {
            public void run() {
                List<AppRow> rows = new ArrayList<AppRow>();
                try {
                    android.content.pm.PackageManager pm = getPackageManager();
                    List<ApplicationInfo> list = pm.getInstalledApplications(0);
                    if (list != null && list.size() > 30) {
                        for (ApplicationInfo ai : list) {
                            AppRow r = new AppRow();
                            r.pkg = ai.packageName;
                            r.uid = ai.uid;
                            r.system = (ai.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                            CharSequence cs = null;
                            try { cs = ai.loadLabel(pm); } catch (Exception ignored) { }
                            r.label = cs != null ? cs.toString() : r.pkg;
                            rows.add(r);
                        }
                    }
                } catch (Throwable ignored) { }
                if (rows.size() <= 30) {
                    Res pl = rootCmd("cat /data/system/packages.list");
                    if (pl.ok) {
                        android.content.pm.PackageManager pm = getPackageManager();
                        for (String ln : pl.out.split("\n")) {
                            String[] p = ln.trim().split("\\s+");
                            if (p.length < 2 || !p[0].contains(".")) continue;
                            AppRow r = new AppRow();
                            r.pkg = p[0];
                            try { r.uid = Integer.parseInt(p[1]); } catch (Exception e) { continue; }
                            r.label = r.pkg;
                            try {
                                ApplicationInfo ai = pm.getApplicationInfo(r.pkg, 0);
                                CharSequence cs = ai.loadLabel(pm);
                                if (cs != null) r.label = cs.toString();
                                r.system = (ai.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                            } catch (Exception ignored) { }
                            rows.add(r);
                        }
                    }
                }
                Collections.sort(rows, new Comparator<AppRow>() {
                    public int compare(AppRow a, AppRow b) {
                        return a.label.compareToIgnoreCase(b.label);
                    }
                });
                synchronized (uid2pkg) {
                    uid2pkg.clear();
                    uid2label.clear();
                    for (AppRow r : rows) {
                        if (!uid2pkg.containsKey(r.uid)) uid2pkg.put(r.uid, r.pkg);
                        if (!uid2label.containsKey(r.uid)) uid2label.put(r.uid, r.label);
                    }
                }
                synchronized (apps) {
                    apps.clear();
                    apps.addAll(rows);
                }
                ui.post(new Runnable() {
                    public void run() {
                        if (isFinishing() || isDestroyed()) return;
                        rebuildAppView();
                    }
                });
            }
        });
    }

    void reloadAllowed() {
        pool.execute(new Runnable() {
            public void run() {
                Res l = adminCmd("LIST");
                if (!l.ok) return;
                final Set<Integer> al = new HashSet<Integer>();
                for (String ln : l.out.split("\n")) {
                    String[] p = ln.trim().split("\\s+");
                    if (p.length >= 1) {
                        try { al.add(Integer.parseInt(p[0])); } catch (Exception ignored) { }
                    }
                }
                ui.post(new Runnable() {
                    public void run() {
                        if (isFinishing() || isDestroyed()) return;
                        synchronized (allowed) {
                            allowed.clear();
                            allowed.addAll(al);
                        }
                        rebuildAppView();
                    }
                });
            }
        });
    }

    View buildApps() {
        LinearLayout col = Theme.col(this);
        col.setBackgroundColor(Color.TRANSPARENT);

        LinearLayout top = Theme.col(this);
        top.setPadding(dp(16), dp(8), dp(16), dp(8));

        LinearLayout searchWrap = Theme.row(this);
        searchWrap.setBackground(Theme.roundStroke(Theme.SURFACE, Theme.BORDER, dp(1), dp(10)));
        searchWrap.setPadding(dp(12), 0, dp(10), 0);
        Icons.IconView sic = new Icons.IconView(this, Icons.SEARCH, Theme.TXT_FAINT);
        searchWrap.addView(sic, new LinearLayout.LayoutParams(dp(17), dp(17)));
        appSearch = new EditText(this);
        appSearch.setHint("搜索应用名称或包名");
        appSearch.setHintTextColor(Theme.TXT_FAINT);
        appSearch.setTextColor(Theme.TXT);
        appSearch.setTextSize(14);
        appSearch.setSingleLine(true);
        appSearch.setBackground(null);
        appSearch.setPadding(dp(10), dp(11), 0, dp(11));
        appSearch.setInputType(InputType.TYPE_CLASS_TEXT);
        appSearch.setHighlightColor(Theme.alpha(Theme.ACCENT, 0.22f));
        appSearch.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence s, int a, int b, int c) { }
            public void onTextChanged(CharSequence s, int a, int b, int c) {
                if (appSearchClear != null) appSearchClear.setVisibility(s.length() > 0 ? View.VISIBLE : View.GONE);
                if (appList != null) appList.setSelection(0);
                rebuildAppView();
            }
            public void afterTextChanged(Editable s) { }
        });
        LinearLayout.LayoutParams aslp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        searchWrap.addView(appSearch, aslp);
        FrameLayout clearWrap = new FrameLayout(this);
        clearWrap.setVisibility(View.GONE);
        clearWrap.setClickable(true);
        clearWrap.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { appSearch.setText(""); }
        });
        Icons.IconView clearIcon = new Icons.IconView(this, Icons.CLOSE, Theme.TXT_FAINT);
        clearIcon.setLayoutParams(new FrameLayout.LayoutParams(dp(16), dp(16), Gravity.CENTER));
        clearWrap.addView(clearIcon);
        appSearchClear = clearWrap;
        searchWrap.addView(clearWrap, new LinearLayout.LayoutParams(dp(30), dp(30)));
        top.addView(searchWrap);

        LinearLayout seg = Theme.row(this);
        seg.setBackground(Theme.roundStroke(Theme.INSET, Theme.BORDER, dp(1), dp(10)));
        seg.setPadding(dp(3), dp(3), dp(3), dp(3));
        final String[] names = {"全部", "已授权", "未授权"};
        for (int i = 0; i < 3; i++) {
            final int idx = i;
            TextView t = Theme.tvBold(this, names[i], 12.5f, Theme.TXT_DIM);
            t.setGravity(Gravity.CENTER);
            t.setPadding(0, dp(8), 0, dp(8));
            t.setClickable(true);
            t.setFocusable(true);
            t.setOnClickListener(new View.OnClickListener() {
                public void onClick(View v) {
                    hideIme();
                    appFilter = idx;
                    applyAppSegStyles();
                    if (appList != null) appList.setSelection(0);
                    rebuildAppView();
                }
            });
            appSegs[i] = t;
            seg.addView(t, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        }
        LinearLayout.LayoutParams seglp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        seglp.topMargin = dp(10);
        top.addView(seg, seglp);

        appCount = Theme.tv(this, "正在读取应用列表…", 11.5f, Theme.TXT_DIM);
        LinearLayout.LayoutParams aclp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        aclp.topMargin = dp(10);
        aclp.leftMargin = dp(2);
        top.addView(appCount, aclp);
        col.addView(top);
        applyAppSegStyles();

        appList = new ListView(this);
        appList.setDivider(null);
        appList.setDividerHeight(0);
        appList.setAdapter(appsAdapter);
        appList.setPadding(dp(16), 0, dp(16), dp(12));
        appList.setClipToPadding(false);
        appList.setBackgroundColor(Color.TRANSPARENT);
        appList.setCacheColorHint(0);
        appList.setVerticalScrollBarEnabled(false);
        appList.setOverScrollMode(View.OVER_SCROLL_NEVER);
        col.addView(appList, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        return col;
    }

    void applyAppSegStyles() {
        for (int i = 0; i < 3; i++) {
            if (appSegs[i] == null) continue;
            boolean sel = i == appFilter;
            appSegs[i].setTextColor(sel ? Theme.ACCENT : Theme.TXT_DIM);
            appSegs[i].setBackground(sel ? Theme.roundStroke(Theme.alpha(Theme.ACCENT, Theme.IS_NIGHT ? 0.16f : 0.10f),
                    Theme.alpha(Theme.ACCENT, 0.34f), dp(1), dp(8)) : null);
        }
    }

    boolean appMatches(AppRow r) {
        if (appFilter == 1 && !allowed.contains(r.uid)) return false;
        if (appFilter == 2 && allowed.contains(r.uid)) return false;
        String q = appSearch != null ? appSearch.getText().toString().trim().toLowerCase(Locale.US) : "";
        if (!q.isEmpty()) {
            if (!r.label.toLowerCase(Locale.US).contains(q) && !r.pkg.toLowerCase(Locale.US).contains(q)) return false;
        }
        return true;
    }

    void rebuildAppView() {
        if (appCount == null || appsAdapter == null) return;
        List<AppRow> snapshot;
        synchronized (apps) { snapshot = new ArrayList<AppRow>(apps); }
        List<AppRow> view = new ArrayList<AppRow>();
        for (AppRow r : snapshot) if (appMatches(r)) view.add(r);
        appsAdapter.view = view;
        appsAdapter.notifyDataSetChanged();
        appCount.setText("已授权 " + allowed.size() + " · 显示 " + view.size() + " / 共 " + snapshot.size() + " 个应用");
    }

    class AppsAdapter extends BaseAdapter {
        List<AppRow> view = new ArrayList<AppRow>();

        public int getCount() { return view.size(); }
        public Object getItem(int i) { return view.get(i); }
        public long getItemId(int i) { return i; }

        public View getView(final int pos, View cv, ViewGroup parent) {
            final AppRow r = view.get(pos);
            final boolean isAllowed = allowed.contains(r.uid);

            LinearLayout row = Theme.row(MainActivity.this);
            row.setBackground(Theme.surface(MainActivity.this, 12));
            row.setPadding(dp(12), dp(10), dp(8), dp(10));

            TextView av = Theme.tvBold(MainActivity.this,
                    r.label != null && r.label.length() > 0 ? r.label.substring(0, 1).toUpperCase(Locale.US) : "?",
                    16, isAllowed ? Theme.ACCENT2 : Theme.TXT_DIM);
            av.setGravity(Gravity.CENTER);
            av.setBackground(Theme.roundStroke(isAllowed ? Theme.alpha(Theme.ACCENT2, Theme.IS_NIGHT ? 0.16f : 0.10f) : Theme.SURFACE2,
                    isAllowed ? Theme.alpha(Theme.ACCENT2, 0.28f) : Theme.BORDER_SOFT, dp(1), dp(20)));
            row.addView(av, new LinearLayout.LayoutParams(dp(40), dp(40)));

            LinearLayout mid = Theme.col(MainActivity.this);
            TextView t1 = Theme.tvBold(MainActivity.this, r.label, 14.5f, isAllowed ? Theme.ACCENT2 : Theme.TXT);
            t1.setSingleLine(true);
            t1.setEllipsize(TextUtils.TruncateAt.END);
            TextView t2 = Theme.tv(MainActivity.this, "uid " + r.uid + "  ·  " + r.pkg, 11, Theme.TXT_DIM);
            t2.setSingleLine(true);
            t2.setEllipsize(TextUtils.TruncateAt.END);
            mid.addView(t1);
            mid.addView(t2);
            LinearLayout.LayoutParams mlp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            mlp.leftMargin = dp(12);
            mlp.rightMargin = dp(8);
            row.addView(mid, mlp);

            final Switch sw = new Switch(MainActivity.this);
            sw.setChecked(isAllowed);
            styleSwitch(sw, isAllowed);
            sw.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
                public void onCheckedChanged(CompoundButton buttonView, boolean checked) {
                    styleSwitch((Switch) buttonView, checked);
                    handleToggle(r, checked, buttonView);
                }
            });
            row.addView(sw);

            row.setClickable(true);
            row.setOnClickListener(new View.OnClickListener() {
                public void onClick(View v) { sw.toggle(); }
            });

            FrameLayout wrap = new FrameLayout(MainActivity.this);
            wrap.setPadding(0, 0, 0, dp(8));
            wrap.addView(row, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            return wrap;
        }
    }

    void handleToggle(final AppRow r, final boolean want, final CompoundButton b) {
        if (want == allowed.contains(r.uid)) return;
        if (want && prefs.getBoolean("confirm", true)) {
            if (b != null) b.setChecked(false);
            ui.post(new Runnable() {
                public void run() {
                    if (isFinishing() || isDestroyed()) return;
                    LinearLayout body = Theme.col(MainActivity.this);
                    body.setPadding(dp(24), dp(4), dp(24), dp(4));
                    TextView nameTv = Theme.tvBold(MainActivity.this, r.label, 16, Theme.TXT);
                    nameTv.setMaxLines(2);
                    nameTv.setEllipsize(TextUtils.TruncateAt.END);
                    TextView pkgTv = Theme.mono(MainActivity.this, "uid " + r.uid + "  ·  " + pkgDisplay(r.pkg), 11, Theme.TXT_DIM);
                    pkgTv.setPadding(0, dp(4), 0, 0);
                    pkgTv.setMaxLines(2);
                    pkgTv.setEllipsize(TextUtils.TruncateAt.END);
                    body.addView(nameTv);
                    body.addView(pkgTv);
                    body.addView(Theme.space(MainActivity.this, 14));
                    TextView msg = Theme.tv(MainActivity.this, "授予后该应用可通过 su 执行任意 root 命令。", 13, Theme.TXT_DIM);
                    msg.setLineSpacing(dp(3), 1f);
                    body.addView(msg);
                    AlertDialog.Builder db = dlg();
                    db.setTitle("允许 Root 访问？");
                    db.setView(body);
                    db.setPositiveButton("允许", new DialogInterface.OnClickListener() {
                        public void onClick(DialogInterface d, int w) { doGrant(r); }
                    });
                    db.setNegativeButton("取消", new DialogInterface.OnClickListener() {
                        public void onClick(DialogInterface d, int w) { rebuildAppView(); }
                    });
                    db.setOnCancelListener(new DialogInterface.OnCancelListener() {
                        public void onCancel(DialogInterface d) { rebuildAppView(); }
                    });
                    AlertDialog ad = db.create();
                    ad.show();
                    Theme.styleDialog(ad, MainActivity.this);
                    nameTv.setTextColor(Theme.TXT);
                    pkgTv.setTextColor(Theme.TXT_DIM);
                    msg.setTextColor(Theme.TXT_DIM);
                }
            });
            return;
        }
        if (want) doGrant(r);
        else doRevoke(r);
    }

    void doGrant(final AppRow r) {
        bg("GRANT " + r.uid + " " + r.pkg, true, new Cb() {
            public void on(Res res) {
                if (res.ok) {
                    allowed.add(r.uid);
                    toast("已授权：" + r.label);
                    if (curTab == 0) refreshHome();
                } else toast("授权失败");
                rebuildAppView();
            }
        });
    }

    void doRevoke(final AppRow r) {
        bg("REVOKE " + r.uid, true, new Cb() {
            public void on(Res res) {
                if (res.ok) {
                    allowed.remove(r.uid);
                    toast("已取消授权：" + r.label);
                    if (curTab == 0) refreshHome();
                } else toast("操作失败");
                rebuildAppView();
            }
        });
    }

    // ================= MODULES =================

    View buildModules() {
        LinearLayout col = Theme.col(this);
        col.setBackgroundColor(Color.TRANSPARENT);
        LinearLayout top = Theme.row(this);
        top.setPadding(dp(16), dp(8), dp(16), dp(8));
        modCount = Theme.tv(this, "正在读取模块…", 12, Theme.TXT_DIM);
        top.addView(modCount, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView help = Theme.ghostButton(this, "格式说明", Theme.TXT_DIM, new View.OnClickListener() {
            public void onClick(View v) { showModuleHelp(); }
        });
        help.setTextSize(12.5f);
        help.setMinHeight(dp(36));
        help.setMinimumHeight(dp(36));
        help.setPadding(dp(12), 0, dp(12), 0);
        top.addView(help);
        View gap = new View(this);
        top.addView(gap, new LinearLayout.LayoutParams(dp(8), dp(1)));
        TextView rf = Theme.ghostButton(this, "刷新", Theme.ACCENT, new View.OnClickListener() {
            public void onClick(View v) { loadModules(); }
        });
        rf.setTextSize(12.5f);
        rf.setMinHeight(dp(36));
        rf.setMinimumHeight(dp(36));
        rf.setPadding(dp(14), 0, dp(14), 0);
        top.addView(rf);
        col.addView(top);

        modsEmpty = Theme.tv(this, "暂无模块", 12.5f, Theme.TXT_DIM);
        modsEmpty.setGravity(Gravity.CENTER);
        modsEmpty.setLineSpacing(dp(3), 1f);
        modsEmpty.setBackground(Theme.surface(this, 12));
        modsEmpty.setPadding(dp(20), dp(24), dp(20), dp(24));
        modsEmpty.setVisibility(View.GONE);
        LinearLayout.LayoutParams elp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        elp.leftMargin = dp(16);
        elp.rightMargin = dp(16);
        elp.topMargin = dp(4);
        col.addView(modsEmpty, elp);

        ListView lv = new ListView(this);
        lv.setDivider(null);
        lv.setDividerHeight(0);
        lv.setAdapter(modsAdapter);
        lv.setPadding(dp(16), 0, dp(16), dp(12));
        lv.setClipToPadding(false);
        lv.setBackgroundColor(Color.TRANSPARENT);
        lv.setCacheColorHint(0);
        lv.setVerticalScrollBarEnabled(false);
        lv.setOverScrollMode(View.OVER_SCROLL_NEVER);
        col.addView(lv, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        return col;
    }

    void showModuleHelp() {
        showStyled(dlg().setTitle("模块格式")
                .setMessage("目录：/data/adb/modules/<模块ID>/\n\n"
                        + "module.prop（必需）\n"
                        + "  id=<ID>\n  name=<名称>\n  version=<版本>\n  versionCode=<数字>\n"
                        + "  author=<作者>\n  description=<描述>\n\n"
                        + "可选脚本：\n"
                        + "  post-fs-data.sh  提权完成时（同步）执行\n"
                        + "  service.sh        提权完成后（后台）执行\n"
                        + "  system.prop       每行 key=value，尝试 setprop（本机属性服务可能拒绝）\n"
                        + "  disable           存在此文件 = 模块被禁用\n\n"
                        + "注意：所有脚本以 root 身份执行，且重启后会在下次提权时自动运行。")
                .setPositiveButton("知道了", null));
    }

    static boolean safeId(String id) {
        return id != null && id.matches("[A-Za-z0-9._-]{1,64}");
    }

    void loadModules() {
        bg("for d in /data/adb/modules/*; do [ -d \"$d\" ] || continue; echo \"@@M $d\"; cat \"$d/module.prop\" 2>/dev/null; [ -f \"$d/disable\" ] && echo \"@@DISABLE 1\"; done; echo \"@@END\"", false, new Cb() {
            public void on(Res r) {
                List<ModuleRow> list = new ArrayList<ModuleRow>();
                if (r.ok) {
                    ModuleRow cur = null;
                    for (String ln : r.out.split("\n")) {
                        ln = ln.trim();
                        if (ln.startsWith("@@M ")) {
                            cur = new ModuleRow();
                            String path = ln.substring(4).trim();
                            int i = path.lastIndexOf('/');
                            cur.id = i >= 0 ? path.substring(i + 1) : path;
                            cur.name = cur.id;
                            list.add(cur);
                        } else if (ln.equals("@@DISABLE 1")) {
                            if (cur != null) cur.disabled = true;
                        } else if (cur != null && ln.contains("=")) {
                            int e = ln.indexOf('=');
                            String k = ln.substring(0, e).trim(), v = ln.substring(e + 1).trim();
                            if (k.equals("name")) cur.name = v;
                            else if (k.equals("version")) cur.version = v;
                            else if (k.equals("author")) cur.author = v;
                            else if (k.equals("description")) cur.desc = v;
                            else if (k.equals("id") && safeId(v)) cur.id = v;
                        }
                    }
                }
                mods.clear();
                mods.addAll(list);
                modsAdapter.notifyDataSetChanged();
                if (modCount != null) modCount.setText(r.ok ? ("已安装 " + list.size() + " 个模块 · 点击模块可管理") : "无法读取模块目录");
                modsEmpty.setVisibility(list.isEmpty() ? View.VISIBLE : View.GONE);
                modsEmpty.setText(r.ok ? "暂无模块\n点右上角「格式说明」查看如何添加" : "无法读取模块目录（rootd 未连接？）");
            }
        });
    }

    class ModulesAdapter extends BaseAdapter {
        public int getCount() { return mods.size(); }
        public Object getItem(int i) { return mods.get(i); }
        public long getItemId(int i) { return i; }

        public View getView(final int pos, View cv, ViewGroup parent) {
            final ModuleRow m = mods.get(pos);
            LinearLayout row = Theme.row(MainActivity.this);
            row.setBackground(Theme.surface(MainActivity.this, 12));
            row.setPadding(dp(12), dp(11), dp(8), dp(11));

            FrameLayout iw = new FrameLayout(MainActivity.this);
            iw.setBackground(Theme.roundStroke(Theme.SURFACE2, Theme.BORDER_SOFT, dp(1), dp(9)));
            Icons.IconView ic = new Icons.IconView(MainActivity.this, Icons.MODULE, m.disabled ? Theme.TXT_FAINT : Theme.ACCENT);
            ic.setLayoutParams(new FrameLayout.LayoutParams(dp(18), dp(18), Gravity.CENTER));
            iw.addView(ic);
            row.addView(iw, new LinearLayout.LayoutParams(dp(36), dp(36)));

            LinearLayout mid = Theme.col(MainActivity.this);
            String head = m.name + (m.version.isEmpty() ? "" : "  v" + m.version);
            TextView ht = Theme.tvBold(MainActivity.this, head, 14.5f, m.disabled ? Theme.TXT_DIM : Theme.TXT);
            ht.setSingleLine(true);
            ht.setEllipsize(TextUtils.TruncateAt.END);
            mid.addView(ht);
            StringBuilder sb = new StringBuilder();
            if (!m.author.isEmpty()) sb.append("by ").append(m.author).append("  ·  ");
            sb.append(m.id);
            TextView mt = Theme.tv(MainActivity.this, sb.toString(), 11, Theme.TXT_DIM);
            mt.setSingleLine(true);
            mt.setEllipsize(TextUtils.TruncateAt.END);
            mid.addView(mt);
            if (!m.desc.isEmpty()) {
                TextView d = Theme.tv(MainActivity.this, m.desc, 12, Theme.TXT_DIM);
                d.setMaxLines(2);
                d.setEllipsize(TextUtils.TruncateAt.END);
                d.setPadding(0, dp(3), 0, 0);
                mid.addView(d);
            }
            LinearLayout.LayoutParams mlp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            mlp.leftMargin = dp(11);
            mlp.rightMargin = dp(8);
            row.addView(mid, mlp);

            final Switch sw = new Switch(MainActivity.this);
            sw.setChecked(!m.disabled);
            styleSwitch(sw, !m.disabled);
            sw.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
                public void onCheckedChanged(CompoundButton b, boolean checked) {
                    styleSwitch((Switch) b, checked);
                    if (checked == !m.disabled) return;
                    toggleModule(m, checked);
                }
            });
            row.addView(sw);

            row.setClickable(true);
            row.setFocusable(true);
            row.setOnClickListener(new View.OnClickListener() {
                public void onClick(View v) { moduleMenu(m); }
            });
            row.setOnLongClickListener(new View.OnLongClickListener() {
                public boolean onLongClick(View v) { moduleMenu(m); return true; }
            });

            FrameLayout wrap = new FrameLayout(MainActivity.this);
            wrap.setPadding(0, 0, 0, dp(8));
            wrap.addView(row, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            return wrap;
        }
    }

    void toggleModule(final ModuleRow m, final boolean enable) {
        if (!safeId(m.id)) {
            toast("非法模块 ID");
            modsAdapter.notifyDataSetChanged();
            return;
        }
        final String cmd = (enable ? "rm -f " : "touch ") + "/data/adb/modules/" + m.id + "/disable";
        bg(cmd, false, new Cb() {
            public void on(Res r) {
                if (r.ok) {
                    m.disabled = !enable;
                    toast((enable ? "已启用：" : "已禁用：") + m.name + (enable ? "（下次提权/开机生效）" : ""));
                    modsAdapter.notifyDataSetChanged();
                } else {
                    toast("操作失败（rootd 未连接或无权限）");
                    loadModules();
                }
            }
        });
    }

    void moduleMenu(final ModuleRow m) {
        AlertDialog.Builder b = dlg();
        b.setTitle(m.name);
        b.setMessage("ID：" + m.id + "\n版本：" + (m.version.isEmpty() ? "-" : m.version)
                + "\n作者：" + (m.author.isEmpty() ? "-" : m.author)
                + (m.desc.isEmpty() ? "" : "\n" + m.desc));
        b.setPositiveButton("关闭", null);
        b.setNeutralButton("删除模块", new DialogInterface.OnClickListener() {
            public void onClick(DialogInterface d, int w) {
                if (!safeId(m.id)) return;
                AlertDialog.Builder cb = dlg();
                cb.setTitle("删除模块？");
                cb.setMessage("将删除 /data/adb/modules/" + m.id + " 及其全部文件，不可恢复。");
                cb.setPositiveButton("删除", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d2, int w2) {
                        bg("rm -rf /data/adb/modules/" + m.id, false, new Cb() {
                            public void on(Res r) { toast(r.ok ? "已删除：" + m.name : "删除失败"); loadModules(); }
                        });
                    }
                });
                cb.setNegativeButton("取消", null);
                showDanger(cb);
            }
        });
        showStyled(b);
    }

    // ================= LOGS =================

    View buildLogs() {
        LinearLayout col = Theme.col(this);
        col.setBackgroundColor(Color.TRANSPARENT);
        LinearLayout top = Theme.col(this);
        top.setPadding(dp(16), dp(8), dp(16), dp(8));

        LinearLayout seg = Theme.row(this);
        seg.setBackground(Theme.roundStroke(Theme.INSET, Theme.BORDER, dp(1), dp(10)));
        seg.setPadding(dp(3), dp(3), dp(3), dp(3));
        final String[] sn = {"授权请求", "守护日志", "注入日志"};
        for (int i = 0; i < 3; i++) {
            final int idx = i;
            TextView b = Theme.tvBold(this, sn[i], 12.5f, Theme.TXT_DIM);
            b.setGravity(Gravity.CENTER);
            b.setPadding(0, dp(8), 0, dp(8));
            b.setClickable(true);
            b.setFocusable(true);
            b.setOnClickListener(new View.OnClickListener() {
                public void onClick(View v) {
                    logSeg = idx;
                    applyLogSegStyles();
                    loadLogs();
                }
            });
            logSegs[i] = b;
            seg.addView(b, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        }
        top.addView(seg);

        LinearLayout acts = Theme.row(this);
        TextView rf = Theme.ghostButton(this, "刷新", Theme.TXT, new View.OnClickListener() {
            public void onClick(View v) { loadLogs(); }
        });
        rf.setTextSize(12.5f);
        rf.setMinHeight(dp(36));
        rf.setMinimumHeight(dp(36));
        rf.setPadding(dp(14), 0, dp(14), 0);
        acts.addView(rf);
        View gap = new View(this);
        acts.addView(gap, new LinearLayout.LayoutParams(dp(8), dp(1)));
        TextView clr = Theme.ghostButton(this, "清空请求记录", Theme.DANGER, new View.OnClickListener() {
            public void onClick(View v) { clearRequests(); }
        });
        clr.setTextSize(12.5f);
        clr.setMinHeight(dp(36));
        clr.setMinimumHeight(dp(36));
        clr.setPadding(dp(14), 0, dp(14), 0);
        acts.addView(clr);
        LinearLayout.LayoutParams actsLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        actsLp.topMargin = dp(10);
        top.addView(acts, actsLp);
        col.addView(top);
        applyLogSegStyles();

        ScrollView sv = new ScrollView(this);
        sv.setVerticalScrollBarEnabled(false);
        sv.setOverScrollMode(View.OVER_SCROLL_NEVER);
        sv.setPadding(dp(16), 0, dp(16), dp(12));
        logView = Theme.mono(this, "加载中…", 11, Theme.TXT_DIM);
        logView.setLineSpacing(dp(3), 1f);
        logView.setTextIsSelectable(true);
        logView.setBackground(Theme.surface(this, 12));
        logView.setPadding(dp(14), dp(12), dp(14), dp(12));
        sv.addView(logView, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        col.addView(sv, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        return col;
    }

    void applyLogSegStyles() {
        for (int i = 0; i < 3; i++) {
            if (logSegs[i] == null) continue;
            boolean sel = i == logSeg;
            logSegs[i].setTextColor(sel ? Theme.ACCENT : Theme.TXT_DIM);
            logSegs[i].setBackground(sel ? Theme.roundStroke(Theme.alpha(Theme.ACCENT, Theme.IS_NIGHT ? 0.16f : 0.10f),
                    Theme.alpha(Theme.ACCENT, 0.34f), dp(1), dp(8)) : null);
        }
    }

    void clearRequests() {
        bg("CLEARREQUESTS", true, new Cb() {
            public void on(Res r) {
                if (r.ok) {
                    synchronized (seenReq) { seenReq.clear(); }
                }
                toast(r.ok ? "已清空授权请求" : "操作失败");
                loadLogs();
            }
        });
    }

    void loadLogs() {
        final int seg = logSeg;
        String cmd; boolean adm = false;
        if (seg == 0) { cmd = "REQUESTS"; adm = true; }
        else if (seg == 1) cmd = "tail -120 /data/local/tmp/watchdog.log 2>&1";
        else cmd = "tail -120 /data/local/tmp/suinject.log 2>&1";
        final boolean isAdm = adm;
        pool.execute(new Runnable() {
            public void run() {
                Res r = isAdm ? adminCmd(cmd) : rootCmd(cmd);
                StringBuilder sb = new StringBuilder();
                if (!r.ok) sb.append("rootd 未连接，无法读取日志").append("\n");
                else if (seg == 0) {
                    Map<Integer, String> u2p;
                    synchronized (uid2pkg) { u2p = new HashMap<Integer, String>(uid2pkg); }
                    String[] lines = r.out.split("\n");
                    List<String> out = new ArrayList<String>();
                    for (String ln : lines) {
                        String[] p = ln.trim().split("\\s+");
                        if (p.length < 2) continue;
                        try {
                            int uid = Integer.parseInt(p[0]);
                            long ts = Long.parseLong(p[1]) * 1000L;
                            String tm = new SimpleDateFormat("MM-dd HH:mm:ss", Locale.US).format(new Date(ts));
                            String pkg = u2p.get(uid);
                            out.add(tm + "   uid " + uid + (pkg != null ? "  " + pkg : ""));
                        } catch (Exception ignored) { }
                    }
                    if (out.isEmpty()) sb.append("暂无授权请求记录");
                    for (String s : out) sb.append(s).append("\n");
                } else {
                    String o = r.out.trim();
                    sb.append(o.isEmpty() ? "（空）" : o);
                }
                final String txt = sb.toString();
                ui.post(new Runnable() {
                    public void run() {
                        if (isFinishing() || isDestroyed()) return;
                        if (logSeg == seg && logView != null) logView.setText(txt);
                    }
                });
            }
        });
    }

    // ================= SETTINGS =================

    View buildSettings() {
        ScrollView sv = new ScrollView(this);
        sv.setVerticalScrollBarEnabled(false);
        sv.setOverScrollMode(View.OVER_SCROLL_NEVER);
        LinearLayout col = Theme.col(this);
        col.setPadding(dp(16), dp(8), dp(16), dp(30));
        sv.addView(col, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        addSection(col, "常规", 4);
        LinearLayout c1 = groupCard();
        LinearLayout swRow = Theme.row(this);
        swRow.setPadding(dp(14), dp(11), dp(10), dp(11));
        View swIc = Icons.view(this, Icons.SLIDERS, 19, Theme.TXT_DIM);
        swRow.addView(swIc, new LinearLayout.LayoutParams(dp(20), dp(20)));
        LinearLayout swCol = Theme.col(this);
        LinearLayout.LayoutParams swclp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        swclp.leftMargin = dp(12);
        swCol.addView(Theme.tvBold(this, "授权前弹窗确认", 14.5f, Theme.TXT));
        TextView swSub = Theme.tv(this, "关闭后点击开关立即授权或撤销", 11.5f, Theme.TXT_DIM);
        swSub.setPadding(0, dp(3), 0, 0);
        swCol.addView(swSub);
        swRow.addView(swCol, swclp);
        prefConfirm = new Switch(this);
        prefConfirm.setChecked(prefs.getBoolean("confirm", true));
        styleSwitch(prefConfirm, prefConfirm.isChecked());
        prefConfirm.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            public void onCheckedChanged(CompoundButton b, boolean c) {
                prefs.edit().putBoolean("confirm", c).apply();
                styleSwitch((Switch) b, c);
            }
        });
        swRow.addView(prefConfirm);
        c1.addView(swRow);
        c1.addView(insetDivider());

        LinearLayout apRow = Theme.row(this);
        apRow.setPadding(dp(14), dp(11), dp(12), dp(11));
        apRow.addView(Icons.view(this, Theme.IS_NIGHT ? Icons.MOON : Icons.SUN, 19, Theme.TXT_DIM), new LinearLayout.LayoutParams(dp(20), dp(20)));
        LinearLayout apCol = Theme.col(this);
        LinearLayout.LayoutParams apclp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        apclp.leftMargin = dp(12);
        apCol.addView(Theme.tvBold(this, "外观", 14.5f, Theme.TXT));
        infoAppearance = Theme.tv(this, "跟随系统 · 当前" + (Theme.IS_NIGHT ? "深色" : "浅色"), 11.5f, Theme.TXT_DIM);
        infoAppearance.setPadding(0, dp(3), 0, 0);
        apCol.addView(infoAppearance);
        apRow.addView(apCol, apclp);
        apRow.addView(Theme.tag(this, "跟随系统", Theme.ACCENT));
        c1.addView(apRow);
        col.addView(c1);

        addSection(col, "状态信息", 18);
        LinearLayout c2 = groupCard();
        infoRootd = addInfoRow(c2, Icons.CPU, "rootd 版本", rootVer.replace("\n", " "), false, true);
        infoSu = addInfoRow(c2, Icons.SHIELD_CHECK, "su 版本", suVer.replace("\n", " "), true, false);
        infoUid = addInfoRow(c2, Icons.USER, "管理器 UID", String.valueOf(android.os.Process.myUid()), true, false);
        addInfoRow(c2, Icons.DATABASE, "配置文件", "/data/local/tmp/rootd.*", true, false);
        addInfoRow(c2, Icons.MODULE, "模块目录", "/data/adb/modules", true, false);
        col.addView(c2);

        addSection(col, "维护", 18);
        LinearLayout c3 = groupCard();
        c3.addView(settingsRow(Icons.EXPORT, "导出诊断信息", "复制运行状态与日志摘要到剪贴板", new View.OnClickListener() {
            public void onClick(View v) { exportDiag(); }
        }));
        c3.addView(insetDivider());
        c3.addView(settingsRow(Icons.REFRESH, "刷新全部状态", "重新读取 rootd、su、守护进程与模块状态", new View.OnClickListener() {
            public void onClick(View v) { refreshAll(); }
        }));
        col.addView(c3);

        addSection(col, "关于", 18);
        LinearLayout c4 = card();
        c4.addView(Theme.tvBold(this, "临时 Root 管理器 v" + VER_NAME, 15, Theme.TXT));
        TextView abSub = Theme.tv(this, "CVE-2026-43499 临时提权 root 管理套件", 11.5f, Theme.TXT_DIM);
        abSub.setPadding(0, dp(4), 0, 0);
        c4.addView(abSub);
        TextView ab = Theme.tv(this, "· 电脑端「一键提权.bat」重新获取临时 Root；App 内多阶段提权已停用。\n"
                + "· su → rootd4（Unix socket 守护）→ 白名单授权（SO_PEERCRED）。\n"
                + "· su 通过 overlayfs 注入 /system/bin 并广播到所有应用命名空间。\n"
                + "· 守护进程 watchdog 每 15 秒巡检，异常自动拉起。", 12, Theme.TXT_DIM);
        ab.setLineSpacing(dp(4), 1f);
        ab.setPadding(0, dp(10), 0, 0);
        c4.addView(ab);
        col.addView(c4);

        TextView ver = Theme.mono(this, "TEMPROOT MANAGER  v" + VER_NAME + "  ·  2026-12-19", 10.5f, Theme.TXT_FAINT);
        ver.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams vp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        vp.topMargin = dp(26);
        col.addView(ver, vp);
        return sv;
    }

    void refreshAll() {
        refreshHome();
        reloadAllowed();
        loadModules();
        refreshSettings();
        toast("正在刷新状态");
    }

    void refreshSettings() {
        if (infoRootd != null) infoRootd.setText(rootVer.replace("\n", " "));
        if (infoSu != null) infoSu.setText(suVer.replace("\n", " "));
        if (infoUid != null) infoUid.setText(String.valueOf(android.os.Process.myUid()));
        if (infoAppearance != null) infoAppearance.setText("跟随系统 · 当前" + (Theme.IS_NIGHT ? "深色" : "浅色"));
        if (prefConfirm != null) {
            boolean c = prefs.getBoolean("confirm", true);
            if (prefConfirm.isChecked() != c) prefConfirm.setChecked(c);
            styleSwitch(prefConfirm, c);
        }
    }
}