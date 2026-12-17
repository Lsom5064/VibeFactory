package kr.ac.kangwon.hai.vibefactory.ui_editor

/** Only build native preview widgets from a fixed allowlist; never load generated app classes. */
internal object UiPreviewViewTypes {
    private val aliases = mapOf(
        "AppCompatTextView" to "TextView", "AppCompatButton" to "Button",
        "AppCompatEditText" to "EditText", "AppCompatImageView" to "ImageView",
        "AppCompatImageButton" to "ImageButton", "AppCompatCheckBox" to "CheckBox",
        "AppCompatRadioButton" to "RadioButton", "AppCompatSeekBar" to "SeekBar",
        "AppCompatRatingBar" to "RatingBar", "MaterialCheckBox" to "CheckBox",
        "MaterialRadioButton" to "RadioButton", "MaterialSwitch" to "Switch",
        "SwitchMaterial" to "Switch", "MaterialAutoCompleteTextView" to "EditText",
        "AppCompatAutoCompleteTextView" to "EditText"
    )
    fun tag(node: UiNode, classes: Map<String, String>): String? {
        val declared = node.unqualifiedAttribute("class") ?: node.tagName
        val simple = declared.substringAfterLast('.')
        aliases[simple]?.let { return it }
        if (simple in AndroidXmlDocument.SUPPORTED_TAGS) return simple
        val base = classes[declared]?.substringAfterLast('.')
        aliases[base]?.let { return it }
        if (base != null && base != "View" && base in AndroidXmlDocument.SUPPORTED_TAGS) return base
        // An unknown container must not hide its declared XML children.
        if (node.children.isNotEmpty()) return if (node.androidAttribute("orientation") != null) "LinearLayout" else "FrameLayout"
        if (node.toolsAttribute("src") != null) return "ImageView"
        if (node.toolsAttribute("text") != null) return "TextView"
        return null
    }
}
