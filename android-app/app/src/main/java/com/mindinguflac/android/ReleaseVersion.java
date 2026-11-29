package com.mindinguflac.android;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Strict comparison of public release tags and versioned Android APK names. */
final class ReleaseVersion {
    private static final Pattern VERSION = Pattern.compile("v?(\\d{1,9})\\.(\\d{1,9})(?:\\.(\\d{1,9}))?");
    private static final Pattern APK = Pattern.compile("Mindinguflac-android-arm64-(v?\\d{1,9}\\.\\d{1,9}(?:\\.\\d{1,9})?)-build(\\d{1,9})\\.apk");
    private ReleaseVersion() {}

    static int[] parse(String value) {
        if (value == null) return null;
        Matcher m = VERSION.matcher(value);
        if (!m.matches()) return null;
        try { return new int[]{Integer.parseInt(m.group(1)), Integer.parseInt(m.group(2)), m.group(3) == null ? 0 : Integer.parseInt(m.group(3))}; }
        catch (NumberFormatException error) { return null; }
    }

    /** Returns MIN_VALUE for invalid input, otherwise -1, 0, or 1. */
    static int compare(String left, String right) {
        int[] a = parse(left), b = parse(right);
        if (a == null || b == null) return Integer.MIN_VALUE;
        for (int i = 0; i < 3; i++) if (a[i] != b[i]) return a[i] > b[i] ? 1 : -1;
        return 0;
    }

    static int assetBuild(String name, String tag) {
        if (name == null) return -1;
        Matcher m = APK.matcher(name);
        if (!m.matches() || compare(m.group(1), tag) != 0) return -1;
        try { return Integer.parseInt(m.group(2)); }
        catch (NumberFormatException error) { return -1; }
    }

    static boolean updateAvailable(String latest, String current, int latestBuild, int currentBuild) {
        int comparison = compare(latest, current);
        return comparison != Integer.MIN_VALUE && (comparison > 0 || (comparison == 0 && latestBuild > currentBuild));
    }
}
