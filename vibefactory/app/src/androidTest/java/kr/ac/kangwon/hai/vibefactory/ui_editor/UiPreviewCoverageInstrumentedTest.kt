package kr.ac.kangwon.hai.vibefactory.ui_editor

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.view.View
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.RelativeLayout
import android.widget.ScrollView
import android.widget.TableRow
import android.widget.TextView
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kr.ac.kangwon.hai.vibefactory.UiResourceFileDto
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.ByteArrayOutputStream
import java.io.File
import java.security.MessageDigest
import java.util.UUID

@RunWith(AndroidJUnit4::class)
class UiPreviewCoverageInstrumentedTest {
    private val context get() = ApplicationProvider.getApplicationContext<Context>()
    private fun main(block: () -> Unit) = InstrumentationRegistry.getInstrumentation().runOnMainSync(block)
    private fun layout(canvas: View) {
        canvas.measure(View.MeasureSpec.makeMeasureSpec(900, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(1600, View.MeasureSpec.EXACTLY))
        canvas.layout(0, 0, 900, 1600)
    }
    @Test fun customScrollParentExposesXmlChildrenAndExplicitPreviewVisibility() = main {
        val xml = """<sample.Panel xmlns:android="$ANDROID_NAMESPACE_URI" xmlns:tools="$TOOLS_NAMESPACE_URI" android:id="@+id/panel" android:layout_width="match_parent" android:layout_height="match_parent"><LinearLayout android:layout_width="match_parent" android:layout_height="wrap_content" android:orientation="vertical"><Button android:id="@+id/action" android:layout_width="match_parent" android:layout_height="60dp" android:visibility="gone" tools:visibility="visible" tools:text="결과 저장" /></LinearLayout></sample.Panel>"""
        val document = AndroidXmlDocument.parse(xml)
        val canvas = FrameLayout(context)
        val result = UiPreviewRenderer(context).render(document, ResolvedUiResources.EMPTY, canvas,
            hiddenViewIds = setOf("action"), previewViewClasses = mapOf("sample.Panel" to "ScrollView"))
        layout(canvas)
        assertTrue(result.rootView is ScrollView)
        assertEquals(View.VISIBLE, result.nodeViews.getValue("id:action").visibility)
        assertTrue(result.nodeViews.getValue("id:action").height > 0)
        assertEquals("결과 저장", (result.nodeViews.getValue("id:action") as TextView).text.toString())
        assertEquals(xml, document.xml())
        assertFalse(document.hasChanges)
    }
    @Test fun unknownParentStillShowsStandardDescendantsWithoutClassMetadata() = main {
        val document=AndroidXmlDocument.parse("""<unknown.Container xmlns:android="$ANDROID_NAMESPACE_URI" android:layout_width="match_parent" android:layout_height="match_parent"><androidx.appcompat.widget.AppCompatButton android:id="@+id/button" android:layout_width="160dp" android:layout_height="60dp" android:text="선택 가능" /></unknown.Container>""")
        val canvas=FrameLayout(context)
        val result=UiPreviewRenderer(context).render(document,ResolvedUiResources.EMPTY,canvas)
        layout(canvas)
        assertTrue(result.rootView is FrameLayout)
        assertTrue(result.nodeViews.getValue("id:button") is android.widget.Button)
        assertFalse(result.warnings.any { it.contains("locked") })
    }
    @Test fun relativeLayoutRulesAndTableCellsUseCorrectParentParameters() = main {
        val document=AndroidXmlDocument.parse("""<RelativeLayout xmlns:android="$ANDROID_NAMESPACE_URI" android:layout_width="match_parent" android:layout_height="match_parent"><TextView android:id="@+id/first" android:layout_width="100dp" android:layout_height="40dp"/><TableLayout android:id="@+id/table" android:layout_width="match_parent" android:layout_height="wrap_content" android:layout_below="@id/first"><TableRow android:layout_width="match_parent" android:layout_height="wrap_content"><TextView android:id="@+id/cell" android:layout_width="80dp" android:layout_height="40dp" android:layout_span="2" android:text="셀"/></TableRow></TableLayout></RelativeLayout>""")
        val canvas=FrameLayout(context)
        val result=UiPreviewRenderer(context).render(document,ResolvedUiResources.EMPTY,canvas)
        layout(canvas)
        assertTrue(result.rootView is RelativeLayout)
        assertTrue(result.nodeViews.getValue("id:table").top >= result.nodeViews.getValue("id:first").bottom)
        assertTrue(result.nodeViews.getValue("id:cell").layoutParams is TableRow.LayoutParams)
        assertEquals(2,(result.nodeViews.getValue("id:cell").layoutParams as TableRow.LayoutParams).span)
    }
    @Test fun vectorPathsAndGroupTransformsRenderResolvedColors() = main {
        val xml="""<vector xmlns:android="$ANDROID_NAMESPACE_URI" android:width="24dp" android:height="24dp" android:viewportWidth="24" android:viewportHeight="24"><group android:translateX="4"><path android:fillColor="@color/icon" android:pathData="M0,4 L16,4 L16,20 L0,20 Z"/></group></vector>"""
        val resources=ResolvedUiResources.EMPTY.copy(colors=mapOf("icon" to "#FF0000"),xmlDrawables=mapOf("icon" to xml))
        val document=AndroidXmlDocument.parse("""<ImageView xmlns:android="$ANDROID_NAMESPACE_URI" android:id="@+id/image" android:layout_width="48px" android:layout_height="48px" android:src="@drawable/icon"/>""")
        val result=UiPreviewRenderer(context).render(document,resources,FrameLayout(context))
        val drawable=(result.rootView as ImageView).drawable
        val bitmap=Bitmap.createBitmap(48,48,Bitmap.Config.ARGB_8888)
        drawable.setBounds(0,0,48,48);drawable.draw(Canvas(bitmap))
        assertEquals(Color.RED,bitmap.getPixel(24,24))
        assertEquals(Color.TRANSPARENT,bitmap.getPixel(1,1))
    }
    @Test fun verifiedRasterResourcesAreRenderedAndCorruptCacheRecovers() = runBlocking {
        val bitmap=Bitmap.createBitmap(20,20,Bitmap.Config.ARGB_8888).apply { eraseColor(Color.BLUE) }
        val bytes=ByteArrayOutputStream().apply { bitmap.compress(Bitmap.CompressFormat.PNG,100,this) }.toByteArray()
        val sha=MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        val directory=File(context.cacheDir,"preview-test-${UUID.randomUUID()}")
        File(directory,"ui_preview_resources").mkdirs()
        File(directory,"ui_preview_resources/$sha").writeText("interrupted cache")
        var calls=0
        val file=UiResourceFileDto("res/drawable/photo.png","binary","image/png",sha,bytes.size.toLong())
        val images=withContext(Dispatchers.IO) { UiPreviewRasterLoader.load(listOf(file),directory) { calls++;bytes } }
        assertEquals(1,calls)
        assertEquals(Color.BLUE,images.getValue("@drawable/photo").getPixel(5,5))
        withContext(Dispatchers.IO) { UiPreviewRasterLoader.load(listOf(file),directory) { error("Verified cache should be reused") } }
        main {
            val doc=AndroidXmlDocument.parse("""<ImageView xmlns:android="$ANDROID_NAMESPACE_URI" android:id="@+id/photo" android:layout_width="40dp" android:layout_height="40dp" android:src="@drawable/photo"/>""")
            val result=UiPreviewRenderer(context).render(doc,ResolvedUiResources.EMPTY,FrameLayout(context),images)
            assertTrue((result.rootView as ImageView).drawable is android.graphics.drawable.BitmapDrawable)
        }
    }
    @Test fun recyclerItemToolsTextAndCustomParentArePreserved() = main {
        val item="""<sample.Item xmlns:android="$ANDROID_NAMESPACE_URI" xmlns:tools="$TOOLS_NAMESPACE_URI" android:layout_width="match_parent" android:layout_height="60dp"><TextView android:layout_width="match_parent" android:layout_height="match_parent" tools:text="실제 항목 미리보기"/></sample.Item>"""
        val resources=ResolvedUiResources.EMPTY.copy(layouts=mapOf("row" to item))
        val doc=AndroidXmlDocument.parse("""<androidx.recyclerview.widget.RecyclerView xmlns:android="$ANDROID_NAMESPACE_URI" xmlns:tools="$TOOLS_NAMESPACE_URI" android:layout_width="match_parent" android:layout_height="match_parent" tools:listitem="@layout/row" tools:itemCount="2"/>""")
        val canvas=FrameLayout(context)
        val result=UiPreviewRenderer(context).render(doc,resources,canvas,previewViewClasses=mapOf("sample.Item" to "FrameLayout"))
        layout(canvas)
        val list=result.rootView as androidx.recyclerview.widget.RecyclerView
        assertEquals(2,list.adapter?.itemCount)
        val texts=mutableListOf<String>()
        fun collect(view: View) { if(view is TextView) texts+=view.text.toString();if(view is android.view.ViewGroup) for(i in 0 until view.childCount) collect(view.getChildAt(i)) }
        collect(list)
        assertTrue(texts.contains("실제 항목 미리보기"))
    }
}
