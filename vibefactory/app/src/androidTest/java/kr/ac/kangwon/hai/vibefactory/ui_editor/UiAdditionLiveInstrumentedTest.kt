package kr.ac.kangwon.hai.vibefactory.ui_editor

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Rect
import android.os.Bundle
import android.os.SystemClock
import android.view.MotionEvent
import android.view.accessibility.AccessibilityNodeInfo
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kr.ac.kangwon.hai.vibefactory.HostAppConfig
import kr.ac.kangwon.hai.vibefactory.MainActivity
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

/** Opt-in live test. Requires the isolated host build, server, and a completed test task. */
@RunWith(AndroidJUnit4::class)
class UiAdditionLiveInstrumentedTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val automation get() = instrumentation.uiAutomation
    private val context get() = instrumentation.targetContext
    private val testAppName get() = InstrumentationRegistry.getArguments().getString("additionAppName") ?: "스케치 메모 검증"

    @Test
    fun sketchDescriptionDeletionUndoAndRecreation() {
        val task = InstrumentationRegistry.getArguments().getString("additionTaskId")
        assumeTrue(!task.isNullOrBlank())
        check(context.packageName.endsWith(".additiontest")) { "Live test must use the isolated package" }
        automation.serviceInfo = automation.serviceInfo.apply {
            flags = flags or android.accessibilityservice.AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS or
                android.accessibilityservice.AccessibilityServiceInfo.FLAG_INCLUDE_NOT_IMPORTANT_VIEWS
        }
        context.getSharedPreferences(HostAppConfig.PREFS_NAME, Context.MODE_PRIVATE).edit()
            .putString(HostAppConfig.PREF_DEVICE_ID, "ui-addition-e2e-20260907")
            .putString(HostAppConfig.PREF_PHONE_NUMBER, "01000009007")
            .putString(HostAppConfig.PREF_LAST_TASK_ID, task).commit()
        val intent = Intent(context, UiAnnotationEditorActivity::class.java)
            .putExtra(UiAnnotationEditorActivity.EXTRA_TASK_ID, task)
            .putExtra(UiAnnotationEditorActivity.EXTRA_REVISION_LABEL, "rev_0001")
            .putExtra(UiAnnotationEditorActivity.EXTRA_APP_NAME, "스케치 메모 검증")
        ActivityScenario.launch<UiAnnotationEditorActivity>(intent).use { scenario ->
            await { findId("btnUiAnnotationAddTool") != null && findId("uiAnnotationCanvas") != null }
            SystemClock.sleep(1500)
            val canvas = bounds(id("uiAnnotationCanvas"))
            val tool = bounds(id("btnUiAnnotationAddTool"))
            val dropX = canvas.centerX().toFloat()
            val dropY = canvas.top + canvas.height() * 0.44f
            println("ADDITION_TOUCH canvas=$canvas tool=$tool drop=$dropX,$dropY")
            gesture(listOf(tool.exactCenterX() to tool.exactCenterY(), dropX to dropY), 1000)
            await { findId("btnUiAnnotationDraw") != null }
            screenshot("addition_region")
            tap(id("btnUiAnnotationDraw"))
            await { findId("uiAdditionSketchCanvas") != null }
            val drawing = bounds(id("uiAdditionSketchCanvas"))
            val density = context.resources.displayMetrics.density
            val aspect = canvas.width() * 0.65f / (160f * density)
            val width = minOf(drawing.width() - 20f * density, (drawing.height() - 20f * density) * aspect)
            val height = width / aspect
            val left = drawing.exactCenterX() - width / 2
            val top = drawing.exactCenterY() - height / 2
            fun box(l: Float, t: Float, r: Float, b: Float) {
                gesture(listOf(l to t, r to t, r to b, l to b, l to t).map { (x, y) ->
                    (left + width * x) to (top + height * y)
                }, 900)
            }
            box(.08f, .10f, .92f, .31f)
            box(.08f, .40f, .50f, .60f)
            box(.08f, .72f, .92f, .90f)
            val explanation = "그림처럼 위에는 메모 입력칸, 그 아래 왼쪽에는 저장 버튼, 맨 아래에는 저장된 메모를 표시하는 영역을 추가해줘. 입력한 내용을 저장 버튼으로 저장하면 아래에 즉시 표시되고 앱을 다시 열어도 유지되어야 해. 입력칸 힌트는 메모 입력, 버튼 글자는 저장, 결과 앞에는 저장된 메모: 를 보여줘. 기존 제목과 안내, 기존 기능 버튼과 동작은 유지해줘."
            id("uiAdditionInstruction").performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, Bundle().apply {
                putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, explanation)
            })
            screenshot("addition_sketch")
            scenario.recreate()
            await { findId("uiAdditionInstruction")?.text?.toString() == explanation }
            screenshot("addition_sketch_with_description")
            tap(text("표시 저장"))
            await { findId("uiAdditionSketchCanvas") == null && id("btnUiAnnotationSave").isEnabled }
            screenshot("addition_annotation")
            tap(dropX, dropY)
            await { findText("이 표시를 지울까요?") != null }
            screenshot("addition_delete_confirmation")
            tap(text("취소"))
            tap(dropX, dropY)
            await { findText("이 표시를 지울까요?") != null }
            tap(text("표시 삭제"))
            await { !id("btnUiAnnotationSave").isEnabled }
            tap(id("btnUiAnnotationUndo"))
            await { id("btnUiAnnotationSave").isEnabled }
            tap(id("btnUiAnnotationSave"))
            await(60000) { findId("uiAnnotationCanvas") == null }
        }
        instrumentation.startActivitySync(Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        SystemClock.sleep(1500)
        screenshot("addition_chat_ready")
    }

    @Test
    fun reopenSavedDraftAndOpenChat() {
        val task = InstrumentationRegistry.getArguments().getString("additionTaskId")
        assumeTrue(!task.isNullOrBlank())
        check(context.packageName.endsWith(".additiontest"))
        automation.serviceInfo = automation.serviceInfo.apply {
            flags = flags or android.accessibilityservice.AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS or
                android.accessibilityservice.AccessibilityServiceInfo.FLAG_INCLUDE_NOT_IMPORTANT_VIEWS
        }
        ActivityScenario.launch<UiAnnotationEditorActivity>(Intent(context, UiAnnotationEditorActivity::class.java)
            .putExtra(UiAnnotationEditorActivity.EXTRA_TASK_ID, task)
            .putExtra(UiAnnotationEditorActivity.EXTRA_REVISION_LABEL, "rev_0001")
            .putExtra(UiAnnotationEditorActivity.EXTRA_APP_NAME, "스케치 메모 검증")).use {
            await { findId("btnUiAnnotationSave")?.isEnabled == true }
            if (findId("uiAnnotationCount")?.text?.toString() == "변경 표시 2개") {
                tap(id("btnUiAnnotationList"))
                await { allNodes(automation.rootInActiveWindow).any { it.text?.startsWith("2.") == true } }
                tap(allNodes(automation.rootInActiveWindow).first { it.text?.startsWith("2.") == true })
                tap(text("표시 삭제"))
                await { findText("이 표시를 지울까요?") != null }
                tap(text("표시 삭제"))
            }
            assertEquals("변경 표시 1개", id("uiAnnotationCount").text.toString())
            screenshot("addition_annotation_final")
            tap(id("btnUiAnnotationSave"))
            await(60000) { findId("uiAnnotationCanvas") == null }
        }
        instrumentation.startActivitySync(Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        SystemClock.sleep(1500)
        screenshot("addition_chat_ready")
    }

    @Test
    fun sendConfirmedSketchFromChat() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("additionTaskId") != null)
        check(context.packageName.endsWith(".additiontest"))
        automation.serviceInfo = automation.serviceInfo.apply {
            flags = flags or android.accessibilityservice.AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS or
                android.accessibilityservice.AccessibilityServiceInfo.FLAG_INCLUDE_NOT_IMPORTANT_VIEWS
        }
        ActivityScenario.launch<MainActivity>(Intent(context, MainActivity::class.java)).use {
            await { findId("btnOpenDrawer") != null }
            tap(id("btnOpenDrawer"))
            await { allNodes(automation.rootInActiveWindow).any { it.isVisibleToUser && it.text?.contains(testAppName) == true } }
            tap(allNodes(automation.rootInActiveWindow).first { it.isVisibleToUser && it.text?.contains(testAppName) == true })
            await { findId("checkUseSavedUi")?.isEnabled == true }
            val checkbox = id("checkUseSavedUi")
            if (!checkbox.isChecked) tap(checkbox)
            assertTrue(id("checkUseSavedUi").isChecked)
            id("inputPrompt").performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, Bundle().apply {
                putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,
                    "저장한 UI 표시와 설명대로 메모 입력·저장·결과 기능을 추가해줘. 기존 기능은 유지해줘.")
            })
            screenshot("addition_chat_submit")
            tap(id("btnSend"))
            await { findId("inputPrompt")?.let { it.text.isNullOrBlank() || it.isShowingHintText } == true }
            SystemClock.sleep(3000)
            screenshot("addition_build_requested")
        }
    }

    @Test
    fun unfinishedAdditionSurvivesClosingAndReopening() {
        val task = InstrumentationRegistry.getArguments().getString("additionTaskId")
        assumeTrue(!task.isNullOrBlank())
        check(context.packageName.endsWith(".additiontest"))
        automation.serviceInfo = automation.serviceInfo.apply {
            flags = flags or android.accessibilityservice.AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS or
                android.accessibilityservice.AccessibilityServiceInfo.FLAG_INCLUDE_NOT_IMPORTANT_VIEWS
        }
        val intent = Intent(context, UiAnnotationEditorActivity::class.java)
            .putExtra(UiAnnotationEditorActivity.EXTRA_TASK_ID, task)
            .putExtra(UiAnnotationEditorActivity.EXTRA_REVISION_LABEL, "rev_0001")
            .putExtra(UiAnnotationEditorActivity.EXTRA_APP_NAME, "스케치 메모 검증")
        ActivityScenario.launch<UiAnnotationEditorActivity>(intent).use {
            await { findId("btnUiAnnotationAddTool") != null }
            SystemClock.sleep(1000)
            tap(id("btnUiAnnotationAddTool"))
            val canvas = bounds(id("uiAnnotationCanvas"))
            tap(canvas.left + canvas.width() * .5f, canvas.top + canvas.height() * .72f)
            await { findId("btnUiAnnotationDraw") != null }
            tap(id("btnUiAnnotationDraw"))
            await { findId("uiAdditionInstruction") != null }
            id("uiAdditionInstruction").performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, Bundle().apply {
                putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, "미완성 추가 초안 복원 확인")
            })
            val drawing = bounds(id("uiAdditionSketchCanvas"))
            gesture(listOf(drawing.exactCenterX() - 50 to drawing.exactCenterY(),
                drawing.exactCenterX() + 50 to drawing.exactCenterY()), 300)
            SystemClock.sleep(1000)
        }
        ActivityScenario.launch<UiAnnotationEditorActivity>(intent).use {
            await { findId("uiAdditionInstruction")?.text?.toString() == "미완성 추가 초안 복원 확인" }
            screenshot("addition_unfinished_restored")
            tap(text("위치·크기 조절"))
            tap(id("btnCancelUiAnnotationAction"))
            SystemClock.sleep(1000)
        }
    }

    @Test
    fun generatedMemoMatchesSketchAndPersists() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("additionTaskId") != null)
        check(context.packageName.endsWith(".additiontest"))
        automation.serviceInfo = automation.serviceInfo.apply {
            flags = flags or android.accessibilityservice.AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS or
                android.accessibilityservice.AccessibilityServiceInfo.FLAG_INCLUDE_NOT_IMPORTANT_VIEWS
        }
        val generatedPackage = "kr.ac.kangwon.hai.generated.customappc1d78502"
        fun launchGenerated() {
            context.startActivity(checkNotNull(context.packageManager.getLaunchIntentForPackage(generatedPackage))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            await { allNodes(automation.rootInActiveWindow).any { it.packageName?.toString() == generatedPackage } }
            SystemClock.sleep(800)
            findText("건너뛰기")?.let(::tap)
        }
        launchGenerated()
        await { allNodes(automation.rootInActiveWindow).any { it.className?.toString()?.endsWith("EditText") == true } }
        val input = allNodes(automation.rootInActiveWindow).first { it.className?.toString()?.endsWith("EditText") == true }
        val inputBounds = bounds(input)
        val saveBounds = bounds(text("저장"))
        assertTrue(inputBounds.top < saveBounds.top)
        assertTrue(saveBounds.width() < inputBounds.width())
        input.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, Bundle().apply {
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, "SketchMemo_0907")
        })
        tap(text("저장"))
        await { allNodes(automation.rootInActiveWindow).any { it.text?.contains("저장된 메모: SketchMemo_0907") == true } }
        val result = allNodes(automation.rootInActiveWindow).first { it.text?.contains("저장된 메모: SketchMemo_0907") == true }
        assertTrue(saveBounds.bottom <= bounds(result).top)
        val inputLayoutBounds = bounds(findId("memoInputLayout") ?: input)
        val density = context.resources.displayMetrics.density
        val widthDp = inputLayoutBounds.width() / density
        val buttonWidthDp = saveBounds.width() / density
        val heightDp = (bounds(result).bottom - inputLayoutBounds.top) / density
        assertTrue("Addition width: $widthDp", widthDp in 224f..244f)
        assertTrue("Addition height: $heightDp", heightDp in 150f..190f)
        val geometry = """{"width_dp":$widthDp,"height_dp":$heightDp,"button_width_dp":$buttonWidthDp,"input_bounds":"$inputLayoutBounds","button_bounds":"$saveBounds","result_bounds":"${bounds(result)}"}"""
        File(context.getExternalFilesDir(null), "generated_geometry.json").writeText(geometry)
        println("GENERATED_GEOMETRY=$geometry")
        val events = java.util.concurrent.CopyOnWriteArrayList<String>()
        automation.setOnAccessibilityEventListener { event -> events += event.text.joinToString(" ") }
        tap(text("기존 기능"))
        await(5000) { events.any { it.contains("기존 기능 유지") } }
        automation.setOnAccessibilityEventListener(null)
        screenshot("generated_after")
        android.os.ParcelFileDescriptor.AutoCloseInputStream(
            automation.executeShellCommand("am force-stop $generatedPackage")
        ).use { it.readBytes() }
        launchGenerated()
        await { allNodes(automation.rootInActiveWindow).any { it.text?.contains("저장된 메모: SketchMemo_0907") == true } }
        screenshot("generated_after_relaunch")
    }

    @Test
    fun savedSketchCanBeEditedInDarkTheme() {
        val task = InstrumentationRegistry.getArguments().getString("additionTaskId")
        assumeTrue(!task.isNullOrBlank())
        check(context.packageName.endsWith(".additiontest"))
        automation.serviceInfo = automation.serviceInfo.apply {
            flags = flags or android.accessibilityservice.AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS or
                android.accessibilityservice.AccessibilityServiceInfo.FLAG_INCLUDE_NOT_IMPORTANT_VIEWS
        }
        val oldMode = androidx.appcompat.app.AppCompatDelegate.getDefaultNightMode()
        instrumentation.runOnMainSync { androidx.appcompat.app.AppCompatDelegate.setDefaultNightMode(androidx.appcompat.app.AppCompatDelegate.MODE_NIGHT_YES) }
        try {
            ActivityScenario.launch<UiAnnotationEditorActivity>(Intent(context, UiAnnotationEditorActivity::class.java)
                .putExtra(UiAnnotationEditorActivity.EXTRA_TASK_ID, task)
                .putExtra(UiAnnotationEditorActivity.EXTRA_REVISION_LABEL, "rev_0001")
                .putExtra(UiAnnotationEditorActivity.EXTRA_APP_NAME, testAppName)).use {
                await { findId("btnUiAnnotationList")?.isEnabled == true }
                tap(id("btnUiAnnotationList"))
                await { allNodes(automation.rootInActiveWindow).any { it.text?.startsWith("1.") == true } }
                tap(allNodes(automation.rootInActiveWindow).first { it.text?.startsWith("1.") == true })
                tap(text("수정"))
                await { findId("uiAdditionInstruction")?.text?.contains("메모 입력칸") == true }
                screenshot("addition_dark_sketch_description")
                tap(text("위치·크기 조절"))
                tap(id("btnCancelUiAnnotationAction"))
                screenshot("addition_dark_toolbar")
                SystemClock.sleep(1000)
            }
        } finally {
            instrumentation.runOnMainSync { androidx.appcompat.app.AppCompatDelegate.setDefaultNightMode(oldMode) }
        }
    }

    private fun allNodes(node: AccessibilityNodeInfo?): List<AccessibilityNodeInfo> {
        if (node == null) return emptyList()
        return listOf(node) + (0 until node.childCount).flatMap { allNodes(node.getChild(it)) }
    }
    private fun findId(name: String) = allNodes(automation.rootInActiveWindow).firstOrNull { it.isVisibleToUser && it.viewIdResourceName?.endsWith("/$name") == true }
    private fun id(name: String) = checkNotNull(findId(name)) { "View missing: $name" }
    private fun findText(value: String) = allNodes(automation.rootInActiveWindow).firstOrNull { it.isVisibleToUser && it.text?.toString() == value }
    private fun text(value: String) = checkNotNull(findText(value)) { "Text missing: $value" }
    private fun bounds(node: AccessibilityNodeInfo) = Rect().also(node::getBoundsInScreen)
    private fun tap(node: AccessibilityNodeInfo) { val r = bounds(node); tap(r.exactCenterX(), r.exactCenterY()) }
    private fun tap(x: Float, y: Float) = gesture(listOf(x to y, x to y), 80)
    private fun gesture(points: List<Pair<Float, Float>>, duration: Long) {
        val down = SystemClock.uptimeMillis()
        fun send(action: Int, x: Float, y: Float) {
            val event = MotionEvent.obtain(down, SystemClock.uptimeMillis(), action, x, y, 0)
            event.source = android.view.InputDevice.SOURCE_TOUCHSCREEN
            check(automation.injectInputEvent(event, true))
            event.recycle()
        }
        send(MotionEvent.ACTION_DOWN, points.first().first, points.first().second)
        points.zipWithNext().forEach { (from, to) ->
            for (step in 1..12) {
                SystemClock.sleep(duration / ((points.size - 1) * 12))
                send(MotionEvent.ACTION_MOVE, from.first + (to.first - from.first) * step / 12,
                    from.second + (to.second - from.second) * step / 12)
            }
        }
        send(MotionEvent.ACTION_UP, points.last().first, points.last().second)
        instrumentation.waitForIdleSync()
    }
    private fun await(timeout: Long = 30000, condition: () -> Boolean) {
        val deadline = SystemClock.uptimeMillis() + timeout
        while (SystemClock.uptimeMillis() < deadline) {
            if (runCatching(condition).getOrDefault(false)) return
            SystemClock.sleep(200)
        }
        screenshot("addition_failure")
        fail("UI condition timed out")
    }
    private fun screenshot(name: String) {
        automation.takeScreenshot()?.let { bitmap ->
            File(context.getExternalFilesDir(null), "$name.png").outputStream().use {
                bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)
            }
            bitmap.recycle()
        }
    }
}
