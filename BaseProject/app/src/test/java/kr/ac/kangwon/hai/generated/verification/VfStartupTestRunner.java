package kr.ac.kangwon.hai.generated.verification;

import java.lang.reflect.Method;
import java.net.ConnectException;
import java.net.UnknownHostException;
import java.security.Permission;
import org.junit.runners.model.FrameworkMethod;
import org.junit.runners.model.InitializationError;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.internal.bytecode.Sandbox;

/** Server-owned JVM verification. Never contact real APIs or participant databases. */
@SuppressWarnings("removal")
public final class VfStartupTestRunner extends RobolectricTestRunner {
    private boolean installed;

    public VfStartupTestRunner(Class<?> testClass) throws InitializationError {
        super(testClass);
    }

    @Override
    protected void beforeTest(Sandbox sandbox, FrameworkMethod method, Method bootstrappedMethod)
            throws Throwable {
        // SDK dependencies have been resolved before this hook. Install before
        // Application.onCreate, not just before Activity.onCreate.
        if (installed) {
            super.beforeTest(sandbox, method, bootstrappedMethod);
            return;
        }
        final SecurityManager previous = System.getSecurityManager();
        try {
            System.setSecurityManager(new SecurityManager() {
                @Override public void checkPermission(Permission permission) {
                    if (permission.getName().equals("setSecurityManager"))
                        throw new SecurityException("Do not disable startup verification's network isolation");
                    if (previous != null) previous.checkPermission(permission);
                }
                @Override public void checkConnect(String host, int port) {
                    // An offline device produces IOException, not a sandbox
                    // permission error. Preserve that contract for HTTP clients.
                    Throwable error = port < 0
                            ? new UnknownHostException("VibeFactory startup verification is offline")
                            : new ConnectException("VibeFactory startup verification is offline");
                    VfStartupTestRunner.<RuntimeException>denyConnection(error);
                }
                @Override public void checkConnect(String host, int port, Object context) {
                    checkConnect(host, port);
                }
            });
            installed = true;
        } catch (UnsupportedOperationException error) {
            throw new IllegalStateException("Startup verification requires the server's JDK 17 runtime", error);
        }
        super.beforeTest(sandbox, method, bootstrappedMethod);
    }

    // Gradle forks one worker per test class. Keep network isolation until that
    // worker exits so delayed app threads cannot send data after a test finishes.
    @SuppressWarnings("unchecked")
    private static <T extends Throwable> void denyConnection(Throwable error) throws T {
        // The JVM permits checked I/O failures at this boundary. Never open a
        // socket first or fall back to a real connection.
        throw (T) error;
    }
}
