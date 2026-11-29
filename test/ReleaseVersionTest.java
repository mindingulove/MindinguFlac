package com.mindinguflac.android;

public final class ReleaseVersionTest {
    private static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }
    public static void main(String[] args) {
        check(ReleaseVersion.compare("v1.5", "1.5.0") == 0, "two- and three-part tags match");
        check(ReleaseVersion.compare("v1.6", "1.5") > 0, "newer release detected");
        check(ReleaseVersion.compare("v1.4.9", "1.5") < 0, "older release rejected");
        check(ReleaseVersion.compare("v1.5-beta", "1.5") == Integer.MIN_VALUE, "prerelease rejected");
        check(ReleaseVersion.compare("v1.5/../../bad", "1.5") == Integer.MIN_VALUE, "unsafe tag rejected");
        int build = ReleaseVersion.assetBuild("Mindinguflac-android-arm64-v1.5-build47.apk", "v1.5");
        check(build == 47, "APK build read");
        check(ReleaseVersion.updateAvailable("v1.5", "1.5", build, 46), "same release newer build detected");
        check(!ReleaseVersion.updateAvailable("v1.5", "1.5", build, 47), "installed build not announced");
        check(!ReleaseVersion.updateAvailable("v1.4", "1.5", 999, 47), "older release not announced");
        check(ReleaseVersion.assetBuild("Mindinguflac-android-arm64-v1.4-build999.apk", "v1.5") == -1, "wrong release ignored");
        check(ReleaseVersion.assetBuild("Mindinguflac-android-arm64-v1.5-build47.apk.sha256", "v1.5") == -1, "checksum ignored");
        check(ReleaseVersion.assetBuild("Mindinguflac-android-arm64-v1.5-build9999999999.apk", "v1.5") == -1, "oversized build ignored");
        System.out.println("Release tags, APK build upgrades and malformed values passed");
    }
}
