package kr.ac.kangwon.hai.generated;

import android.app.Application;
import android.app.BroadcastOptions;
import android.content.Context;
import android.content.ContextWrapper;
import android.content.Intent;
import android.os.Bundle;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34, application = Application.class)
public class VibeCrashReporterTest {
    @Test public void android14ReportSharesTheIdentityRequiredByHostValidation() {
        AtomicReference<Intent> captured = new AtomicReference<>();
        AtomicReference<Bundle> options = new AtomicReference<>();
        Context context = new ContextWrapper(RuntimeEnvironment.getApplication()) {
            @Override public Context getApplicationContext() { return this; }
            @Override public void sendBroadcast(Intent intent, String permission, Bundle bundle) {
                captured.set(intent);
                options.set(bundle);
            }
            @Override public void sendBroadcast(Intent intent) {
                fail("Android 14 requires broadcast identity sharing");
            }
        };
        Thread.UncaughtExceptionHandler previous = Thread.getDefaultUncaughtExceptionHandler();
        try {
            VibeCrashReporter.INSTANCE.initialize(context);
            VibeCrashReporter.INSTANCE.report("test", "test stack", "manual_test_report", true);
            assertEquals("kr.ac.kangwon.hai.vibefactory", captured.get().getPackage());
            assertEquals(context.getPackageName(), captured.get().getStringExtra("package_name"));
            assertNotNull(options.get());
            assertTrue(BroadcastOptions.fromBundle(options.get()).isShareIdentityEnabled());
        } finally {
            Thread.setDefaultUncaughtExceptionHandler(previous);
        }
    }
}
