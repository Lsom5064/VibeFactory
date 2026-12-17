package kr.ac.kangwon.hai.vibefactory.ui_editor

import android.graphics.Canvas
import android.graphics.Color
import android.graphics.ColorFilter
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PathMeasure
import android.graphics.PixelFormat
import android.graphics.drawable.Drawable
import androidx.core.graphics.PathParser
import org.w3c.dom.Element

/** Render generated vector paths locally; no generated code or network content is executed. */
internal class UiPreviewVectorDrawable(
    xml: String,
    private val resources: ResolvedUiResources,
    private val density: Float
) : Drawable() {
    private val root = SecureAndroidXml.parse(xml).documentElement
    private val viewportWidth = number(root, "viewportWidth", 24f).also { require(it > 0 && it.isFinite()) }
    private val viewportHeight = number(root, "viewportHeight", 24f).also { require(it > 0 && it.isFinite()) }
    private var opacity = 255
    private var filter: ColorFilter? = null
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val paths = mutableMapOf<Element, Path>()
    override fun getIntrinsicWidth() = size(root.getAttributeNS(ANDROID_NAMESPACE_URI, "width"), viewportWidth)
    override fun getIntrinsicHeight() = size(root.getAttributeNS(ANDROID_NAMESPACE_URI, "height"), viewportHeight)
    override fun setAlpha(alpha: Int) { opacity = alpha.coerceIn(0, 255); invalidateSelf() }
    override fun setColorFilter(colorFilter: ColorFilter?) { filter = colorFilter; invalidateSelf() }
    @Deprecated("Deprecated in Android") override fun getOpacity() = PixelFormat.TRANSLUCENT

    override fun draw(canvas: Canvas) {
        val save = canvas.save()
        canvas.translate(bounds.left.toFloat(), bounds.top.toFloat())
        canvas.scale(bounds.width() / viewportWidth, bounds.height() / viewportHeight)
        drawChildren(canvas, root, number(root, "alpha", 1f))
        canvas.restoreToCount(save)
    }
    private fun drawChildren(canvas: Canvas, parent: Element, alpha: Float) {
        for (i in 0 until parent.childNodes.length) {
            val node = parent.childNodes.item(i) as? Element ?: continue
            when (node.tagName.substringAfterLast(':')) {
                "group" -> {
                    val save = canvas.save()
                    val px = number(node, "pivotX", 0f); val py = number(node, "pivotY", 0f)
                    canvas.translate(number(node, "translateX", 0f) + px, number(node, "translateY", 0f) + py)
                    canvas.rotate(number(node, "rotation", 0f))
                    canvas.scale(number(node, "scaleX", 1f), number(node, "scaleY", 1f))
                    canvas.translate(-px, -py)
                    drawChildren(canvas, node, alpha)
                    canvas.restoreToCount(save)
                }
                "path", "clip-path" -> {
                    var path = paths[node] ?: runCatching { PathParser.createPathFromPathData(node.getAttributeNS(ANDROID_NAMESPACE_URI, "pathData")) }.getOrNull()?.also { paths[node] = it } ?: continue
                    path.fillType = if (node.getAttributeNS(ANDROID_NAMESPACE_URI, "fillType") == "evenOdd") Path.FillType.EVEN_ODD else Path.FillType.WINDING
                    if (node.tagName.substringAfterLast(':') == "clip-path") { canvas.clipPath(path); continue }
                    val start = number(node, "trimPathStart", 0f); val end = number(node, "trimPathEnd", 1f)
                    if (start != 0f || end != 1f) {
                        val measure = PathMeasure(path, false)
                        val offset = number(node, "trimPathOffset", 0f)
                        val from = ((start + offset) % 1f) * measure.length
                        val to = ((end + offset) % 1f) * measure.length
                        path = Path().apply {
                            if (from > to) { measure.getSegment(from, measure.length, this, true); measure.getSegment(0f, to, this, true) }
                            else measure.getSegment(from, to, this, true)
                        }
                    }
                    fun drawColor(attribute: String, style: Paint.Style, factor: Float) {
                        val value = resources.color(node.getAttributeNS(ANDROID_NAMESPACE_URI, attribute)) ?: return
                        val color = runCatching { Color.parseColor(value) }.getOrNull() ?: return
                        paint.reset(); paint.isAntiAlias = true; paint.style = style; paint.color = color
                        paint.alpha = (Color.alpha(color) * alpha * factor * opacity / 255f).toInt().coerceIn(0, 255)
                        paint.colorFilter = filter
                        paint.strokeWidth = number(node, "strokeWidth", 0f)
                        paint.strokeCap = when (node.getAttributeNS(ANDROID_NAMESPACE_URI, "strokeLineCap")) { "round" -> Paint.Cap.ROUND; "square" -> Paint.Cap.SQUARE; else -> Paint.Cap.BUTT }
                        paint.strokeJoin = when (node.getAttributeNS(ANDROID_NAMESPACE_URI, "strokeLineJoin")) { "round" -> Paint.Join.ROUND; "bevel" -> Paint.Join.BEVEL; else -> Paint.Join.MITER }
                        paint.strokeMiter = number(node, "strokeMiterLimit", 4f)
                        canvas.drawPath(path, paint)
                    }
                    drawColor("fillColor", Paint.Style.FILL, number(node, "fillAlpha", 1f))
                    if (number(node, "strokeWidth", 0f) > 0) drawColor("strokeColor", Paint.Style.STROKE, number(node, "strokeAlpha", 1f))
                }
            }
        }
    }
    private fun number(element: Element, name: String, default: Float) = element.getAttributeNS(ANDROID_NAMESPACE_URI, name).toFloatOrNull() ?: default
    private fun size(value: String, fallback: Float): Int {
        val resolved = resources.dimen(value).orEmpty()
        val factor = if (resolved.endsWith("px")) 1f else density
        return ((resolved.removeSuffix("dp").removeSuffix("dip").removeSuffix("px").toFloatOrNull() ?: fallback) * factor).toInt().coerceAtLeast(1)
    }
}
