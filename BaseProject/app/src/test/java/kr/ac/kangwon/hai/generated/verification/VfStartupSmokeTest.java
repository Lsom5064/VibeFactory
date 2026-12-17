package kr.ac.kangwon.hai.generated.verification;

import android.app.Activity;
import android.app.Application;
import android.content.Intent;
import android.content.pm.ResolveInfo;
import android.os.Looper;
import android.view.ViewGroup;
import java.time.Duration;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.io.IOException;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.Shadows;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.LooperMode;
import static org.junit.Assert.*;

/** Execute real app initialization, XML inflation and first layout on API 34/JDK 17. */
@RunWith(VfStartupTestRunner.class)
@Config(sdk = 34)
@LooperMode(LooperMode.Mode.PAUSED)
public final class VfStartupSmokeTest {
    @Test public void launcherInitializesAndDisplays() throws Exception { verifyLaunch(false); }
    @Test public void launcherRestoresAfterRecreation() throws Exception { verifyLaunch(true); }

    private void verifyLaunch(boolean recreate) throws Exception {
        try (Socket socket = new Socket()) {
            IOException error = assertThrows("Test worker must deny all app network connections", IOException.class,
                    () -> socket.connect(new InetSocketAddress("127.0.0.1", 9), 250));
            assertTrue(error.getMessage().contains("VibeFactory startup verification is offline"));
        }
        Application application = RuntimeEnvironment.getApplication();
        Intent intent = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
                .setPackage(application.getPackageName());
        List<ResolveInfo> launchers = application.getPackageManager().queryIntentActivities(intent, 0);
        assertFalse("Manifest must declare an enabled launcher activity", launchers.isEmpty());
        List<Throwable> uncaught = new CopyOnWriteArrayList<>();
        Thread.UncaughtExceptionHandler previous = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((thread, error) -> uncaught.add(error));
        try {
            for (ResolveInfo launcher : launchers) {
                String name = launcher.activityInfo.targetActivity != null
                        ? launcher.activityInfo.targetActivity : launcher.activityInfo.name;
                Class<? extends Activity> type = Class.forName(name).asSubclass(Activity.class);
                try (ActivityController<? extends Activity> controller = Robolectric.buildActivity(type)) {
                    controller.setup().visible();
                    verifyFirstLayout(controller.get());
                    if (recreate) {
                        controller.recreate().visible();
                        verifyFirstLayout(controller.get());
                    }
                }
            }
            if (!uncaught.isEmpty()) throw new AssertionError("Uncaught startup/background exception", uncaught.get(0));
        } finally {
            Thread.setDefaultUncaughtExceptionHandler(previous);
        }
    }

    private void verifyFirstLayout(Activity activity) throws InterruptedException {
        // Drain immediate UI work and give asynchronous initialization a bounded
        // window. Do not run future alarms, recurring work or real network calls.
        for (int step = 0; step < 4; step++) {
            Shadows.shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(100));
            Thread.sleep(50);
        }
        ViewGroup content = activity.findViewById(android.R.id.content);
        assertTrue("Launcher must display UI or explicitly navigate to another screen",
                (content != null && content.getChildCount() > 0)
                || Shadows.shadowOf(activity).peekNextStartedActivity() != null);
    }
}
