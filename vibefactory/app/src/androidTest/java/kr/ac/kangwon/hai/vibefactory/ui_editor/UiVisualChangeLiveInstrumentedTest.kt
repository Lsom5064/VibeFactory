package kr.ac.kangwon.hai.vibefactory.ui_editor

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
import kr.ac.kangwon.hai.vibefactory.MainActivity
import kr.ac.kangwon.hai.vibefactory.HostAppConfig
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

/** Opt-in real server test; creates a new verification chat and preserves the user's identity/history. */
@RunWith(AndroidJUnit4::class)
class UiVisualChangeLiveInstrumentedTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val automation get() = instrumentation.uiAutomation
    private val context get() = instrumentation.targetContext
    private fun setup() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("visualE2E") == "1")
        automation.serviceInfo = automation.serviceInfo.apply {
            flags = flags or android.accessibilityservice.AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS or
                android.accessibilityservice.AccessibilityServiceInfo.FLAG_INCLUDE_NOT_IMPORTANT_VIEWS
        }
    }

    @Test fun createVerificationAppFromHost() {
        setup()
        ActivityScenario.launch<MainActivity>(Intent(context, MainActivity::class.java)).use {
            await { findId("btnOpenDrawer") != null }
            tap(id("btnOpenDrawer")); await { findId("btnNewChat") != null }; tap(id("btnNewChat"))
            val request = "새 검증용 앱 '화면 수정 검증'을 만들어줘. 외부 연동 없는 한 화면 앱이야. 흰 배경에 세로로 제목 '화면 수정 검증', 숫자 표시 '횟수: 0', 파란 직사각형 버튼 '횟수 증가', 버튼 '초기화'를 배치해줘. 횟수 증가를 누르면 숫자가 1씩 증가하고 초기화를 누르면 0이 돼. 앱을 닫고 열어도 숫자가 유지돼야 해. 화면 하단에는 새 UI를 나중에 추가할 빈 공간을 넉넉히 남겨줘. 이 내용으로 앱 생성 요청 문구를 준비해줘."
            setText(id("inputPrompt"), request); tap(id("btnSend"))
            await(180000) { findText("프롬프트 확인") != null }
            screenshot("01_prompt_ready")
            tap(text("프롬프트 확인")); await { findText("전송하기") != null }
            screenshot("02_prompt_review"); tap(text("전송하기"))
            SystemClock.sleep(3000)
            val task = context.getSharedPreferences(HostAppConfig.PREFS_NAME, 0).getString(HostAppConfig.PREF_LAST_TASK_ID, "")!!
            assertTrue(task.isNotBlank())
            File(context.getExternalFilesDir(null), "visual_e2e_task.txt").writeText(task)
            println("VISUAL_E2E_TASK=$task")
            screenshot("03_generation_requested")
        }
    }

    @Test fun styleSketchAndImageSurviveRecreationAndSubmit() {
        setup()
        val task = verificationTask()
        val revision = InstrumentationRegistry.getArguments().getString("visualRevision") ?: "rev_0001"
        val uri = createReferenceImage("vf_style_reference_20260917.png")
        val intent = Intent(context, UiAnnotationEditorActivity::class.java)
            .putExtra(UiAnnotationEditorActivity.EXTRA_TASK_ID, task)
            .putExtra(UiAnnotationEditorActivity.EXTRA_REVISION_LABEL, revision)
            .putExtra(UiAnnotationEditorActivity.EXTRA_APP_NAME, "화면 수정 검증")
        ActivityScenario.launch<UiAnnotationEditorActivity>(intent).use { scenario ->
            await { findId("uiAdditionInstruction") != null || (findText("횟수 증가") != null && findId("btnUiAnnotationBehaviorTool") != null) }
            if (findId("uiAdditionInstruction") == null) {
                tap(id("btnUiAnnotationBehaviorTool")); tap(text("횟수 증가"))
            }
            await { findId("uiAdditionInstruction") != null }
            setText(id("uiAdditionInstruction"), "")
            tap(text("표시 저장")); assertNotNull(findId("uiAdditionInstruction"))
            val instruction = "선택한 횟수 증가 버튼의 동작은 1씩 증가하는 그대로 유지해줘. 참고 이미지처럼 배경을 보라색(#7B1FA2), 글자를 흰색으로 바꾸고 모서리를 20dp로 둥글게 해줘. 버튼 글자, 위치, 크기, 숫자 저장 기능과 초기화 버튼은 유지해줘. 그린 테두리는 둥근 모양을 나타내는 참고 표시야."
            setText(id("uiAdditionInstruction"), instruction)
            // Hide keyboard, then draw in normalized coordinates of the real visible canvas.
            hideEditorKeyboard(scenario)
            SystemClock.sleep(500)
            drawInEditor(scenario)
            attachReferenceThroughPicker(uri)
            await { hasCanvasImage() }
            screenshot("04_style_sketch_reference")
            scenario.recreate()
            await { findId("uiAdditionInstruction")?.text?.toString() == instruction && hasCanvasImage() }
            scenario.onActivity { activity ->
                val session = session(activity)
                assertTrue(session.pendingModification!!.sketch!!.strokes.isNotEmpty())
                assertEquals(1, session.pendingModification!!.referenceImages(session.images).size)
            }
            screenshot("05_style_restored")
            tap(text("표시 저장")); await { findId("uiAdditionInstruction") == null && findId("btnUiAnnotationSave")?.isEnabled == true }
            screenshot("06_style_marked")
            tap(id("btnUiAnnotationSave")); await(60000) { findId("uiAnnotationCanvas") == null }
        }
        sendSavedChanges("저장한 모양·기능 변경 표시의 설명, 스케치와 참고 이미지를 적용해줘. 버튼 동작은 유지해줘.", revision)
    }

    @Test fun behaviorAndAdditionWithSketchAndImageSubmit() {
        setup()
        val task = verificationTask()
        val revision = InstrumentationRegistry.getArguments().getString("visualRevision") ?: "rev_0002"
        val uri = createReferenceImage("vf_add_reference_20260917.png")
        ActivityScenario.launch<UiAnnotationEditorActivity>(Intent(context, UiAnnotationEditorActivity::class.java)
            .putExtra(UiAnnotationEditorActivity.EXTRA_TASK_ID, task)
            .putExtra(UiAnnotationEditorActivity.EXTRA_REVISION_LABEL, revision)
            .putExtra(UiAnnotationEditorActivity.EXTRA_APP_NAME, "화면 수정 검증")).use { scenario ->
            await { findText("횟수 증가") != null && findId("btnUiAnnotationBehaviorTool") != null }
            tap(id("btnUiAnnotationBehaviorTool")); tap(text("횟수 증가"))
            await { findId("uiAdditionInstruction") != null }
            setText(id("uiAdditionInstruction"), "선택한 횟수 증가 버튼을 누르면 숫자가 2씩 증가하도록 동작만 바꿔줘. 보라색 둥근 모양, 버튼 글자, 숫자 저장과 초기화 기능은 유지해줘.")
            tap(text("표시 저장")); await { findId("uiAdditionInstruction") == null }
            tap(id("btnUiAnnotationAddTool"))
            val canvas = Rect().also(id("uiAnnotationCanvas")::getBoundsInScreen)
            tapAt(canvas.exactCenterX(), canvas.top + canvas.height() * .70f)
            await { findId("btnUiAnnotationDraw")?.isVisibleToUser == true }
            tap(id("btnUiAnnotationDraw")); await { findId("uiAdditionInstruction") != null }
            tap(text("표시 저장")); assertNotNull(findId("uiAdditionInstruction"))
            val description = "초록 영역 안에 그림처럼 넓은 메모 입력칸을 위에, 보라색 둥근 저장 버튼을 아래에 추가해줘. 입력칸 힌트는 메모 입력, 버튼 글자는 메모 저장이야. 버튼을 누르면 바로 그 아래에 저장된 메모: 다음에 입력한 내용이 표시되고 앱을 닫았다 열어도 유지돼야 해. 참고 이미지는 저장 버튼의 보라색(#7B1FA2)과 둥근 모서리 스타일이야. 기존 횟수 증가와 초기화 기능, 화면 제목은 유지해줘."
            setText(id("uiAdditionInstruction"), description)
            hideEditorKeyboard(scenario)
            SystemClock.sleep(500)
            drawInEditor(scenario, addition = true)
            attachReferenceThroughPicker(uri)
            await { hasCanvasImage() }
            screenshot("08_add_sketch_reference")
            scenario.recreate()
            await { findId("uiAdditionInstruction")?.text?.toString() == description && hasCanvasImage() }
            scenario.onActivity { activity ->
                val session = session(activity)
                assertTrue(session.pendingAddition!!.addition!!.strokes.isNotEmpty())
                assertEquals(1, session.pendingAddition!!.referenceImages(session.images).size)
            }
            tap(text("표시 저장")); await { findId("uiAdditionInstruction") == null && findId("btnUiAnnotationSave")?.isEnabled == true }
            screenshot("09_add_and_behavior_marked")
            tap(id("btnUiAnnotationSave")); await(60000) { findId("uiAnnotationCanvas") == null }
        }
        sendSavedChanges("저장한 모양·기능 변경과 추가 표시를 반영해줘. 각 설명과 스케치·참고 이미지를 함께 사용해줘.", revision)
    }

    @Test fun submitPreviouslySavedAddition() {
        setup()
        sendSavedChanges("저장한 모양·기능 변경과 추가 표시를 적용해줘. 위치·모양·동작과 스케치·참고 이미지는 체크한 UI 초안에 모두 저장했어.", "rev_0002")
    }

    @Test fun canvasImagePlacementIconsAndPenWidthSubmit() {
        setup()
        val revision = InstrumentationRegistry.getArguments().getString("visualRevision") ?: "rev_0003"
        val uri = createReferenceImage("vf_canvas_image_20260917.png")
        ActivityScenario.launch<UiAnnotationEditorActivity>(Intent(context, UiAnnotationEditorActivity::class.java)
            .putExtra(UiAnnotationEditorActivity.EXTRA_TASK_ID, verificationTask())
            .putExtra(UiAnnotationEditorActivity.EXTRA_REVISION_LABEL, revision)
            .putExtra(UiAnnotationEditorActivity.EXTRA_APP_NAME, "화면 수정 검증")).use { scenario ->
            await { findId("uiAdditionInstruction") != null || findId("btnUiAnnotationBehaviorTool") != null }
            if (findId("uiAdditionInstruction") != null) { tap(text("닫기")); await { findId("uiAdditionInstruction") == null } }
            await { findText("횟수 증가") != null && findId("btnUiAnnotationBehaviorTool") != null }
            tap(id("btnUiAnnotationBehaviorTool")); tap(text("횟수 증가"))
            await { findId("uiAdditionInstruction") != null }
            attachReferenceThroughPicker(uri); await { hasCanvasImage() }
            val moved = moveAndResizeCanvasImage(scenario)
            val row = listOf("uiSketchPen","uiSketchEraser","uiSketchUndo","uiSketchRedo","uiSketchAddImage","uiSketchOriginal")
                .map { Rect().also(id(it)::getBoundsInScreen) }
            assertEquals(1, row.map { it.top }.distinct().size)
            tap(id("uiSketchPen"))
            await { findText("펜 굵기") != null }; tap(text("굵은 선"))
            await { findText("펜 굵기") == null && findId("uiAdditionInstruction") != null }
            drawInEditor(scenario)
            val instruction = "선택한 횟수 증가 버튼의 기존 2씩 증가하는 동작과 모양을 유지해줘. 캔버스에 넣은 이미지는 보라색 스타일 참고용이고 그린 선은 강조 표시야. 기존 숫자 저장과 초기화, 메모 기능을 유지해줘."
            setText(id("uiAdditionInstruction"),instruction)
            scenario.recreate(); await { findId("uiAdditionInstruction")?.text?.toString() == instruction && hasCanvasImage() }
            scenario.onActivity { activity ->
                val a = session(activity).pendingModification!!
                assertEquals(moved,a.canvasImages.single().bounds)
                assertEquals(.018f,a.sketch!!.strokes.last().width,.00001f)
            }
            screenshot("v3_modification_canvas_image")
            tap(text("표시 저장")); await { findId("uiAdditionInstruction") == null }
            tap(id("btnUiAnnotationAddTool"))
            val canvas = Rect().also(id("uiAnnotationCanvas")::getBoundsInScreen)
            tapAt(canvas.exactCenterX(),canvas.top+canvas.height()*.90f)
            await { findId("btnUiAnnotationDraw")?.isVisibleToUser == true };tap(id("btnUiAnnotationDraw"))
            await { findId("uiAdditionInstruction") != null }
            attachReferenceThroughPicker(uri); await { hasCanvasImage() }
            val addedBounds = moveAndResizeCanvasImage(scenario)
            setText(id("uiAdditionInstruction"),"초록 영역 안에서 캔버스에 배치한 보라색 BUTTON 이미지를 그 위치와 크기에 맞춰 실제 이미지로 추가해줘. 참고용이 아니라 원본 이미지 파일을 사용하는 요소야. 이 이미지의 접근성 설명은 추가 이미지로 정하고, 누르면 바로 아래에 이미지 선택됨이라는 글자가 표시되게 해줘. 기존 숫자 증가, 초기화, 메모 입력과 저장 기능을 모두 유지해줘.")
            scenario.recreate(); await { findId("uiAdditionInstruction") != null && hasCanvasImage() }
            scenario.onActivity { activity ->
                val a = session(activity).pendingAddition!!
                assertEquals(addedBounds,a.canvasImages.single().bounds)
                assertTrue(a.addition!!.strokes.isEmpty())
            }
            screenshot("v3_add_canvas_image")
            tap(text("표시 저장")); await { findId("uiAdditionInstruction") == null && findId("btnUiAnnotationSave")?.isEnabled == true }
            screenshot("v3_canvas_images_marked")
            tap(id("btnUiAnnotationSave"));await(60000) { findId("uiAnnotationCanvas") == null }
        }
        sendSavedChanges("저장한 UI 표시를 적용해줘. 추가 영역의 이미지는 캔버스에 배치한 원본 이미지를 실제로 사용해줘.",revision)
    }

    @Test fun generatedCanvasImageIsInteractive() {
        setup()
        val name = "kr.ac.kangwon.hai.generated.customapp"+verificationTask().take(8)
        context.startActivity(context.packageManager.getLaunchIntentForPackage(name)!!.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        SystemClock.sleep(1200);findText("건너뛰기")?.let(::tap)
        await { findText("횟수 증가") != null }
        fun imageNode() = nodes(automation.rootInActiveWindow).firstOrNull { it.isVisibleToUser && it.contentDescription?.toString() == "추가 이미지" }
        await {
            if (imageNode() == null) nodes(automation.rootInActiveWindow).firstOrNull { it.isScrollable }?.performAction(AccessibilityNodeInfo.ACTION_SCROLL_FORWARD)
            imageNode() != null
        }
        screenshot("v3_generated_image_before_tap")
        tap(imageNode()!!);await { findText("이미지 선택됨") != null };screenshot("v3_generated_image_clicked")
    }

    private fun hasCanvasImage() = nodes(automation.rootInActiveWindow).any { it.isVisibleToUser && it.text?.startsWith("이미지 1장 / 최대 5장") == true }

    private fun moveAndResizeCanvasImage(scenario: ActivityScenario<UiAnnotationEditorActivity>): UiNormalizedRect {
        var result: UiNormalizedRect? = null
        scenario.onActivity { activity ->
            val field = activity.javaClass.getDeclaredField("additionDialog").apply { isAccessible = true }
            val dialog = field.get(activity) as UiVisualChangeDialog
            val view = dialog.findViewById<UiSketchCanvasView>(kr.ac.kangwon.hai.vibefactory.R.id.uiAdditionSketchCanvas)
            fun drag(a: UiSketchPoint,b: UiSketchPoint) {
                val now = SystemClock.uptimeMillis()
                listOf(MotionEvent.ACTION_DOWN to a, MotionEvent.ACTION_MOVE to b, MotionEvent.ACTION_UP to b).forEach { (action,p) ->
                    val q=view.viewport.screenPoint(p)
                    MotionEvent.obtain(now,SystemClock.uptimeMillis(),action,q.x,q.y,0).also { view.dispatchTouchEvent(it);it.recycle() }
                }
            }
            val b=view.imageLayers.single().bounds
            val center=UiSketchPoint((b.left+b.right)/2,(b.top+b.bottom)/2)
            drag(center,UiSketchPoint(center.x+.08f,center.y-.04f))
            val moved=view.imageLayers.single().bounds
            assertNotEquals(b,moved)
            drag(UiSketchPoint(moved.right,moved.bottom),UiSketchPoint(moved.right-.08f,moved.bottom-.08f))
            result=view.imageLayers.single().bounds
            assertNotEquals(moved,result)
            view.undo();assertEquals(moved,view.imageLayers.single().bounds)
            view.redo();assertEquals(result,view.imageLayers.single().bounds)
        }
        return result!!
    }

    @Test fun generatedAppCounterAndMemoWork() {
        setup()
        val task = verificationTask()
        val stage = InstrumentationRegistry.getArguments().getString("visualStage") ?: "baseline"
        val packageName = "kr.ac.kangwon.hai.generated.customapp" + task.take(8)
        fun launch() {
            context.startActivity(checkNotNull(context.packageManager.getLaunchIntentForPackage(packageName)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            await { nodes(automation.rootInActiveWindow).any { it.packageName?.toString() == packageName } }
            SystemClock.sleep(1000)
            findText("건너뛰기")?.let(::tap)
            await { findText("횟수 증가") != null }
        }
        fun count(): Int? = nodes(automation.rootInActiveWindow).mapNotNull {
            Regex("횟수\\s*:\\s*(\\d+)").find(it.text?.toString().orEmpty())?.groupValues?.get(1)?.toIntOrNull()
        }.firstOrNull()
        launch(); val before = checkNotNull(count())
        tap(text("횟수 증가")); await { count() == before + if (stage == "final") 2 else 1 }
        tap(text("초기화")); await { count() == 0 }
        if (stage == "final") {
            val input = nodes(automation.rootInActiveWindow).first { it.isVisibleToUser && it.className?.toString()?.endsWith("EditText") == true }
            setText(input, "스케치와 이미지 저장 확인")
            tap(text("메모 저장"))
            await { nodes(automation.rootInActiveWindow).any { it.text?.contains("저장된 메모: 스케치와 이미지 저장 확인") == true } }
            screenshot("10_generated_final")
            tap(text("횟수 증가")); await { count() == 2 }
            // Background normally before process termination so Android can flush pending
            // SharedPreferences.apply() writes in the Activity stop lifecycle.
            assertTrue(automation.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_HOME))
            SystemClock.sleep(800)
            android.os.ParcelFileDescriptor.AutoCloseInputStream(automation.executeShellCommand("am force-stop $packageName")).use { it.readBytes() }
            launch()
            await { nodes(automation.rootInActiveWindow).any { it.text?.contains("저장된 메모: 스케치와 이미지 저장 확인") == true } }
            assertEquals(2, count())
        }
        screenshot("generated_$stage")
    }

    private fun verificationTask(): String {
        val task = File(context.getExternalFilesDir(null), "visual_e2e_task.txt").readText().trim()
        require(task.isNotBlank())
        return task
    }

    private fun session(activity: UiAnnotationEditorActivity): UiAnnotationSession {
        val getter = activity.javaClass.getDeclaredMethod("getViewModel").apply { isAccessible = true }
        return (getter.invoke(activity) as UiAnnotationViewModel).session!!
    }

    private fun hideEditorKeyboard(scenario: ActivityScenario<UiAnnotationEditorActivity>) {
        scenario.onActivity { activity ->
            val field = activity.javaClass.getDeclaredField("additionDialog").apply { isAccessible = true }
            val dialog = field.get(activity) as UiVisualChangeDialog
            val input = dialog.findViewById<android.widget.EditText>(kr.ac.kangwon.hai.vibefactory.R.id.uiAdditionInstruction)
            (activity.getSystemService(android.content.Context.INPUT_METHOD_SERVICE) as android.view.inputmethod.InputMethodManager)
                .hideSoftInputFromWindow(input.windowToken, 0)
            input.clearFocus()
        }
    }

    private fun drawInEditor(scenario: ActivityScenario<UiAnnotationEditorActivity>, addition: Boolean = false) {
        scenario.onActivity { activity ->
            val field = activity.javaClass.getDeclaredField("additionDialog").apply { isAccessible = true }
            val dialog = field.get(activity) as UiVisualChangeDialog
            val view = dialog.findViewById<UiSketchCanvasView>(kr.ac.kangwon.hai.vibefactory.R.id.uiAdditionSketchCanvas)
            fun stroke(points: List<UiSketchPoint>) {
                val now = SystemClock.uptimeMillis()
                points.forEachIndexed { i, point ->
                    val screen = view.viewport.screenPoint(point)
                    val action = if (i == 0) MotionEvent.ACTION_DOWN else if (i == points.lastIndex) MotionEvent.ACTION_UP else MotionEvent.ACTION_MOVE
                    val event = MotionEvent.obtain(now, SystemClock.uptimeMillis(), action, screen.x, screen.y, 0)
                    view.dispatchTouchEvent(event); event.recycle()
                }
            }
            if (addition) {
                stroke(listOf(UiSketchPoint(.05f,.08f), UiSketchPoint(.95f,.08f), UiSketchPoint(.95f,.35f), UiSketchPoint(.05f,.35f), UiSketchPoint(.05f,.08f)))
                stroke(listOf(UiSketchPoint(.08f,.50f), UiSketchPoint(.60f,.50f), UiSketchPoint(.63f,.72f), UiSketchPoint(.08f,.72f), UiSketchPoint(.08f,.50f)))
            } else {
                stroke(listOf(UiSketchPoint(.12f,.12f), UiSketchPoint(.88f,.12f), UiSketchPoint(.96f,.5f), UiSketchPoint(.88f,.88f), UiSketchPoint(.12f,.88f), UiSketchPoint(.04f,.5f), UiSketchPoint(.12f,.12f)))
            }
        }
    }

    private fun createReferenceImage(name: String): android.net.Uri {
        val values = android.content.ContentValues().apply {
            put(android.provider.MediaStore.Images.Media.DISPLAY_NAME, name)
            put(android.provider.MediaStore.Images.Media.MIME_TYPE, "image/png")
            put(android.provider.MediaStore.Images.Media.RELATIVE_PATH, "Pictures/VibeFactoryTests")
        }
        val uri = context.contentResolver.insert(android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)!!
        val bitmap = Bitmap.createBitmap(640, 240, Bitmap.Config.ARGB_8888)
        val canvas = android.graphics.Canvas(bitmap)
        canvas.drawColor(android.graphics.Color.WHITE)
        val paint = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = android.graphics.Color.rgb(123,31,162) }
        canvas.drawRoundRect(24f,24f,616f,216f,48f,48f,paint)
        paint.color = android.graphics.Color.WHITE; paint.textSize = 58f; paint.textAlign = android.graphics.Paint.Align.CENTER
        canvas.drawText("BUTTON", 320f, 140f, paint)
        context.contentResolver.openOutputStream(uri)!!.use { bitmap.compress(Bitmap.CompressFormat.PNG,100,it) }
        bitmap.recycle()
        return uri
    }

    private fun attachReferenceThroughPicker(uri: android.net.Uri) {
        // Inject a picker result for this test-created image through the real activity callback,
        // avoiding reading or selecting any participant photos from the gallery.
        val filter = android.content.IntentFilter(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            addDataType("image/*")
        }
        val monitor = instrumentation.addMonitor(filter,
            android.app.Instrumentation.ActivityResult(android.app.Activity.RESULT_OK, Intent().setData(uri)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)), true)
        try {
            tap(id("uiSketchAddImage")); SystemClock.sleep(700)
            assertEquals("Image picker intent must be intercepted", 1, monitor.hits)
        }
        finally { instrumentation.removeMonitor(monitor) }
    }

    private fun serverRevisions(): kr.ac.kangwon.hai.vibefactory.TaskRevisionsResponse {
        val prefs = context.getSharedPreferences(HostAppConfig.PREFS_NAME, 0)
        return kotlinx.coroutines.runBlocking {
            kr.ac.kangwon.hai.vibefactory.createVibeApiService().getTaskRevisions(
                verificationTask(),
                prefs.getString(HostAppConfig.PREF_DEVICE_ID, "")!!,
                phoneNumber = prefs.getString(HostAppConfig.PREF_PHONE_NUMBER, null))
        }
    }

    private fun sendSavedChanges(request: String, revision: String) {
        ActivityScenario.launch<MainActivity>(Intent(context, MainActivity::class.java)).use { scenario ->
            await { findId("btnOpenDrawer") != null }
            tap(id("btnOpenDrawer")); await { findText("화면 수정 검증") != null }; tap(text("화면 수정 검증"))
            await { findId("checkUseSavedUi")?.isEnabled == true }
            // Let restoration finish before entering input; assert the selected state explicitly.
            SystemClock.sleep(1500)
            setText(id("inputPrompt"), request)
            await { findId("inputPrompt")?.text?.toString() == request }
            if (!id("checkUseSavedUi").isChecked) assertTrue(id("checkUseSavedUi").performAction(AccessibilityNodeInfo.ACTION_CLICK))
            await { findId("checkUseSavedUi")?.isChecked == true }
            SystemClock.sleep(500)
            assertTrue(id("checkUseSavedUi").isChecked)
            assertEquals(request, id("inputPrompt").text.toString())
            screenshot("chat_before_submit"); tap(id("btnSend"))
            await(120000) {
                scenario.onActivity { activity ->
                    val list = activity.findViewById<androidx.recyclerview.widget.RecyclerView>(kr.ac.kangwon.hai.vibefactory.R.id.recyclerMessages)
                    list.scrollToPosition((list.adapter?.itemCount ?: 1) - 1)
                }
                findText("진행")?.let(::tap)
                // The progress bubble can be below the keyboard or scroll viewport.
                // Verify creation of a new server revision instead of a visible cancel button.
                serverRevisions().revisions.any { it.revision_label > revision }
            }
            screenshot("chat_request_sent")
        }
    }

    private fun tapAt(x: Float, y: Float) {
        val time = SystemClock.uptimeMillis()
        for (action in listOf(MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP)) {
            MotionEvent.obtain(time, SystemClock.uptimeMillis(), action, x, y, 0).also {
                it.source = android.view.InputDevice.SOURCE_TOUCHSCREEN; check(automation.injectInputEvent(it, true)); it.recycle()
            }
        }
        instrumentation.waitForIdleSync()
    }

    private fun nodes(node: AccessibilityNodeInfo?): List<AccessibilityNodeInfo> = if (node == null) emptyList()
        else listOf(node) + (0 until node.childCount).flatMap { nodes(node.getChild(it)) }
    private fun findId(name: String) = nodes(automation.rootInActiveWindow).firstOrNull { it.isVisibleToUser && it.viewIdResourceName?.endsWith("/$name") == true }
    private fun id(name: String) = checkNotNull(findId(name)) { "View missing: $name" }
    private fun findText(value: String) = nodes(automation.rootInActiveWindow).firstOrNull { it.isVisibleToUser && it.text?.toString() == value }
    private fun text(value: String) = checkNotNull(findText(value)) { "Text missing: $value" }
    private fun setText(node: AccessibilityNodeInfo, value: String) {
        assertTrue(node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, Bundle().apply {
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, value)
        }))
    }
    private fun tap(node: AccessibilityNodeInfo) {
        val r = Rect().also(node::getBoundsInScreen)
        val down = SystemClock.uptimeMillis()
        for (action in listOf(MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP)) {
            MotionEvent.obtain(down, SystemClock.uptimeMillis(), action, r.exactCenterX(), r.exactCenterY(), 0).also {
                it.source = android.view.InputDevice.SOURCE_TOUCHSCREEN; check(automation.injectInputEvent(it, true)); it.recycle()
            }
        }
        instrumentation.waitForIdleSync()
    }
    private fun await(timeout: Long = 30000, condition: () -> Boolean) {
        val deadline = SystemClock.uptimeMillis() + timeout
        while (SystemClock.uptimeMillis() < deadline) {
            if (runCatching(condition).getOrDefault(false)) return
            SystemClock.sleep(250)
        }
        screenshot("failure"); fail("UI condition timed out")
    }
    private fun screenshot(name: String) {
        SystemClock.sleep(400) // Let dialog/window transitions and button ripples settle.
        automation.takeScreenshot()?.let { bitmap ->
            val folder = File(context.getExternalFilesDir(null), "visual_change_v2").apply { mkdirs() }
            File(folder, "$name.png").outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
            bitmap.recycle()
        }
    }
}
